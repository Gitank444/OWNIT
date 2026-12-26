"""Work out what an expression refers to, without running anything.

`Resolver.eval` returns every value an expression may have. An empty list means "unknown".
A value is `certain` only when scope and import rules leave exactly one possibility.
"""

from __future__ import annotations

import ast
import builtins
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Literal

from ownit.analyzer.modules import ModuleIndex
from ownit.analyzer.scopes import Binding, ClassInfo, FuncInfo, Scope, ScopeBuilder
from ownit.stop import checkpoint

ValueKind = Literal[
    "module",  # ref: file path, or "folder/"
    "func",  # ref: node id
    "class",  # ref: node id
    "instance",  # ref: class id
    "ext",  # ref: dotted name in an outside package
    "extinst",  # ref: dotted expression, e.g. "openai.OpenAI().chat"
    "builtin",  # ref: type name of a built-in value
    "bfunc",  # ref: name of a built-in function
    "param",  # ref: "function id|parameter"
    "container",  # ref: key into Resolver.containers
    "router",  # ref: key of a FastAPI app or router object
    "lgbuilder", "compiled",  # ref: key of a LangGraph builder
    "super",  # ref: class id whose parents are meant
]


@dataclass(frozen=True)
class Value:
    kind: ValueKind
    ref: str
    certain: bool = True
    exact: bool = True  # instance: exactly this class, not maybe a subclass
    via: str = ""  # how the name was reached: imported, global, attribute, star, method, local
    how: str = ""


BUILTIN_TYPES = {"str", "int", "float", "bool", "dict", "list", "set", "tuple", "bytes", "frozenset", "object", "None"}
BUILTIN_RESULTS = {
    "sorted": "list", "range": "range", "len": "int", "sum": "int", "repr": "str", "input": "str", "open": "file",
}
TYPING_CONTAINERS = {
    "Dict": "dict", "List": "list", "Set": "set", "Tuple": "tuple", "Mapping": "dict", "MutableMapping": "dict",
    "Sequence": "list", "Iterable": "list", "Iterator": "list", "Literal": "str",
}
ROUTER_CLASSES = {
    "fastapi.FastAPI", "fastapi.APIRouter", "fastapi.applications.FastAPI", "fastapi.routing.APIRouter",
}
STATE_GRAPHS = {
    "langgraph.graph.StateGraph", "langgraph.graph.state.StateGraph", "langgraph.graph.MessageGraph",
    "langgraph.graph.message.MessageGraph",
}
PREBUILT_AGENTS = {
    "langgraph.prebuilt.create_react_agent", "langgraph.prebuilt.chat_agent_executor.create_react_agent",
    "langchain.agents.create_agent",
}
FRAMEWORK_OBJECTS = {"router", "lgbuilder", "compiled"}
DEPENDS = {"fastapi.Depends", "fastapi.params.Depends", "fastapi.Security", "fastapi.param_functions.Depends"}
# Decorators that hand back something that still calls the function and lets its errors through.
CLEAR_DECORATORS = {
    "staticmethod", "classmethod", "property", "functools.wraps", "functools.lru_cache", "functools.cache",
    "functools.cached_property", "abc.abstractmethod", "contextlib.contextmanager", "contextlib.asynccontextmanager",
    "dataclasses.dataclass", "typing.override", "typing_extensions.override", "typing.final", "typing.overload",
    "typing.no_type_check", "pydantic.field_validator", "pydantic.model_validator", "pydantic.validator",
    "pydantic.root_validator", "pydantic.computed_field", "pydantic.field_serializer", "pytest.fixture",
    "streamlit.cache_data", "streamlit.cache_resource", "traceable", "langsmith.traceable",
}
PROPERTY_DECORATORS = {"property", "functools.cached_property", "pydantic.computed_field", "abc.abstractproperty"}


def unique(values: Iterable[Value]) -> list[Value]:
    """Drop duplicates; more than one distinct answer means none of them is certain."""
    seen: dict[tuple[str, str], Value] = {}
    for value in values:
        key = (value.kind, value.ref)
        old = seen.get(key)
        seen[key] = value if old is None else replace(old, certain=old.certain and value.certain,
                                                      exact=old.exact and value.exact)
    found = list(seen.values())
    return found if len(found) <= 1 else [replace(v, certain=False) for v in found]


