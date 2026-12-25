"""The documents point to real code."""

import re

from ownit.config import ROOT

DEFEND = (ROOT / "docs" / "DEFEND.md").read_text(encoding="utf-8")


def test_references_in_defend_exist() -> None:
    found = re.findall(r"`([\w/]+\.py): ([\w.]+)`", DEFEND)
    assert len(found) > 30
    for file, name in found:
        text = (ROOT / "backend" / "ownit" / file).read_text(encoding="utf-8")
        for part in name.split("."):
            assert re.search(rf"\b(def|class) {part}\b", text), (file, name)
    tests = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "backend" / "tests").glob("test_*.py"))
    for name in re.findall(r"`(test_\w+)`", DEFEND):
        assert f"def {name}(" in tests, name


def test_there_are_twenty_questions() -> None:
    assert re.findall(r"^\*\*(\d+)\.", DEFEND, re.M) == [str(n) for n in range(1, 21)]


def test_links_between_documents_work() -> None:
    for path in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        for link in re.findall(r"\]\((?!http)([^)#]+)\)", path.read_text(encoding="utf-8")):
            assert (path.parent / link).exists(), (path.name, link)
