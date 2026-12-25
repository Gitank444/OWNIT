"""Follow one request (or script run) through the code, in the order the lines run."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ownit.analyzer.model import Edge, Graph

MAX_DEPTH = 12
MAX_STEPS = 160


@dataclass
class Step:
    index: int
    node: str
    name: str
    kind: str
    file: str
    line: int  # where the code of this step starts
    end_line: int
    call_file: str  # the line that leads here
    call_line: int
    depth: int
    parent: int  # index of the step that leads here, -1 for the first
    text: str
    certain: bool = True
    branch: str = ""  # why this step may be skipped
    loop: bool = False
    repeat: str = ""  # "again" (already shown above) or "recursion" or "back" (a graph loop)
    services: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Flow:
    entry: str
    steps: list[Step]
    cut: bool  # stopped at a limit
    unclear: list[dict[str, Any]]  # calls on the way that we could not follow


class _Builder:
    def __init__(self, graph: Graph) -> None:
        self.graph = graph
        self.steps: list[Step] = []
        self.shown: set[str] = set()
        self.injected: set[str] = set()
        self.cut = False

    def add(self, node_id: str, edge: Edge | None, parent: int, depth: int, text: str, repeat: str = "") -> int:
        node = self.graph.nodes[node_id]
        attrs = edge.attrs if edge else {}
        why = str(attrs.get("why", ""))
        if attrs.get("guarded") and not why:
            why = "inside try/except"
        services = [] if repeat else self.services(node_id)
        self.steps.append(Step(
            len(self.steps), node_id, node.name, node.kind, node.file, node.line, node.end_line,
            edge.file if edge else node.file, edge.line if edge else node.line, depth, parent, text,
            edge.certain if edge else node.confidence == "certain", why, "loop" in why, repeat, services,
        ))
        return len(self.steps) - 1

    def services(self, node_id: str) -> list[dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for edge in self.graph.out.get(node_id, []):
            if edge.kind == "calls" and edge.dst.startswith("pkg:"):
                package = self.graph.nodes[edge.dst]
                if package.attrs.get("service"):
                    found.setdefault(edge.dst, {"name": package.name, "service": package.attrs["service"],
                                                "line": edge.line})
        return list(found.values())

    def follow(self, edge: Edge, parent: int, depth: int, stack: tuple[str, ...], text: str) -> None:
        target = self.graph.nodes[edge.dst]
        if target.kind not in {"function", "graph", "file"}:
            return
        if len(self.steps) >= MAX_STEPS or depth > MAX_DEPTH:
            self.cut = True
            return
        if edge.dst in stack:
            self.add(edge.dst, edge, parent, depth, text, "recursion")
            return
        if edge.dst in self.shown:
            self.add(edge.dst, edge, parent, depth, text, "again")
            return
        self.shown.add(edge.dst)
        index = self.add(edge.dst, edge, parent, depth, text)
        if target.kind == "graph":
            self.graph_run(edge.dst, index, depth + 1, (*stack, edge.dst))
        else:
            self.body(edge.dst, index, depth + 1, (*stack, edge.dst))

    def body(self, node_id: str, parent: int, depth: int, stack: tuple[str, ...]) -> None:
        for edge in self.graph.out.get(node_id, []):
            if edge.kind == "calls" and not edge.attrs.get("type_only"):
                self.follow(edge, parent, depth, stack, "calls")

    def inject(self, node_id: str, parent: int, depth: int, stack: tuple[str, ...]) -> None:
        """FastAPI runs dependencies first, deepest first, and each only once per request."""
        for edge in self.graph.out.get(node_id, []):
            if edge.kind == "depends" and edge.dst not in self.injected:
                self.injected.add(edge.dst)
                if edge.dst not in stack:
                    self.inject(edge.dst, parent, depth, (*stack, edge.dst))
                self.follow(edge, parent, depth, stack, "FastAPI runs this dependency first")

    def graph_run(self, graph_id: str, parent: int, depth: int, stack: tuple[str, ...]) -> None:
        seen: set[str] = set()

        def visit(step: str, edge: Edge | None) -> None:
            node = self.graph.nodes[step]
            if node.name == "END":
                return
            if step in seen:
                if edge:
                    self.add(step, edge, parent, depth, f"goes back to the step “{node.name}”", "back")
                return
            seen.add(step)
            index = parent
            inner = depth
            if node.name != "START":
                index = self.add(step, edge, parent, depth, "graph step")
                inner = depth + 1
            for out in self.graph.out.get(step, []):
                if out.kind == "handles":
                    self.follow(out, index, inner, stack, "runs")
            for out in self.graph.out.get(step, []):
                if out.kind == "calls":
                    self.follow(out, index, inner, stack, "chooses the next step")
            for out in self.graph.out.get(step, []):
                if out.kind == "next":
                    visit(out.dst, out)

        visit(f"{graph_id}#START", None)


def build_flow(graph: Graph, entry_id: str) -> Flow:
    builder = _Builder(graph)
    node = graph.nodes[entry_id]
    first = builder.add(entry_id, None, -1, 0, "starts here")
    stack = (entry_id,)
    if node.kind == "graph":
        builder.shown.add(entry_id)
        builder.graph_run(entry_id, first, 1, stack)
    else:
        for edge in graph.out.get(entry_id, []):
            if edge.kind == "calls":
                builder.follow(edge, first, 1, stack, "middleware runs first" if node.kind == "endpoint" else "runs")
        builder.inject(entry_id, first, 1, stack)
        for edge in graph.out.get(entry_id, []):
            if edge.kind == "handles":
                builder.inject(edge.dst, first, 1, stack)
                builder.follow(edge, first, 1, stack, "handled by")
    visited = {step.node for step in builder.steps}
    unclear = [
        {"node": u.src, "text": u.text, "file": u.file, "line": u.line, "reason": u.reason}
        for u in graph.unresolved if u.src in visited
    ]
    return Flow(entry_id, builder.steps, builder.cut, unclear)
