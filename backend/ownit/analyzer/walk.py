"""Walk each file in the order Python runs it and record imports, calls and references as edges."""

from __future__ import annotations

import ast
from dataclasses import dataclass, replace
from typing import Any, Protocol

from ownit.analyzer.infer import FRAMEWORK_OBJECTS, Resolver, Value
from ownit.analyzer.model import Edge, Graph, Unresolved
from ownit.analyzer.scopes import Binding, ClassInfo, FuncInfo, FunctionNode, Scope, params
from ownit.stop import checkpoint

# Calls that run a coroutine or read a generator to the end.
CONSUMERS = {"list", "sum", "tuple", "set", "sorted", "dict", "max", "min", "any", "all", "frozenset", "next"}
CALLING_BUILTINS = {"sorted", "map", "filter", "max", "min"}  # these call a function they are given
RUNNERS = {"asyncio.run", "anyio.run", "asyncio.wait_for"}
SERVICE_STDLIB = {"sqlite3", "urllib", "http", "smtplib", "socket", "subprocess", "ftplib", "imaplib"}
MAX_NAME_MATCHES = 6
GRAPH_RUN_CALLS = {"invoke", "ainvoke", "stream", "astream", "astream_events", "batch", "abatch"}
BUILTIN_METHODS = {name for kind in (str, bytes, list, dict, set, tuple, int, float) for name in dir(kind)}

HOW = {
    "imported": "imported name",
    "global": "name defined in this file",
    "attribute": "name inside an imported module",
    "star": "name from a star import",
    "method": "method of a known type",
    "local": "local name",
    "dynamic": "looked up by a computed name",
    "argument": "function passed as an argument",
}


@dataclass(frozen=True)
class Ctx:
    owner: str
    scope: Scope
    conditional: str = ""  # why the line may be skipped
    guarded: bool = False
    deferred: bool = False
    type_only: bool = False
    annotation: bool = False
    linked: bool = False  # argument of a framework call that we model with its own edge

    def when(self, why: str) -> Ctx:
        return replace(self, conditional=self.conditional or why)


class Hook(Protocol):
    """A framework reader. It sees every call and decorator."""

    def on_call(self, node: ast.Call, ctx: Ctx, values: list[Value]) -> bool:
        """Return True if function arguments of this call are linked by the hook."""
        ...

    def on_decorated(self, info: FuncInfo, decorator: ast.expr, ctx: Ctx) -> None: ...


def package_of(ref: str) -> str:
    parts = ref.replace("()", "").replace("[]", "").split(".")
    return ".".join(parts[:2]) if parts[0] == "google" and len(parts) > 1 else parts[0]


