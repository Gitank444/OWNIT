"""The public website: strangers share one server, so nobody may see, change or block more than their own things."""

import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ownit import project
from ownit.api.app import create_app
from ownit.api.visitors import COOKIE, MAX_BODY
from ownit.config import PUBLIC_LIMITS, Limits, Settings, load_settings
from ownit.ingest import Snapshot, read_folder
from ownit.secrets import mask_secrets
from ownit.store import Store
from tests.helpers import folder, graph_of

HOST = "ownit.example.com"
REPO = {"main.py": "def run():\n    return help_me()\n\n\ndef help_me():\n    return 1\n\n\nif __name__ == '__main__':\n    run()\n"}
Visit = Callable[[], TestClient]


def site(tmp_path: Path, limits: Limits = PUBLIC_LIMITS) -> Visit:
    web = folder(tmp_path / "web", {"index.html": '<!doctype html><html lang="en"><body></body></html>'})
    app = create_app(Settings(data_dir=tmp_path / "data", web_dir=web, public=True, public_hosts=(HOST,), limits=limits,
                              llm_provider="claude"))
    return lambda: TestClient(app, base_url=f"https://{HOST}")


@pytest.fixture
def visit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Visit]:
    def fake(url: str, _work: Path, limits: Limits) -> Snapshot:
        return read_folder(folder(tmp_path / "repo", REPO), url.split("github.com/")[1], limits)

    monkeypatch.setattr(project, "load_github", fake)
    yield site(tmp_path)


def finish(client: TestClient, started: dict) -> dict:  # type: ignore[type-arg]
    for _ in range(200):
        job = client.get(f"/api/jobs/{started['id']}").json()
        if job["state"] != "running":
            return job  # type: ignore[no-any-return]
        time.sleep(0.05)
    raise AssertionError("the job never finished")


def add(client: TestClient, kind: str = "demo", source: str = "") -> str:
    started = client.post("/api/projects", json={"kind": kind, "source": source})
    assert started.status_code == 202, started.text
    job = finish(client, started.json())
    assert job["state"] == "done", job
    return str(job["project"])


# --- who sees what -----------------------------------------------------------------------------


def test_visitors_never_see_each_others_projects(visit: Visit) -> None:
    ann, bob = visit(), visit()
    ann.get("/"), bob.get("/")
    mine, theirs = add(ann), add(bob)
    assert mine != theirs
    assert [p["id"] for p in ann.get("/api/projects").json()] == [mine]
    node = {"node": "app/rag/store.py::VectorStore.add"}
    path = f"/api/projects/{mine}"
    for method, end, body in [
        ("GET", "", None), ("GET", "/map", None), ("GET", "/node?id=app/main.py", None), ("GET", "/break", None),
        ("GET", "/code?file=app/config.py", None), ("GET", "/flow?entry=x", None), ("GET", "/practice", None),
        ("GET", "/learn", None), ("GET", "/learn/rag", None), ("GET", "/report", None), ("GET", "/report.md", None),
        ("GET", "/interviews", None), ("GET", "/mentor", None), ("POST", "/seen", node), ("POST", "/refresh", None),
        ("POST", "/answer", {"question": "q", "answer": ["a"]}), ("POST", "/interviews", {"mode": "self"}),
        ("POST", "/break", {"target": "x", "scenario": "crash", "prediction": ["none"]}),
        ("POST", "/interviews/1/answer", {"turn": 0, "answer": "x"}), ("POST", "/interviews/1/check", {"turn": 0, "met": []}),
        ("POST", "/mentor/consent", {"given": True}), ("POST", "/mentor/explain", node), ("DELETE", "", None),
    ]:
        assert bob.request(method, path + end, json=body).status_code == 404, (method, end)
    assert ann.get(path).status_code == 200


def test_the_list_above_has_every_project_route(visit: Visit) -> None:
    source = Path(__file__).read_text(encoding="utf-8")
    routes = [(m, r.path) for r in visit().app.routes if "{ident}" in getattr(r, "path", "")  # type: ignore[attr-defined]
              and r.path.startswith("/api/projects") for m in r.methods]
    assert len(routes) > 20
    for method, path in routes:
        end = path.removeprefix("/api/projects/{ident}").replace("{number}", "1").replace("{concept}", "rag")
        assert f'("{method}", "{end}' in source, (method, path)


def test_visitors_never_see_each_others_jobs(visit: Visit) -> None:
    ann, bob = visit(), visit()
    ann.get("/"), bob.get("/")
    job = ann.post("/api/projects", json={"kind": "demo"}).json()
    assert bob.get(f"/api/jobs/{job['id']}").status_code == 404
    assert bob.post(f"/api/jobs/{job['id']}/cancel").status_code == 404
    assert finish(ann, job)["state"] == "done"


