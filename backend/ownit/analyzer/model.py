"""The graph of facts. Every other part of the engine reads this and nothing else."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from functools import cached_property
from typing import Any, Literal

Confidence = Literal["certain", "possible"]
NodeKind = Literal[
    "folder", "file", "class", "function", "endpoint", "entry", "package", "config", "graph", "graph_node"
]
EdgeKind = Literal["defines", "imports", "calls", "references", "inherits", "handles", "depends", "next"]


@dataclass(slots=True)
class Node:
    id: str
    kind: NodeKind
    name: str
    file: str = ""
    line: int = 0
    end_line: int = 0
    how: str = ""
    confidence: Confidence = "certain"
    attrs: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Edge:
    """src uses dst, at file:line.

    Useful attrs (missing means False):
      conditional  the line may not run each time src runs (a branch, a loop body, after an early return)
      guarded      inside try/except, so an error may be swallowed
      deferred     inside a lambda, so it runs later or never
      lazy         an async function not awaited here, or a generator not consumed here
      star_args    called with *args or **kwargs
      why          plain words for the first of these that applies
    """

    src: str
    dst: str
    kind: EdgeKind
    file: str
    line: int
    how: str
    confidence: Confidence = "certain"
    attrs: dict[str, Any] = field(default_factory=dict)

    @property
    def certain(self) -> bool:
        return self.confidence == "certain"


@dataclass(slots=True)
class Unresolved:
    """A call we could not link. Kept so that later stages can say "I can't tell"."""

    src: str
    text: str
    file: str
    line: int
    reason: str
    name: str = ""  # method name, when known
    wildcard: bool = False  # could be any function (computed names, eval)


@dataclass
class Graph:
    name: str
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)
    unresolved: list[Unresolved] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)  # files that do not parse
    stages: list[dict[str, Any]] = field(default_factory=list)  # RAG stages
    call_counts: dict[str, int] = field(default_factory=dict)
    others: list[dict[str, Any]] = field(default_factory=list)
    declared: list[dict[str, Any]] = field(default_factory=list)
    secrets: list[dict[str, Any]] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    facts: list[dict[str, Any]] = field(default_factory=list)  # small framework facts, used by the cards
    commit: str | None = None

    @cached_property
    def out(self) -> dict[str, list[Edge]]:
        """Edges by source, in the order the code runs them."""
        index: dict[str, list[Edge]] = defaultdict(list)
        for edge in self.edges:
            index[edge.src].append(edge)
        return index

    @cached_property
    def into(self) -> dict[str, list[Edge]]:
        index: dict[str, list[Edge]] = defaultdict(list)
        for edge in self.edges:
            index[edge.dst].append(edge)
        return index

    def of_kind(self, *kinds: NodeKind) -> list[Node]:
        return [node for node in self.nodes.values() if node.kind in kinds]

    def entry_points(self) -> list[Node]:
        """Things that start work: endpoints, scripts, commands, graphs nobody else runs."""
        found = [n for n in self.of_kind("endpoint", "entry") if n.attrs.get("entry_type") != "startup"]
        for graph in self.of_kind("graph"):
            users = [self.nodes[e.src] for e in self.into.get(graph.id, []) if e.kind == "calls"]
            if all(user.attrs.get("test") for user in users):
                found.append(graph)
        return found

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Graph:
        rest = {k: v for k, v in data.items() if k not in {"nodes", "edges", "unresolved"}}
        return cls(
            nodes={key: Node(**value) for key, value in data["nodes"].items()},
            edges=[Edge(**edge) for edge in data["edges"]],
            unresolved=[Unresolved(**item) for item in data["unresolved"]],
            **rest,
        )
