"""The mock interview: about eight questions on this project, each with a rubric from facts and concept packs.

This module never grades free text. The user compares the answer with the rubric, or the mentor gives advice.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any

from ownit.analyzer.model import Graph, Node
from ownit.cards import find_cards
from ownit.flows import build_flow
from ownit.importance import is_trivial
from ownit.learn import Pack, concepts_in
from ownit.questions import QuestionBank

SIZE = 8


@dataclass
class Point:
    """One thing a strong answer contains."""

    text: str
    source: str  # "code": computed from the project. "concept": from a hand-written pack
    file: str = ""
    line: int = 0


@dataclass
class Turn:
    kind: str  # overview, flow, decision, failure, change, improve
    question: str
    rubric: list[Point]
    concept: str = ""
    weak: str = ""  # a typical weak answer, from the pack
    refs: list[dict[str, Any]] = field(default_factory=list)


def plan(bank: QuestionBank, seed: int = 0) -> list[dict[str, Any]]:
    graph = bank.graph
    rng = random.Random(f"{graph.name}|interview|{seed}")
    concepts = concepts_in(graph)
    turns = [_overview(graph, concepts), _flow(graph, rng), *_decisions(graph, concepts, rng), _failure(bank, rng),
             _change(bank, rng), _improve(graph)]
    return [asdict(t) for t in turns if t is not None and t.rubric][:SIZE]


def _entries(graph: Graph) -> list[Node]:
    return [e for e in graph.entry_points() if not e.attrs.get("test")]


def _names(items: list[str], limit: int = 3) -> str:
    shown = items[:limit]
    return ", ".join(shown) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def _overview(graph: Graph, concepts: list[tuple[Pack, Any]]) -> Turn | None:
    entries = _entries(graph)
    entries = [e for e in entries if e.kind == "endpoint"] or entries
    entries.sort(key=lambda e: -len(build_flow(graph, e.id).steps))  # the busiest ones say most about the project
    points = [Point("Says in one sentence what problem it solves, and for whom", "concept")]
    if entries:
        word = "endpoints" if entries[0].kind == "endpoint" else "start points"
        points.append(Point(f"Names the main {word}, such as {_names([e.name for e in entries])}", "code",
                            entries[0].file, entries[0].line))
    folders: dict[str, int] = {}
    for file in graph.of_kind("file"):
        if not file.attrs["test"] and "/" in file.id:
            folder = file.id.rsplit("/", 1)[0] + "/"
            folders[folder] = folders.get(folder, 0) + file.attrs.get("loc", 1)
    if len(folders) > 1:
        biggest = sorted(folders, key=lambda f: (-folders[f], f))
        points.append(Point(f"Names the main parts, such as {_names(biggest)}", "code"))
    if concepts:
        titles = [pack.data["title"] for pack, _ in concepts[::-1]]
        points.append(Point(f"Names the important techniques: {_names(titles)}", "code",
                            concepts[-1][1][0].file, concepts[-1][1][0].line))
    return Turn("overview", "Tell me about your project. What does it do, and what are its main parts?", points)


def _flow(graph: Graph, rng: random.Random) -> Turn | None:
    best = None
    for entry in _entries(graph):
        if entry.confidence != "certain":
            continue
        steps = [s for s in build_flow(graph, entry.id).steps
                 if s.kind == "function" and s.certain and not s.repeat and not is_trivial(graph, graph.nodes[s.node])]
        if best is None or len(steps) > len(best[1]):
            best = (entry, steps)
    if best is None or len(best[1]) < 2:
        return None
    entry, steps = best
    chosen = steps if len(steps) <= 5 else [steps[0], *sorted(rng.sample(steps[1:-1], 3), key=lambda s: s.index),
                                            steps[-1]]
    points = [Point(f"{s.name} {'may run' if s.branch else 'runs'}{'' if i == 0 else ', after ' + chosen[i - 1].name}",
                    "code", s.call_file, s.call_line) for i, s in enumerate(chosen)]
    what = f"one request to `{entry.name}`" if entry.kind == "endpoint" else f"one run of `{entry.name}`"
    return Turn("flow", f"Walk me through {what}, from start to end. Name the functions.", points)


def _facts_for(graph: Graph, concept: str, question: str) -> list[Point]:
    """The project's real values and places behind a concept question."""
    found = []
    if concept == "vector_search" and " k" in question or concept == "rag" and "chunk" in question:
        wanted = ("k", "top_k", "limit") if concept == "vector_search" else ("size", "chunk_size", "overlap",
                                                                          "chunk_overlap")
        for edge in graph.edges:
            for name, known in (edge.attrs.get("args") or {}).items():
                if edge.kind == "calls" and edge.certain and name in wanted and "value" in known and not (
                    graph.nodes[edge.src].attrs.get("test")
                ):
                    text = f"Knows the real value: {graph.nodes[edge.src].name} passes {name}={known['value']}"
                    found.append(Point(text, "code", edge.file, edge.line))
    if concept == "langgraph" and "loop" in question:
        for edge in graph.edges:
            if edge.kind == "calls" and graph.nodes[edge.src].kind == "graph_node":
                target = graph.nodes[edge.dst]
                found.append(Point(f"Points to {target.name}, which chooses the next step", "code", target.file,
                                   target.line))
    return found[:2]


