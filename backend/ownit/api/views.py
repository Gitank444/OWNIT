"""Shape engine data for the page."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from functools import lru_cache
from typing import Any

from ownit.analyzer.model import Edge, Node
from ownit.analyzer.walk import is_test
from ownit.impact import SCENARIOS, Impact
from ownit.learn import Pack, Place, concepts_in, load_packs
from ownit.project import Project


def node_brief(project: Project, node: Node) -> dict[str, Any]:
    return {"id": node.id, "kind": node.kind, "name": node.name, "file": node.file, "line": node.line,
            "certain": node.confidence == "certain", "test": bool(node.attrs.get("test"))}


@lru_cache(maxsize=4)
def journeys(project: Project) -> dict[str, dict[str, int]]:
    """How long the way of each start point is, and how many of the project's own files it visits."""
    sizes = {}
    for entry in project.graph.entry_points():
        if not entry.attrs.get("test"):
            steps = project.flow(entry.id).steps
            sizes[entry.id] = {"steps": len(steps), "stops": len({s.file for s in steps if s.file in project.sources})}
    return sizes


EASY_TO_FOLLOW = 40  # steps


def best_journey(sizes: dict[str, dict[str, int]]) -> str | None:
    """The request that teaches most: through many files, but not so long that nobody can follow it."""
    def worth(ident: str) -> tuple[float, int]:
        steps, stops = sizes[ident]["steps"], sizes[ident]["stops"]
        return stops * min(1.0, EASY_TO_FOLLOW / max(1, steps)), -steps
    return max(sizes, key=worth, default=None)


def next_step(project: Project) -> dict[str, str]:
    """One clear thing to do now."""
    rows = project.store.answer_rows(project.id)
    score = project.ownership()["score"]
    first = project.starts[0] if project.starts else None
    watched = any(n.id in project.store.seen(project.id) for n in project.starts)
    if first and not watched and not rows:
        return {"screen": "flow", "title": "Watch one request travel through your code",
                "why": "It shows how your files work together. It takes two minutes."}
    if not any(r["origin"] == "break" for r in rows) and project.starts:
        return {"screen": "break", "title": "Break something, on purpose",
                "why": "Guess what fails first, then see the truth."}
    interviewed = any(i["finished"] for i in project.store.interviews(project.id))
    if score >= 50 and not interviewed:
        return {"screen": "interview", "title": "Try a mock interview",
                "why": "You own half of your map. Now say it out loud."}
    if score < 100 and project.core:
        return {"screen": "practice", "title": "Prove what you know: 5 questions",
                "why": "Only correct answers colour your map."}
    return {"screen": "report", "title": "Read your report", "why": "The whole map is yours. See what to say about it."}


def summary(project: Project) -> dict[str, Any]:
    graph = project.graph
    kinds = Counter(n.kind for n in graph.nodes.values())
    sizes = journeys(project)
    languages = Counter(o["language"] for o in graph.others)
    return {
        "id": project.id, "name": graph.name, "kind": project.kind, "source": project.source,
        "counts": {"files": kinds["file"], "functions": kinds["function"], "classes": kinds["class"],
                   "endpoints": kinds["endpoint"], "packages": kinds["package"], "graphs": kinds["graph"]},
        "calls": graph.call_counts, "notices": graph.notices,
        "errors": [{k: e[k] for k in ("file", "line", "message")} for e in graph.errors],
        "secrets": [{**s, "test": is_test(s["file"])} for s in graph.secrets],
        "not_analysed": [{"language": name, "files": count} for name, count in languages.most_common()],
        "entries": [{**node_brief(project, n), **sizes[n.id]} for n in project.graph.entry_points() if n.id in sizes],
        "watch": best_journey(sizes),
        "ownership": project.ownership(), "next": next_step(project), "answered": len(project.answers()),
    }


