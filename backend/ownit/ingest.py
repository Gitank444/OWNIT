"""Get a repo's text safely. Nothing in the repo is ever imported, executed or installed."""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import time
import tokenize
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ownit.config import Limits
from ownit.secrets import mask_secrets
from ownit.stop import Stopped, checkpoint


class IngestError(Exception):
    """A problem the user can understand and act on."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class RepoRef:
    owner: str
    repo: str
    branch: str | None = None

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}.git"

    @property
    def name(self) -> str:
        return f"{self.owner}/{self.repo}"


@dataclass
class SourceFile:
    path: str
    text: str  # secrets already masked
    sha: str
    lines: int


@dataclass
class OtherFile:
    path: str
    language: str
    size: int


@dataclass
class Snapshot:
    """Everything later stages may know about the repo."""

    name: str
    files: list[SourceFile] = field(default_factory=list)
    others: list[OtherFile] = field(default_factory=list)
    declared: list[dict[str, Any]] = field(default_factory=list)  # packages from requirements/pyproject
    secrets: list[dict[str, Any]] = field(default_factory=list)  # file, line, kind (never the value)
    notices: list[str] = field(default_factory=list)
    commit: str | None = None


_URL = re.compile(
    r"https://github\.com/(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/(?P<repo>[A-Za-z0-9._-]{1,100}?)"
    r"(?:\.git)?(?:/tree/(?P<branch>[A-Za-z0-9._/-]{1,200}?))?/?"
)
BAD_URL = "Use a link like https://github.com/owner/repo (you can add /tree/branch)."


def parse_github_url(url: str) -> RepoRef:
    match = _URL.fullmatch(url.strip(" "))
    if not match:
        raise IngestError("bad_url", BAD_URL)
    owner, repo, branch = match.group("owner", "repo", "branch")
    if repo in {".", ".."} or repo.startswith("-"):
        raise IngestError("bad_url", BAD_URL)
    if branch and (branch.startswith(("-", "/", ".")) or ".." in branch or "//" in branch):
        raise IngestError("bad_url", BAD_URL)
    return RepoRef(owner, repo, branch)


# --- cloning -----------------------------------------------------------------------------------


def _force_remove(func: Callable[..., Any], path: str, _exc: BaseException) -> None:
    os.chmod(path, stat.S_IWRITE)  # git marks its object files read-only on Windows
    func(path)


def remove_tree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, onexc=_force_remove)


def _tree_size(path: Path) -> int:
    total = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                continue  # git moves temporary files while we look
    return total


def _stop(process: subprocess.Popen[bytes]) -> None:
    """Stop our own git process and the helpers it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
    else:
        process.kill()
    process.wait()


def git_clone_args(ref: RepoRef, target: Path) -> list[str]:
    args = [
        "git",
        "-c", "core.longpaths=true",
        "-c", "core.symlinks=false",
        "-c", "core.hooksPath=/dev/null",
        "-c", "credential.helper=",
        "-c", "filter.lfs.smudge=",
        "-c", "filter.lfs.process=",
        "-c", "filter.lfs.required=false",
        "-c", "protocol.allow=never",
        "-c", "protocol.https.allow=always",
        "clone", "--depth=1", "--single-branch", "--no-tags", "--no-recurse-submodules", "--template=",
    ]
    if ref.branch:
        args.append(f"--branch={ref.branch}")
    return [*args, "--", ref.url, str(target)]


def clone(ref: RepoRef, target: Path, limits: Limits) -> str | None:
    """Shallow clone into target. Returns the commit id."""
    remove_tree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
        "GIT_ASKPASS": "",
        "GIT_LFS_SKIP_SMUDGE": "1",
        "LC_ALL": "C",
    }
    log = target.parent / f"{target.name}.log"
    try:
        with log.open("wb") as output:
            process = subprocess.Popen(
                git_clone_args(ref, target), env=env, stdin=subprocess.DEVNULL, stdout=output, stderr=output
            )
            deadline = time.monotonic() + limits.clone_timeout_s
            while process.poll() is None:
                time.sleep(0.2)
                try:
                    checkpoint()
                except Stopped:
                    _stop(process)
                    raise
                if time.monotonic() > deadline:
                    _stop(process)
                    raise IngestError("timeout", "Downloading the repo took too long. Try a smaller repo.")
                if _tree_size(target) > limits.max_repo_bytes:
                    _stop(process)
                    megabytes = limits.max_repo_bytes // 1_000_000
                    raise IngestError("too_big", f"This repo is larger than the {megabytes} MB limit.")
        if process.returncode != 0:
            raise _clone_error(log.read_text(encoding="utf-8", errors="replace"), ref)
        found = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        )
        return found.stdout.strip() or None
    except FileNotFoundError as error:
        raise IngestError("no_git", "Git is not installed, so links cannot be opened. Open a folder.") from error
    except (IngestError, Stopped):
        remove_tree(target)
        raise
    finally:
        log.unlink(missing_ok=True)


