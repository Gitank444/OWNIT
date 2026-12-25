"""LangGraph: nodes, edges and routes of every StateGraph, and the functions they run."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from ownit.analyzer.infer import PREBUILT_AGENTS, Resolver, Value
from ownit.analyzer.model import Edge, Graph, Node
from ownit.analyzer.scopes import FuncInfo, Scope, shallow
from ownit.analyzer.walk import Ctx, Walker

BUILDER_CALLS = {
    "add_node", "add_edge", "add_conditional_edges", "set_entry_point", "set_finish_point",
    "set_conditional_entry_point", "add_sequence", "compile",
}
RUN_CALLS = {"invoke", "ainvoke", "stream", "astream", "astream_events", "batch", "abatch"}
START, END = "START", "END"


@dataclass
class Link:
    src: str
    dst: str
    line: int
    certain: bool = True
    branch: bool = False


@dataclass
class GraphFacts:
    file: str
    line: int
    name: str
    steps: dict[str, tuple[list[Value], int, bool]] = field(default_factory=dict)  # name -> functions, line, tools
    links: list[Link] = field(default_factory=list)
    routers: list[tuple[str, Value, int]] = field(default_factory=list)  # step, function, line
    unknown: list[str] = field(default_factory=list)  # reasons the picture may be incomplete
    checkpointer: bool = False
    compiled: bool = False
    prebuilt: bool = False


class LangGraphReader:
    def __init__(self, graph: Graph, resolver: Resolver) -> None:
        self.graph = graph
        self.r = resolver
        self.found: dict[str, GraphFacts] = {}
        self.runs: list[tuple[Ctx, str, ast.Call, bool, str]] = []
        self.linked_functions: set[str] = set()
        self.foreign_builder = False

    def on_decorated(self, info: FuncInfo, decorator: ast.expr, ctx: Ctx) -> None:
        return

    def _facts(self, key: str) -> GraphFacts:
        if key not in self.found:
            call, scope = self.r.object_scopes[key]
            self.found[key] = GraphFacts(scope.file, call.lineno, key.split("::")[-1])
        return self.found[key]

    def on_call(self, node: ast.Call, ctx: Ctx, values: list[Value]) -> bool:
        if any(v.kind == "ext" and v.ref in PREBUILT_AGENTS for v in values):
            for made in self.r.eval(node, ctx.scope):
                if made.kind == "compiled":
                    self._prebuilt(self._facts(made.ref), node, ctx.scope)
            return True
        if any(v.kind == "ext" and v.ref.endswith(".ToolNode") for v in values):
            return True
        if not isinstance(node.func, ast.Attribute):
            return False
        name = node.func.attr
        if name not in BUILDER_CALLS | RUN_CALLS:
            return False
        handled = False
        for base in self.r.eval(node.func.value, ctx.scope):
            if base.kind == "lgbuilder" and name in BUILDER_CALLS:
                self._build(self._facts(base.ref), name, node, ctx)
                handled = True
            elif base.kind == "compiled" and name in RUN_CALLS:
                self.runs.append((ctx, base.ref, node, base.certain, name))
                handled = True
            elif base.kind == "extinst" and "StateGraph" in base.ref and name in BUILDER_CALLS:
                self.foreign_builder = True  # a graph passed as a parameter: we cannot tell which one
        return handled

    # --- reading the builder calls ----------------------------------------------------------

    def _name(self, node: ast.expr | None, scope: Scope) -> str | None:
        if node is None:
            return None
        for value in self.r.eval(node, scope):
            if value.kind == "ext" and value.ref.startswith("langgraph"):
                last = value.ref.split(".")[-1]
                if last in {START, END}:
                    return last
        text = self.r.constant(node, scope)
        if not isinstance(text, str):
            return None
        return {"__start__": START, "__end__": END}.get(text, text)

    def _argument(self, node: ast.Call, position: int, *names: str) -> ast.expr | None:
        for keyword in node.keywords:
            if keyword.arg in names:
                return keyword.value
        return node.args[position] if len(node.args) > position else None

    def _functions(self, node: ast.expr | None, scope: Scope) -> tuple[list[Value], bool]:
        """The project functions behind a node, and whether they are tools the model may pick."""
        if isinstance(node, ast.Call):
            for value in self.r.eval(node.func, scope):
                if value.ref.endswith(".ToolNode") and node.args:
                    return self._tools(node.args[0], scope), True
        found: list[Value] = []
        for value in self.r.eval(node, scope):
            if value.kind == "extinst" and "ToolNode" in value.ref:
                source = self.r.definition(node, scope) if node is not None else None
                if source and isinstance(source[0].node, ast.Call) and source[0].node.args:
                    return self._tools(source[0].node.args[0], source[1]), True
            if value.kind in {"func", "compiled"}:
                found.append(value)
            elif value.kind == "instance":
                found += [m for m in self.r.member(value, "__call__") if m.kind == "func"]
        return found, False

    def _tools(self, node: ast.expr, scope: Scope) -> list[Value]:
        found = []
        for value in self.r.eval(node, scope):
            if value.kind == "container":
                found += [v for v in self.r.containers[value.ref] if v.kind == "func"]
        return found

    def _build(self, facts: GraphFacts, call: str, node: ast.Call, ctx: Ctx) -> None:
        scope, line = ctx.scope, node.lineno
        if ctx.conditional or ctx.guarded:
            facts.unknown.append("some of the graph is built inside a branch or loop")
        certain = not (ctx.conditional or ctx.guarded)
        if call == "compile":
            facts.compiled = True
            saver = self._argument(node, 0, "checkpointer")
            facts.checkpointer = saver is not None and not (isinstance(saver, ast.Constant) and saver.value is None)
        elif call == "add_node":
            self._add_node(facts, node, scope, line)
        elif call == "add_edge":
            first = self._argument(node, 0, "start_key")
            starts = first.elts if isinstance(first, ast.List | ast.Tuple) else [first]
            target = self._name(self._argument(node, 1, "end_key"), scope)
            for start in starts:
                self._link(facts, self._name(start, scope), target, line, certain)
        elif call == "set_entry_point":
            self._link(facts, START, self._name(self._argument(node, 0, "key"), scope), line, certain)
        elif call == "set_finish_point":
            self._link(facts, self._name(self._argument(node, 0, "key"), scope), END, line, certain)
        elif call == "add_sequence" and node.args and isinstance(node.args[0], ast.List | ast.Tuple):
            previous = None
            for item in node.args[0].elts:
                values, _ = self._functions(item, scope)
                if not values:
                    facts.unknown.append("a step in add_sequence could not be read")
                    continue
                name = self.r.functions[values[0].ref].name if values[0].kind == "func" else values[0].ref
                facts.steps[name] = (values, line, False)
                if previous:
                    facts.links.append(Link(previous, name, line))
                previous = name
        elif call == "add_conditional_edges":
            self._branch(facts, self._name(self._argument(node, 0, "source"), scope), node, 1, scope, certain)
        elif call == "set_conditional_entry_point":
            self._branch(facts, START, node, 0, scope, certain)

    def _link(self, facts: GraphFacts, src: str | None, dst: str | None, line: int, certain: bool) -> None:
        if src is None or dst is None:
            facts.unknown.append("an edge uses a computed name")
        else:
            facts.links.append(Link(src, dst, line, certain))

    def _add_node(self, facts: GraphFacts, node: ast.Call, scope: Scope, line: int) -> None:
        first, action = self._argument(node, 0, "node"), self._argument(node, 1, "action")
        name = self._name(first, scope)
        if action is None:
            action = first
            values, tools = self._functions(action, scope)
            if values and values[0].kind == "func":
                name = self.r.functions[values[0].ref].name
        else:
            values, tools = self._functions(action, scope)
        if name is None:
            facts.unknown.append("a node has a computed name")
            return
        facts.steps[name] = (values, line, tools)
        for value in values:
            if value.kind == "func":
                self._command_targets(facts, name, self.r.functions[value.ref])

    def _command_targets(self, facts: GraphFacts, step: str, func: FuncInfo) -> None:
        """Nodes can choose the next step by returning Command(goto=...)."""
        note = func.node.returns
        if isinstance(note, ast.Subscript) and ast.unparse(note.value).split(".")[-1] == "Command":
            for target in self._literals(note.slice, func.scope):
                facts.links.append(Link(step, target, func.node.lineno, True, True))
            return
        for item in shallow(func.node):
            if not isinstance(item, ast.Call):
                continue
            if any(v.ref.endswith(".Command") for v in self.r.eval(item.func, func.scope)):
                goto = self._argument(item, 99, "goto")
                if goto is None:
                    continue
                chosen = self._name(goto, func.scope)
                if chosen:
                    facts.links.append(Link(step, chosen, item.lineno, True, True))
                else:
                    facts.unknown.append("a Command goes to a computed step")

    def _literals(self, node: ast.expr | None, scope: Scope) -> list[str]:
        if isinstance(node, ast.Subscript) and ast.unparse(node.value).split(".")[-1] == "Literal":
            items = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            return [name for name in (self._name(item, scope) for item in items) if name]
        return []

    def _branch(self, facts: GraphFacts, src: str | None, node: ast.Call, position: int, scope: Scope,
                certain: bool) -> None:
        line = node.lineno
        if src is None:
            facts.unknown.append("a branch starts from a computed name")
            return
        router = self._argument(node, position, "path")
        values = [v for v in self.r.eval(router, scope) if v.kind == "func"]
        for value in values:
            facts.routers.append((src, value, line))
        mapping = self._argument(node, position + 1, "path_map")
        targets: list[str | None] = []
        if isinstance(mapping, ast.Name):
            source = self.r.definition(mapping, scope)
            mapping = source[0].node if source and isinstance(source[0].node, ast.expr) else mapping
        if isinstance(mapping, ast.Dict):
            targets = [self._name(value, scope) for value in mapping.values]
        elif isinstance(mapping, ast.List | ast.Tuple):
            targets = [self._name(value, scope) for value in mapping.elts]
        elif len(values) == 1:
            targets = self._router_targets(self.r.functions[values[0].ref])
        elif any(v.kind == "ext" and v.ref.endswith("tools_condition") for v in self.r.eval(router, scope)):
            targets = ["tools", END]
        else:
            targets = [None]
        for target in targets or [None]:
            if target is None:
                facts.unknown.append("a branch can go to a computed step")
            else:
                facts.links.append(Link(src, target, line, certain, True))

    def _router_targets(self, func: FuncInfo) -> list[str | None]:
        named = self._literals(func.node.returns, func.scope)
        if named:
            return list(named)
        targets: list[str | None] = []
        for value in func.returns:
            options = [value.body, value.orelse] if isinstance(value, ast.IfExp) else [value]
            for option in options:
                targets.append(self._name(option, func.scope))
        return targets

    def _prebuilt(self, facts: GraphFacts, node: ast.Call, scope: Scope) -> None:
        facts.prebuilt = facts.compiled = True
        facts.checkpointer = self._argument(node, 99, "checkpointer") is not None
        tools = self._argument(node, 1, "tools")
        functions = self._tools(tools, scope) if tools is not None else []
        facts.steps = {"agent": ([], node.lineno, False), "tools": (functions, node.lineno, True)}
        facts.links = [
            Link(START, "agent", node.lineno), Link("agent", "tools", node.lineno, True, True),
            Link("agent", END, node.lineno, True, True), Link("tools", "agent", node.lineno),
        ]

    # --- turning it into nodes and edges ----------------------------------------------------

    def finish(self, walker: Walker) -> None:
        for key, facts in self.found.items():
            if self.foreign_builder:
                facts.unknown.append("a graph is changed inside a helper function")
            self._emit(key, facts)
        for ctx, key, node, certain, name in self.runs:
            if key not in self.found:
                continue
            lazy = (name.startswith("a") or name == "stream") and id(node) not in walker.consumed
            walker.file = ctx.scope.file
            walker.edge(ctx, f"graph:{key}", "calls", node.func, f"runs the graph with .{name}()", certain, lazy=lazy)

    def _emit(self, key: str, facts: GraphFacts) -> None:
        ident = f"graph:{key}"
        for link in facts.links:
            for name in (link.src, link.dst):
                if name not in facts.steps and name not in {START, END}:
                    facts.unknown.append(f"the step “{name}” was not found")
        complete = not facts.unknown
        self.graph.nodes[ident] = Node(
            ident, "graph", facts.name, facts.file, facts.line, facts.line, "LangGraph StateGraph",
            "certain" if complete else "possible",
            {"complete": complete, "unknown": sorted(set(facts.unknown)), "checkpointer": facts.checkpointer,
             "compiled": facts.compiled, "prebuilt": facts.prebuilt},
        )

        def step_id(name: str) -> str:
            return f"{ident}#{name}"

        names = {START: facts.line, **{name: step[1] for name, step in facts.steps.items()}, END: facts.line}
        for name, line in names.items():
            self.graph.nodes[step_id(name)] = Node(
                step_id(name), "graph_node", name, facts.file, line, line, "add_node", attrs={"graph": ident}
            )
            self.graph.edges.append(Edge(ident, step_id(name), "defines", facts.file, line, "part of the graph"))
        for name, (values, line, tools) in facts.steps.items():
            for value in values:
                target = f"graph:{value.ref}" if value.kind == "compiled" else value.ref
                sure = value.certain and len(values) == 1 and not tools
                attrs = {"conditional": True, "why": "the model decides which tool to use"} if tools else {}
                self.graph.edges.append(Edge(step_id(name), target, "handles", facts.file, line,
                                             "tool given to the agent" if tools else "function given to add_node",
                                             "certain" if sure else "possible", dict(attrs)))
                if value.kind == "func":
                    self.linked_functions.add(value.ref)
        for name, value, line in facts.routers:
            if name in facts.steps or name == START:
                self.linked_functions.add(value.ref)
                self.graph.edges.append(Edge(step_id(name), value.ref, "calls", facts.file, line,
                                             "chooses the next step", "certain" if value.certain else "possible",
                                             {"router": True}))
        for link in facts.links:
            if all(name in facts.steps or name in {START, END} for name in (link.src, link.dst)):
                branch = {"conditional": True, "why": "a branch in the graph"} if link.branch else {}
                self.graph.edges.append(Edge(step_id(link.src), step_id(link.dst), "next", facts.file, link.line,
                                             "add_conditional_edges" if link.branch else "add_edge",
                                             "certain" if link.certain else "possible", dict(branch)))
