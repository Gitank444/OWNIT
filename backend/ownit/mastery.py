"""From answers to ownership. Only correct answers to computed questions can raise it."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from ownit.importance import Importance
from ownit.questions import Question, QuestionBank

State = Literal["unknown", "seen", "practised", "owned"]
REST = 3  # answers to other questions before a missed one counts again
ORDER: dict[State, int] = {"unknown": 0, "seen": 1, "practised": 2, "owned": 3}


@dataclass(frozen=True)
class Answer:
    """One saved answer. `hashes` holds the content hash of each covered function when it was given."""

    question: str
    kind: str
    correct: bool
    hashes: Mapping[str, str]


def node_hash(bank: QuestionBank, ident: str) -> str:
    node = bank.graph.nodes.get(ident)
    return str(node.attrs.get("hash", node.id)) if node else ""


def just_shown(answers: list[Answer], question: Question) -> bool:
    """Did the user see this answer a moment ago? After a miss the truth is on the screen, so repeating it is no proof.

    It is proof again after three answers to other questions.
    """
    others = 0
    for answer in reversed(answers):
        same = answer.kind == question.kind and bool(set(answer.hashes) & set(question.covers))
        if same and not answer.correct:
            return True
        others += bool(answer.hashes) and not same  # a repeat that did not count has no hashes
        if others == REST:
            return False
    return False


def states(bank: QuestionBank, answers: Iterable[Answer], seen: Mapping[str, str]) -> dict[str, State]:
    """State of every function that has any history. Answers about code that changed since do not count."""
    kinds: dict[str, set[str]] = {}
    latest: dict[str, bool] = {}
    result: dict[str, State] = {i: "seen" for i, h in seen.items() if h == node_hash(bank, i)}
    for answer in answers:
        for ident, digest in answer.hashes.items():
            if digest != node_hash(bank, ident):
                continue
            latest[ident] = answer.correct
            result.setdefault(ident, "seen")
            if answer.correct:
                kinds.setdefault(ident, set()).add(answer.kind)
    for ident, correct_kinds in kinds.items():
        owned = len(correct_kinds) >= 2 and latest[ident]
        result[ident] = "owned" if owned else "practised"
    return result


def ownership(core: list[str], ranked: Mapping[str, Importance], state: Mapping[str, State]) -> dict[str, Any]:
    """The score and the numbers behind it."""
    weights = {ident: ranked[ident].score for ident in core}
    total = sum(weights.values())
    owned = sum(w for ident, w in weights.items() if state.get(ident) == "owned")
    counts = {name: sum(state.get(i, "unknown") == name for i in core) for name in ORDER}
    return {
        "score": round(100 * owned / total) if total else 0,
        "owned_weight": round(owned, 1),
        "total_weight": round(total, 1),
        "counts": counts,
        "core": len(core),
    }


def pick(bank: QuestionBank, core: list[str], answers: list[Answer], seen: Mapping[str, str], size: int,
         only: str | None = None) -> list[Question]:
    """The next session: weakest core functions first, never the same kind twice in a row for one function."""
    state = states(bank, answers, seen)
    right: dict[str, set[str]] = {}
    last_kind: dict[str, str] = {}
    recent = [a.question for a in answers[-size:]]
    missed_last = {i: a.kind for a in answers for i in a.hashes if not a.correct}
    for answer in answers:
        for ident, digest in answer.hashes.items():
            if digest == node_hash(bank, ident):
                last_kind[ident] = answer.kind
                if answer.correct:
                    right.setdefault(ident, set()).add(answer.kind)
    by_node: dict[str, list[Question]] = {}
    for question in bank.all.values():
        for ident in question.covers:
            by_node.setdefault(ident, []).append(question)

    def usefulness(question: Question, ident: str) -> tuple[int, int, int, int, str]:
        return (
            question.kind in right.get(ident, set()),  # a new kind of question proves more
            question.kind == missed_last.get(ident),  # a missed question comes back in a different form
            question.id in recent,
            question.difficulty,
            question.id,
        )

    if only:
        return sorted(by_node.get(only, []), key=lambda q: usefulness(q, only))[:size]
    weakest = sorted(core, key=lambda i: (ORDER[state.get(i, "unknown")] == 3, i in {
        n for a in answers[-3:] for n in a.hashes  # let something else come first after a recent answer
    }, -ORDER[state.get(i, "unknown")] if state.get(i) == "practised" else 0, core.index(i)))
    chosen: list[Question] = []
    for wave in range(2):
        for ident in weakest:
            options = [q for q in by_node.get(ident, []) if q not in chosen]
            if options and len(chosen) < size:
                best = min(options, key=lambda q: usefulness(q, ident))
                if wave or best.id not in recent:
                    chosen.append(best)
    if len(chosen) < size:  # small projects: add package and other questions
        rest = [q for q in bank.all.values() if q not in chosen and q.id not in recent]
        chosen += sorted(rest, key=lambda q: (q.difficulty, q.id))[:size - len(chosen)]
    return chosen
