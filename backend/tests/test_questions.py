"""Answer keys, checked against the hand-written truth and the raw text, not against the engine."""

import re
from collections import defaultdict

import pytest

from ownit.importance import core_nodes
from ownit.questions import KINDS, NONE, QuestionBank, grade
from tests.helpers import FIXTURES, TRUTH, fixture_graph, graph_of

NAMES = sorted(TRUTH)
ALL = [*NAMES, "holdout"]


def bank(name: str, seed: int = 0) -> QuestionBank:
    return QuestionBank(fixture_graph(name), seed)


def of(name: str, kind: str, seed: int = 0) -> list:  # type: ignore[type-arg]
    return [q for q in bank(name, seed).all.values() if q.kind == kind]


def truth_links(name: str) -> dict[str, set[str]]:
    """Who runs whom, from the hand-written facts only."""
    truth = TRUTH[name]
    links: dict[str, set[str]] = defaultdict(set)
    for table in (truth.CERTAIN_CALLS, truth.POSSIBLE_CALLS):
        for source, targets in table.items():
            links[source] |= targets
    for source, target in truth.DEPENDS:
        links[source].add(target)
    for endpoint, handler in truth.ENDPOINTS.items():
        links[endpoint].add(handler)
    if hasattr(truth, "GRAPH"):
        links[truth.GRAPH] = set(truth.LG_NODES.values()) | set(truth.LG_ROUTERS.values())
    return links


def reaches(links: dict[str, set[str]], start: str, goal: str) -> bool:
    seen, pending = {start}, [start]
    while pending:
        for target in links.get(pending.pop(), ()):
            if target not in seen:
                seen.add(target)
                pending.append(target)
    return goal in seen


@pytest.mark.parametrize("seed", [0, 1, 7])
@pytest.mark.parametrize("name", NAMES)
def test_keys_match_the_truth(name: str, seed: int) -> None:
    truth, links = TRUTH[name], truth_links(name)
    for q in bank(name, seed).all.values():
        offered = [o["id"] for o in q.options]
        right = set(q.answer)
        if q.kind == "locate":
            assert q.answer == [truth.ENDPOINTS[q.id.removeprefix("locate:")]]
        elif q.kind == "next":
            assert right == {o for o in offered if o in truth.CERTAIN_CALLS.get(q.target, set())}, q.id
            assert not truth.POSSIBLE_CALLS.get(q.target), q.id
        elif q.kind == "signature":
            assert right == {o for o in offered if q.target in truth.CERTAIN_CALLS.get(o, set())}, q.id
        elif q.kind == "crash":
            assert right == {o for o in offered if reaches(links, o, q.target)}, q.id
        elif q.kind == "value":
            caller, target, parameter = q.id.removeprefix("value:").rsplit(":", 1)[0], q.target, q.id.rsplit(":", 1)[1]
            assert q.answer == [truth.VALUES[(caller.removesuffix(":" + target), target, parameter)]]
        elif q.kind == "dependency":
            package = q.target.removeprefix("pkg:")
            pattern = re.compile(rf"^\s*(from|import) {package}\b", re.MULTILINE)
            texts = {o: (FIXTURES / name / o).read_text(encoding="utf-8") for o in offered}
            assert right == {o for o in offered if pattern.search(texts[o])}, q.id
        elif q.kind == "route":
            step = q.id.split("#")[1]
            assert right == {o for o in offered if (step, o.split("#")[1]) in truth.LG_NEXT}, q.id


@pytest.mark.parametrize("name", ALL)
def test_every_question_is_well_formed(name: str) -> None:
    graph = fixture_graph(name)
    for q in bank(name).all.values():
        offered = [o["id"] for o in q.options]
        labels = [(o["label"], o.get("detail")) for o in q.options]
        assert len(set(offered)) == len(offered) and len(set(labels)) == len(labels), q.id
        assert q.answer and set(q.answer) <= set(offered), q.id
        assert q.mode != "single" or len(q.answer) == 1
        if q.mode != "order":
            assert len(set(offered) - set(q.answer)) >= 2, q.id
        assert q.explanation and all(s["file"] in graph.nodes and s["line"] > 0 for s in q.explanation), q.id
        assert not any(graph.nodes[o].attrs.get("test") for o in offered if o in graph.nodes), q.id
        assert "__init__`" not in q.prompt
        assert "answer" not in q.public() and "explanation" not in q.public() and "notes" not in q.public()


