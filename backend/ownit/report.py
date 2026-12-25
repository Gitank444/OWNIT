"""One page with everything: what you own, what is weak, what an interviewer may ask."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from ownit.cards import find_cards
from ownit.interview import plan, readiness

if TYPE_CHECKING:
    from ownit.project import Project


def build_report(project: Project) -> dict[str, Any]:
    graph, state, ranked = project.graph, project.states(), project.bank(0).ranked
    rows: list[dict[str, Any]] = [
        {"id": n.id, "name": n.name, "file": n.file, "line": n.line, "state": state.get(n.id, "unknown"),
         "weight": ranked[n.id].score} for n in (graph.nodes[i] for i in project.core)
    ]
    answers = project.answers()
    missed: dict[str, int] = {}
    for answer in answers:
        for ident in answer.hashes:
            if ident in graph.nodes:
                missed[ident] = 0 if answer.correct else missed.get(ident, 0) + 1
    weak = [r for r in rows if r["state"] != "owned"]
    weak.sort(key=lambda r: (-missed.get(r["id"], 0), -r["weight"]))
    return {
        "name": graph.name, "ownership": project.ownership(), "answers": len(answers),
        "correct": sum(a.correct for a in answers),
        "strong": [r for r in rows if r["state"] == "owned"],
        "practised": [r for r in rows if r["state"] == "practised"],
        "weak": [{**r, "missed": missed.get(r["id"], 0)} for r in weak[:8]],
        "cards": [asdict(c) for c in find_cards(graph)],
        "questions": [t["question"] for t in plan(project.bank(0))],
        "readiness": readiness(project.store.interviews(project.id)),
    }


def _plain(text: str) -> str:
    """Names from a repository are data. They must not become formatting in the report."""
    return "".join("\\" + c if c in "\\*_[]<>#|" else c for c in text.replace("\n", " "))


def to_markdown(report: dict[str, Any], next_step: dict[str, str]) -> str:
    own = report["ownership"]
    out = [f"# {_plain(report['name'])}: ownership report", "",
           f"**Ownership: {own['score']}%.** {own['counts']['owned']} of {own['core']} core functions owned, "
           f"{own['counts']['practised']} practised. {report['correct']} of {report['answers']} answers correct.", "",
           f"The score is the share of importance you own: {own['owned_weight']} of {own['total_weight']} points. "
           "A function is owned after correct answers to two different kinds of question.", ""]
    ready = report["readiness"]
    if ready:
        out += [f"Interview practice: {ready['score']}% ({ready['by']}, {ready['answered']} answers). "
                "This is advice and not part of the ownership score.", ""]

    def places(title: str, rows: list[dict[str, Any]], empty: str) -> None:
        out.extend([f"## {title}", ""])
        out.extend([f"- `{r['name']}` ({_plain(r['file'])}:{r['line']})" for r in rows] or [empty])
        out.append("")

    places("Strong", report["strong"], "Nothing yet. Answer two different kinds of question about a function.")
    places("Work on these first", report["weak"], "Nothing left. Well done.")
    if report["cards"]:
        out += ["## Do you need this?", ""]
        for card in report["cards"]:
            out += [f"### {_plain(card['question'])}{'' if card['sure'] else ' (worth checking)'}", "",
                    _plain(card["why"]), ""]
            out += [f"- {_plain(e['text'])} ({_plain(e['file'])}:{e['line']})" for e in card["evidence"]]
            out += ["", f"It is the right choice when: {_plain(card['right_when'])}", ""]
    out += ["## Likely interview questions", "", *(f"{i}. {q}" for i, q in enumerate(report["questions"], 1)), "",
            "## Next", "", f"{next_step['title']}. {next_step['why']}", ""]
    return "\n".join(out)
