"""Stopping an analysis: by the user, and by the time limit."""

import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ownit import ingest, project
from ownit.api.app import create_app
from ownit.config import Limits, Settings
from ownit.ingest import RepoRef, clone
from ownit.stop import Stop, Stopped, checkpoint, watching
from tests.helpers import folder

BASE = "http://127.0.0.1:8321"


def make(data: Path, seconds: int = 120) -> TestClient:
    settings = Settings(data_dir=data, web_dir=data / "none", llm_provider="off", limits=Limits(analysis_timeout_s=seconds))
    return TestClient(create_app(settings), base_url=BASE)


def ended(client: TestClient, ident: str) -> dict[str, Any]:
    for _ in range(200):
        job: dict[str, Any] = client.get(f"/api/jobs/{ident}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("the job never ended")


@pytest.fixture
def endless(monkeypatch: pytest.MonkeyPatch) -> Iterator[threading.Event]:
    """An analysis that only ends when it is stopped."""
    begun = threading.Event()

    def forever(*_: Any) -> None:
        begun.set()
        while True:
            checkpoint()
            time.sleep(0.01)

    monkeypatch.setattr(project, "analyze", forever)
    yield begun


def test_cancel_ends_the_running_and_the_waiting_analysis(tmp_path: Path, endless: threading.Event) -> None:
    with make(tmp_path) as client:
        first = client.post("/api/projects", json={"kind": "demo"}).json()["id"]
        assert endless.wait(5)
        second = client.post("/api/projects", json={"kind": "demo"}).json()["id"]
        for ident in (second, first):  # the waiting one ends while the other still runs
            assert client.post(f"/api/jobs/{ident}/cancel").status_code == 202
            assert ended(client, ident)["error"]["code"] == "cancelled"
        assert client.get("/api/projects").json() == []


def test_after_a_cancel_the_next_analysis_works(
    tmp_path: Path, endless: threading.Event, monkeypatch: pytest.MonkeyPatch
) -> None:
    with make(tmp_path) as client:
        ident = client.post("/api/projects", json={"kind": "demo"}).json()["id"]
        assert endless.wait(5)
        client.post(f"/api/jobs/{ident}/cancel")
        ended(client, ident)
        monkeypatch.undo()
        assert ended(client, client.post("/api/projects", json={"kind": "demo"}).json()["id"])["state"] == "done"


def test_the_real_analysis_obeys_the_time_limit(tmp_path: Path) -> None:
    with make(tmp_path, seconds=0) as client:
        job = ended(client, client.post("/api/projects", json={"kind": "demo"}).json()["id"])
        assert job["error"]["code"] == "too_slow" and "smaller folder" in job["error"]["message"]
        assert client.get("/api/projects").json() == []


def test_cancel_of_an_unknown_job(tmp_path: Path) -> None:
    with make(tmp_path) as client:
        assert client.post("/api/jobs/nope/cancel").status_code == 404


def test_cancel_during_a_download_stops_git_and_cleans_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    stopped: list[int] = []
    real = ingest._stop
    monkeypatch.setattr(ingest, "git_clone_args", lambda *_: [sys.executable, "-c", "import time; time.sleep(60)"])
    monkeypatch.setattr(ingest, "_stop", lambda process: (real(process), stopped.append(process.pid)))
    stop = Stop()
    stop.cancel()
    with watching(stop), pytest.raises(Stopped):
        clone(RepoRef("a", "b"), tmp_path / "work" / "target", Limits())
    assert stopped and list((tmp_path / "work").iterdir()) == []


def test_checkpoints_do_nothing_outside_an_analysis() -> None:
    checkpoint()


def test_keys_in_test_files_are_marked(tmp_path: Path) -> None:
    line = 'API_KEY = "4f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c"\n'
    root = folder(tmp_path / "app", {"main.py": line, "tests/test_main.py": line})
    with make(tmp_path / "data") as client:
        job = ended(client, client.post("/api/projects", json={"kind": "folder", "source": str(root)}).json()["id"])
        secrets = client.get(f"/api/projects/{job['project']}").json()["secrets"]
    assert {s["file"]: s["test"] for s in secrets} == {"main.py": False, "tests/test_main.py": True}
