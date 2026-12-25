"""Static analysis of real public repos (needs the network). Their code is only read, never run.

    cd backend
    ..\\.venv\\Scripts\\python -m tests.real_repos [--save FOLDER]
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ownit.analyzer import analyze
from ownit.config import Limits
from ownit.flows import build_flow
from ownit.impact import SCENARIOS, ImpactEngine
from ownit.ingest import load_github

REPOS = [
    ("FastAPI app", "https://github.com/fastapi/full-stack-fastapi-template"),
    ("FastAPI, layered", "https://github.com/nsidnev/fastapi-realworld-example-app"),
    ("LangGraph agent", "https://github.com/langchain-ai/react-agent"),
    ("RAG, Streamlit", "https://github.com/alejandro-ao/ask-multiple-pdfs"),
    ("Plain library and scripts", "https://github.com/karpathy/minGPT"),
    ("Agent product", "https://github.com/assafelovic/gpt-researcher"),
    ("Large", "https://github.com/fastapi/fastapi"),
]


def study(item: tuple[str, str], save: str | None) -> str:
    shape, url = item
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        began = time.monotonic()
        snapshot = load_github(url, Path(temp), Limits())
        fetched = time.monotonic() - began
    began = time.monotonic()
    graph = analyze(snapshot)
    analysed = time.monotonic() - began
    engine = ImpactEngine(graph)
    began = time.monotonic()
    runs = 0
    for node in graph.of_kind("function", "class"):
        for scenario in SCENARIOS:
            if engine.supports(scenario, node) and time.monotonic() - began < 15:
                engine.run(scenario, node.id)
                runs += 1
    entries = graph.entry_points()
    for entry in entries:
        build_flow(graph, entry.id)
    if save:
        name = url.rsplit("/", 1)[1]
        Path(save, f"{name}.json").write_text(json.dumps(graph.to_dict()), encoding="utf-8")
    counts = graph.call_counts
    total = sum(counts.values()) or 1
    mine = counts["certain"] + counts["possible"] + counts["unresolved"]
    return (f"| {shape} | {url.removeprefix('https://github.com/')} | {len(snapshot.files)} | {len(graph.nodes)} | "
            f"{len(graph.edges)} | {len(graph.of_kind('endpoint'))} | {len(entries)} | {total} | "
            f"{100 * counts['unresolved'] / total:.0f}% | {100 * counts['certain'] / (mine or 1):.0f}% | "
            f"{len(graph.errors)} | {fetched:.0f}s | {analysed:.1f}s | {runs} |")


def main() -> None:
    save = sys.argv[sys.argv.index("--save") + 1] if "--save" in sys.argv else None
    print("| Shape | Repo | Python files | Nodes | Edges | Endpoints | Entry points | Calls | Unresolved calls | "
          "Certain, of calls that may be project code | Files that do not parse | Download | Analysis | Impact runs |")
    print("|" + "---|" * 14)
    with ProcessPoolExecutor(3) as pool:
        for row in pool.map(study, REPOS, [save] * len(REPOS)):
            print(row, flush=True)


if __name__ == "__main__":
    main()
