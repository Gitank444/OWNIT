from ownit.importance import core_nodes
from ownit.mastery import Answer, node_hash, ownership, pick, states
from ownit.questions import QuestionBank
from tests.helpers import fixture_graph

BANK = QuestionBank(fixture_graph("demo_rag"))
CORE = core_nodes(BANK.ranked, BANK.provable)
NODE = "app/rag/retriever.py::retrieve"


def answer(kind: str, correct: bool, node: str = NODE, digest: str | None = None) -> Answer:
    return Answer(f"{kind}:{node}", kind, correct, {node: digest or node_hash(BANK, node)})


def state(*answers: Answer, seen: dict[str, str] | None = None) -> str:
    return states(BANK, answers, seen or {}).get(NODE, "unknown")


def test_states() -> None:
    assert state() == "unknown"
    assert state(seen={NODE: node_hash(BANK, NODE)}) == "seen"
    assert state(answer("crash", False)) == "seen"
    assert state(answer("crash", True)) == "practised"
    assert state(answer("crash", True), answer("crash", True)) == "practised"  # same kind twice proves less
    assert state(answer("crash", True), answer("next", True)) == "owned"
    assert state(answer("crash", True), answer("next", True), answer("delete", False)) == "practised"
    assert state(answer("crash", True), answer("next", True), answer("delete", False), answer("delete", True)) == "owned"


def test_changed_code_starts_again() -> None:
    old = [answer("crash", True, digest="old"), answer("next", True, digest="old")]
    assert state(*old, seen={NODE: "old"}) == "unknown"


def test_looking_never_raises_the_score() -> None:
    seen = {i: node_hash(BANK, i) for i in BANK.graph.nodes}
    assert ownership(CORE, BANK.ranked, states(BANK, [], seen))["score"] == 0


def test_score_is_the_weighted_share() -> None:
    everything = [answer(k, True, n) for n in CORE for k in ("a", "b")]
    assert ownership(CORE, BANK.ranked, states(BANK, everything, {}))["score"] == 100
    one = ownership(CORE, BANK.ranked, states(BANK, [answer("a", True), answer("b", True)], {}))
    assert one["score"] == round(100 * BANK.ranked[NODE].score / one["total_weight"])


def test_a_student_who_answers_well_reaches_full_ownership() -> None:
    answers: list[Answer] = []
    for _ in range(40):
        for q in pick(BANK, CORE, answers, {}, 5):
            answers.append(Answer(q.id, q.kind, True, {i: node_hash(BANK, i) for i in q.covers}))
        if ownership(CORE, BANK.ranked, states(BANK, answers, {}))["score"] == 100:
            break
    assert ownership(CORE, BANK.ranked, states(BANK, answers, {}))["score"] == 100
    assert len(answers) <= 3 * len(CORE)  # no long grind


def test_missed_question_comes_back_in_another_form_later() -> None:
    first = pick(BANK, CORE, [], {}, 5)
    missed = first[0]
    answers = [Answer(q.id, q.kind, q is not missed, {i: node_hash(BANK, i) for i in q.covers}) for q in first]
    following = pick(BANK, CORE, answers, {}, 5)
    assert missed.id not in [q.id for q in following]
    again = [q for q in pick(BANK, CORE, answers, {}, 60) if missed.covers[0] in q.covers]
    assert again and again[0].kind != missed.kind


def test_practice_on_one_function() -> None:
    chosen = pick(BANK, CORE, [], {}, 5, only=NODE)
    assert len(chosen) >= 3 and all(NODE in q.covers for q in chosen)
    assert len({q.kind for q in chosen}) == len(chosen)
