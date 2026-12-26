import os
import subprocess
from pathlib import Path

import pytest

from ownit.config import Limits, Settings
from ownit.ingest import (
    IngestError,
    clone,
    git_clone_args,
    load_local,
    parse_github_url,
    read_folder,
    remove_tree,
)
from ownit.project import Library
from ownit.report import build_report
from ownit.secrets import mask_secrets
from ownit.store import Store
from tests.helpers import folder

LIMITS = Limits()


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/tiangolo/fastapi", ("tiangolo", "fastapi", None)),
        ("https://github.com/a/b.git", ("a", "b", None)),
        ("https://github.com/a/b/", ("a", "b", None)),
        ("https://github.com/a/b.c/tree/feature/x-1", ("a", "b.c", "feature/x-1")),
        ("  https://github.com/a/b ", ("a", "b", None)),
    ],
)
def test_good_urls(url: str, expected: tuple[str, str, str | None]) -> None:
    ref = parse_github_url(url)
    assert (ref.owner, ref.repo, ref.branch) == expected


@pytest.mark.parametrize(
    "url",
    [
        "", "a/b", "http://github.com/a/b", "https://gitlab.com/a/b", "https://github.com/a",
        "https://github.com.evil.com/a/b", "https://user:pw@github.com/a/b", "https://github.com@evil.com/a/b",
        "git@github.com:a/b.git", "file:///C:/Windows", "ext::sh -c calc", "--upload-pack=calc",
        "https://github.com/--upload-pack=calc/b", "https://github.com/a/-b", "https://github.com/a/..",
        "https://github.com/a/b/tree/--upload-pack=calc", "https://github.com/a/b/tree/x/../../y",
        "https://github.com/a/b; calc", "https://github.com/a/b\n--config=x", "https://github.com/a/b\n",
        "https://github.com/a/b?x=1", "https://github.com/a/b/blob/main/x.py", "https://github.com/a/b/tree/$(calc)",
    ],
)
def test_bad_urls(url: str) -> None:
    with pytest.raises(IngestError) as caught:
        parse_github_url(url)
    assert caught.value.code == "bad_url"


def test_clone_arguments_cannot_become_options(tmp_path: Path) -> None:
    args = git_clone_args(parse_github_url("https://github.com/a/b/tree/dev"), tmp_path)
    assert args[-3:] == ["--", "https://github.com/a/b.git", str(tmp_path)]
    assert "--branch=dev" in args
    assert "--no-recurse-submodules" in args


def test_clone_failure_is_explained(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # An unroutable proxy stands in for "no internet".
    monkeypatch.setenv("https_proxy", "http://127.0.0.1:9")
    with pytest.raises(IngestError) as caught:
        clone(parse_github_url("https://github.com/a/b"), tmp_path / "x", LIMITS)
    assert caught.value.code == "no_network"
    assert not (tmp_path / "x").exists()


def make(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_skips_and_masks(tmp_path: Path) -> None:
    root = make(tmp_path / "my repo", {
        "app.py": 'API_KEY = "abcd1234efgh5678"\r\nx = 1\r\n',
        "node_modules/x.py": "", ".git/hook.py": "", "env9/pyvenv.cfg": "", "env9/lib.py": "",
        "build/out.py": "", "tools/build/__init__.py": "",
        ".env": "SECRET=do-not-read-me", "web/index.ts": "let a = 1",
    })
    snapshot = read_folder(root, "x", LIMITS)
    assert [f.path for f in snapshot.files] == ["app.py", "tools/build/__init__.py"]
    assert "abcd1234" not in repr(snapshot)
    assert "do-not-read-me" not in repr(snapshot)
    assert snapshot.secrets == [{"file": "app.py", "line": 1, "kind": "password or key"}]
    assert "\r" not in snapshot.files[0].text
    assert {o.path: o.language for o in snapshot.others}["web/index.ts"] == "TypeScript"


@pytest.mark.parametrize(
    ("files", "code"),
    [({}, "empty"), ({"a.js": ""}, "no_python"), ({"a.ipynb": "{}"}, "notebooks_only")],
)
def test_nothing_to_analyse(tmp_path: Path, files: dict[str, str], code: str) -> None:
    with pytest.raises(IngestError) as caught:
        read_folder(make(tmp_path, files), "x", LIMITS)
    assert caught.value.code == code


def test_limits_are_reported(tmp_path: Path) -> None:
    make(tmp_path, {f"f{i}.py": "x = 1" for i in range(6)} | {"big.py": "#" * 500})
    few = read_folder(tmp_path, "x", Limits(max_python_files=3, max_file_bytes=100))
    assert len(few.files) == 2 and any("first 3" in n for n in few.notices)
    assert any("big.py" in n for n in few.notices)
    assert any("more than 4 files" in n for n in read_folder(tmp_path, "x", Limits(max_files=4)).notices)


def test_links_out_of_the_repo_are_not_followed(tmp_path: Path) -> None:
    outside = make(tmp_path / "outside", {"private.py": "SECRET_PLAN = 1"})
    root = make(tmp_path / "repo", {"a.py": "x = 1"})
    if os.name == "nt":  # junctions need no admin rights
        subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "link"), str(outside)], check=True, capture_output=True)
    else:
        (root / "link").symlink_to(outside, target_is_directory=True)
    snapshot = read_folder(root, "x", LIMITS)
    assert [f.path for f in snapshot.files] == ["a.py"]
    assert any("not followed" in n for n in snapshot.notices)


