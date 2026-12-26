"""Which functions matter most in this project?"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ownit.analyzer.model import Graph, Node
from ownit.stop import checkpoint

CORE_LIMIT = 25
RUNS = {"calls", "handles", "depends", "next", "defines"}


@dataclass(frozen=True)
class Importance:
    score: float
    entry_points: int  # how many entry points can reach it
    dependents: int  # how many functions use it, directly or not


def is_trivial(graph: Graph, node: Node) -> bool:
    """Too small, or too special, to ask about."""
    attrs = node.attrs
    name = node.name.split(".")[-1]
    if attrs.get("test") or attrs.get("nested") or attrs.get("abstract") or attrs.get("redefined"):
        return True
    if name.startswith("__") or "#" in node.id:
        return True
    if node.kind != "function":
        return False
    calls = any(e.kind == "calls" for e in graph.out.get(node.id, []))
    return bool(attrs["statements"] <= 1 and not calls and not attrs["params"])


def reachable(graph: Graph, start: str) -> set[str]:
    seen, pending = {start}, [start]
    while pending:
        current = pending.pop()
        for edge in graph.out.get(current, []):
            inside_graph = edge.kind == "defines" and graph.nodes[current].kind != "graph"
            if edge.kind in RUNS and not inside_graph and edge.dst not in seen:
                seen.add(edge.dst)
                pending.append(edge.dst)
    return seen


def rank(graph: Graph) -> dict[str, Importance]:
    """Importance of every project function, highest first: reach + use + size, plus a bonus for handlers."""
    entries = [n.id for n in graph.entry_points() if not n.attrs.get("test")]
    entries += [n.id for n in graph.of_kind("entry") if n.attrs.get("entry_type") == "startup"]
    reach: dict[str, int] = {}
    for entry in entries:
        checkpoint()
        for ident in reachable(graph, entry):
            reach[ident] = reach.get(ident, 0) + 1
    found: dict[str, Importance] = {}
    for node in graph.of_kind("function"):
        checkpoint()
        if node.attrs.get("test"):
            continue
        users: set[str] = set()
        pending = [node.id]
        while pending:
            for edge in graph.into.get(pending.pop(), []):
                source = graph.nodes[edge.src]
                if edge.kind in {"calls", "depends", "handles"} and source.kind == "function" and (
                    edge.src not in users and not source.attrs.get("test")
                ):
                    users.add(edge.src)
                    pending.append(edge.src)
        count = reach.get(node.id, 0)
        score = 5 * count / max(1, len(entries)) + 2 * math.log2(1 + len(users)) + math.log2(1 + node.attrs["loc"])
        if any(e.kind == "handles" for e in graph.into.get(node.id, [])):
            score += 2  # endpoints and graph steps are where people start asking
        found[node.id] = Importance(round(score if count else score * 0.3, 2), count, len(users))
    return dict(sorted(found.items(), key=lambda item: (-item[1].score, item[0])))


def core_nodes(ranked: dict[str, Importance], provable: dict[str, set[str]]) -> list[str]:
    """The most important functions that can really be proven: at least two different kinds of question exist."""
    return [ident for ident in ranked if len(provable.get(ident, ())) >= 2][:CORE_LIMIT]
