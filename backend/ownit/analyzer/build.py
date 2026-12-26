"""Run all analyser steps and put the graph together."""

from __future__ import annotations

import ast
import hashlib
import re
import warnings
from collections.abc import Callable
from dataclasses import asdict
from pathlib import PurePosixPath
from typing import Any

from ownit.analyzer.fastapi_facts import FastApiReader
from ownit.analyzer.infer import Resolver
from ownit.analyzer.langgraph_facts import LangGraphReader
from ownit.analyzer.model import Edge, Graph, Node
from ownit.analyzer.modules import STDLIB, ModuleIndex
from ownit.analyzer.scopes import Binding, FuncInfo, Scope, ScopeBuilder, params
from ownit.analyzer.stages import calls_model, own_stage, service_of, stage_of
from ownit.analyzer.walk import SERVICE_STDLIB, Walker, is_test, package_of
from ownit.ingest import Snapshot
from ownit.stop import checkpoint

Progress = Callable[[str, int, int], None]


def _quiet(_step: str, _done: int, _total: int) -> None:
    return


def analyze(snapshot: Snapshot, progress: Progress = _quiet) -> Graph:
    graph = Graph(name=snapshot.name, commit=snapshot.commit)
    graph.others = [asdict(other) for other in snapshot.others]
    graph.declared = snapshot.declared
    graph.secrets = snapshot.secrets
    graph.notices = list(snapshot.notices)

    trees: dict[str, ast.Module] = {}
    builders: dict[str, ScopeBuilder] = {}
    total = len(snapshot.files)
    for number, source in enumerate(snapshot.files):
        checkpoint()
        progress("Reading files", number, total)
        _file_node(graph, source.path, source.lines, source.sha)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # odd escapes in their strings are not our news
                tree = _parse(source.text)
            builder = ScopeBuilder(source.path)
            builder.visit(tree)
        except (SyntaxError, ValueError, RecursionError, MemoryError) as error:  # MemoryError: nested too deeply
            line = getattr(error, "lineno", None) or 1
            message = getattr(error, "msg", None) or "this file is too complex to read"
            words = sorted(set(re.findall(r"[A-Za-z_]\w*", source.text)))[:5000]  # who might be used in there
            graph.errors.append({"file": source.path, "line": line, "message": str(message), "words": words,
                                 "test": is_test(source.path)})
            graph.nodes[source.path].attrs["error"] = str(message)
            continue
        trees[source.path] = tree
        builders[source.path] = builder

    resolver = Resolver(ModuleIndex([f.path for f in snapshot.files]), builders)
    texts = {f.path: f.text.split("\n") for f in snapshot.files}
    config = {}
    for path, builder in builders.items():
        _name_objects(resolver, trees[path])
        config.update(_config_nodes(graph, resolver, builder))
        for info in builder.classes:
            _class_node(graph, info.id, info.name, info.node, info.outer, texts[path])

    # Pass 1 learns which functions are passed around. Pass 2 uses that and records the edges.
    base_edges = list(graph.edges)
    for step in (1, 2):
        graph.edges = list(base_edges)
        graph.unresolved.clear()
        graph.facts.clear()
        resolver.reset()
        fastapi, langgraph = FastApiReader(graph, resolver), LangGraphReader(graph, resolver)
        walker = Walker(graph, resolver, [fastapi, langgraph], frozenset(STDLIB))
        walker.config_ids = set(config)
        for number, (path, tree) in enumerate(trees.items()):
            progress("Finding names" if step == 1 else "Linking calls", number, len(trees))
            walker.file_body(path, tree, builders[path].module)
    progress("Reading frameworks", 0, 1)
    for builder in builders.values():
        checkpoint()
        for func in builder.functions:
            _function_node(graph, resolver, func, texts[builder.file])
    fastapi.finish(walker)
    langgraph.finish(walker)
    linked = fastapi.linked_functions | langgraph.linked_functions
    for ident in linked:
        graph.nodes[ident].attrs["framework"] = True
    graph.call_counts = walker.counts
    _packages(graph)
    _stages(graph, resolver, walker)
    _entries(graph, resolver)
    return graph