def map_data(project: Project) -> dict[str, Any]:
    """Nodes and edges for the map. Grouping happens in the page."""
    state = project.states()
    ranked = project.bank(0).ranked
    core = set(project.core)
    parents = {e.dst: e.src for e in project.graph.edges if e.kind == "defines"}
    shown = {"folder", "file", "class", "function", "endpoint", "entry", "package", "graph", "graph_node"}
    nodes = []
    for node in project.graph.nodes.values():
        if node.kind not in shown:
            continue
        item = {**node_brief(project, node), "parent": parents.get(node.id), "state": state.get(node.id, "unknown")}
        if node.id in ranked:
            item["weight"] = ranked[node.id].score
            item["core"] = node.id in core
        if node.kind == "package":
            item["service"] = node.attrs["service"]
        nodes.append(item)
    known = {n["id"] for n in nodes}
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}
    for edge in project.graph.edges:
        if edge.kind == "defines" or edge.src not in known or edge.dst not in known or edge.attrs.get("symbol"):
            continue
        if edge.kind == "references" and edge.attrs.get("annotation"):
            continue
        key = (edge.src, edge.dst, edge.kind)
        if key not in edges or (edge.certain and not edges[key]["certain"]):
            edges[key] = {"from": edge.src, "to": edge.dst, "kind": edge.kind, "certain": edge.certain}
    return {"nodes": nodes, "edges": list(edges.values())}


def _link(project: Project, edge: Edge, other: str) -> dict[str, Any]:
    return {**node_brief(project, project.graph.nodes[other]), "link": edge.kind, "how": edge.how,
            "sure": edge.certain, "at_file": edge.file, "at_line": edge.line, "why": edge.attrs.get("why", "")}


def code(project: Project, file: str, start: int, end: int) -> dict[str, Any]:
    lines = project.sources.get(file, "").split("\n")
    start = max(1, start)
    return {"file": file, "start": start, "lines": lines[start - 1:min(len(lines), end)]}


def node_detail(project: Project, ident: str) -> dict[str, Any]:
    graph, node = project.graph, project.graph.nodes[ident]
    skip = {"defines"}
    uses = [_link(project, e, e.dst) for e in graph.out.get(ident, []) if e.kind not in skip]
    used_by = [_link(project, e, e.src) for e in graph.into.get(ident, []) if e.kind not in skip]
    inside = [node_brief(project, graph.nodes[e.dst]) for e in graph.out.get(ident, []) if e.kind == "defines"]
    ranked = project.bank(0).ranked.get(ident)
    questions = [q for q in project.bank(0).all.values() if ident in q.covers]
    detail = {
        **node_brief(project, node), "how": node.how, "end_line": node.end_line, "doc": node.attrs.get("doc", ""),
        "attrs": {k: node.attrs.get(k) for k in ("async", "decorators", "params", "service", "value", "env", "default",
                                                 "checkpointer", "complete", "unknown", "error") if k in node.attrs},
        "uses": uses[:60], "used_by": used_by[:60], "inside": inside[:80],
        "state": project.states().get(ident, "unknown"), "core": ident in project.core,
        "importance": {"entry_points": ranked.entry_points, "dependents": ranked.dependents} if ranked else None,
        "questions": sorted({q.kind for q in questions}),
        "breakable": [s for s in SCENARIOS if project.engine.supports(s, node)],
        "hidden": project.engine.hidden_callers(ident) if node.kind == "function" else "",
    }
    if node.file and node.kind != "folder":
        end = node.end_line if node.kind in {"function", "class", "file"} else node.line + 3
        detail["code"] = code(project, node.file, node.line, min(end, node.line + 400))
    return detail


def impact_view(project: Project, impact: Impact) -> dict[str, Any]:
    items = []
    for affected in impact.affected.values():
        node = project.graph.nodes[affected.id]
        items.append({**node_brief(project, node), **asdict(affected)})
    order = {"endpoint": 0, "entry": 1, "file": 2, "graph": 3}
    items.sort(key=lambda i: (i["test"], order.get(i["kind"], 4), i["level"] != "will", i["id"]))
    return {"scenario": impact.scenario, "target": node_brief(project, project.graph.nodes[impact.target]),
            "affected": items, "open": impact.open_reasons}


def concept_list(project: Project) -> list[dict[str, Any]]:
    return [{"id": pack.id, "title": pack.data["title"], "short": pack.data["short"], "places": len(places),
             "files": sorted({p.file for p in places}),
             "needs": [load_packs()[n].data["title"] for n in pack.needs]}
            for pack, places in concepts_in(project.graph)]


def concept_detail(project: Project, pack: Pack, places: list[Place]) -> dict[str, Any]:
    data = pack.data
    return {
        "id": pack.id, **{k: data[k] for k in ("title", "short", "basic", "example", "tradeoffs", "when_not", "deeper",
                                               "interview", "sources")},
        "places": [{**asdict(p), "code": code(project, p.file, p.line, p.end_line)} for p in places],
    }
