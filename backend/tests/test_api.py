import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ownit.api.app import create_app
from ownit.api.views import best_journey
from ownit.config import Settings
from tests.helpers import folder

BASE = "http://127.0.0.1:8321"


def make_client(data: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=data, web_dir=data / "none", llm_provider="off")), base_url=BASE)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with make_client(tmp_path / "data") as found:
        yield found


def add(client: TestClient, kind: str, source: str = "") -> dict:  # type: ignore[type-arg]
    started = client.post("/api/projects", json={"kind": kind, "source": source})
    assert started.status_code == 202, started.text
    for _ in range(200):
        job = client.get(f"/api/jobs/{started.json()['id']}").json()
        if job["state"] != "running":
            return job  # type: ignore[no-any-return]
        time.sleep(0.05)
    raise AssertionError("the job never finished")


@pytest.fixture
def demo(client: TestClient) -> str:
    job = add(client, "demo")
    assert job["state"] == "done", job
    return f"/api/projects/{job['project']}"


def right_answer(client: TestClient, question: dict, seed: int) -> list[str]:  # type: ignore[type-arg]
    project = client.app.state.library.get(client.get("/api/projects").json()[0]["id"])  # type: ignore[attr-defined]
    return list(project.bank(seed).all[question["id"]].answer)


def test_summary_and_map(client: TestClient, demo: str) -> None:
    data = client.get(demo).json()
    assert data["counts"]["endpoints"] == 6 and data["ownership"]["score"] == 0
    assert data["next"]["screen"] == "flow"
    assert data["secrets"] == [{"file": "app/config.py", "line": 17, "kind": "API key", "test": False}]
    graph = client.get(f"{demo}/map").json()
    ids = {n["id"] for n in graph["nodes"]}
    assert all(e["from"] in ids and e["to"] in ids for e in graph["edges"])


def test_secrets_never_leave_the_server(client: TestClient, demo: str, tmp_path: Path) -> None:
    secret = "4f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c"
    urls = ["", "/map", "/code?file=app/config.py", "/node?id=app/config.py", "/node?id=app/config.py::LLM_API_KEY",
            "/practice?size=20", "/flow?entry=POST /ask"]
    for url in urls:
        response = client.get(demo + url)
        assert response.status_code == 200, url
        assert secret not in response.text
    project = client.app.state.library.get(demo.split("/")[-1])  # type: ignore[attr-defined]
    assert secret not in json.dumps(project.graph.to_dict()) + json.dumps(project.sources)
    for file in (tmp_path / "data").rglob("*"):
        assert not file.is_file() or secret.encode() not in file.read_bytes()


def test_questions_do_not_leak_answers(client: TestClient, demo: str) -> None:
    for question in client.get(f"{demo}/practice?size=20").json()["questions"]:
        assert not {"answer", "explanation", "notes"} & set(question)