def test_bad_bytes_do_not_stop_the_rest(tmp_path: Path) -> None:
    make(tmp_path, {"good.py": "x = 1"})
    (tmp_path / "bad.py").write_bytes(b"x = '\xff\xfe\x00'")
    snapshot = read_folder(tmp_path, "x", LIMITS)
    assert [f.path for f in snapshot.files] == ["good.py"]


@pytest.mark.parametrize("path", ["relative/path", "\\\\server\\share", "C:\\does\\not\\exist-42", ""])
def test_bad_folders(path: str) -> None:
    with pytest.raises(IngestError) as caught:
        load_local(path, LIMITS)
    assert caught.value.code == "no_folder"


def test_read_only_files_can_be_removed(tmp_path: Path) -> None:
    root = make(tmp_path / "r", {".git/objects/aa": "x"})
    os.chmod(root / ".git/objects/aa", 0o444)
    remove_tree(root)
    assert not root.exists()


@pytest.mark.parametrize(
    "code",
    [
        'key = "sk-proj-abcdefghij1234567890"',
        'OPENAI_API_KEY: str = "zz99yy88xx77"',
        'client = Client(api_key="zz99yy88xx77")',
        'x = os.getenv("DB_PASSWORD", "zz99yy88xx77")',
        'os.environ["HF_TOKEN"] = "zz99yy88xx77"',
        'cfg = {"password": "zz99yy88xx77"}',
        'url = "postgres://bob:zz99yy88xx77@db/x"',
        "# old key ghp_abcdefghijklmnopqrstuvwxyz123456",
        'k = """-----BEGIN RSA PRIVATE KEY-----\nMIIzz99yy88xx77\n-----END RSA PRIVATE KEY-----"""',
    ],
)
def test_secrets_are_masked_in_place(code: str) -> None:
    masked, hits = mask_secrets(code)
    assert hits and len(masked) == len(code) and masked.count("\n") == code.count("\n")
    for part in ("zz99yy88xx77", "abcdefghij1234567890", "ghp_abc"):
        assert part not in masked


@pytest.mark.parametrize(
    "code",
    ['api_key = "your-api-key-here"', 'KEY_NAME = "OPENAI_API_KEY"', 'token_url="/auth/token"', "token = get_token()",
     'api_key = os.getenv("OPENAI_API_KEY")', 'password: str = Field(min_length=8)',
     '{"K": self.api_key, "Content-Type": "application/json"}', "f(token, 'something')"],
)
def test_normal_code_is_not_masked(code: str) -> None:
    assert mask_secrets(code) == (code, [])


def test_reading_a_project_never_runs_it(tmp_path: Path) -> None:
    """Every file leaves a mark if it is ever executed or imported. We use every part of OwnIt, then look."""
    mark = tmp_path / "it-ran.txt"
    boom = f"open({str(mark)!r}, 'a').write(__name__)\n"
    app = boom + ("import helper\nfrom fastapi import FastAPI\napp = FastAPI()\n\n@app.get('/a')\ndef page(x: int):\n"
                  "    return helper.load(x)\n")
    files = {"main.py": app, "helper.py": boom + "def load(x):\n    return x\n", "setup.py": boom, "conftest.py": boom,
             "__init__.py": boom, "sitecustomize.py": boom, "pkg/__init__.py": boom, "pkg/__main__.py": boom,
             "requirements.txt": "-e .\n", "pyproject.toml": "[build-system]\nrequires = []\nbuild-backend = 'main'\n"}
    project = Library(Settings(data_dir=tmp_path / "data"), Store(tmp_path / "data")).add(
        "folder", str(folder(tmp_path / "repo", files)))
    bank = project.bank(0)
    assert bank.all and project.flow("GET /a").steps and build_report(project)["questions"]
    for question in bank.all.values():
        project.answer(question, question.answer, "practice")
    assert "helper.py::load" in project.graph.nodes and not mark.exists()


def test_a_path_to_a_file_asks_for_its_folder(tmp_path: Path) -> None:
    file = tmp_path / "main.py"
    file.write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(IngestError) as caught:
        load_local(str(file), LIMITS)
    assert caught.value.code == "not_folder"
    assert "file, not a folder" in caught.value.message and str(tmp_path) in caught.value.message
