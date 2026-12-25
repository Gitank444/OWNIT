"""Check every claim about the project against the code. An invalid claim is never shown."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from ownit.mentor.tools import Toolbox


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Claim(Strict):
    text: str
    about: Literal["repo", "general"]
    cites: list[str]


class Explanation(Strict):
    claims: list[Claim]


class Mark(Strict):
    point: int
    met: Literal["yes", "partly", "no"]
    quote: str


class Grade(Strict):
    marks: list[Mark]
    strong: str
    missing: str
    better: list[Claim]
    follow_up: str


PLACE = re.compile(r"^(.+):(\d+)$")
NAME = re.compile(r"`([^`\n]+)`")
INTENT = re.compile(r"\b(because (you|the author|they) wanted|the author (wanted|decided|chose)|"
                    r"was (chosen|designed) to|you (decided|chose|wanted))\b", re.IGNORECASE)


OURS = re.compile(r"\b(your|this|the) (project|repo|repository|code|app)\b", re.IGNORECASE)


class Checker:
    def __init__(self, box: Toolbox) -> None:
        self.box = box
        names = {n.name for n in box.graph.nodes.values()} | {n.id for n in box.graph.nodes.values()}
        self.names = names | {n.split(".")[-1] for n in names} | {n.rsplit("/", 1)[-1] for n in names}
        self.words = set(re.findall(r"\w+", " ".join(box.project.sources.values())))

    def place(self, cite: str) -> tuple[str, int, int] | None:
        """File and lines behind a citation, or None if it does not exist."""
        cite = cite.strip().strip("[]")
        if cite in self.box.book.facts:
            fact = self.box.book.facts[cite]
            return fact.file, fact.line, fact.end_line
        match = PLACE.match(cite)
        if not match or match.group(1) not in self.box.project.sources:
            return None
        line = int(match.group(2))
        lines = self.box.project.sources[match.group(1)].count("\n") + 1
        return (match.group(1), line, line) if 1 <= line <= lines else None

    def problem(self, claim: Claim) -> str:
        """Why this claim cannot be shown, or an empty string."""
        mentioned = [n.strip().removesuffix("()") for n in NAME.findall(claim.text)]
        ours = [n for n in mentioned if n in self.names]
        for name in mentioned:
            parts = re.findall(r"\w+", name)
            looks_like_code = re.fullmatch(r"[\w./:]+", name) and ("_" in name or "/" in name or "::" in name)
            if looks_like_code and name not in self.names and not set(parts) <= self.words:
                return f"`{name}` does not exist in this project"
        if claim.about == "general" and not ours and not OURS.search(claim.text):
            return ""
        if not claim.cites:
            return "it says something about the project without a citation"
        found = [self.place(c) for c in claim.cites]
        if None in found:
            return f"the citation {claim.cites[found.index(None)]} does not exist"
        if INTENT.search(claim.text) and "likely" not in claim.text.lower():
            return "it states an intention as a fact. Say “a likely reason is…”"
        seen = " ".join(self._text(place) for place in found if place)
        for name in ours:
            if re.split(r"[./:]+", name.removesuffix(".py"))[-1].lower() not in seen.lower():
                return f"no citation shows `{name}`"
        return ""

    def unknown_name(self, text: str, allowed: str) -> str:
        """For free feedback: a code name must already stand in the text it is about."""
        for name in NAME.findall(text):
            if name.strip().removesuffix("()") not in allowed:
                return f"`{name}` is not part of the points or the answer"
        return ""

    def _text(self, place: tuple[str, int, int]) -> str:
        """The cited lines, the name of the function around them, and the file name."""
        file, start, end = place
        lines = self.box.project.sources[file].split("\n")[max(0, start - 2):end + 1] if file in (
            self.box.project.sources) else []
        around = [n.name for n in self.box.graph.nodes.values()
                  if n.file == file and n.kind in {"function", "class"} and n.line <= start <= n.end_line]
        facts = [f.text for f in self.box.book.facts.values() if (f.file, f.line) == (file, start)]
        return " ".join([file, *around, *facts, *lines])

    def show(self, claim: Claim) -> dict[str, Any]:
        places = [p for p in (self.place(c) for c in claim.cites) if p]
        return {"text": claim.text, "about": claim.about,
                "places": [{"file": f, "line": line} for f, line, _ in dict.fromkeys(places)]}


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def check_marks(grade: Grade, points: int, answer: str) -> tuple[list[dict[str, Any]], list[str]]:
    """One mark for each point. Credit needs a quote that is really in the answer."""
    found: dict[int, Mark] = {m.point: m for m in grade.marks if 1 <= m.point <= points}
    marks, problems = [], []
    said = f" {_plain(answer)} "
    for number in range(1, points + 1):
        mark = found.get(number) or Mark(point=number, met="no", quote="")
        quote = _plain(mark.quote)
        if mark.met != "no" and (not quote or f" {quote} " not in said):
            problems.append(f"point {number}: the quote is not in the answer")
            mark = Mark(point=number, met="no", quote="")
        marks.append({"met": mark.met, "quote": mark.quote if mark.met != "no" else ""})
    return marks, problems