class Resolver:
    def __init__(self, index: ModuleIndex, builders: dict[str, ScopeBuilder]) -> None:
        self.index = index
        self.builders = builders
        self.functions = {f.id: f for b in builders.values() for f in b.functions}
        self.classes = {c.id: c for b in builders.values() for c in b.classes}
        self.by_node = {key: info for b in builders.values() for key, info in b.by_node.items()}
        self.param_args: dict[str, dict[tuple[str, str], Value]] = defaultdict(dict)
        self.containers: dict[str, list[Value]] = defaultdict(list)
        self.patched: set[str] = set()  # attribute names assigned on objects from outside
        self.object_scopes: dict[str, tuple[ast.Call, Scope]] = {}  # routers and graph builders by key
        self.object_names: dict[int, str] = {}  # id(call node) -> variable name
        self._memo: dict[tuple[int, int], list[Value]] = {}
        self._active: set[tuple[int, int]] = set()
        self._cycles = 0
        self._bases: dict[str, list[Value]] = {}
        self._mro: dict[str, tuple[list[ClassInfo], bool]] = {}
        self.subclasses: dict[str, set[str]] = defaultdict(set)
        for cls in self.classes.values():
            for base in self.bases(cls):
                if base.kind == "class":
                    self.subclasses[base.ref].add(cls.id)

    def reset(self) -> None:
        self._memo.clear()

    # --- names -----------------------------------------------------------------------------

    def lookup(self, name: str, scope: Scope) -> list[Value]:
        current: Scope | None = scope
        while current:
            usable = current.kind != "class" or current is scope
            if usable and name in current.bindings and name not in current.global_names:
                return self.binding_values(current, name, "global" if current.kind == "module" else "local")
            current = current.parent
        values = self._from_stars(scope.module, name)
        if values:
            return values
        if hasattr(builtins, name) and not scope.module.stars:
            return [Value("bfunc", name)]
        return []

    def _from_stars(self, module: Scope, name: str) -> list[Value]:
        found: list[Value] = []
        unknown = False
        for star in module.stars:
            path = self.module_of(module.file, star)
            if path is None:
                unknown = True
            elif path in self.builders and name in self.star_names(path):
                found += [replace(v, via="star") for v in self.module_attr(path, name)]
        if unknown:
            return [replace(v, certain=False) for v in found]
        return unique(found)

    def all_names(self, path: str) -> list[str] | None:
        """The literal __all__ of a file, if it has one."""
        for binding in self.builders[path].module.bindings.get("__all__", []):
            if isinstance(binding.node, ast.List | ast.Tuple):
                return [e.value for e in binding.node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        return None

    def star_names(self, path: str, seen: frozenset[str] = frozenset()) -> set[str]:
        declared = self.all_names(path)
        if declared is not None:
            return set(declared)
        scope = self.builders[path].module
        names = {name for name in scope.bindings if not name.startswith("_")}
        for star in scope.stars:
            target = self.module_of(path, star)
            if target in self.builders and target not in seen:
                names |= self.star_names(target, seen | {path})
        return names

    def binding_values(self, scope: Scope, name: str, via: str) -> list[Value]:
        bindings = scope.bindings[name]
        real = [b for b in bindings if not self._ignorable(b, len(bindings))]
        found: list[Value] = []
        unknown = False
        for binding in real:
            values = self.one_binding(binding, scope)
            unknown = unknown or not values
            found += values
        result = unique(found)
        if len(real) > 1 and (unknown or scope.kind == "module" or len(result) > 1):
            result = [replace(v, certain=False) for v in result]
        return [replace(v, via=v.via if v.via == "imported" else via) for v in result]

    def _ignorable(self, binding: Binding, total: int) -> bool:
        """`x = None` placeholders and @overload stubs say nothing about the real value."""
        if total == 1:
            return False
        if isinstance(binding.node, ast.Constant) and binding.node.value is None:
            return True
        if isinstance(binding.info, FuncInfo):
            names = {ast.unparse(d).split(".")[-1] for d in binding.info.node.decorator_list}
            return bool(names & {"overload", "setter", "deleter"})
        return False

    def one_binding(self, binding: Binding, scope: Scope) -> list[Value]:
        match binding.kind:
            case "func":
                assert binding.info
                return [Value("func", binding.info.id)]
            case "class":
                assert binding.info
                return [Value("class", binding.info.id)]
            case "import":
                return self._import_value(scope.file, binding.module)
            case "from":
                return [replace(v, via="imported") for v in self.from_values(scope.file, binding)]
            case "assign":
                if binding.annotation is not None:
                    values = self.annotation(binding.annotation, scope)
                    if values and not (binding.node and values[0].kind == "instance"):
                        return values
                return self.eval(binding.node, scope) if isinstance(binding.node, ast.expr) else []
            case "param":
                return self._param(binding, scope)
            case "iter":
                items = self.eval(binding.node, scope) if isinstance(binding.node, ast.expr) else []
                stored = [v for c in items if c.kind == "container" for v in self.containers[c.ref]]
                return [replace(v, certain=False) for v in stored]
            case "with":
                return self._entered(binding.node, scope)
        return []

    def _entered(self, node: ast.AST | None, scope: Scope) -> list[Value]:
        """The value of `with expr as x`."""
        if not isinstance(node, ast.expr):
            return []
        found: list[Value] = []
        if isinstance(node, ast.Call):
            for value in self.eval(node.func, scope):
                if value.kind == "func" and self.functions[value.ref].is_generator:
                    found += self.results(self.functions[value.ref], yields=True)
        if found:
            return unique(found)
        for value in self.eval(node, scope):
            if value.kind == "extinst":
                found.append(value)
            elif value.kind == "instance":
                for method in self.member(value, "__enter__") + self.member(value, "__aenter__"):
                    if method.kind == "func":
                        found += self.results(self.functions[method.ref])
        return unique(found)

    def _param(self, binding: Binding, scope: Scope) -> list[Value]:
        func = scope.func
        if not func:
            return []
        plain = [*func.node.args.posonlyargs, *func.node.args.args]
        if func.cls and plain and plain[0].arg == binding.symbol:
            decorators = {ast.unparse(d) for d in func.node.decorator_list}
            if "staticmethod" not in decorators:
                if "classmethod" in decorators or func.name in {"__new__", "__init_subclass__"}:
                    return [Value("class", func.cls.id, exact=False)]
                return [Value("instance", func.cls.id, exact=False)]
        passed = [v for v in self.param_args[f"{func.id}|{binding.symbol}"].values() if v.kind in FRAMEWORK_OBJECTS]
        if len(passed) == 1:  # def add_routes(app): ... called with the one app we know
            return [passed[0]]
        if binding.annotation is not None:
            values = self.annotation(binding.annotation, scope)
            if values:
                return values
        injected = self.dependency_of(binding, scope)
        if injected is not None:
            found: list[Value] = []
            for value in self.eval(*injected):
                if value.kind == "func":
                    dependency = self.functions[value.ref]
                    found += self.results(dependency, yields=dependency.is_generator)
                elif value.kind == "class":
                    found.append(Value("instance", value.ref))
            return unique(found)
        return [Value("param", f"{func.id}|{binding.symbol}")]

    def dependency_of(self, binding: Binding, scope: Scope) -> tuple[ast.expr, Scope] | None:
        """The function inside Depends(...), from the default or from Annotated[...], and where to look it up."""
        places: list[tuple[ast.AST | None, Scope]] = [(binding.node, scope)]
        note, home = binding.annotation, scope
        if isinstance(note, ast.Name | ast.Attribute):  # DbDep = Annotated[Session, Depends(get_db)]
            note, home = self.alias_target(note, scope)
        annotated = note.slice.elts if isinstance(note, ast.Subscript) and isinstance(note.slice, ast.Tuple) else []
        places += [(item, home) for item in annotated[1:]]
        for place, where in places:
            if isinstance(place, ast.Call) and self.is_depends(place, where):
                if place.args:
                    return place.args[0], where
                for keyword in place.keywords:
                    if keyword.arg == "dependency":
                        return keyword.value, where
                kind = annotated[0] if annotated else note  # Depends() uses the annotated class itself
                return (kind, home) if kind is not None else None
        return None

    def is_depends(self, call: ast.Call, scope: Scope) -> bool:
        return any(v.kind == "ext" and v.ref in DEPENDS for v in self.eval(call.func, scope))

    def alias_target(self, expr: ast.expr, scope: Scope) -> tuple[ast.expr, Scope]:
        """Follow `Name = <expr>` to the expression and the scope it was written in, through imports."""
        if isinstance(expr, ast.Attribute):  # deps.DbDep
            for base in self.eval(expr.value, scope):
                if base.kind == "module" and base.ref in self.builders:
                    return self._alias(expr.attr, self.builders[base.ref].module) or (expr, scope)
        if isinstance(expr, ast.Name):
            return self._alias(expr.id, scope) or (expr, scope)
        return expr, scope

    def _alias(self, name: str, scope: Scope, depth: int = 0) -> tuple[ast.expr, Scope] | None:
        current: Scope | None = scope
        while current and name not in current.bindings:
            current = current.parent
        if not current or len(current.bindings[name]) != 1 or depth > 8:
            return None
        binding = current.bindings[name][0]
        if binding.kind == "from":
            path = self.module_of(current.file, binding)
            return self._alias(binding.symbol, self.builders[path].module, depth + 1) if path in self.builders else None
        if binding.kind == "assign" and isinstance(binding.node, ast.expr):
            return binding.node, current
        return None

    # --- modules ---------------------------------------------------------------------------

    def module_of(self, file: str, binding: Binding) -> str | None:
        if binding.level:
            found = self.index.relative(file, binding.level, binding.module)
        else:
            found = self.index.absolute(file, binding.module)
        return found.path if found else None

    def is_local(self, file: str, dotted: str) -> bool:
        """Does the first part of a dotted name belong to the project?"""
        found = self.index.absolute(file, dotted.split(".")[0])
        return found is not None and not found.path.endswith("/")

    def _import_value(self, file: str, dotted: str) -> list[Value]:
        found = self.index.absolute(file, dotted)
        if found:
            return [Value("module", found.path, found.certain)]
        return [] if self.is_local(file, dotted) else [Value("ext", dotted)]

    def from_values(self, file: str, binding: Binding) -> list[Value]:
        if binding.level:
            found = self.index.relative(file, binding.level, binding.module)
            if not found:
                return []
        else:
            found = self.index.absolute(file, binding.module)
            if not found:
                if self.is_local(file, binding.module):
                    return []  # a project module that does not exist
                return [Value("ext", f"{binding.module}.{binding.symbol}")]
        values = self.module_attr(found.path, binding.symbol)
        return values if found.certain else [replace(v, certain=False) for v in values]

    def binds(self, path: str, name: str) -> bool:
        """Does this file give `name` a value itself? `from . import name` in a package __init__ does not:
        it asks for the submodule."""
        bindings = self.builders[path].module.bindings.get(name, [])
        return any(
            not (b.kind == "from" and b.symbol == name and self.module_of(path, b) == path) for b in bindings
        )

    def module_attr(self, path: str, name: str) -> list[Value]:
        key = (hash(path), hash(name))
        if key in self._active:
            self._cycles += 1
            return []
        self._active.add(key)
        try:
            if path in self.builders:
                scope = self.builders[path].module
                if self.binds(path, name):
                    return self.binding_values(scope, name, "attribute")
                values = self._from_stars(scope, name)
                if values:
                    return values
            child = self.index.child(path, name)
            return [Value("module", child)] if child else []
        finally:
            self._active.discard(key)

    # --- types -----------------------------------------------------------------------------

    def annotation(self, node: ast.expr, scope: Scope) -> list[Value]:
        """The value an annotation promises. Subclasses are allowed, so it is never `exact`."""
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                try:
                    return self.annotation(ast.parse(node.value, mode="eval").body, scope)
                except SyntaxError:
                    return []
            return [Value("builtin", "None")] if node.value is None else []
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            parts = self.annotation(node.left, scope) + self.annotation(node.right, scope)
            return unique(p for p in parts if p.ref != "None")
        if isinstance(node, ast.Subscript):
            head = ast.unparse(node.value).split(".")[-1]
            if head in {"Optional", "Annotated", "Final", "ClassVar", "Required", "NotRequired"}:
                inner = node.slice.elts[0] if isinstance(node.slice, ast.Tuple) else node.slice
                return self.annotation(inner, scope)
            if head == "Union" and isinstance(node.slice, ast.Tuple):
                parts = [v for item in node.slice.elts for v in self.annotation(item, scope)]
                return unique(p for p in parts if p.ref != "None")
            if head in TYPING_CONTAINERS or head in BUILTIN_TYPES:
                return [Value("builtin", TYPING_CONTAINERS.get(head, head))]
            if head in {"Callable", "Type", "type", "Generator", "AsyncGenerator", "AsyncIterator"}:
                return []
            return self.annotation(node.value, scope)
        found: list[Value] = []
        for value in self.eval(node, scope):
            if value.kind == "class":
                found.append(Value("instance", value.ref, value.certain, exact=False))
            elif value.kind == "bfunc" and value.ref in BUILTIN_TYPES:
                found.append(Value("builtin", value.ref))
            elif value.kind == "ext" and not value.ref.startswith(("typing.", "typing_extensions.", "collections.abc")):
                found.append(Value("extinst", value.ref + "()", value.certain))
        if not found:
            target, home = self.alias_target(node, scope)
            if isinstance(target, ast.Subscript | ast.BinOp) and target is not node:
                return self.annotation(target, home)
        return unique(found)

    def bases(self, cls: ClassInfo) -> list[Value]:
        if cls.id not in self._bases:
            self._bases[cls.id] = []
            found: list[Value] = []
            for base in cls.node.bases:
                target = base.value if isinstance(base, ast.Subscript) else base
                values = self.eval(target, cls.outer)
                found += values if values else [Value("ext", "?" + ast.unparse(target))]
            self._bases[cls.id] = found
        return self._bases[cls.id]

    def mro(self, class_id: str) -> tuple[list[ClassInfo], bool]:
        """(classes to search in order, True if an outside base class could add more)."""
        if class_id not in self._mro:
            self._mro[class_id] = ([self.classes[class_id]], True)
            chain = [self.classes[class_id]]
            outside = False
            for base in self.bases(self.classes[class_id]):
                if base.kind == "class" and base.ref != class_id:
                    more, more_outside = self.mro(base.ref)
                    chain += [c for c in more if c not in chain]
                    outside = outside or more_outside
                elif not (base.kind == "bfunc" and base.ref == "object") and base.ref not in {
                    "abc.ABC", "typing.Protocol", "typing.Generic",
                }:
                    outside = True
            self._mro[class_id] = (chain, outside)
        return self._mro[class_id]

    def all_subclasses(self, class_id: str) -> set[str]:
        found: set[str] = set()
        pending = [class_id]
        while pending:
            for child in self.subclasses.get(pending.pop(), ()):
                if child not in found:
                    found.add(child)
                    pending.append(child)
        return found

    def member(self, value: Value, name: str) -> list[Value]:
        """Attribute `name` of a class, instance or super() value."""
        chain, outside = self.mro(value.ref)
        if value.kind == "super":
            chain = chain[1:]
        found = self._member_in(chain, name, value)
        if found and value.kind != "super" and not value.exact:
            for child in self.all_subclasses(value.ref):
                if name in self.classes[child].scope.bindings:
                    found += self._member_in([self.classes[child]], name, value)
        if found:
            uncertain = name in self.patched or not value.certain
            if value.kind == "super" and len(self.bases(self.classes[value.ref])) > 1:
                uncertain = True
            result = unique(found)
            return [replace(v, certain=False) for v in result] if uncertain else result
        if outside:
            base = next((b.ref for b in self._outside_bases(value.ref)), "?")
            return [Value("ext" if value.kind == "class" else "extinst", f"{base}.{name}", value.certain)]
        return []

    def _outside_bases(self, class_id: str) -> list[Value]:
        chain, _ = self.mro(class_id)
        return [b for c in chain for b in self.bases(c) if b.kind == "ext"]

    def _member_in(self, chain: list[ClassInfo], name: str, value: Value) -> list[Value]:
        for cls in chain:
            assigned = cls.self_attrs.get(name, []) if value.kind != "class" else []
            if name in cls.scope.bindings:
                values = self.binding_values(cls.scope, name, "method")
                known_function = any(v.kind == "func" for v in values)
                if known_function or not assigned:
                    if known_function and assigned:
                        return [replace(v, certain=False) for v in values]
                    return values
            if assigned:
                found: list[Value] = []
                unknown = 0
                real = [a for a in assigned if not (isinstance(a[0], ast.Constant) and a[0].value is None)]
                for expr, note, scope in real or assigned:
                    values = self.annotation(note, scope) if note is not None else []
                    if not values and expr is not None:
                        values = self.eval(expr, scope)
                    unknown += not values
                    found += values
                result = unique(found)
                return [replace(v, certain=False) for v in result] if unknown else result
        return []

    # --- expressions -----------------------------------------------------------------------

    def eval(self, node: ast.AST | None, scope: Scope) -> list[Value]:
        if not isinstance(node, ast.expr):
            return []
        key = (id(node), id(scope))
        if key in self._memo:
            return self._memo[key]
        checkpoint()
        if key in self._active or len(self._active) > 80:
            self._cycles += 1
            return []
        self._active.add(key)
        before = self._cycles
        try:
            result = unique(self._eval(node, scope))
        finally:
            self._active.discard(key)
        if self._cycles == before or not self._active:
            self._memo[key] = result  # a result cut short by a cycle is only safe to keep at the top
        return result

    def _eval(self, node: ast.expr, scope: Scope) -> list[Value]:
        match node:
            case ast.Name():
                return self.lookup(node.id, scope)
            case ast.Attribute():
                return [v for base in self.eval(node.value, scope) for v in self.attribute(base, node.attr)]
            case ast.Call():
                return self._call(node, scope)
            case ast.Await() | ast.NamedExpr():
                return self.eval(node.value, scope)
            case ast.IfExp():
                return self._union([node.body, node.orelse], scope)
            case ast.BoolOp():
                return self._union(node.values, scope)
            case ast.Constant():
                return [Value("builtin", type(node.value).__name__.replace("NoneType", "None"))]
            case ast.JoinedStr():
                return [Value("builtin", "str")]
            case (ast.Dict() | ast.List() | ast.Tuple() | ast.Set() | ast.ListComp() | ast.SetComp()
                  | ast.GeneratorExp() | ast.DictComp()):
                key = f"{scope.file}:{node.lineno}:{node.col_offset}"
                items: list[ast.expr]
                if isinstance(node, ast.Dict | ast.List | ast.Tuple | ast.Set):
                    items = node.values if isinstance(node, ast.Dict) else node.elts
                else:
                    items = [node.value if isinstance(node, ast.DictComp) else node.elt]
                known = {(v.kind, v.ref) for v in self.containers[key]}
                for item in items:
                    for value in self.eval(item, scope):
                        pair = (value.kind, value.ref)
                        if value.kind in {"func", "class", "instance", "param"} and pair not in known:
                            known.add(pair)
                            self.containers[key].append(value)
                return [Value("container", key)]
            case ast.Subscript():
                found: list[Value] = []
                for base in self.eval(node.value, scope):
                    if base.kind == "container":
                        found += [replace(v, certain=False) for v in self.containers[base.ref]]
                    elif base.kind == "extinst":
                        found.append(Value("extinst", base.ref + "[]", base.certain))
                return found
        return []

    def _union(self, nodes: list[ast.expr], scope: Scope) -> list[Value]:
        found: list[Value] = []
        unknown = False
        for part in nodes:
            if isinstance(part, ast.Constant) and part.value is None:
                continue
            values = self.eval(part, scope)
            unknown = unknown or not values
            found += values
        result = unique(found)
        return [replace(v, certain=False) for v in result] if unknown else result

    def attribute(self, base: Value, name: str) -> list[Value]:
        match base.kind:
            case "module":
                return [replace(v, certain=v.certain and base.certain, via="attribute")
                        for v in self.module_attr(base.ref, name)]
            case "class" | "instance" | "super":
                found = []
                for value in self.member(base, name):
                    if value.kind == "func" and base.kind != "class" and self.is_property(value.ref):
                        found += [replace(v, certain=v.certain and value.certain)
                                  for v in self.results(self.functions[value.ref])]
                    else:
                        found.append(replace(value, via="method") if value.kind in {"func", "class"} else value)
                return found
            case "ext" | "extinst":
                return [Value(base.kind, f"{base.ref}.{name}", base.certain)]
            case "param":
                known = [v for v in self.arguments(base) if v.kind != "param"]
                return [replace(v, certain=False) for value in known for v in self.attribute(value, name)]
        return []

    def arguments(self, value: Value, depth: int = 0) -> list[Value]:
        """Everything the repo passes for a parameter. There may be other callers, so nothing is certain."""
        found: list[Value] = []
        for item in list(self.param_args[value.ref].values()):
            if item.kind == "param":
                found += self.arguments(item, depth + 1) if depth < 4 else []
            else:
                found.append(replace(item, certain=False))
        return found

    def is_property(self, func_id: str) -> bool:
        return bool(self.decorator_names(self.functions[func_id]) & PROPERTY_DECORATORS)

    def decorator_names(self, func: FuncInfo) -> set[str]:
        names: set[str] = set()
        for decorator in func.node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            values = self.eval(target, func.outer)
            names |= {v.ref for v in values} or {"?" + ast.unparse(target)}
        return names

    def results(self, func: FuncInfo, yields: bool = False) -> list[Value]:
        """What calling (or iterating) a repo function gives."""
        if not yields and func.node.returns is not None:
            promised = self.annotation(func.node.returns, func.outer)
            if promised:
                return promised
        exprs = func.yields if yields else ([] if func.is_generator else func.returns)
        return self._union(exprs, func.scope) if exprs else []

    def object_key(self, node: ast.Call, scope: Scope, default: str) -> str:
        key = f"{scope.file}::{self.object_names.get(id(node), default)}"
        while key in self.object_scopes and self.object_scopes[key][0] is not node:
            key += "'"
        self.object_scopes[key] = (node, scope)
        return key

    def _call(self, node: ast.Call, scope: Scope) -> list[Value]:
        if isinstance(node.func, ast.Name) and node.func.id == "super" and not node.args:
            current: Scope | None = scope
            while current and not (current.func and current.func.cls):
                current = current.parent
            if current and current.func and current.func.cls:
                return [Value("super", current.func.cls.id)]
        if isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) >= 2:
            return self.getattr_values(node, scope)
        found: list[Value] = []
        for target in self.eval(node.func, scope):
            sure = target.certain
            match target.kind:
                case "class":
                    found.append(Value("instance", target.ref, sure, exact=target.exact))
                case "func":
                    func = self.functions[target.ref]
                    clear = not self.opaque_decorators(func)
                    found += [replace(v, certain=v.certain and sure and clear) for v in self.results(func)]
                case "instance":
                    for method in self.member(target, "__call__"):
                        if method.kind == "func":
                            found += self.results(self.functions[method.ref])
                case "ext" if target.ref in ROUTER_CLASSES:
                    found.append(Value("router", self.object_key(node, scope, "app"), sure))
                case "ext" if target.ref in STATE_GRAPHS:
                    found.append(Value("lgbuilder", self.object_key(node, scope, "graph"), sure))
                case "ext" if target.ref in PREBUILT_AGENTS:
                    found.append(Value("compiled", self.object_key(node, scope, "agent"), sure))
                case "ext" if target.ref == "functools.partial" and node.args:
                    found += [replace(v, certain=False) for v in self.eval(node.args[0], scope)]
                case "ext":
                    found.append(Value("extinst", target.ref + "()", sure))
                case "extinst":
                    found.append(Value("extinst", target.ref + "()", sure))
                case "bfunc" if target.ref in BUILTIN_TYPES or target.ref in BUILTIN_RESULTS:
                    found.append(Value("builtin", BUILTIN_RESULTS.get(target.ref, target.ref)))
                case "param":
                    for value in self.arguments(target):
                        if value.kind == "class":
                            found.append(Value("instance", value.ref, certain=False))
                        elif value.kind == "func":
                            found += [replace(v, certain=False) for v in self.results(self.functions[value.ref])]
        if not found and isinstance(node.func, ast.Attribute):
            found += self._object_method(node, node.func, scope)
        return found

    def _object_method(self, node: ast.Call, func: ast.Attribute, scope: Scope) -> list[Value]:
        """Calls on FastAPI, LangGraph and built-in objects, which `attribute` does not model."""
        found: list[Value] = []
        for base in self.eval(func.value, scope):
            if base.kind == "lgbuilder":
                found.append(replace(base, kind="compiled") if func.attr == "compile" else base)
            elif base.kind == "compiled":
                if func.attr == "with_config":
                    found.append(base)
                elif func.attr in {"invoke", "ainvoke", "stream", "astream", "batch", "abatch"}:
                    found.append(Value("builtin", "dict"))
            elif base.kind == "builtin" and base.ref == "str" and func.attr != "split":
                found.append(Value("builtin", "str"))
            elif base.kind == "container" and func.attr in {"get", "pop"}:
                found += [replace(v, certain=False) for v in self.containers[base.ref]]
        return found

    def getattr_values(self, node: ast.Call, scope: Scope) -> list[Value]:
        """getattr(obj, name): exact for a literal name, otherwise every function it could be."""
        wanted = node.args[1]
        bases = self.eval(node.args[0], scope)
        if isinstance(wanted, ast.Constant) and isinstance(wanted.value, str):
            found = [v for base in bases for v in self.attribute(base, wanted.value)]
            return [replace(v, certain=False) for v in found] if len(node.args) > 2 else found
        prefix = suffix = ""
        if isinstance(wanted, ast.JoinedStr) and wanted.values:
            first, last = wanted.values[0], wanted.values[-1]
            prefix = str(first.value) if isinstance(first, ast.Constant) else ""
            suffix = str(last.value) if isinstance(last, ast.Constant) and last is not first else ""
        found = []
        for base in bases:
            if base.kind == "module" and base.ref in self.builders:
                scopes = [self.builders[base.ref].module]
            elif base.kind in {"instance", "class"}:
                ids = [c.id for c in self.mro(base.ref)[0]] + sorted(self.all_subclasses(base.ref))
                scopes = [self.classes[i].scope for i in ids]
            else:
                continue
            for owner in scopes:
                for name in owner.bindings:
                    if name.startswith(prefix) and name.endswith(suffix) and name[:2] != "__":
                        found += [replace(v, certain=False) for v in self.binding_values(owner, name, "dynamic")
                                  if v.kind == "func"]
        return found

    def opaque_decorators(self, func: FuncInfo) -> list[str]:
        """Decorators that may change what a call to this function does."""
        found = []
        for decorator in func.node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if isinstance(target, ast.Attribute):
                if target.attr in {"setter", "deleter", "getter"}:
                    continue
                if any(v.kind in {"router"} for v in self.eval(target.value, func.outer)):
                    continue  # FastAPI returns the function unchanged
            refs = {v.ref for v in self.eval(target, func.outer)}
            if not refs or not refs <= CLEAR_DECORATORS:
                found.append(ast.unparse(target))
        return found

    # --- constants -------------------------------------------------------------------------

    def constant(self, node: ast.AST | None, scope: Scope, depth: int = 0) -> object | None:
        """The literal value of an expression, following names to single assignments. None if unknown."""
        if depth > 8 or node is None:
            return None
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.JoinedStr):
            parts = []
            for piece in node.values:
                inner = piece.value if isinstance(piece, ast.FormattedValue) else piece
                value = self.constant(inner, scope, depth + 1)
                if value is None:
                    return None
                parts.append(str(value))
            return "".join(parts)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = self.constant(node.left, scope, depth + 1), self.constant(node.right, scope, depth + 1)
            return left + right if isinstance(left, str) and isinstance(right, str) else None
        found = self.definition(node, scope) if isinstance(node, ast.Name | ast.Attribute) else None
        return self.constant(found[0].node, found[1], depth + 1) if found else None

    def definition(self, node: ast.expr, scope: Scope) -> tuple[Binding, Scope, str] | None:
        """The single assignment a name or `module.NAME` or `settings.name` points to."""
        if isinstance(node, ast.Name):
            current: Scope | None = scope
            while current:
                if node.id in current.bindings and (current.kind != "class" or current is scope):
                    return self._single(current, node.id)
                current = current.parent
            for star in scope.module.stars:
                path = self.module_of(scope.file, star)
                if path in self.builders and node.id in self.star_names(path):
                    return self._single(self.builders[path].module, node.id)
        elif isinstance(node, ast.Attribute):
            bases = self.eval(node.value, scope)
            if len(bases) == 1 and bases[0].kind == "module" and bases[0].ref in self.builders:
                return self._single(self.builders[bases[0].ref].module, node.attr)
            if len(bases) == 1 and bases[0].kind == "instance":
                for cls in self.mro(bases[0].ref)[0]:
                    if node.attr in cls.scope.bindings:
                        return self._single(cls.scope, node.attr)
        return None

    def _single(self, scope: Scope, name: str, depth: int = 0) -> tuple[Binding, Scope, str] | None:
        bindings = scope.bindings.get(name, [])
        if len(bindings) != 1 or depth > 8:
            return None
        binding = bindings[0]
        if binding.kind == "from":
            path = self.module_of(scope.file, binding)
            if path not in self.builders:
                return None
            return self._single(self.builders[path].module, binding.symbol, depth + 1)
        return (binding, scope, name) if binding.kind == "assign" else None