def _parse(text: str) -> ast.Module:
    """Parse a file. Python 3.14 allows `except A, B:`, which our 3.12 parser rejects, so add the brackets."""
    for _ in range(50):
        try:
            return ast.parse(text)
        except SyntaxError as error:
            if "multiple exception types must be parenthesized" not in error.msg or not error.lineno:
                raise
            lines = text.split("\n")
            line = lines[error.lineno - 1]
            if len(line) > 1000:
                raise  # nobody writes this, and the search below would take very long
            lines[error.lineno - 1] = re.sub(r"\bexcept(\*?)\s+([^:()]+?)\s*:", r"except\1 (\2):", line, count=1)
            if lines[error.lineno - 1] == line:
                raise
            text = "\n".join(lines)
    return ast.parse(text)


def _name_objects(resolver: Resolver, tree: ast.Module) -> None:
    """Remember the variable name of objects like graph = StateGraph(...)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign | ast.AnnAssign) and isinstance(node.value, ast.Call):
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            name = getattr(target, "id", "") or getattr(target, "attr", "")
            call: ast.expr = node.value
            while isinstance(call, ast.Call):
                if name:
                    resolver.object_names[id(call)] = name
                call = call.func.value if isinstance(call.func, ast.Attribute) else call.func


# --- nodes -------------------------------------------------------------------------------------


def _file_node(graph: Graph, path: str, lines: int, sha: str) -> None:
    graph.nodes[path] = Node(path, "file", PurePosixPath(path).name, path, 1, lines, "found on disk",
                             attrs={"sha": sha, "test": is_test(path), "loc": lines})
    child = path
    for parent in PurePosixPath(path).parents:
        if str(parent) == ".":
            break
        ident = f"{parent}/"
        new = ident not in graph.nodes
        if new:
            graph.nodes[ident] = Node(ident, "folder", parent.name, str(parent), how="found on disk")
        graph.edges.append(Edge(ident, child, "defines", path, 0, "folder"))
        if not new:
            break
        child = ident


def _doc(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str:
    text = ast.get_docstring(node) or ""
    return text.strip().split("\n\n")[0].replace("\n", " ")[:300]


def _content_hash(lines: list[str], node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str:
    start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    body = "\n".join(line.rstrip() for line in lines[start - 1:node.end_lineno])
    return hashlib.sha256(body.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _class_node(graph: Graph, ident: str, name: str, node: ast.ClassDef, outer: Scope, lines: list[str]) -> None:
    fields = [s.target.id for s in node.body if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name)]
    end = node.end_lineno or node.lineno
    graph.nodes[ident] = Node(
        ident, "class", name, outer.file, node.lineno, end, "class statement",
        attrs={"doc": _doc(node), "hash": _content_hash(lines, node), "test": is_test(outer.file), "fields": fields,
               "bases": [ast.unparse(b) for b in node.bases], "loc": end - node.lineno + 1},
    )
    graph.edges.append(Edge(outer.owner, ident, "defines", outer.file, node.lineno, "class statement"))


def _function_node(graph: Graph, resolver: Resolver, func: FuncInfo, lines: list[str]) -> None:
    node = func.node
    decorators = [ast.unparse(d)[:100] for d in node.decorator_list]
    listed = []
    for arg, default in params(node):
        item: dict[str, Any] = {"name": arg.arg, "required": default is None}
        if default is not None:
            item["default"] = ast.unparse(default)[:80]
        listed.append(item)
    if func.cls and listed and not any(d == "staticmethod" for d in decorators):
        listed = listed[1:]
    siblings = len([b for b in func.outer.bindings[func.name] if b.kind != "param"])
    chain, outside = resolver.mro(func.cls.id) if func.cls else ([], False)
    graph.nodes[func.id] = Node(
        func.id, "function", (f"{func.cls.name}." if func.cls else "") + func.name, func.scope.file, node.lineno,
        node.end_lineno or node.lineno, "async def" if func.is_async else "def",
        attrs={
            "doc": _doc(node), "hash": _content_hash(lines, node), "test": is_test(func.scope.file),
            "async": func.is_async, "generator": func.is_generator, "decorators": decorators,
            "opaque": resolver.opaque_decorators(func), "params": listed, "method": bool(func.cls),
            "star_params": bool(node.args.vararg or node.args.kwarg), "redefined": siblings > 1,
            "parent_defines": any(func.name in c.scope.bindings for c in chain[1:]), "outside_base": outside,
            "abstract": any("abstractmethod" in d for d in decorators),
            "nested": func.outer.kind == "function", "loc": (node.end_lineno or node.lineno) - node.lineno + 1,
            "statements": len(node.body), "first_line": node.body[0].lineno,
        },
    )
    graph.edges.append(Edge(func.outer.owner, func.id, "defines", func.scope.file, node.lineno, "def statement"))


def _env_name(node: ast.AST | None) -> tuple[str, ast.expr | None] | None:
    """(variable, default) for os.getenv("X", d), os.environ.get("X", d), os.environ["X"], int(os.getenv(..))."""
    if isinstance(node, ast.Call):
        text = ast.unparse(node.func)
        if text in {"os.getenv", "getenv", "os.environ.get", "environ.get"} and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                return first.value, node.args[1] if len(node.args) > 1 else None
        if text in {"int", "float", "str", "bool"} and node.args:
            return _env_name(node.args[0])
    if isinstance(node, ast.Subscript) and ast.unparse(node.value) in {"os.environ", "environ"}:
        if isinstance(node.slice, ast.Constant):
            return str(node.slice.value), None
    if isinstance(node, ast.BoolOp):
        return _env_name(node.values[0])
    return None


def _config_nodes(graph: Graph, resolver: Resolver, builder: ScopeBuilder) -> dict[str, Node]:
    """Module constants in capitals, and the fields of settings classes."""
    found: dict[str, Node] = {}

    def add(scope: Scope, name: str, binding: Binding, ident: str) -> None:
        env = _env_name(binding.node)
        value = None if env else resolver.constant(binding.node, scope)
        if not env and not isinstance(value, str | int | float | bool):
            return
        attrs: dict[str, Any] = {"test": is_test(builder.file)}
        if env:
            attrs["env"] = env[0]
            if isinstance(env[1], ast.Constant):
                attrs["default"] = env[1].value
        else:
            attrs["value"] = value if not isinstance(value, str) else value[:200]
        found[ident] = Node(ident, "config", name, builder.file, binding.line, binding.line, "constant", attrs=attrs)
        graph.edges.append(Edge(scope.owner, ident, "defines", builder.file, binding.line, "assignment"))

    for name, bindings in builder.module.bindings.items():
        if name.isupper() and len(bindings) == 1 and bindings[0].kind == "assign":
            add(builder.module, name, bindings[0], f"{builder.file}::{name}")
    for info in builder.classes:
        if any("BaseSettings" in ast.unparse(base) for base in info.node.bases):
            for name, bindings in info.scope.bindings.items():
                if len(bindings) == 1 and bindings[0].kind == "assign":
                    add(info.scope, name, bindings[0], f"{info.id}.{name}")
    graph.nodes.update(found)
    return found


# --- packages, stages and entry points ---------------------------------------------------------


def _packages(graph: Graph) -> None:
    for edge in graph.edges:
        if edge.dst.startswith("pkg:") and edge.dst not in graph.nodes:
            name = edge.dst.removeprefix("pkg:")
            graph.nodes[edge.dst] = Node(
                edge.dst, "package", name, how="import statement",
                attrs={"service": service_of(name), "stdlib": name in SERVICE_STDLIB},
            )


def _stages(graph: Graph, resolver: Resolver, walker: Walker) -> None:
    seen: set[tuple[str, str, int]] = set()

    def add(stage: str, owner: str, file: str, line: int, text: str, confidence: str) -> None:
        if (stage, file, line) not in seen and not is_test(file):
            seen.add((stage, file, line))
            graph.stages.append({"stage": stage, "owner": owner, "file": file, "line": line, "text": text,
                                 "confidence": confidence})

    for ref, ctx, node in walker.external_calls:
        stage = stage_of(ref)
        if stage and package_of(ref) not in STDLIB:
            end = node.func.end_lineno if isinstance(node.func, ast.Attribute) else node.lineno
            add(stage, ctx.owner, ctx.scope.file, end or node.lineno, ref, "certain")
            if calls_model(ref):
                graph.facts.append({"kind": "model_call", "owner": ctx.owner, "file": ctx.scope.file,
                                    "line": end or node.lineno, "text": ref, "guarded": ctx.guarded})
    for cls in resolver.classes.values():
        for base in resolver.bases(cls):
            stage = stage_of(base.ref) if base.kind == "ext" else None
            if stage:
                add(stage, cls.id, cls.scope.file, cls.node.lineno, f"{cls.name} extends {base.ref}", "certain")
        if cls.name.endswith(("VectorStore", "VectorDB")):
            add("store", cls.id, cls.scope.file, cls.node.lineno, cls.name, "possible")
    for func in resolver.functions.values():
        stage = own_stage(func.name)
        if stage:
            add(stage, func.id, func.scope.file, func.node.lineno, func.name, "possible")


def _command_line(resolver: Resolver, func: FuncInfo) -> int:
    """The line of a Typer or Click command decorator, or 0."""
    for decorator in func.node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if not (isinstance(target, ast.Attribute) and target.attr in {"command", "callback"}):
            continue
        for value in resolver.eval(target.value, func.outer):
            if value.kind in {"ext", "extinst"} and value.ref.split(".")[0] in {"typer", "click"}:
                return decorator.lineno
            if value.kind == "func":  # @cli.command() where cli is itself a @click.group()
                names = resolver.decorator_names(resolver.functions[value.ref])
                if any(n.startswith("click.") for n in names):
                    return decorator.lineno
    return 0


def _entries(graph: Graph, resolver: Resolver) -> None:
    """Where work starts when it is not an HTTP request."""
    for owner in {e.src for e in graph.edges if e.src.startswith("main:")} | {
        u.src for u in graph.unresolved if u.src.startswith("main:")
    }:
        file = owner.removeprefix("main:")
        line = min((e.line for e in graph.edges if e.src == owner and e.line), default=1)
        run = "streamlit run" if any(e.src == file and e.dst == "pkg:streamlit" for e in graph.edges) else "python"
        graph.nodes[owner] = Node(owner, "entry", f"{run} {file}", file, line, line,
                                  'if __name__ == "__main__"', attrs={"entry_type": "script", "test": is_test(file)})
    for func in resolver.functions.values():
        line = _command_line(resolver, func)
        if line:
            ident = f"command:{func.id}"
            graph.nodes[ident] = Node(ident, "entry", f"command {func.name}", func.scope.file, line, line,
                                      "command decorator", attrs={"entry_type": "command"})
            graph.edges.append(Edge(ident, func.id, "handles", func.scope.file, line, "command decorator"))
            graph.nodes[func.id].attrs["framework"] = True
    imported = {e.dst for e in graph.edges if e.kind == "imports"}
    has_other = any(n.kind in {"endpoint", "graph"} or n.kind == "entry" and n.attrs["entry_type"] != "startup"
                    for n in graph.nodes.values())
    for node in list(graph.of_kind("file")):
        streamlit = any(e.src == node.id and e.dst == "pkg:streamlit" for e in graph.edges)
        if node.id in imported or node.attrs["test"] or f"main:{node.id}" in graph.nodes:
            continue
        does_work = any(e.src == node.id and e.kind == "calls" for e in graph.edges)
        if does_work and (streamlit or not has_other):
            ident = f"script:{node.id}"
            label = f"{'streamlit run' if streamlit else 'python'} {node.id}"
            graph.nodes[ident] = Node(ident, "entry", label, node.id, 1, 1, "top-level script",
                                      attrs={"entry_type": "script"})
            graph.edges.append(Edge(ident, node.id, "handles", node.id, 1, "runs the whole file"))


__all__ = ["analyze"]