def _decisions(graph: Graph, concepts: list[tuple[Pack, Any]], rng: random.Random) -> list[Turn]:
    """The most special techniques first: an interviewer asks about LangGraph before HTTP."""
    turns: list[Turn] = []
    order = concepts[::-1]
    for round_ in range(2):
        for pack, places in order:
            questions = list(pack.data["interview"])
            rng.shuffle(questions)
            if round_ >= len(questions) or len(turns) >= 3:
                continue
            item = questions[round_]
            facts = _facts_for(graph, pack.id, item["question"])
            general = [s for s in item["strong"] if not (facts and s.startswith("Knows the"))]
            points = [*facts, *(Point(s, "concept") for s in general)]
            refs = [{"text": p.text, "file": p.file, "line": p.line} for p in places[:2]]
            turns.append(Turn("decision", item["question"], points, pack.id, item["weak"], refs))
    return turns


def _failure(bank: QuestionBank, rng: random.Random) -> Turn | None:
    questions = [q for q in bank.all.values() if q.kind == "crash"][:8]
    if not questions:
        return None
    question = rng.choice(questions)
    node = bank.graph.nodes[question.target]
    impact = bank.impact.run("crash", node.id)
    broken = bank.impact.settled(impact, "endpoint") or set()
    names = sorted(bank.graph.nodes[i].name for i in broken)
    safe = sorted(e.name for e in bank.graph.of_kind("endpoint") if e.id not in broken)
    points = [Point(f"Can fail: {_names(names, 4)}", "code", node.file, node.line)]
    if safe:
        points.append(Point(f"Keeps working: {_names(safe, 4)}", "code"))
    step = impact.affected[min(broken)].chain[1] if len(impact.affected[min(broken)].chain) > 1 else None
    if step:
        points.append(Point(f"Explains the way there: {step['text']}", "code", step["file"], step["line"]))
    points.append(Point("Says what the user sees, and how the error should be handled", "concept"))
    return Turn("failure", f"`{node.name}` starts to raise an error every time. What stops working, and what does not?",
                points)


def _change(bank: QuestionBank, rng: random.Random) -> Turn | None:
    questions = [q for q in bank.all.values() if q.kind in {"signature", "dependency"} and len(q.answer) > 1][:8]
    if not questions:
        questions = [q for q in bank.all.values() if q.kind in {"signature", "dependency"}][:8]
    if not questions:
        return None
    question = rng.choice(questions)
    name = bank.graph.nodes[question.target].name
    if question.kind == "dependency":
        text = f"You must replace the package `{name}`. Where do you start, and what do you touch?"
    else:
        text = f"`{name}` needs a new required parameter. What else do you have to change?"
    points = [Point(e["text"].removesuffix(" here"), "code", e["file"], e["line"]) for e in question.explanation[:4]]
    points.append(Point("Says how to check that nothing was forgotten, for example with a test", "concept"))
    return Turn("change", text, points)


def _improve(graph: Graph) -> Turn:
    points = [Point(f"Sees this: {c.question}", "code", c.evidence[0]["file"], c.evidence[0]["line"])
              for c in find_cards(graph)[:3]]
    if not any(n.attrs["test"] for n in graph.of_kind("file")):
        points.append(Point("Says that there are no tests yet", "code"))
    points += [Point("Picks one thing to do first and says why that one", "concept"),
               Point("Is honest about a real weakness", "concept")]
    return Turn("improve", "What would you improve first in this project, and why?", points)


def readiness(interviews: list[dict[str, Any]]) -> dict[str, Any] | None:
    """How the last finished interview went. Separate from ownership, and advice only."""
    for interview in interviews:
        scores = [t["score"] for t in interview["turns"] if t.get("score") is not None]
        if interview["finished"] and scores:
            graded = any(t.get("graded_by") == "ai" for t in interview["turns"])
            return {"score": round(100 * sum(scores) / len(scores)), "answered": len(scores),
                    "by": "AI advice" if graded else "self-assessed", "when": interview["finished"]}
    return None


HIDDEN = ("rubric", "weak", "refs")


def visible(interview: dict[str, Any]) -> dict[str, Any]:
    """The rubric stays hidden until the question is answered."""
    turns = [{k: v for k, v in t.items() if "answer" in t or k not in HIDDEN} for t in interview["turns"]]
    return {**interview, "turns": turns}


def is_finished(turns: list[dict[str, Any]]) -> bool:
    return all(t.get("score") is not None for t in turns)


def check_turn(turn: dict[str, Any], met: list[bool]) -> None:
    """The user marks the points. After an AI grade this is a correction, and the AI grade is kept next to it."""
    turn["corrected"] = turn.get("graded_by") == "ai" or bool(turn.get("corrected"))
    turn["graded_by"] = "self"
    turn["checked"] = met
    turn["score"] = sum(met) / max(1, len(met))