def _clone_error(output: str, ref: RepoRef) -> IngestError:
    text = output.lower()
    if "remote branch" in text and "not found" in text:
        return IngestError("no_branch", f"The branch “{ref.branch}” does not exist in {ref.name}.")
    if "could not resolve host" in text or "failed to connect" in text or "unable to access" in text and (
        "timed out" in text or "connection" in text
    ):
        return IngestError("no_network", "Could not reach GitHub. Check your internet, or open a local folder.")
    if "not found" in text or "could not read username" in text or "authentication" in text or "403" in text:
        return IngestError(
            "not_found", f"{ref.name} was not found. It may be private or misspelled. Only public repos work."
        )
    return IngestError("clone_failed", "Git could not download this repo. Clone it yourself, then open the folder.")


# --- reading -----------------------------------------------------------------------------------

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".nox", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", ".ipynb_checkpoints", ".idea", ".vscode", "site-packages", ".next",
    ".cache", ".eggs", "htmlcov", "bower_components",
}
BUILD_DIRS = {"build", "dist", "target", "out"}  # skipped unless they are Python packages
KEY_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks"}
LANGUAGES = {
    ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".html": "HTML", ".css": "CSS", ".scss": "CSS", ".md": "Markdown", ".json": "JSON", ".yml": "YAML",
    ".yaml": "YAML", ".toml": "TOML", ".sql": "SQL", ".sh": "Shell", ".ipynb": "Notebook", ".java": "Java",
    ".go": "Go", ".rs": "Rust", ".c": "C", ".cpp": "C++", ".txt": "Text", ".ps1": "PowerShell",
}


def is_env_file(name: str) -> bool:
    lowered = name.lower()
    return lowered == ".env" or lowered.startswith(".env.") or lowered.endswith(".env")


def _language(name: str) -> str:
    if name.lower().startswith("dockerfile") or name.lower().startswith("docker-compose"):
        return "Docker"
    return LANGUAGES.get(Path(name).suffix.lower(), "Other")


def _decode(raw: bytes) -> str:
    """Decode the way Python itself would: BOM, coding comment, else UTF-8."""
    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    return raw.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")


def _walk(root: Path, limits: Limits, notices: list[str]) -> list[tuple[str, Path, int]]:
    """(relative path, full path, size) of regular files inside root. Links are never followed."""
    found: list[tuple[str, Path, int]] = []
    links = 0
    pending = [root]
    while pending:
        checkpoint()
        folder = pending.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda entry: entry.name)
        except OSError:
            notices.append(f"Could not open the folder {folder.relative_to(root).as_posix()}.")
            continue
        for entry in entries:
            if entry.is_symlink() or entry.is_junction():
                links += 1
                continue
            path = Path(entry.path)
            if entry.is_dir(follow_symlinks=False):
                name = entry.name
                if name in SKIP_DIRS or name.endswith(".egg-info") or (path / "pyvenv.cfg").exists():
                    continue
                if name in BUILD_DIRS and not (path / "__init__.py").exists():
                    continue
                pending.append(path)
            elif entry.is_file(follow_symlinks=False):
                if len(found) >= limits.max_files:
                    notices.append(f"This repo has more than {limits.max_files} files. The rest were not read.")
                    return found
                found.append((path.relative_to(root).as_posix(), path, entry.stat(follow_symlinks=False).st_size))
    if links:
        notices.append(f"{links} symbolic link(s) were not followed.")
    return found