def test_the_cookie_is_safe_and_the_database_does_not_hold_it(visit: Visit, tmp_path: Path) -> None:
    ann = visit()
    header = ann.get("/").headers["set-cookie"].lower()
    assert all(part in header for part in ("httponly", "secure", "samesite=lax", "path=/")) and "domain" not in header
    add(ann)
    key = ann.cookies[COOKIE]
    assert "set-cookie" not in ann.get("/api/projects").headers
    assert key.encode() not in b"".join(p.read_bytes() for p in (tmp_path / "data").glob("ownit.db*"))


@pytest.mark.parametrize("bad", ["", "x", "a" * 42, "a" * 5000, "../" * 15])
def test_a_made_up_short_cookie_is_replaced(visit: Visit, bad: str) -> None:
    answer = visit().get("/api/projects", headers={"Cookie": f"{COOKIE}={bad}"})
    assert COOKIE in answer.headers["set-cookie"]


# --- what is closed ----------------------------------------------------------------------------


@pytest.mark.parametrize("source", ["C:\\Windows", "/etc", "/app/backend", "\\\\server\\share", "."])
def test_folders_on_the_server_stay_closed(visit: Visit, source: str) -> None:
    ann = visit()
    assert ann.post("/api/projects", json={"kind": "folder", "source": source}).status_code == 403
    assert ann.post("/api/projects", json={"kind": "github", "source": source}).status_code == 400
    assert ann.get("/api/projects").json() == []


@pytest.mark.parametrize("link", [
    "http://github.com/a/b", "https://github.com.evil.com/a/b", "https://evil.com/a/b", "file:///etc/passwd",
    "https://github.com@evil.com/a/b", "https://user:pw@github.com/a/b", "https://github.com:22/a/b", "ssh://github.com/a/b",
    "https://github.com/a/b/tree/--upload-pack=x", "https://github.com/a/..", "https://169.254.169.254/latest", "ext::sh -c id",
])
def test_only_plain_github_links(visit: Visit, link: str) -> None:
    assert visit().post("/api/projects", json={"kind": "github", "source": link}).status_code == 400


def test_things_for_everybody_at_once_are_gone(visit: Visit) -> None:
    ann = visit()
    for path in ["/api/traces", "/api/settings", "/api/export.jsonl", "/docs", "/openapi.json"]:
        assert ann.get(path).status_code == 404, path
    assert ann.post("/api/settings", json={"given": True}).status_code in {404, 405}