def test_ownership_rises_only_by_correct_answers_and_survives_a_restart(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        demo = f"/api/projects/{add(client, 'demo')['project']}"
        for node in client.get(f"{demo}/map").json()["nodes"]:
            client.get(f"{demo}/node", params={"id": node["id"]})
            client.post(f"{demo}/seen", json={"node": node["id"]})
        client.get(f"{demo}/flow", params={"entry": "POST /ask"})
        looked = client.get(demo).json()["ownership"]
        assert looked["score"] == 0 and looked["counts"]["practised"] == 0 and looked["counts"]["seen"] > 0

        session = client.get(f"{demo}/practice?size=5").json()
        for question in session["questions"]:
            wrong = [question["options"][0]["id"]]
            if wrong != right_answer(client, question, session["seed"]):
                client.post(f"{demo}/answer", json={"question": question["id"], "seed": session["seed"], "answer": wrong})
        assert client.get(demo).json()["ownership"]["score"] == 0

        for _ in range(12):
            session = client.get(f"{demo}/practice?size=5").json()
            for question in session["questions"]:
                answer = right_answer(client, question, session["seed"])
                result = client.post(f"{demo}/answer", json={"question": question["id"], "seed": session["seed"],
                                                             "answer": answer}).json()
                assert result["correct"], question
        score = client.get(demo).json()["ownership"]["score"]
        assert score > 50
    with make_client(tmp_path) as again:
        assert again.get(demo).json()["ownership"]["score"] == score


def test_break_it(client: TestClient, demo: str) -> None:
    listed = client.get(f"{demo}/break").json()
    assert {o["id"] for o in listed["options"]} >= {"POST /ask", "GET /search"}
    body = {"target": "app/rag/retriever.py::retrieve", "scenario": "crash", "prediction": ["POST /ask"]}
    result = client.post(f"{demo}/break", json=body).json()
    assert not result["correct"] and result["missed"] == ["GET /search"] and result["counts"]
    result = client.post(f"{demo}/break", json={**body, "prediction": ["GET /search", "POST /ask"]}).json()
    assert result["correct"] and result["repeat"] and result["changes"][0]["after"] == "seen"  # just copied
    chain = next(a for a in result["impact"]["affected"] if a["id"] == "GET /search")["chain"]
    assert [c["file"] for c in chain] == ["app/rag/retriever.py", "app/routers/ask.py", "app/routers/ask.py"]


def test_an_uncertain_break_does_not_count(client: TestClient, demo: str) -> None:
    body = {"target": "app/feedback.py::save_feedback", "scenario": "crash", "prediction": ["POST /feedback"]}
    result = client.post(f"{demo}/break", json=body).json()
    assert result["correct"] and not result["counts"] and result["changes"] == []


def test_changed_code_resets_only_that_code(tmp_path: Path) -> None:
    files = {
        "main.py": "from fastapi import FastAPI\nfrom lib import one, two\napp = FastAPI()\n"
                   "@app.get('/a')\ndef page_one(x: int):\n    return one(x)\n@app.get('/b')\ndef page_two(x: int):\n    return two(x)\n"
                   "@app.get('/c')\ndef page_three(x: int):\n    return x\n@app.get('/d')\ndef page_four(x: int):\n    return x\n",
        "lib.py": "def one(x):\n    return x + 1\n\ndef two(x):\n    return x + 2\n",
    }
    root = folder(tmp_path / "my repo", files)
    with make_client(tmp_path / "data") as client:
        url = f"/api/projects/{add(client, 'folder', str(root))['project']}"
        for name, page in (("one", "/a"), ("two", "/b")):
            for scenario in ("crash", "signature"):
                body = {"target": f"lib.py::{name}", "scenario": scenario, "prediction": [f"GET {page}"]}
                assert client.post(f"{url}/break", json=body).json()["correct"]

        def state(name: str) -> str:
            return client.get(f"{url}/node", params={"id": f"lib.py::{name}"}).json()["state"]  # type: ignore[no-any-return]

        assert state("one") == state("two") == "owned"
        folder(root, {"lib.py": files["lib.py"].replace("x + 1", "x + 100")})
        assert add(client, "folder", str(root))["state"] == "done"
        assert (state("one"), state("two")) == ("unknown", "owned")


@pytest.mark.parametrize(
    ("kind", "source", "code"),
    [("github", "https://evil.com/a/b", "bad_url"), ("github", "https://github.com/a/b --x", "bad_url")],
)
def test_bad_links_fail_at_once(client: TestClient, kind: str, source: str, code: str) -> None:
    response = client.post("/api/projects", json={"kind": kind, "source": source})
    assert response.status_code == 400 and response.json()["error"]["code"] == code


def test_bad_folder_is_explained(client: TestClient) -> None:
    job = add(client, "folder", "C:\\nothing\\here")
    assert job["state"] == "failed" and job["error"]["code"] == "no_folder"


@pytest.mark.parametrize("file", ["../../ownit.db", "C:\\Windows\\win.ini", "app/../../x", ".env"])
def test_code_view_cannot_leave_the_project(client: TestClient, demo: str, file: str) -> None:
    assert client.get(f"{demo}/code", params={"file": file}).status_code == 404


@pytest.mark.parametrize(
    "headers",
    [{"host": "evil.com"}, {"host": "evil.com:8321"}, {"origin": "https://evil.com"}, {"origin": "null"},
     {"origin": "http://localhost:3000"}, {"sec-fetch-site": "cross-site"}],
)
def test_other_websites_are_refused(client: TestClient, headers: dict[str, str]) -> None:
    assert client.get("/api/projects", headers=headers).status_code == 403
    assert client.post("/api/projects", headers=headers, json={"kind": "demo"}).status_code == 403


def test_own_page_is_allowed(client: TestClient) -> None:
    assert client.get("/api/health", headers={"origin": BASE, "sec-fetch-site": "same-origin"}).status_code == 200


def test_unknown_things_give_clear_errors(client: TestClient, demo: str) -> None:
    assert client.get("/api/projects/nope").json()["error"]["message"].startswith("This project")
    assert client.get(f"{demo}/node?id=nope").status_code == 404
    assert client.get(f"{demo}/flow?entry=nope").status_code == 404
    assert client.post(f"{demo}/answer", json={"question": "x", "answer": ["a"]}).status_code == 404
    assert client.post(f"{demo}/break", json={"target": "app/config.py", "scenario": "crash",
                                              "prediction": ["x"]}).status_code == 400


def test_delete_project(client: TestClient, demo: str) -> None:
    assert client.delete(demo).status_code == 200
    assert client.get(demo).status_code == 404 and client.get("/api/projects").json() == []


def test_learn_and_report(client: TestClient, demo: str) -> None:
    concepts = client.get(f"{demo}/learn").json()
    assert "langgraph" in [c["id"] for c in concepts]
    for concept in concepts:
        page = client.get(f"{demo}/learn/{concept['id']}").json()
        assert concept["files"] == sorted({p["file"] for p in page["places"]})
        assert page["interview"] and all(p["code"]["lines"] for p in page["places"])
    assert client.get(f"{demo}/learn/sql").status_code == 404
    report = client.get(f"{demo}/report").json()
    assert report["ownership"]["score"] == 0 and len(report["questions"]) == 8 and report["readiness"] is None
    text = client.get(f"{demo}/report.md").text
    assert text.startswith("# Campus Q&A (demo): ownership report") and "retrieve" in text
    assert client.get(demo).json()["ownership"]["score"] == 0  # reading proves nothing


def test_an_answer_you_just_saw_is_no_proof(client: TestClient, demo: str) -> None:
    def predict(target: str, *said: str) -> dict:  # type: ignore[type-arg]
        body = {"target": target, "scenario": "crash", "prediction": list(said)}
        return client.post(f"{demo}/break", json=body).json()  # type: ignore[no-any-return]

    def state() -> str:
        return str(client.get(f"{demo}/node", params={"id": target}).json()["state"])

    target, truth = "app/rag/retriever.py::retrieve", ["POST /ask", "GET /search"]
    assert not predict(target, "POST /ask")["correct"]
    for _ in range(5):  # repeating it does not help, however often
        result = predict(target, *truth)
        assert result["correct"] and result["repeat"] and state() == "seen"
    project = client.app.state.library.get(demo.rsplit("/", 1)[1])  # type: ignore[attr-defined]
    same = next(q for q in project.bank(0).all.values() if q.kind == "crash" and target in q.covers)
    assert client.post(f"{demo}/answer", json={"question": same.id, "answer": same.answer}).json()["repeat"]
    for name in ("VectorStore.add", "VectorStore.search", "cosine"):
        predict(f"app/rag/store.py::{name}", "none")
    assert not predict(target, *truth)["repeat"] and state() == "practised"


def test_the_first_request_to_watch_is_instructive(client: TestClient, demo: str) -> None:
    data = client.get(demo).json()
    by_id = {e["id"]: e for e in data["entries"]}
    assert data["watch"] == "POST /ask"
    assert by_id["POST /ask"]["stops"] > by_id["GET /health"]["stops"]
    flow = client.get(f"{demo}/flow", params={"entry": "POST /ask"}).json()
    assert by_id["POST /ask"]["steps"] == len(flow["steps"])
    assert best_journey({"long": {"steps": 160, "stops": 20}, "good": {"steps": 24, "stops": 9}}) == "good"
    assert best_journey({}) is None