def read_folder(root: Path, name: str, limits: Limits) -> Snapshot:
    if root.is_file():
        raise IngestError("not_folder", f"This is a file, not a folder. Open the folder it is in: {root.parent}")
    if not root.is_dir():
        raise IngestError("no_folder", "That folder does not exist. Copy the full path from File Explorer.")
    snapshot = Snapshot(name=name)
    entries = sorted(_walk(root, limits, snapshot.notices))
    if not entries:
        raise IngestError("empty", "This repo has no files to read.")
    python_seen = notebooks = words = left_out = 0
    for relative, path, size in entries:
        checkpoint()
        base = path.name
        if is_env_file(base) or path.suffix.lower() in KEY_SUFFIXES or base.startswith("id_rsa"):
            snapshot.others.append(OtherFile(relative, "Private settings (not opened)", size))
            continue
        if path.suffix.lower() != ".py":
            notebooks += path.suffix.lower() == ".ipynb"
            snapshot.others.append(OtherFile(relative, _language(base), size))
            if size <= limits.max_file_bytes and (
                re.fullmatch(r"requirements[\w.-]*\.txt", base) or base == "pyproject.toml"
            ):
                snapshot.declared += _declared_packages(relative, path)
            continue
        python_seen += 1
        if python_seen > limits.max_python_files:
            continue
        if size > limits.max_file_bytes:
            snapshot.notices.append(f"{relative} is too large to analyse and was skipped.")
            snapshot.others.append(OtherFile(relative, "Python (too large)", size))
            continue
        try:
            text = _decode(path.read_bytes())
        except (OSError, SyntaxError, UnicodeDecodeError, LookupError):
            snapshot.notices.append(f"{relative} could not be read as text and was skipped.")
            snapshot.others.append(OtherFile(relative, "Python (unreadable)", size))
            continue
        if limits.max_words is not None:
            here = len(re.findall(r"\w+|[^\w\s]", text))
            if words + here > limits.max_words:
                left_out += 1
                continue
            words += here
        sha = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
        masked, hits = mask_secrets(text)
        snapshot.secrets += [{"file": relative, "line": hit.line, "kind": hit.kind} for hit in hits]
        snapshot.files.append(SourceFile(relative, masked, sha, masked.count("\n") + 1))
    if python_seen > limits.max_python_files:
        snapshot.notices.append(
            f"Only the first {limits.max_python_files} of {python_seen} Python files were analysed."
        )
    if left_out:
        snapshot.notices.append(f"This project is large. {left_out} Python files were not analysed.")
    if not snapshot.files:
        if left_out:
            raise IngestError("too_large", "The Python files of this project are too large for this website.")
        if notebooks:
            raise IngestError(
                "notebooks_only",
                "This repo only has notebooks. OwnIt reads .py files. Export a notebook to .py and try again.",
            )
        raise IngestError("no_python", "No readable Python files were found. OwnIt v1 only understands Python.")
    return snapshot


def _declared_packages(relative: str, path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return []
    name = r"([A-Za-z0-9][A-Za-z0-9._-]*)"
    if path.suffix == ".txt":
        matches = [(number, re.match(name, line.strip())) for number, line in enumerate(lines, 1)]
    else:
        # Only the [project] dependencies list; good enough without executing any build backend.
        matches, inside = [], False
        for number, line in enumerate(lines, 1):
            if re.match(r"dependencies\s*=\s*\[", line):
                inside = True
                line = line.split("[", 1)[1]
            if inside:
                for item in re.finditer(r"""["']\s*([A-Za-z0-9][A-Za-z0-9._-]*)[^"']*["']""", line):
                    matches.append((number, item))
                if re.search(r"\]\s*$", line):
                    inside = False
    return [{"name": m.group(1).lower().replace("_", "-"), "file": relative, "line": n} for n, m in matches if m]


def load_github(url: str, work_dir: Path, limits: Limits) -> Snapshot:
    """Clone, read the text, then delete the clone."""
    ref = parse_github_url(url)
    target = work_dir / hashlib.sha256(f"{url}{time.time_ns()}".encode()).hexdigest()[:12]
    try:
        commit = clone(ref, target, limits)
        snapshot = read_folder(target, ref.name, limits)
        snapshot.commit = commit
        return snapshot
    finally:
        remove_tree(target)


def load_local(path_text: str, limits: Limits, name: str | None = None) -> Snapshot:
    path = Path(path_text.strip().strip('"'))
    if not path.is_absolute() or str(path).startswith("\\\\"):
        raise IngestError("no_folder", "Paste the full path of a folder on this computer, like C:\\code\\my-app.")
    return read_folder(path, name or path.name or str(path), limits)