def _leaves(node: ast.AST) -> bool:
    """True if some path through this statement returns early (so what follows may not run)."""
    known = getattr(node, "_ownit_leaves", None)
    if known is None:
        known = False
        if not isinstance(node, ast.Return | ast.expr | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            known = any(isinstance(child, ast.Return | ast.Continue | ast.Break) or _leaves(child)
                        for child in ast.iter_child_nodes(node))
        node._ownit_leaves = known  # type: ignore[attr-defined]  # asked again at every nesting level
    return bool(known)


class Walker:
    def __init__(self, graph: Graph, resolver: Resolver, hooks: list[Hook], stdlib: frozenset[str]) -> None:
        self.graph = graph
        self.r = resolver
        self.hooks = hooks
        self.stdlib = stdlib
        self.consumed: set[int] = set()
        self.counts = {"certain": 0, "possible": 0, "external": 0, "builtin": 0, "unresolved": 0}
        self.external_calls: list[tuple[str, Ctx, ast.Call]] = []  # (dotted ref, where, node)
        self.methods: dict[str, list[FuncInfo]] = {}
        for func in resolver.functions.values():
            if func.cls:
                self.methods.setdefault(func.name, []).append(func)
        self.properties = {name: matching for name, funcs in self.methods.items()
                           if (matching := [f for f in funcs if resolver.is_property(f.id)])}
        self.project_names = {func.name for func in resolver.functions.values()}
        self.config_ids: set[str] = set()
        self.future = False
        self.file = ""

    # --- output ----------------------------------------------------------------------------

    def edge(self, ctx: Ctx, dst: str, kind: Any, node: ast.AST, how: str, certain: bool, **attrs: Any) -> None:
        if ctx.conditional:
            attrs.update(conditional=True, why=ctx.conditional)
        if ctx.guarded:
            attrs["guarded"] = True
        for flag in ("deferred", "type_only", "annotation", "linked"):
            if getattr(ctx, flag):
                attrs[flag] = True
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Attribute | ast.Call) and node.end_lineno and isinstance(node, ast.Attribute):
            line = node.end_lineno
        self.graph.edges.append(
            Edge(ctx.owner, dst, kind, self.file, line, how, "certain" if certain else "possible",
                 {k: v for k, v in attrs.items() if v})
        )

    # --- statements ------------------------------------------------------------------------

    def file_body(self, file: str, tree: ast.Module, scope: Scope) -> None:
        self.file = file
        self.future = any(
            isinstance(s, ast.ImportFrom) and s.module == "__future__" and any(a.name == "annotations" for a in s.names)
            for s in tree.body
        )
        self.body(tree.body, Ctx(file, scope))

    def body(self, statements: list[ast.stmt], ctx: Ctx) -> None:
        for statement in statements:
            checkpoint()
            self.statement(statement, ctx)
            if _leaves(statement):
                ctx = ctx.when("after a line that can return early")

    def statement(self, node: ast.stmt, ctx: Ctx) -> None:
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                self.function(node, ctx)
            case ast.ClassDef():
                self.class_(node, ctx)
            case ast.Import() | ast.ImportFrom():
                self.import_(node, ctx)
            case ast.If():
                self.if_(node, ctx)
            case ast.For() | ast.AsyncFor():
                self.consume(node.iter)
                self.expr(node.iter, ctx)
                self.body(node.body, ctx.when("inside a loop"))
                self.body(node.orelse, ctx.when("after a loop"))
            case ast.While():
                self.expr(node.test, ctx)
                self.body(node.body, ctx.when("inside a loop"))
                self.body(node.orelse, ctx.when("after a loop"))
            case ast.Try() | ast.TryStar():
                self.body(node.body, replace(ctx, guarded=ctx.guarded or bool(node.handlers)))
                for handler in node.handlers:
                    self.expr(handler.type, ctx.when("only after an error"))
                    self.body(handler.body, ctx.when("only after an error"))
                swallowed = any(not isinstance(h.body[-1], ast.Raise) for h in node.handlers)
                self.body(node.orelse, ctx.when("only when no error happened") if swallowed else ctx)
                self.body(node.finalbody, ctx)
            case ast.With() | ast.AsyncWith():
                inner = ctx
                for item in node.items:
                    self.consume(item.context_expr)
                    self.expr(item.context_expr, ctx)
                    if self.may_swallow(item.context_expr, ctx.scope):
                        inner = replace(inner, guarded=True)
                self.body(node.body, inner)
            case ast.Match():
                self.expr(node.subject, ctx)
                for case in node.cases:
                    self.expr(case.guard, ctx.when("inside a match case"))
                    self.body(case.body, ctx.when("inside a match case"))
            case ast.Assign():
                self.expr(node.value, ctx)
                for target in node.targets:
                    self.target(target, node.value, ctx)
            case ast.AnnAssign():
                if ctx.scope.kind != "function":
                    self.annotation(node.annotation, ctx, ctx.scope.kind == "class")
                self.expr(node.value, ctx)
                self.target(node.target, node.value, ctx)
            case _:
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, ast.expr):
                        self.expr(child, ctx)

    def may_swallow(self, node: ast.expr, scope: Scope) -> bool:
        """Can this context manager hide an error?"""
        for value in self.r.eval(node.func if isinstance(node, ast.Call) else node, scope):
            if value.kind == "func":
                func = self.r.functions[value.ref]
                if any(isinstance(n, ast.Try) and n.handlers for n in ast.walk(func.node)):
                    return True
            elif value.kind in {"class", "instance"}:
                if any(v.kind == "func" for name in ("__exit__", "__aexit__")
                       for v in self.r.member(replace(value, kind="instance"), name)):
                    return True
            elif "suppress" in value.ref or value.ref.endswith("raises"):
                return True
        return False

    def if_(self, node: ast.If, ctx: Ctx) -> None:
        test = ast.unparse(node.test)
        if test in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}:
            self.body(node.body, replace(ctx, type_only=True))
            self.body(node.orelse, ctx)
            return
        if test.replace('"', "'") == "__name__ == '__main__'" and ctx.scope.kind == "module":
            entry = f"main:{self.file}"
            self.body(node.body, replace(ctx, owner=entry))
            self.body(node.orelse, ctx)
            return
        self.expr(node.test, ctx)
        self.body(node.body, ctx.when("inside an if"))
        self.body(node.orelse, ctx.when("inside an else"))

    def target(self, target: ast.expr, value: ast.expr | None, ctx: Ctx) -> None:
        """Assignments that change objects: registries (X[k] = f) and patches (module.f = g)."""
        if isinstance(target, ast.Subscript):
            self.expr(target.value, ctx)
            self.expr(target.slice, ctx)
            for box in self.r.eval(target.value, ctx.scope):
                if box.kind == "container" and value is not None:
                    self.store(box.ref, value, ctx)
        elif isinstance(target, ast.Attribute):
            self.expr(target.value, ctx)
            for base in self.r.eval(target.value, ctx.scope):
                if base.kind == "module" and base.ref in self.r.builders:
                    bindings = self.r.builders[base.ref].module.bindings[target.attr]
                    if not any(b.line == -target.lineno and b.node is value for b in bindings):
                        bindings.append(Binding("other", -target.lineno, value))
                elif base.kind in {"instance", "class"}:
                    owned = any(target.attr in c.scope.bindings for c in self.r.mro(base.ref)[0])
                    if owned and any(v.kind == "func" for v in self.r.member(base, target.attr)):
                        self.r.patched.add(target.attr)
        elif isinstance(target, ast.Tuple | ast.List):
            for item in target.elts:
                self.target(item, None, ctx)

    def store(self, key: str, value: ast.expr, ctx: Ctx) -> None:
        box = self.r.containers[key]
        for item in self.r.eval(value, ctx.scope):
            if item.kind in {"func", "class", "instance", "param"} and not any(
                (old.kind, old.ref) == (item.kind, item.ref) for old in box
            ):
                box.append(item)

    # --- definitions -----------------------------------------------------------------------

    def function(self, node: FunctionNode, ctx: Ctx) -> None:
        info = self.r.by_node[id(node)]
        assert isinstance(info, FuncInfo)
        for decorator in reversed(node.decorator_list):
            self.decorator(info, decorator, ctx)
        for arg, default in params(node):
            self.expr(default, ctx)
            self.annotation(arg.annotation, ctx, bool(node.decorator_list))
        self.annotation(node.returns, ctx, bool(node.decorator_list))
        self.dependencies(info)
        self.body(node.body, Ctx(info.id, info.scope))

    def decorator(self, info: FuncInfo, decorator: ast.expr, ctx: Ctx) -> None:
        if isinstance(decorator, ast.Call):
            self.expr(decorator, ctx)
        elif isinstance(decorator, ast.Attribute):
            self.expr(decorator.value, ctx)
        for hook in self.hooks:
            hook.on_decorated(info, decorator, ctx)
        wrapped = Value("func", info.id)
        for value in self.r.eval(decorator, ctx.scope):
            if value.kind == "func":
                self.bind_value(value, 0, wrapped)
                self.edge(ctx, value.ref, "calls", decorator, "used as a decorator", value.certain, via=value.via)
            elif value.kind == "class":
                self.instantiate(value, decorator, ctx, value.certain, {})
            elif value.kind == "param":
                pass

    def class_(self, node: ast.ClassDef, ctx: Ctx) -> None:
        info = self.r.by_node[id(node)]
        assert isinstance(info, ClassInfo)
        for decorator in node.decorator_list:
            self.expr(decorator, ctx)
        for base in node.bases:
            self.expr(base, ctx)
            target = base.value if isinstance(base, ast.Subscript) else base
            for value in self.r.eval(target, ctx.scope):
                if value.kind == "class":
                    self.edge(replace(ctx, owner=info.id), value.ref, "inherits", base, "base class", value.certain)
                elif value.kind == "ext":
                    self.package_edge(replace(ctx, owner=info.id), value.ref, base, "inherits")
        for keyword in node.keywords:
            self.expr(keyword.value, ctx)
        self.body(node.body, replace(ctx, scope=info.scope))

    def annotation(self, node: ast.expr | None, ctx: Ctx, may_be_read: bool) -> None:
        """Annotations run when the function is defined, unless the file postpones them."""
        if node is None:
            return
        if not self.future:
            self.expr(node, replace(ctx, annotation=True))
        elif may_be_read:  # FastAPI, Pydantic and dataclasses look postponed annotations up later
            self.expr(node, replace(ctx, annotation=True, deferred=True))

    def dependencies(self, info: FuncInfo) -> None:
        """FastAPI Depends(...) in the signature."""
        for arg, default in params(info.node):
            binding = Binding("param", arg.lineno, default, annotation=arg.annotation, symbol=arg.arg)
            found = self.r.dependency_of(binding, info.outer)
            if found:
                self.depends_edge(info.id, *found)

    def depends_edge(self, owner: str, target: ast.expr, scope: Scope) -> None:
        ctx = Ctx(owner, scope)
        self.file, previous = scope.file, self.file  # the Depends(...) may be written in another file
        try:
            self._depends_edges(ctx, target, self.r.eval(target, scope))
        finally:
            self.file = previous

    def _depends_edges(self, ctx: Ctx, target: ast.expr, values: list[Value]) -> None:
        known = False
        for value in values:
            if value.kind == "func":
                known = True
                self.edge(ctx, value.ref, "depends", target, "FastAPI Depends", value.certain)
            elif value.kind == "class":
                known = True
                self.edge(ctx, value.ref, "depends", target, "FastAPI Depends", value.certain)
                for init in self.r.member(value, "__init__"):
                    if init.kind == "func":
                        self.edge(ctx, init.ref, "depends", target, "FastAPI Depends", value.certain)
            elif value.kind == "instance":
                for method in self.r.member(value, "__call__"):
                    if method.kind == "func":
                        known = True
                        self.edge(ctx, method.ref, "depends", target, "FastAPI Depends", method.certain)
            elif value.kind in {"ext", "extinst"}:
                known = True
        if not known:
            text = ast.unparse(target)
            self.unknown(ctx, target, text, "a dependency we could not find", text.split("(")[0].split(".")[-1])

    # --- imports ---------------------------------------------------------------------------

    def import_(self, node: ast.Import | ast.ImportFrom, ctx: Ctx) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                found = self.r.index.absolute(self.file, alias.name)
                if found:
                    self.load(found.path, found.root, found.certain, node, ctx)
                else:
                    self.outside_import(alias.name, node, ctx)
            return
        if node.module == "__future__":
            return
        if node.level:
            found = self.r.index.relative(self.file, node.level, node.module or "")
        else:
            found = self.r.index.absolute(self.file, node.module or "")
        if not found:
            self.outside_import(node.module or "", node, ctx)
            return
        self.load(found.path, found.root, found.certain, node, ctx)
        for alias in node.names:
            if alias.name == "*":
                self.star_import(found.path, node, ctx)
                continue
            bound = found.path in self.r.builders and self.r.binds(found.path, alias.name)
            child = None if bound else self.r.index.child(found.path, alias.name)
            if child:
                self.load(child, found.root, found.certain, node, ctx)
                continue
            values = self.r.module_attr(found.path, alias.name)
            direct = found.path in self.r.builders and not any(
                b.kind == "from" for b in self.r.builders[found.path].module.bindings.get(alias.name, [])
            )
            for value in values:
                if value.kind in {"func", "class"}:
                    self.edge(ctx, value.ref, "imports", node, "imported name", value.certain and found.certain,
                              symbol=True, direct=direct)
            config = f"{found.path}::{alias.name}"
            if config in self.config_ids:
                self.edge(ctx, config, "imports", node, "imported name", found.certain, symbol=True, direct=True)

    def outside_import(self, dotted: str, node: ast.Import | ast.ImportFrom, ctx: Ctx) -> None:
        relative = isinstance(node, ast.ImportFrom) and node.level > 0
        if relative or self.r.is_local(self.file, dotted):
            self.graph.facts.append({"kind": "missing_import", "file": self.file, "line": node.lineno,
                                     "text": ast.unparse(node), "guarded": ctx.guarded})
        else:
            self.package_edge(ctx, dotted, node, "imports")

    def star_import(self, path: str, node: ast.stmt, ctx: Ctx) -> None:
        """A star import fails only for a missing name that __all__ promises."""
        if path not in self.r.builders:
            return
        for name in self.r.all_names(path) or []:
            for value in self.r.module_attr(path, name):
                if value.kind in {"func", "class"}:
                    direct = not any(b.kind == "from" for b in self.r.builders[path].module.bindings.get(name, []))
                    self.edge(ctx, value.ref, "imports", node, "star import of a name listed in __all__",
                              value.certain, symbol=True, direct=direct)

    def load(self, path: str, root: str, certain: bool, node: ast.stmt, ctx: Ctx) -> None:
        """Importing a module runs its file and every package __init__.py above it."""
        for init in self.r.index.package_inits(path, root):
            if init != self.file:
                self.edge(ctx, init, "imports", node, "package __init__ runs first", certain, package=True)
        if path.endswith(".py") and path != self.file:
            self.edge(ctx, path, "imports", node, "import statement", certain)

    def package_edge(self, ctx: Ctx, ref: str, node: ast.AST, kind: str, **attrs: Any) -> None:
        name = package_of(ref)
        if ref == "time.sleep" and kind == "calls":
            self.graph.facts.append({"kind": "blocking", "src": ctx.owner, "file": self.file,
                                     "line": getattr(node, "lineno", 0), "text": "time.sleep"})
        if ref.startswith("?") or not name or (name in self.stdlib and name not in SERVICE_STDLIB):
            return
        self.edge(ctx, f"pkg:{name}", kind, node, "outside package", True, api=ref, **attrs)

    # --- expressions -----------------------------------------------------------------------

    def consume(self, node: ast.AST | None) -> None:
        if isinstance(node, ast.Call):
            self.consumed.add(id(node))

    def expr(self, node: ast.AST | None, ctx: Ctx) -> None:
        match node:
            case None:
                return
            case ast.Call():
                self.call(node, ctx)
            case ast.Name(ctx=ast.Load()):
                self.reference(node, ctx)
            case ast.Attribute(ctx=ast.Load()):
                self.expr(node.value, ctx)
                self.reference(node, ctx)
            case ast.Await() | ast.YieldFrom():
                self.consume(node.value)
                self.expr(node.value, ctx)
            case ast.Lambda():
                for default in [*node.args.defaults, *node.args.kw_defaults]:
                    self.expr(default, ctx)
                self.expr(node.body, replace(ctx, deferred=True))
            case ast.IfExp():
                self.expr(node.test, ctx)
                self.expr(node.body, ctx.when("inside an if"))
                self.expr(node.orelse, ctx.when("inside an else"))
            case ast.BoolOp():
                self.expr(node.values[0], ctx)
                for value in node.values[1:]:
                    self.expr(value, ctx.when("skipped when the first part decides"))
            case ast.ListComp() | ast.SetComp() | ast.GeneratorExp() | ast.DictComp():
                self.comprehension(node, ctx)
            case ast.Constant():
                return
            case _:
                for child in ast.iter_child_nodes(node):
                    self.expr(child, ctx)

    def comprehension(self, node: ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp, ctx: Ctx) -> None:
        inner = ctx.when("inside a loop")
        for number, part in enumerate(node.generators):
            self.consume(part.iter)
            self.expr(part.iter, inner if number else ctx)
            for test in part.ifs:
                self.expr(test, inner)
        if isinstance(node, ast.DictComp):
            self.expr(node.key, inner)
            self.expr(node.value, inner)
        else:
            self.expr(node.elt, inner)

    def reference(self, node: ast.Name | ast.Attribute, ctx: Ctx) -> None:
        """A name used as a value, not called."""
        if isinstance(node, ast.Attribute):
            for base in self.r.eval(node.value, ctx.scope):
                if base.kind in {"instance", "super"}:
                    for method in self.r.member(base, node.attr):
                        if method.kind == "func" and self.r.is_property(method.ref):
                            self.edge(ctx, method.ref, "calls", node, "property", method.certain, via="method")
                            return
            if node.attr in self.properties and all(b.kind == "param" for b in self.r.eval(node.value, ctx.scope)):
                for func in self.properties[node.attr]:
                    if self.visible(func.scope.file):
                        self.edge(ctx, func.id, "calls", node, "only the property name matches", False, via="name")
        for value in self.r.eval(node, ctx.scope):
            if value.kind in {"func", "class"}:
                self.edge(ctx, value.ref, "references", node, HOW.get(value.via, "name"), value.certain, via=value.via)
        config = self.config_of(node, ctx.scope)
        if config:
            self.edge(ctx, config, "references", node, "reads a setting", True)

    def config_of(self, node: ast.expr, scope: Scope) -> str | None:
        found = self.r.definition(node, scope)
        if not found:
            return None
        _, home, name = found
        key = f"{home.owner}::{name}" if home.kind == "module" else f"{home.owner}.{name}"
        return key if key in self.config_ids else None

    # --- calls -----------------------------------------------------------------------------

    def call(self, node: ast.Call, ctx: Ctx) -> None:
        func = node.func
        if isinstance(func, ast.Attribute):
            self.expr(func.value, ctx)
        elif not isinstance(func, ast.Name):
            self.expr(func, ctx)
        values = self.r.eval(func, ctx.scope)
        if any(v.kind == "bfunc" and v.ref in CONSUMERS or v.ref in RUNNERS for v in values):
            for arg in node.args[:1]:
                self.consume(arg)
        linked = [hook.on_call(node, ctx, values) for hook in self.hooks]
        inner = replace(ctx, linked=True) if any(linked) else ctx
        for arg in node.args:
            self.expr(arg.value if isinstance(arg, ast.Starred) else arg, inner)
        for keyword in node.keywords:
            self.expr(keyword.value, inner)
        self.emit(node, ctx, values)
        if not any(linked) and values and all(
            v.kind in {"ext", "extinst"} or v.ref in CALLING_BUILTINS for v in values
        ):
            self.callbacks(node, ctx)

    def callbacks(self, node: ast.Call, ctx: Ctx) -> None:
        """sorted(items, key=f) or background.add_task(f): code we cannot see may call f."""
        for arg in [*node.args, *(k.value for k in node.keywords)]:
            if isinstance(arg, ast.Name | ast.Attribute):
                for value in self.r.eval(arg, ctx.scope):
                    if value.kind == "func":
                        how = f"passed to {ast.unparse(node.func)[:40]}, which may call it"
                        self.edge(ctx, value.ref, "calls", arg, how, False, via="callback")

    def wrappers(self, func: FuncInfo) -> list[Value]:
        """Project functions that replace `func` because of its decorators."""
        found: list[Value] = []
        for decorator in func.node.decorator_list:
            for value in self.r.eval(decorator, func.outer):
                if value.kind == "func":
                    found += [v for v in self.r.results(self.r.functions[value.ref]) if v.kind == "func"]
        return found

    def emit(self, node: ast.Call, ctx: Ctx, values: list[Value]) -> None:
        expanded: list[Value] = []
        for value in values:
            if value.kind == "param":
                expanded += [replace(v, via="argument") for v in self.r.arguments(value)]
            else:
                expanded.append(value)
        single = len(expanded) == 1
        project = external = builtin = False
        sure = False
        for value in expanded:
            certain = value.certain and single
            match value.kind:
                case "func":
                    project = True
                    sure = sure or certain
                    self.project_call(value, node, ctx, certain)
                case "class":
                    project = True
                    sure = sure or certain
                    self.instantiate(value, node, ctx, certain, self.bound_arguments(value, node, ctx.scope))
                case "instance":
                    for method in self.r.member(value, "__call__"):
                        if method.kind == "func":
                            project = True
                            self.project_call(replace(method, via="method"), node, ctx, certain and method.certain)
                case "ext" | "extinst":
                    external = True
                    self.external_calls.append((value.ref, ctx, node))
                    self.package_edge(ctx, value.ref, node, "calls")
                    if value.ref in {"importlib.import_module", "importlib.__import__"}:
                        self.dynamic(node, ctx, "imports a module by a computed name")
                case "bfunc":
                    builtin = True
                    if value.ref in {"eval", "exec", "__import__"}:
                        self.dynamic(node, ctx, f"{value.ref}() can run any code")
                case "builtin":
                    builtin = True
        if project:
            self.counts["certain" if sure else "possible"] += 1
        elif external:
            self.counts["external"] += 1
        elif builtin:
            self.counts["builtin"] += 1
        else:
            self.unlinked(node, ctx)

    def dynamic(self, node: ast.Call, ctx: Ctx, reason: str) -> None:
        if node.args and isinstance(node.args[0], ast.Constant):
            return
        self.graph.unresolved.append(
            Unresolved(ctx.owner, ast.unparse(node.func), self.file, node.lineno, reason, wildcard=True)
        )

    def unlinked(self, node: ast.Call, ctx: Ctx) -> None:
        """No definition found from types and names. Try the method name, then give up honestly."""
        func = node.func
        text = ast.unparse(func)
        if len(text) > 60:
            text = text[:57] + "..."
        if isinstance(func, ast.Attribute):
            bases = self.r.eval(func.value, ctx.scope)
            if bases and all(b.kind in {"builtin", "container", "bfunc"} for b in bases):
                self.counts["builtin"] += 1
                adds = func.attr in {"append", "add", "insert", "setdefault"} and bool(node.args)
                for base in bases:
                    if adds and base.kind == "container":
                        self.store(base.ref, node.args[-1], ctx)
                return
            for base in bases:
                if base.kind == "compiled" and func.attr in GRAPH_RUN_CALLS:
                    lazy = (func.attr.startswith("a") or func.attr == "stream") and id(node) not in self.consumed
                    self.edge(ctx, f"graph:{base.ref}", "calls", func, f"runs the graph with .{func.attr}()",
                              base.certain and len(bases) == 1, lazy=lazy)
            if bases and all(b.kind in {"router", "lgbuilder", "compiled"} for b in bases):
                self.counts["external"] += 1
                return
            if not bases or all(b.kind == "param" for b in bases):
                matches = [m for m in self.methods.get(func.attr, []) if self.visible(m.scope.file)]
                if matches and len(matches) <= MAX_NAME_MATCHES:
                    self.counts["possible"] += 1
                    for match in matches:
                        self.project_call(Value("func", match.id, False, via="name"), node, ctx, False)
                    return
                if not matches and func.attr in BUILTIN_METHODS and func.attr not in self.project_names:
                    self.counts["builtin"] += 1  # text.lower(): no project function has this name
                    return
                self.unknown(ctx, node, text, "the type of the object is not known", func.attr)
                return
            self.unknown(ctx, node, text, "this name was not found on the object", func.attr)
            return
        if isinstance(func, ast.Call) and isinstance(func.func, ast.Name) and func.func.id == "getattr":
            self.unknown(ctx, node, text, "the name is computed while running", wildcard=True)
            return
        self.unknown(ctx, node, text, "the function is only known while running")

    def visible(self, other: str) -> bool:
        """Project code does not call test helpers."""
        return is_test(self.file) or not is_test(other)

    def unknown(self, ctx: Ctx, node: ast.AST, text: str, reason: str, name: str = "", wildcard: bool = False) -> None:
        self.counts["unresolved"] += 1
        self.graph.unresolved.append(
            Unresolved(ctx.owner, text, self.file, getattr(node, "lineno", 0), reason, name, wildcard)
        )

    def project_call(self, value: Value, node: ast.Call, ctx: Ctx, certain: bool) -> None:
        func = self.r.functions[value.ref]
        lazy = (func.is_async or func.is_generator) and id(node) not in self.consumed
        how = HOW.get(value.via, "only the method name matches" if value.via == "name" else "known function")
        self.edge(ctx, value.ref, "calls", node.func if isinstance(node.func, ast.Attribute) else node, how, certain,
                  via=value.via, lazy=lazy, star_args=self.has_star(node),
                  args=self.bound_arguments(value, node, ctx.scope))
        for wrapper in self.wrappers(func):
            if wrapper.ref != value.ref:
                self.edge(ctx, wrapper.ref, "calls", node, "wrapper added by a decorator", False, via="wrapper")

    def instantiate(self, value: Value, node: ast.AST, ctx: Ctx, certain: bool, args: dict[str, Any]) -> None:
        certain = certain and value.exact
        star = self.has_star(node) if isinstance(node, ast.Call) else False
        how = HOW.get(value.via, "known class")
        self.edge(ctx, value.ref, "calls", node, how, certain, via=value.via, creates=True, star_args=star)
        for name in ("__init__", "__post_init__"):
            for init in self.r.member(Value("instance", value.ref), name):
                if init.kind == "func":
                    self.edge(ctx, init.ref, "calls", node, "creating the object runs it", certain and init.certain,
                              via="method", star_args=star, args=args)

    @staticmethod
    def has_star(node: ast.Call) -> bool:
        return any(isinstance(a, ast.Starred) for a in node.args) or any(k.arg is None for k in node.keywords)

    # --- arguments -------------------------------------------------------------------------

    def _parameters(self, value: Value) -> tuple[FuncInfo, list[str]] | None:
        """The function that receives the arguments, and its parameter names without self."""
        if value.kind == "class":
            for init in self.r.member(Value("instance", value.ref), "__init__"):
                if init.kind == "func":
                    func = self.r.functions[init.ref]
                    return func, [a.arg for a, _ in params(func.node)][1:]
            return None
        if value.kind != "func":
            return None
        func = self.r.functions[value.ref]
        names = [a.arg for a, _ in params(func.node)]
        static = any(ast.unparse(d) == "staticmethod" for d in func.node.decorator_list)
        if func.cls and value.via in {"method", "name", "dynamic"} and not static:
            names = names[1:]
        return func, names

    def bind_value(self, target: Value, position: int, value: Value) -> None:
        found = self._parameters(target)
        if found and position < len(found[1]):
            self.r.param_args[f"{found[0].id}|{found[1][position]}"][(value.kind, value.ref)] = value

    def bound_arguments(self, value: Value, node: ast.Call, scope: Scope) -> dict[str, Any]:
        """Link arguments to parameters. Returns what we know about each literal or setting."""
        found = self._parameters(value)
        if not found:
            return {}
        func, names = found
        pairs: list[tuple[str, ast.expr]] = []
        for number, arg in enumerate(node.args):
            if isinstance(arg, ast.Starred):
                break
            if number < len(names):
                pairs.append((names[number], arg))
        pairs += [(k.arg, k.value) for k in node.keywords if k.arg in names]
        known: dict[str, Any] = {}
        for name, arg in pairs:
            for item in self.r.eval(arg, scope):
                if item.kind in {"func", "class", "instance", "param", "ext", "extinst"} | FRAMEWORK_OBJECTS:
                    key = f"{func.id}|{name}"
                    if item.kind != "param" or item.ref != key:
                        self.r.param_args[key][(item.kind, item.ref)] = item
            constant = self.r.constant(arg, scope)
            config = self.config_of(arg, scope) if isinstance(arg, ast.Name | ast.Attribute) else None
            known[name] = {"text": ast.unparse(arg)[:80]}
            if constant is not None:
                known[name]["value"] = constant if isinstance(constant, int | float | str | bool) else str(constant)
            if config:
                known[name]["config"] = config
        return known


def is_test(path: str) -> bool:
    parts = path.split("/")
    return any(p in {"tests", "test"} for p in parts[:-1]) or parts[-1].startswith("test_") or (
        parts[-1].endswith("_test.py") or parts[-1] == "conftest.py"
    )


__all__ = ["Ctx", "Hook", "Walker", "is_test", "package_of"]
