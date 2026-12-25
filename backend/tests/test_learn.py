import re
from pathlib import Path

import pytest

from ownit.analyzer import analyze
from ownit.cards import find_cards
from ownit.config import Limits
from ownit.ingest import load_local
from ownit.interview import plan
from ownit.learn import concepts_in, load_packs
from ownit.questions import QuestionBank
from tests.helpers import fixture_graph, folder, graph_of

WANTED = {"python_async", "http_rest", "fastapi", "pydantic", "dependency_injection", "sql", "llm_api", "embeddings",
          "vector_search", "rag", "langgraph"}


def cards(files: dict[str, str]) -> dict[str, object]:
    return {c.id.split(":")[0]: c for c in find_cards(graph_of(files))}


def test_every_pack_is_complete() -> None:
    packs = load_packs()
    assert set(packs) == WANTED
    for pack in packs.values():
        data = pack.data
        assert set(pack.needs) <= WANTED
        assert all(data[k] for k in ("title", "short", "basic", "example", "tradeoffs", "when_not", "deeper", "sources"))
        assert len(data["interview"]) >= 2
        assert all(q["question"] and len(q["strong"]) >= 2 and q["weak"] for q in data["interview"])
        assert all(s["url"].startswith("https://") for s in data["sources"])


def test_only_concepts_the_project_uses() -> None:
    found = {name: [p.id for p, _ in concepts_in(fixture_graph(name))] for name in ("demo_rag", "crud_app", "holdout")}
    assert set(found["demo_rag"]) == WANTED - {"sql"}
    assert set(found["crud_app"]) == {"python_async", "http_rest", "fastapi", "pydantic", "dependency_injection", "sql"}
    assert "langgraph" not in found["holdout"] and "rag" not in found["holdout"]
    assert concepts_in(graph_of({"a.py": "print('hello')\n"})) == []


@pytest.mark.parametrize("name", ["demo_rag", "crud_app"])
def test_concepts_come_after_what_they_need(name: str) -> None:
    order = [p.id for p, _ in concepts_in(fixture_graph(name))]
    for pack, places in concepts_in(fixture_graph(name)):
        assert all(order.index(n) < order.index(pack.id) for n in pack.needs if n in order)
        assert places and all(p.file and p.line > 0 and p.end_line >= p.line for p in places)


GRAPH = """
from langgraph.graph import StateGraph, START, END
def a(s): return s
def b(s): return s
def pick(s): return "b"
g = StateGraph(dict)
g.add_node("a", a)
g.add_node("b", b)
g.add_edge(START, "a")
{edges}
app = g.compile({compile})
"""


def test_graph_without_a_branch() -> None:
    line = 'g.add_edge("a", "b")\ng.add_edge("b", END)'
    assert "simple_graph" in cards({"g.py": GRAPH.format(edges=line, compile="")})
    branch = 'g.add_conditional_edges("a", pick, {"b": "b", "end": END})\ng.add_edge("b", END)'
    assert "simple_graph" not in cards({"g.py": GRAPH.format(edges=branch, compile="")})
    loop = 'g.add_edge("a", "b")\ng.add_edge("b", "a")'
    assert "simple_graph" not in cards({"g.py": GRAPH.format(edges=loop, compile="")})
    assert "simple_graph" not in cards({"g.py": GRAPH.format(edges=line, compile="checkpointer=make()")})


ASYNC = "import requests, time, asyncio\nfrom fastapi import FastAPI\napp = FastAPI()\n@app.get('/a')\n{kind} page(x: int):\n    {body}\n"


@pytest.mark.parametrize(
    ("kind", "body", "expected"),
    [
        ("async def", "return requests.get('http://x').text", True),
        ("async def", "time.sleep(1)", True),
        ("def", "return requests.get('http://x').text", False),
        ("async def", "await asyncio.sleep(1)", False),
        ("async def", "return await asyncio.to_thread(requests.get, 'http://x')", False),
    ],
)
def test_blocking_call_in_async(kind: str, body: str, expected: bool) -> None:
    assert ("blocking_async" in cards({"m.py": ASYNC.format(kind=kind, body=body)})) is expected


def test_blocking_call_behind_a_helper() -> None:
    card = cards({"m.py": ASYNC.format(kind="async def", body="return load()") + "def load():\n    time.sleep(2)\n"})
    assert [e["text"] for e in card["blocking_async"].evidence] == ["page calls load", "load calls time.sleep"]  # type: ignore[attr-defined]


CALL = "from openai import OpenAI\nclient = OpenAI()\ndef ask(q):\n    return client.chat.completions.create(model='m', messages=[q])\n"


def test_model_call_without_error_handling() -> None:
    found = cards({"m.py": CALL})
    assert "model_errors" in found and found["model_errors"].sure is False  # type: ignore[attr-defined]
    guarded = CALL + "def safe(q):\n    try:\n        return ask(q)\n    except Exception:\n        return ''\n"
    assert "model_errors" not in cards({"m.py": guarded})


def test_unused_dependency(tmp_path: Path) -> None:
    files = {"m.py": "import yaml\n", "requirements.txt": "pyyaml\nuvicorn\npandas>=2\n"}
    found = find_cards(analyze(load_local(str(folder(tmp_path / "a", files)), Limits())))
    assert [[e["text"] for e in c.evidence] for c in found] == [["pandas is listed here"]]
    assert find_cards(analyze(load_local(str(folder(tmp_path / "b", {**files, "broken.py": "def ("})), Limits()))) == []


def test_cards_of_the_demo() -> None:
    found = {c.id: c for c in find_cards(fixture_graph("demo_rag"))}
    assert set(found) == {"blocking_async", "secret", "unused"}
    assert "4f9a8b7c" not in str(found)
    assert find_cards(fixture_graph("crud_app")) == []  # blocking work at startup is fine


@pytest.mark.parametrize("name", ["demo_rag", "crud_app", "tricky", "holdout"])
def test_interview_plan(name: str) -> None:
    bank = QuestionBank(fixture_graph(name))
    turns = plan(bank)
    assert 4 <= len(turns) <= 8 and turns == plan(bank)
    assert [t["kind"] for t in turns][0] == "overview" and turns[-1]["kind"] == "improve"
    assert len({t["question"] for t in turns}) == len(turns)
    for turn in turns:
        assert turn["rubric"]
        for point in turn["rubric"]:
            assert point["source"] in {"code", "concept"}
            assert not re.search(r"\bNone\b|\['|\{'|<\w+ ", point["text"]), point


def test_demo_interview_knows_the_real_values() -> None:
    bank = QuestionBank(fixture_graph("demo_rag"))
    texts = [p["text"] for seed in range(6) for t in plan(bank, seed) for p in t["rubric"]]
    assert any("retrieve_node passes k=4" in t for t in texts)
    assert len(plan(bank)) == 8


def test_made_up_keys_in_tests_and_dev_packages_are_no_topic(tmp_path: Path) -> None:
    key = 'API_KEY = "sk-ant-api03-Zx81kQpL0vYtR3mNwB7cHd52JfGa9sUe"\n'
    files = {"m.py": "import yaml\n", "tests/test_m.py": key, "requirements.txt": "pyyaml\n",
             "requirements-dev.txt": "pandas\n"}
    graph = analyze(load_local(str(folder(tmp_path / "a", files)), Limits()))
    assert graph.secrets and find_cards(graph) == []
    files["m.py"] += key
    assert [c.id for c in find_cards(analyze(load_local(str(folder(tmp_path / "b", files)), Limits())))] == ["secret"]
