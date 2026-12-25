"""Collect what every name means in every scope, following Python's own scope rules."""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
BindingKind = Literal["func", "class", "import", "from", "assign", "param", "iter", "with", "other"]


@dataclass(eq=False)
class Binding:
    kind: BindingKind
    line: int
    node: ast.AST | None = None  # value expression, or the import statement
    info: FuncInfo | ClassInfo | None = None
    annotation: ast.expr | None = None
    module: str = ""  # imports: dotted module as written
    symbol: str = ""  # from-imports: the original name
    level: int = 0


@dataclass(eq=False)
class Scope:
    kind: Literal["module", "function", "class"]
    owner: str  # node id
    file: str
    parent: Scope | None = None
    bindings: dict[str, list[Binding]] = field(default_factory=lambda: defaultdict(list))
    stars: list[Binding] = field(default_factory=list)
    global_names: set[str] = field(default_factory=set)
    outer_names: set[str] = field(default_factory=set)  # declared nonlocal
    cls: ClassInfo | None = None
    func: FuncInfo | None = None

    @property
    def module(self) -> Scope:
        scope = self
        while scope.parent:
            scope = scope.parent
        return scope


@dataclass(eq=False)
class FuncInfo:
    id: str
    name: str
    node: FunctionNode
    scope: Scope  # its own inner scope
    outer: Scope
    cls: ClassInfo | None = None
    is_generator: bool = False
    returns: list[ast.expr] = field(default_factory=list)
    yields: list[ast.expr] = field(default_factory=list)

    @property
    def is_async(self) -> bool:
        return isinstance(self.node, ast.AsyncFunctionDef)


@dataclass(eq=False)
class ClassInfo:
    id: str
    name: str
    node: ast.ClassDef
    scope: Scope
    outer: Scope
    self_attrs: dict[str, list[tuple[ast.expr | None, ast.expr | None, Scope]]] = field(
        default_factory=lambda: defaultdict(list)
    )  # name -> (value, annotation, scope of the method that sets it)


def params(node: FunctionNode | ast.Lambda) -> list[tuple[ast.arg, ast.expr | None]]:
    """Every parameter with its default, in order (*args and **kwargs left out)."""
    args = node.args
    plain = [*args.posonlyargs, *args.args]
    defaults: list[ast.expr | None] = [None] * (len(plain) - len(args.defaults)) + list(args.defaults)
    return [*zip(plain, defaults, strict=True), *zip(args.kwonlyargs, args.kw_defaults, strict=True)]