def test_all_kinds_appear_in_the_demo() -> None:
    assert {q.kind for q in bank("demo_rag").all.values()} == set(KINDS)


@pytest.mark.parametrize("name", ALL)
def test_same_seed_same_questions(name: str) -> None:
    assert QuestionBank(fixture_graph(name), 3).all == QuestionBank(fixture_graph(name), 3).all


def test_another_seed_changes_the_options() -> None:
    assert bank("demo_rag", 1).all != bank("demo_rag", 2).all


def test_abstains_when_uncertain() -> None:
    kinds = {q.target.split("::")[-1]: set() for q in bank("tricky").all.values()}  # type: ignore[var-annotated]
    for q in bank("tricky").all.values():
        kinds[q.target.split("::")[-1]].add(q.kind)
    assert "crash" not in kinds.get("to_upper", set())  # reached through a registry
    assert "crash" not in kinds.get("Exporter.export_csv", set())  # reached through getattr
    assert "crash" not in kinds.get("risky", set())  # one caller has try/except
    assert "crash" not in kinds.get("double", set())  # passed as a value
    assert "next" not in kinds.get("Exporter.run", set())
    assert "next" not in kinds.get("call_later", set())


APP = "from fastapi import FastAPI\nfrom lib import f, other, third\napp = FastAPI()\n" + "".join(
    f"@app.get('/p{i}')\ndef page{i}(x: int):\n    return {body}\n"
    for i, body in enumerate(["f(x)", "other(x)", "third(x)", "x + 1", "x + 2"])
)
LIB = "def f(x):\n    return x * 2\ndef other(x):\n    return x * 3\ndef third(x):\n    return x * 4\n"


def crash_targets(extra: dict[str, str]) -> set[str]:
    graph = graph_of({"main.py": APP, "lib.py": LIB, **extra})
    return {q.target for q in QuestionBank(graph).all.values() if q.kind == "crash"}


def test_one_doubtful_line_removes_the_question() -> None:
    assert "lib.py::f" in crash_targets({})
    # The same project, plus one line that might call f in a way we cannot follow.
    assert "lib.py::f" not in crash_targets({"x.py": "def g(thing):\n    thing.f(1)\n"})
    assert "lib.py::f" not in crash_targets({"x.py": "from lib import f\nTABLE = {'a': f}\n"})
    assert "lib.py::f" not in crash_targets({"x.py": "def g(code):\n    exec(code)\n"})
    assert "lib.py::f" not in crash_targets({"broken.py": "from lib import f\ndef g(:\n    f(1)\n"})
    dynamic = "import lib\ndef g(n):\n    return getattr(lib, n)(1)\n"
    assert "lib.py::f" in crash_targets({"x.py": dynamic})  # no endpoint reaches g, so the answer is still sure
    reached = APP.replace("x + 1", "g(x)").replace("from lib", "from x import g\nfrom lib", 1)
    assert "lib.py::f" not in crash_targets({"x.py": dynamic, "main.py": reached})
    assert "lib.py::other" in crash_targets({"x.py": "def g(thing):\n    thing.f(1)\n"})  # unrelated names are fine


def test_grading() -> None:
    q = next(q for q in of("demo_rag", "crash") if len(q.answer) == 2)
    wrong = next(o["id"] for o in q.options if o["id"] not in q.answer)
    assert grade(q, q.answer[::-1])["correct"]
    partly = grade(q, [q.answer[0], wrong])
    assert not partly["correct"] and partly["right"] == [q.answer[0]] and partly["wrong"] == [wrong]
    assert partly["missed"] == [q.answer[1]]
    order = of("demo_rag", "trace")[0]
    assert grade(order, order.answer)["correct"] and not grade(order, order.answer[::-1])["correct"]
    late = next(q for q in of("demo_rag", "delete") if q.answer == [NONE])
    assert grade(late, [NONE])["correct"]


def test_core_functions_can_all_be_proven() -> None:
    for name in ALL:
        b = bank(name)
        core = core_nodes(b.ranked, b.provable)
        assert 5 <= len(core) <= 25
        assert all(len(b.provable[i]) >= 2 for i in core)