def test_ai_help_is_off_even_with_a_key(visit: Visit, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    ann = visit()
    assert ann.get(f"/api/projects/{add(ann)}/mentor").json()["on"] is False


def test_other_websites_and_other_names_are_refused(visit: Visit) -> None:
    ann = visit()
    assert ann.get("/api/projects", headers={"Host": "127.0.0.1"}).status_code == 403
    assert ann.get("/", headers={"Host": "evil.com"}).status_code == 403
    assert ann.get("/api/projects", headers={"Origin": "https://evil.com"}).status_code == 403
    assert ann.get("/api/projects", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert ann.post("/api/projects", json={"kind": "demo"}, headers={"Origin": f"https://{HOST}"}).status_code == 202
    assert ann.get("/api/health", headers={"Host": "10.1.2.3:10000"}).status_code == 200


@pytest.mark.parametrize("path", ["/../data/ownit.db", "/%2e%2e/data/ownit.db", "/..%2fdata%2fownit.db", "/ownit.db"])
def test_the_database_cannot_be_downloaded(visit: Visit, path: str) -> None:
    assert visit().get(path).status_code == 404


def test_headers_and_the_mark_for_the_page(visit: Visit) -> None:
    page = visit().get("/")
    assert "<html data-public lang" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert "max-age" in page.headers["strict-transport-security"]
    assert visit().get("/api/projects").headers["cache-control"] == "no-store"


# --- how much ----------------------------------------------------------------------------------


def test_a_visitor_keeps_a_few_projects(tmp_path: Path, visit: Visit) -> None:
    ann = site(tmp_path / "small", replace(PUBLIC_LIMITS, projects_per_visitor=2))()
    first = add(ann, "github", "https://github.com/a/one")
    add(ann, "github", "https://github.com/a/two")
    more = {"kind": "github", "source": "https://github.com/a/three"}
    refused = ann.post("/api/projects", json=more)
    assert refused.status_code == 429 and "Remove one first" in refused.json()["error"]["message"]
    assert add(ann, "github", "https://github.com/a/one/") == first  # the same one again is fine
    ann.delete(f"/api/projects/{first}")
    add(ann, "github", more["source"])


def test_one_at_a_time_and_a_short_queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(_url: str, _work: Path, limits: Limits) -> Snapshot:
        time.sleep(1.5)
        return read_folder(folder(tmp_path / "repo", REPO), "slow", limits)

    monkeypatch.setattr(project, "load_github", slow)
    visit = site(tmp_path, replace(PUBLIC_LIMITS, waiting=1))
    people = [visit() for _ in range(4)]
    for person in people:
        person.get("/")
    body = {"kind": "github", "source": "https://github.com/a/b"}
    first = people[0].post("/api/projects", json=body)
    assert people[0].post("/api/projects", json=body).status_code == 429
    second = people[1].post("/api/projects", json=body)
    assert people[2].post("/api/projects", json=body).status_code == 429
    time.sleep(0.5)
    assert "Waiting" in people[1].get(f"/api/jobs/{second.json()['id']}").json()["step"]
    assert finish(people[0], first.json())["state"] == finish(people[1], second.json())["state"] == "done"


def test_only_so_much_code_is_read(tmp_path: Path) -> None:
    root = folder(tmp_path, {f"m{n}.py": "x = 1\n" * 100 for n in range(5)})
    snapshot = read_folder(root, "big", replace(PUBLIC_LIMITS, max_words=700))
    assert [f.path for f in snapshot.files] == ["m0.py", "m1.py"]
    assert snapshot.notices == ["This project is large. 3 Python files were not analysed."]


def test_large_projects_leave_the_memory(tmp_path: Path) -> None:
    limits = replace(PUBLIC_LIMITS, cached_parts=10)
    library = project.Library(Settings(data_dir=tmp_path, limits=limits), Store(tmp_path))
    root = folder(tmp_path / "repo", REPO)
    first = library.add("folder", str(root), owner="ann")
    library.add("folder", str(root), owner="bob")
    again = library.get(first.id)
    assert len(library._cache) == 1 and again is not None and again is not first and again.owner == "ann"


def test_old_projects_go(tmp_path: Path) -> None:
    store = Store(tmp_path)
    for n in range(4):
        store.save_project(f"p{n}", "demo", "demo", graph_of(REPO), {}, "someone")
        time.sleep(0.01)
    store._write("UPDATE projects SET updated = 1 WHERE id = ?", ("p3",))
    assert store.outdated(most=2, days=30) == ["p0", "p3"]


def test_too_much_is_refused(visit: Visit) -> None:
    ann = visit()
    ann.get("/")
    assert ann.post("/api/projects", content=b"x" * (MAX_BODY + 1)).status_code == 413
    assert ann.post("/api/projects", content=iter([b"x"] * 3)).status_code == 411
    codes = {ann.post("/api/projects/x/seen", json={"node": "x"}).status_code for _ in range(130)}
    assert codes == {404, 429}
    assert visit().get("/api/projects").status_code == 200


# --- settings ----------------------------------------------------------------------------------


def test_settings_of_the_website(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("OWNIT_PORT", "OWNIT_HOSTS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PORT", "10000")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "OwnIt-1.onrender.com")
    home = load_settings()
    assert (home.host, home.port, home.public) == ("127.0.0.1", 8321, False)
    monkeypatch.setenv("OWNIT_PUBLIC", "1")
    monkeypatch.setenv("OWNIT_LLM", "claude")
    public = load_settings()
    assert (public.host, public.port, public.public_hosts) == ("0.0.0.0", 10000, ("ownit-1.onrender.com",))
    assert public.llm_provider == "off" and public.limits.max_python_files < home.limits.max_python_files


def test_a_database_from_before_still_opens(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store._write("ALTER TABLE projects DROP COLUMN owner", ())
    Store(tmp_path).save_project("p", "demo", "demo", graph_of(REPO), {})
    assert [p["id"] for p in Store(tmp_path).projects()] == ["p"]


# --- hostile code ------------------------------------------------------------------------------

LONG = 100_000


@pytest.mark.parametrize("line", [
    "a" * LONG, "a." * LONG, "sk-" * LONG, "eyJ-" * LONG, "token:" + " " * LONG, "token: a" + " " * LONG, "pwd" + "\n" * LONG,
    "a+" * LONG, "a://" * LONG, "password=" * LONG,
], ids=range(10))
def test_long_lines_do_not_block_the_server(line: str) -> None:
    started = time.perf_counter()
    mask_secrets(line)
    assert time.perf_counter() - started < 3


@pytest.mark.parametrize("text", [
    "x=" + "(" * 5000 + "1" + ")" * 5000, "x=" + "+".join(["1"] * 60_000), "x=a" + ".b" * 60_000, "x=" + "-" * 90_000 + "1",
    "def f(x):\n if x: pass\n" + " elif x: g()\n" * 9000, "def " + "make_" * 40_000 + "x():\n pass\n",
    "try:\n pass\nexcept a" + " " * LONG + ", b:\n pass\n",
], ids=range(7))
def test_strange_code_does_not_stop_the_rest(text: str) -> None:
    started = time.perf_counter()
    graph = graph_of({"bad.py": text, **REPO})
    assert "main.py::run" in graph.nodes
    assert time.perf_counter() - started < 5