def shallow(node: ast.AST) -> Iterator[ast.AST]:
    """Walk a node without entering nested functions, classes or lambdas."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            continue
        yield child
        yield from shallow(child)


class ScopeBuilder(ast.NodeVisitor):
    """Builds scopes for one file."""

    def __init__(self, file: str) -> None:
        self.file = file
        self.module = Scope("module", file, file)
        self.scope = self.module
        self.functions: list[FuncInfo] = []
        self.classes: list[ClassInfo] = []
        self.by_node: dict[int, FuncInfo | ClassInfo] = {}
        self._used: set[str] = set()

    def _id(self, name: str) -> str:
        prefix = self.scope.owner + "." if self.scope.kind != "module" else f"{self.file}::"
        base, number = prefix + name, 1
        result = base
        while result in self._used:
            number += 1
            result = f"{base}#{number}"
        self._used.add(result)
        return result

    def _bind(self, name: str, binding: Binding) -> None:
        scope = self.scope
        if name in scope.global_names:
            scope = scope.module
        elif name in scope.outer_names and scope.parent:
            scope = scope.parent
        scope.bindings[name].append(binding)

    # definitions

    def _function(self, node: FunctionNode) -> None:
        outer = self.scope
        scope = Scope("function", self._id(node.name), self.file, outer)
        info = FuncInfo(scope.owner, node.name, node, scope, outer, outer.cls if outer.kind == "class" else None)
        scope.func = info
        self.functions.append(info)
        self.by_node[id(node)] = info
        self._bind(node.name, Binding("func", node.lineno, info=info))
        for decorator in node.decorator_list:
            self.visit(decorator)
        self.scope = scope
        for item in shallow(node):
            if isinstance(item, ast.Global):
                scope.global_names.update(item.names)
            elif isinstance(item, ast.Nonlocal):
                scope.outer_names.update(item.names)
            elif isinstance(item, ast.Yield | ast.YieldFrom):
                info.is_generator = True
                if isinstance(item, ast.Yield) and item.value:
                    info.yields.append(item.value)
            elif isinstance(item, ast.Return) and item.value:
                info.returns.append(item.value)
        for arg, default in params(node):
            self._bind(arg.arg, Binding("param", arg.lineno, default, annotation=arg.annotation, symbol=arg.arg))
        for extra in (node.args.vararg, node.args.kwarg):
            if extra:
                self._bind(extra.arg, Binding("other", extra.lineno))
        for statement in node.body:
            self.visit(statement)
        self.scope = outer

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        outer = self.scope
        scope = Scope("class", self._id(node.name), self.file, outer)
        info = ClassInfo(scope.owner, node.name, node, scope, outer)
        scope.cls = info
        self.classes.append(info)
        self.by_node[id(node)] = info
        self._bind(node.name, Binding("class", node.lineno, info=info))
        self.scope = scope
        for statement in node.body:
            self.visit(statement)
        self.scope = outer

    # names

    def _target(self, target: ast.expr, value: ast.AST | None, kind: BindingKind = "assign",
                annotation: ast.expr | None = None) -> None:
        if isinstance(target, ast.Name):
            self._bind(target.id, Binding(kind, target.lineno, value, annotation=annotation))
        elif isinstance(target, ast.Tuple | ast.List):
            pairs: list[tuple[ast.expr, ast.AST | None]] = [(item, None) for item in target.elts]
            if kind == "assign" and isinstance(value, ast.Tuple | ast.List) and len(value.elts) == len(target.elts):
                pairs = list(zip(target.elts, value.elts, strict=True))
            for item, part in pairs:
                self._target(item, part, kind if part is not None else "other")
        elif isinstance(target, ast.Starred):
            self._target(target.value, None, "other")
        elif isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
            func = self.scope.func
            if func and func.cls and func.node.args.args and func.node.args.args[0].arg == target.value.id:
                func.cls.self_attrs[target.attr].append(
                    (value if isinstance(value, ast.expr) else None, annotation, self.scope)
                )

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._target(target, node.value)
        self.visit(node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._target(node.target, node.value, annotation=node.annotation)
        if node.value:
            self.visit(node.value)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self._target(node.target, None, "other")
        self.visit(node.value)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self._target(node.target, node.value)
        self.visit(node.value)

    def _loop(self, node: ast.For | ast.AsyncFor | ast.comprehension) -> None:
        self._target(node.target, node.iter, "iter")
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self._loop(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self._loop(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self._loop(node)

    def _with(self, node: ast.With | ast.AsyncWith) -> None:
        for item in node.items:
            if item.optional_vars:
                self._target(item.optional_vars, item.context_expr, "with")
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        self._with(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self._with(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name:
            self._bind(node.name, Binding("other", node.lineno))
        self.generic_visit(node)

    def visit_MatchAs(self, node: ast.MatchAs) -> None:
        if node.name:
            self._bind(node.name, Binding("other", node.lineno))
        self.generic_visit(node)

    def visit_MatchStar(self, node: ast.MatchStar) -> None:
        if node.name:
            self._bind(node.name, Binding("other", node.lineno))

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            self._target(target, None, "other")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            module = alias.name if alias.asname else name
            # "import a.b" then "import a.c" bind the same name to the same module.
            if not any(b.kind == "import" and b.module == module for b in self.scope.bindings.get(name, [])):
                self._bind(name, Binding("import", node.lineno, node, module=module))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            binding = Binding("from", node.lineno, node, module=node.module or "", symbol=alias.name, level=node.level)
            if alias.name == "*":
                self.scope.stars.append(binding)
            else:
                self._bind(alias.asname or alias.name, binding)
