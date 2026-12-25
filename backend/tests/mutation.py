"""Mutation check: really break our fixture projects and compare with what the engine predicted.

    cd backend
    ..\\.venv\\Scripts\\python -m tests.mutation            (prints the numbers)
    ..\\.venv\\Scripts\\python -m tests.mutation --write     (also updates docs/ENGINE_ACCURACY.md)
"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ownit.analyzer import Graph
from ownit.analyzer.model import Node
from ownit.config import ROOT
from ownit.impact import SCENARIOS, Impact, ImpactEngine, Scenario
from tests.helpers import FIXTURES, fixture_graph

PROBE = Path(__file__).with_name("mutation_probe.py")
WORKERS = 4  # starting Python with langgraph is the slow part, so few workers with long batches win


def mutate(source: str, node_id: str, scenario: Scenario) -> str:
    """Apply one change to the text of a file."""
    path = node_id.split("::")[1].split(".")
    current: Any = ast.parse(source)
    for part in path:
        name, _, number = part.partition("#")
        matches = [n for n in ast.walk(current) if n is not current and isinstance(
            n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and n.name == name]
        current = matches[int(number or 1) - 1]
    lines = source.split("\n")
    start = min([current.lineno, *(d.lineno for d in current.decorator_list)]) - 1
    indent = " " * current.col_offset
    one_line = current.body[0].lineno == current.lineno and scenario != "delete"  # def f(self): ...
    if one_line:
        lines[start:current.end_lineno] = textwrap.indent(ast.unparse(current), indent).split("\n")
        return mutate("\n".join(lines), node_id, scenario)
    if scenario == "crash":
        first = current.body[0]
        top = min([first.lineno, *(d.lineno for d in getattr(first, "decorator_list", []))])
        lines.insert(top - 1, " " * first.col_offset + 'raise RuntimeError("mutation")')
        return "\n".join(lines)
    if scenario == "delete":
        lines[start:current.end_lineno] = [indent + "pass"]
        return "\n".join(lines)
    current.args.kwonlyargs.append(ast.arg("brand_new_argument"))
    current.args.kw_defaults.append(None)
    lines[start:current.end_lineno] = textwrap.indent(ast.unparse(current), indent).split("\n")
    return "\n".join(lines)


MADE_BY_APPS = ["*.db", "*.jsonl"]  # files the fixture apps write while running
Change = tuple[str, str | None, Scenario | None]  # fixture, node id, scenario (None = unchanged)


def observe(changes: list[Change]) -> list[dict[str, Any]]:
    """Apply each change to its own copy of the fixture and run them in one subprocess."""
    probes = json.loads((FIXTURES / "probes.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        specs = []
        for number, (name, node_id, scenario) in enumerate(changes):
            graph = fixture_graph(name)
            work = Path(temp).resolve() / name  # shared by the batch: the probe swaps one file and restores it
            if not work.exists():
                shutil.copytree(FIXTURES / name, work, ignore=shutil.ignore_patterns("__pycache__", *MADE_BY_APPS))
            change = None
            if node_id and scenario:
                file = node_id.split("::")[0]
                change = [file, mutate((work / file).read_text(encoding="utf-8"), node_id, scenario)]
            spec = Path(temp) / f"{number}.json"
            spec.write_text(json.dumps({
                **probes[name], "root": str(work), "change": change, "made": MADE_BY_APPS, "files": [n.id for n in graph.of_kind("file")],
                "entries": [n.id for n in graph.of_kind("entry") if n.id.startswith("main:")],
            }), encoding="utf-8")
            specs.append(str(spec))
        done = subprocess.run([sys.executable, "-B", str(PROBE), *specs], cwd=temp, capture_output=True,
                              text=True, encoding="utf-8", timeout=300, check=False)
        results = [dict(json.loads(line.removeprefix("RESULT")))
                   for line in done.stdout.splitlines() if line.startswith("RESULT")]
        if len(results) != len(changes):
            raise RuntimeError(f"{changes[len(results)]}: the probe crashed\n{done.stderr[-2000:]}")
        return results


@dataclass
class Tally:
    will: int = 0  # predicted "will break"
    will_right: int = 0
    may: int = 0
    may_right: int = 0
    real: int = 0  # really failed
    real_will: int = 0
    real_any: int = 0


@dataclass
class Report:
    mutations: int = 0
    seconds: float = 0
    tallies: dict[tuple[str, str], Tally] = field(default_factory=lambda: defaultdict(Tally))
    false_will: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)
    silent: list[str] = field(default_factory=list)  # missed, and the engine did not warn that callers may be hidden
    downgraded: list[str] = field(default_factory=list)  # really failed, engine only said "may"
    passed_through: int = 0
    changed: int = 0  # still answers 2xx but with a different body
    changed_seen: int = 0  # ... and the engine said "may" or "will"


def compare(report: Report, graph: Graph, impact: Impact, base: dict[str, Any], real: dict[str, Any]) -> None:
    failed: dict[str, list[bool]] = defaultdict(list)
    differs: set[str] = set()
    for (name, status, body), (_, old_status, old_body) in zip(real["endpoints"], base["endpoints"], strict=True):
        failed[name].append(status != old_status)
        if status == old_status and body != old_body and name != "POST /api/users":  # that one returns a random token
            differs.add(name)
    outcomes: list[tuple[str, str, bool, bool]] = [
        ("endpoint", name, any(marks), all(marks)) for name, marks in failed.items()
    ]
    outcomes += [("file", name, not ok, not ok) for name, ok in real["files"].items() if base["files"][name]]
    outcomes += [("script", name, not ok, not ok) for name, ok in real["entries"].items()]
    for ident, starts in real["started"].items():
        node = graph.nodes.get(ident)
        if node and node.kind == "function" and ident != impact.target and not (
            node.attrs["generator"] or node.attrs["redefined"]  # Python reports both definitions under one name
        ):
            broken = real["unwound"].get(ident, 0)
            if any(p["name"] == "call_next" for p in node.attrs["params"]) and ident not in impact.affected:
                report.passed_through += broken > 0  # HTTP middleware: the request's own error passes through it
                continue
            outcomes.append(("function", ident, broken > 0, broken >= starts))
    label = f"{graph.name}: {impact.scenario} {impact.target}"
    for kind, ident, some, always in outcomes:
        tally = report.tallies[(impact.scenario, kind)]
        guess = impact.affected.get(ident)
        level = guess.level if guess else None
        tally.real += some
        if level == "will":
            tally.will += 1
            tally.will_right += always
            if not always:
                report.false_will.append(f"{label} -> {ident}")
        elif level == "may":
            tally.may += 1
            tally.may_right += some
        if some:
            tally.real_will += level == "will"
            tally.real_any += level is not None
            if level is None:
                report.missed.append(f"{label} -> {ident}")
                if not impact.open_reasons:
                    report.silent.append(f"{label} -> {ident}")
            elif level == "may":
                why = guess.why_may if guess else ""
                report.downgraded.append(f"{label} -> {ident} ({why})")
        if kind == "endpoint" and ident in differs:
            report.changed += 1
            report.changed_seen += level is not None


def targets(graph: Graph, engine: ImpactEngine) -> list[tuple[Node, Scenario]]:
    return [(node, scenario) for node in graph.of_kind("function", "class") for scenario in SCENARIOS
            if engine.supports(scenario, node)]


def check(names: list[str], isolated: bool = False) -> tuple[Report, dict[Change, dict[str, Any]]]:
    """Returns the report, and what was really observed for each change."""
    report, began = Report(), time.monotonic()
    impacts: list[tuple[str, Impact]] = []
    changes: list[Change] = [(name, None, None) for name in names]
    for name in names:
        graph = fixture_graph(name)
        engine = ImpactEngine(graph)
        for node, scenario in targets(graph, engine):
            impacts.append((name, engine.run(scenario, node.id)))
            changes.append((name, node.id, scenario))
    size = 1 if isolated else 36
    batches = [changes[i:i + size] for i in range(0, len(changes), size)]
    with ThreadPoolExecutor(WORKERS) as pool:
        results = [result for batch in pool.map(observe, batches) for result in batch]
    bases = dict(zip(names, results, strict=False))
    for (name, impact), real in zip(impacts, results[len(names):], strict=True):
        compare(report, fixture_graph(name), impact, bases[name], real)
        report.mutations += 1
    report.seconds = time.monotonic() - began
    return report, dict(zip(changes, results, strict=True))


def percent(part: int, whole: int) -> str:
    return "-" if not whole else f"{100 * part / whole:.1f}% ({part}/{whole})"


def table(report: Report) -> str:
    rows = ["| Change | What | Right when it says “will break” | Real failures it called “will” | "
            "Right when it says “will” or “may” | Real failures it called “will” or “may” |",
            "|---|---|---|---|---|---|"]
    total = Tally()
    for (scenario, kind), t in sorted(report.tallies.items()):
        rows.append(f"| {scenario} | {kind} | {percent(t.will_right, t.will)} | {percent(t.real_will, t.real)} | "
                    f"{percent(t.will_right + t.may_right, t.will + t.may)} | {percent(t.real_any, t.real)} |")
        for key in vars(total):
            setattr(total, key, getattr(total, key) + getattr(t, key))
    rows.append(f"| **all** | **all** | **{percent(total.will_right, total.will)}** | "
                f"**{percent(total.real_will, total.real)}** | "
                f"**{percent(total.will_right + total.may_right, total.will + total.may)}** | "
                f"**{percent(total.real_any, total.real)}** |")
    return "\n".join(rows)


def main() -> None:
    names = [a for a in sys.argv[1:] if (FIXTURES / a).is_dir()] or sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())
    report, results = check(names, "--isolated" in sys.argv)
    if "--raw" in sys.argv:  # every observation, for comparing the two modes
        Path(sys.argv[sys.argv.index("--raw") + 1]).write_text(json.dumps(list(results.values()), indent=1), encoding="utf-8")
    text = table(report)
    print(text)
    print(names)
    print(f"{report.mutations} mutations in {report.seconds:.0f}s with {WORKERS} workers")
    print(f"changed answers without an error: {report.changed}, flagged: {report.changed_seen}")
    for title, items in (("FALSE WILL", report.false_will), ("MISSED", report.missed), ("SILENT", report.silent),
                         ("ONLY MAY", report.downgraded)):
        print(f"\n{title} ({len(items)})")
        print("\n".join(items))
    if "--write" in sys.argv:
        path = ROOT / "docs" / "ENGINE_ACCURACY.md"
        before = path.read_text(encoding="utf-8")
        start, end = "<!-- numbers:start -->", "<!-- numbers:end -->"
        numbers = (f"{start}\n{text}\n\n{report.mutations} changes were applied and run.\n\n"
                   f"- False “will break”: **{len(report.false_will)}**\n"
                   f"- Real failures the engine did not mention at all: **{len(report.missed)}**\n"
                   f"- Of those, without a warning that the list may be incomplete: **{len(report.silent)}**\n"
                   f"- Real failures it only called “may break”: **{len(report.downgraded)}**\n"
                   f"- Endpoints that still answered but with a different result: {report.changed}, "
                   f"of which {report.changed_seen} were flagged as “will” or “may”\n{end}")
        path.write_text(before[:before.index(start)] + numbers + before[before.index(end) + len(end):],
                        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
