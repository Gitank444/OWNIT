"""FastAPI: routes, routers, prefixes, dependencies, middleware and startup code."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any

from ownit.analyzer.infer import DEPENDS, Resolver, Value
from ownit.analyzer.model import Edge, Graph, Node
from ownit.analyzer.scopes import FuncInfo, Scope
from ownit.analyzer.walk import Ctx, Walker

UNKNOWN = "{?}"  # a path part that is computed while running
METHODS = {"get", "post", "put", "delete", "patch", "options", "head", "trace"}
LINKED = {"add_api_route", "add_middleware", "include_router", "mount", "add_exception_handler", "add_event_handler"}


@dataclass
class Route:
    router: str
    method: str
    path: str | None
    func: str | None
    depends: list[tuple[ast.expr, Scope]]
    file: str
    line: int
    certain: bool


@dataclass
class Mount:
    parent: str
    child: str | None
    prefix: str | None
    depends: list[tuple[ast.expr, Scope]]
    certain: bool


@dataclass
class AppFacts:
    middleware: list[tuple[str, int, str]] = field(default_factory=list)  # function id, line, file
    startup: list[tuple[str, int, str]] = field(default_factory=list)


class FastApiReader:
    def __init__(self, graph: Graph, resolver: Resolver) -> None:
        self.graph = graph
        self.r = resolver
        self.routes: list[Route] = []
        self.mounts: list[Mount] = []
        self.apps: dict[str, AppFacts] = {}
        self.linked_functions: set[str] = set()

    # --- collecting ------------------------------------------------------------------------

    def _routers(self, node: ast.expr, scope: Scope) -> list[Value]:
        return [v for v in self.r.eval(node, scope) if v.kind == "router"]

    def _depends(self, node: ast.Call, scope: Scope) -> list[tuple[ast.expr, Scope]]:
        """dependencies=[Depends(a), Depends(b)]"""
        found: list[tuple[ast.expr, Scope]] = []
        for keyword in node.keywords:
            if keyword.arg == "dependencies" and isinstance(keyword.value, ast.List | ast.Tuple):
                for item in keyword.value.elts:
                    if isinstance(item, ast.Call) and self.r.is_depends(item, scope) and item.args:
                        found.append((item.args[0], scope))
        return found

    def _text(self, node: ast.expr | None, scope: Scope) -> str | None:
        value = self.r.constant(node, scope)
        return value if isinstance(value, str) else None

    def _argument(self, node: ast.Call, position: int, name: str) -> ast.expr | None:
        for keyword in node.keywords:
            if keyword.arg == name:
                return keyword.value
        return node.args[position] if len(node.args) > position else None

    def _methods(self, node: ast.Call, scope: Scope) -> list[str]:
        listed = self._argument(node, 99, "methods")
        if isinstance(listed, ast.List | ast.Tuple | ast.Set):
            return [str(self.r.constant(item, scope) or "?").upper() for item in listed.elts]
        return ["GET"]

    def on_decorated(self, info: FuncInfo, decorator: ast.expr, ctx: Ctx) -> None:
        if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)):
            return
        name = decorator.func.attr
        for router in self._routers(decorator.func.value, ctx.scope):
            certain = router.certain and not ctx.conditional
            app = self.apps.setdefault(router.ref, AppFacts())
            place = (info.id, decorator.lineno, info.scope.file)
            if name in METHODS or name in {"api_route", "websocket"}:
                methods = [name.upper()]
                if name == "api_route":
                    methods = self._methods(decorator, ctx.scope)
                elif name == "websocket":
                    methods = ["WS"]
                path = self._text(self._argument(decorator, 0, "path"), ctx.scope)
                for method in methods:
                    self.routes.append(Route(router.ref, method, path, info.id, self._depends(decorator, ctx.scope),
                                             info.scope.file, decorator.lineno, certain))
            elif name == "middleware":
                app.middleware.append(place)
            elif name == "on_event" and self._text(self._argument(decorator, 0, "event_type"), ctx.scope) == "startup":
                app.startup.append(place)
            else:
                continue
            self.linked_functions.add(info.id)

    def on_call(self, node: ast.Call, ctx: Ctx, values: list[Value]) -> bool:
        if any(v.kind == "ext" and v.ref in DEPENDS for v in values):
            return True
        for value in self.r.eval(node, ctx.scope):
            if value.kind == "router" and any(v.kind == "ext" for v in values):
                self._created(node, ctx, value.ref)
                return True
        if not isinstance(node.func, ast.Attribute) or node.func.attr not in LINKED:
            return False
        routers = self._routers(node.func.value, ctx.scope)
        for router in routers:
            self._configure(node, node.func.attr, router, ctx)
        return bool(routers)

    def _created(self, node: ast.Call, ctx: Ctx, key: str) -> None:
        for keyword in node.keywords:
            if keyword.arg in {"lifespan", "on_startup"}:
                items = keyword.value.elts if isinstance(keyword.value, ast.List) else [keyword.value]
                for item in items:
                    for value in self.r.eval(item, ctx.scope):
                        if value.kind == "func":
                            self.linked_functions.add(value.ref)
                            facts = self.apps.setdefault(key, AppFacts())
                            facts.startup.append((value.ref, node.lineno, ctx.scope.file))

    def _configure(self, node: ast.Call, name: str, router: Value, ctx: Ctx) -> None:
        certain = router.certain and not ctx.conditional
        if name in {"include_router", "mount"}:
            child = self._argument(node, 0 if name == "include_router" else 1, "router")
            prefix_node = self._argument(node, 99 if name == "include_router" else 0, "prefix")
            prefix = "" if prefix_node is None else self._text(prefix_node, ctx.scope)
            children = self._routers(child, ctx.scope) if child is not None else []
            depends = self._depends(node, ctx.scope)
            for item in children:
                sure = certain and item.certain and len(children) == 1
                self.mounts.append(Mount(router.ref, item.ref, prefix, depends, sure))
            if not children and name == "include_router":
                self.mounts.append(Mount(router.ref, None, prefix, depends, False))
        elif name == "add_api_route":
            endpoint = self._argument(node, 1, "endpoint")
            path = self._text(self._argument(node, 0, "path"), ctx.scope)
            for value in self.r.eval(endpoint, ctx.scope):
                if value.kind == "func":
                    self.linked_functions.add(value.ref)
                    for verb in self._methods(node, ctx.scope):
                        self.routes.append(Route(router.ref, verb, path, value.ref, self._depends(node, ctx.scope),
                                                 ctx.scope.file, node.lineno, certain and value.certain))
        elif name == "add_middleware" and node.args:
            for value in self.r.eval(node.args[0], ctx.scope):
                if value.kind == "class":
                    for method_name in ("dispatch", "__call__"):
                        for method in self.r.member(Value("instance", value.ref), method_name):
                            if method.kind == "func":
                                self.linked_functions.add(method.ref)
                                self.apps.setdefault(router.ref, AppFacts()).middleware.append(
                                    (method.ref, node.lineno, ctx.scope.file)
                                )

    # --- turning it into nodes and edges ----------------------------------------------------

    def _is_app(self, key: str) -> bool:
        call, scope = self.r.object_scopes[key]
        return any(v.ref.endswith("FastAPI") for v in self.r.eval(call.func, scope))

    def _own(self, key: str) -> tuple[str | None, list[tuple[ast.expr, Scope]]]:
        """The prefix and dependencies given to APIRouter(...) itself."""
        call, scope = self.r.object_scopes[key]
        prefix = self._argument(call, 99, "prefix")
        return ("" if prefix is None else self._text(prefix, scope)), self._depends(call, scope)

    def _served_from(self, key: str) -> tuple[str, bool]:
        """The file whose import creates the app that the server runs."""
        home = self.r.object_scopes[key][1].file
        places = []
        for file, builder in self.r.builders.items():
            for name, bindings in builder.module.bindings.items():
                if any(b.kind == "assign" for b in bindings):
                    values = self.r.binding_values(builder.module, name, "global")
                    if any(v.kind == "router" and v.ref == key for v in values):
                        places.append(file)
        if home in places or not places:
            return home, bool(places)
        return places[0], len(places) == 1

    def finish(self, walker: Walker) -> None:
        used: set[str] = set()
        apps = [key for key in self.r.object_scopes if self._routerish(key) and self._is_app(key)]
        children = {m.child for m in self.mounts}
        unknown_mounts = any(m.child is None for m in self.mounts)
        for key in apps:
            if key not in children:
                self._app(walker, key, used)
        loose = [r for r in self.routes if r.router not in used]
        if unknown_mounts:
            self.graph.facts.append({"kind": "unknown_router", "file": "", "line": 0})
        for route in loose:
            prefix, depends = self._own(route.router)
            self._endpoint(walker, route, (prefix or "") + (route.path or "?"), depends, False, {"mounted": False}, [])

    def _routerish(self, key: str) -> bool:
        call, scope = self.r.object_scopes[key]
        return any(v.kind == "router" for v in self.r.eval(call, scope))

    def _app(self, walker: Walker, key: str, used: set[str]) -> None:
        file, sure = self._served_from(key)
        facts = self.apps.get(key, AppFacts())
        attrs: dict[str, Any] = {"mounted": True, "app": key, "app_file": file, "app_sure": sure}
        if facts.startup:
            entry = f"startup:{key}"
            attrs["startup"] = entry
            call, scope = self.r.object_scopes[key]
            self.graph.nodes[entry] = Node(entry, "entry", "App startup", scope.file, call.lineno, call.lineno,
                                           "FastAPI startup code", attrs={"entry_type": "startup", "app_file": file})
            for func, line, where in facts.startup:
                self.graph.edges.append(Edge(entry, func, "calls", where, line, "runs when the app starts"))
        self._mount(walker, key, "", [], True, attrs, used, facts.middleware, ())

    def _mount(self, walker: Walker, key: str, prefix: str, depends: list[tuple[ast.expr, Scope]],
               certain: bool, attrs: dict[str, Any], used: set[str],
               middleware: list[tuple[str, int, str]], trail: tuple[str, ...]) -> None:
        if key in trail:
            return
        used.add(key)
        own_prefix, own_depends = self._own(key)
        base = prefix + (UNKNOWN if own_prefix is None else own_prefix)
        depends = depends + own_depends
        for route in self.routes:
            if route.router == key:
                path = base + (UNKNOWN if route.path is None else route.path)
                self._endpoint(walker, route, path or "/", depends,
                               certain and UNKNOWN not in path and route.certain, attrs, middleware)
        for mount in self.mounts:
            if mount.parent == key and mount.child:
                below = base + (UNKNOWN if mount.prefix is None else mount.prefix)
                self._mount(walker, mount.child, below, depends + mount.depends, certain and mount.certain,
                            attrs, used, middleware, (*trail, key))

    def _endpoint(self, walker: Walker, route: Route, path: str, depends: list[tuple[ast.expr, Scope]],
                  certain: bool, attrs: dict[str, Any], middleware: list[tuple[str, int, str]]) -> None:
        if not route.func:
            return
        ident = f"{route.method} {path}"
        if ident in self.graph.nodes:
            ident = f"{ident} ({route.file}:{route.line})"
        confidence = "certain" if certain else "possible"
        self.graph.nodes[ident] = Node(
            ident, "endpoint", f"{route.method} {path}", route.file, route.line, route.line, "FastAPI route decorator",
            "certain" if certain else "possible",
            {**attrs, "method": route.method, "path": path, "handler": route.func},
        )
        for func, line, file in middleware:
            self.graph.edges.append(Edge(ident, func, "calls", file, line, "middleware runs for every request",
                                         attrs={"middleware": True}))
        walker.file = route.file
        for target, scope in [*depends, *route.depends]:
            walker.file = scope.file
            walker.depends_edge(ident, target, scope)
        self.graph.edges.append(Edge(ident, route.func, "handles", route.file, route.line, "route decorator",
                                     "certain" if confidence == "certain" else "possible"))
