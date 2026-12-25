"""Shared by the engine tests."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from types import ModuleType

from ownit.analyzer import Graph, analyze
from ownit.config import ROOT, Limits
from ownit.ingest import OtherFile, Snapshot, SourceFile, read_folder
from ownit.secrets import mask_secrets
from tests.truth import crud_app, demo_rag, tricky

FIXTURES = ROOT / "fixtures"
TRUTH: dict[str, ModuleType] = {"crud_app": crud_app, "demo_rag": demo_rag, "tricky": tricky}


@lru_cache
def fixture_graph(name: str) -> Graph:
    return analyze(read_folder(FIXTURES / name, name, Limits()))


def graph_of(files: dict[str, str]) -> Graph:
    """Analyse a small project given as text."""
    snapshot = Snapshot("test", others=[OtherFile("x.js", "JavaScript", 1)])
    for path, text in files.items():
        masked, _ = mask_secrets(text)
        snapshot.files.append(SourceFile(path, masked, str(hash(text)), text.count("\n") + 1))
    return analyze(snapshot)


def folder(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root
