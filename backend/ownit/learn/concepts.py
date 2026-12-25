"""Which concepts does this project use, and exactly where?"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from ownit.analyzer.model import Edge, Graph, Node

FOLDER = Path(__file__).parent / "packs"
MAX_PLACES = 4
# From the ground up. A pack always comes after the ones it needs.
ORDER = ["http_rest", "python_async", "pydantic", "fastapi", "dependency_injection", "sql", "llm_api", "embeddings",
         "vector_search", "rag", "langgraph"]


@dataclass(frozen=True)
class Pack:
    id: str
    data: dict[str, Any]

    @property
    def needs(self) -> list[str]:
        return list(self.data["needs"])


@dataclass(frozen=True)
class Place:
    text: str
    file: str
    line: int
    end_line: int
    node: str = ""


@cache
def load_packs() -> dict[str, Pack]:
    found = {}
    for ident in ORDER:
        found[ident] = Pack(ident, tomllib.loads((FOLDER / f"{ident}.toml").read_text(encoding="utf-8")))
    return found


def _at(node: Node, text: str) -> Place:
    return Place(text, node.file, node.line, min(node.end_line, node.line + 30), node.id)


def _line(graph: Graph, edge: Edge, text: str) -> Place:
    owner = graph.nodes[edge.src]
    if owner.kind == "function":
        return Place(text, owner.file, owner.line, min(owner.end_line, max(edge.line + 4, owner.line + 12)), owner.id)
    return Place(text, edge.file, edge.line, edge.line + 3, edge.src)


def _uses(graph: Graph, *packages: str) -> list[Edge]:
    """Places that call one of these packages, or at least import it."""
    edges = [e for p in packages for e in graph.into.get(f"pkg:{p}", []) if not graph.nodes[e.src].attrs.get("test")]
    calls = [e for e in edges if e.kind == "calls"]
    return calls or [e for e in edges if e.kind == "imports"]


def _stages(graph: Graph, *names: str) -> list[Place]:
    """Sure places first. A guess from a name is only used when it is marked as such."""
    found = []
    for stage in sorted(graph.stages, key=lambda s: s["confidence"] != "certain"):
        node = graph.nodes.get(stage["owner"])
        if stage["stage"] in names and node and not node.attrs.get("test"):
            sure = stage["confidence"] == "certain"
            text = f"{node.name} {'does' if sure else 'probably does'} the “{stage['stage']}” step"
            found.append(_at(node, text) if node.kind in {"function", "class"}
                         else Place(text, stage["file"], stage["line"], stage["line"] + 3, node.id))
    return found


def _functions(graph: Graph) -> Iterable[Node]:
    return (n for n in graph.of_kind("function") if not n.attrs.get("test"))


def _last_line(graph: Graph, item: Node) -> int:
    """The graph is built over many lines: go to the last step or edge that is added in this file."""
    parts = [e for n in graph.nodes if n.startswith(f"{item.id}#") for e in graph.out.get(n, [])]
    return max([item.line, *(e.line for e in parts if e.file == item.file)])


def _places(graph: Graph, concept: str) -> list[Place]:
    nodes = graph.nodes
    endpoints = [e for e in graph.of_kind("endpoint") if not e.attrs.get("test")]
    handlers = [(e, nodes[e.attrs["handler"]]) for e in endpoints]
    if concept == "python_async":
        waiting = [n for n in _functions(graph) if n.attrs["async"]]
        return [_at(n, f"{n.name} is async") for n in waiting]
    if concept == "http_rest":
        return [_at(h, f"{h.name} answers {e.name}") for e, h in handlers]
    if concept == "fastapi":
        return [_line(graph, e, "The app is created here") for e in _uses(graph, "fastapi")
                if e.attrs.get("api") == "fastapi.FastAPI"] + [
            _at(h, f"FastAPI connects {e.name} to {h.name}") for e, h in handlers] if endpoints else []
    if concept == "pydantic":
        models = [n for n in graph.of_kind("class") if not n.attrs.get("test")
                  and {"BaseModel", "BaseSettings"} & set(n.attrs.get("bases", []))]
        return [_at(n, f"{n.name} describes and checks data") for n in models]
    if concept == "dependency_injection":
        needed: dict[str, Place] = {}
        for edge in graph.edges:
            if edge.kind == "depends" and not nodes[edge.src].attrs.get("test"):
                target = nodes[edge.dst]
                needed.setdefault(edge.dst, _at(target, f"FastAPI runs {target.name} for {nodes[edge.src].name}"))
        return list(needed.values())
    if concept == "sql":
        sql = ("sqlite3", "aiosqlite", "sqlalchemy", "sqlmodel", "psycopg", "psycopg2", "asyncpg", "pymysql", "duckdb")
        return [_line(graph, e, f"{nodes[e.src].name} uses {nodes[e.dst].name}") for e in _uses(graph, *sql)]
    if concept == "llm_api":
        return _stages(graph, "model")
    if concept == "embeddings":
        return _stages(graph, "embed")
    if concept == "vector_search":
        return _stages(graph, "retrieve", "store")
    if concept == "rag":
        found = {s["stage"] for s in graph.stages}
        return _stages(graph, "retrieve", "prompt") if "retrieve" in found and found & {"model", "prompt"} else []
    if concept == "langgraph":
        return [Place(f"The graph “{g.name}” is built here", g.file, g.line,
                      min(_last_line(graph, g), g.line + 40), g.id)
                for g in graph.of_kind("graph") if not g.attrs.get("test")]
    raise ValueError(f"no detector for the pack {concept}")


def concepts_in(graph: Graph) -> list[tuple[Pack, list[Place]]]:
    """The packs this project uses, each after the ones it builds on."""
    packs = load_packs()
    places = {ident: _places(graph, ident) for ident in packs}
    wanted = {ident for ident in packs if places[ident]}
    for ident in reversed(ORDER):  # also teach what a used concept builds on
        if ident in wanted:
            wanted.update(packs[ident].needs)
    result = []
    for ident in ORDER:
        seen: dict[str, Place] = {}
        for place in places[ident]:
            seen.setdefault(place.node or f"{place.file}:{place.line}", place)
        if ident in wanted:
            result.append((packs[ident], list(seen.values())[:MAX_PLACES]))
    return result
