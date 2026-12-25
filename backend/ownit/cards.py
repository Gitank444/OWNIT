"""“Do you need this?” Questions an interviewer could ask, found by rules over the graph."""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass
from typing import Any

from ownit.analyzer.model import Edge, Graph
from ownit.analyzer.stages import calls_model
from ownit.analyzer.walk import is_test

# What you install -> what you import, when the names differ.
IMPORT_NAMES = {
    "pyyaml": "yaml", "python_dotenv": "dotenv", "beautifulsoup4": "bs4", "pillow": "PIL", "scikit_learn": "sklearn",
    "opencv_python": "cv2", "faiss_cpu": "faiss", "faiss_gpu": "faiss", "python_jose": "jose", "pyjwt": "jwt",
    "google_generativeai": "google.generativeai", "google_genai": "google.genai", "pymupdf": "fitz",
    "python_docx": "docx", "python_dateutil": "dateutil", "psycopg2_binary": "psycopg2", "mysqlclient": "MySQLdb",
    "pinecone_client": "pinecone", "attrs": "attr", "python_telegram_bot": "telegram", "discord_py": "discord",
}
# Used without an import in the code: servers, tools, drivers and optional parts of other packages.
NOT_IMPORTED = re.compile(
    r"^(uvicorn|gunicorn|hypercorn|pytest.*|ruff|black|isort|flake8|mypy|pylint|pre_commit|tox|coverage|httptools|uvloop|"
    r"watchfiles|python_multipart|email_validator|greenlet|aiosqlite|asyncpg|psycopg.*|pymysql|cryptography|lxml|"
    r"html5lib|openpyxl|xlrd|pyarrow|tiktoken|sentencepiece|protobuf|accelerate|types_.*|setuptools|wheel|pip|"
    r"typing_extensions|jinja2|itsdangerous|passlib|bcrypt|certifi|numpy|torchvision|torchaudio|langchain.*|httpx)$"
)
BLOCKING = re.compile(
    r"^(requests\.(get|post|put|patch|delete|head|request|Session\(\)\.\w+)|time\.sleep|urllib\.request\.urlopen|"
    r"httpx\.(get|post|put|patch|delete|request)|sqlite3\..+|psycopg2\..+|pymysql\..+|smtplib\..+|"
    r"(openai\.OpenAI|anthropic\.Anthropic|groq\.Groq)\(\)\..+)$"
)
_DEV = "(dev|test|lint|docs)"
DEV_FILE = re.compile(rf"requirements[^/]*{_DEV}|{_DEV}[^/]*requirements|requirements/{_DEV}")
MAX_EVIDENCE = 4


@dataclass
class Card:
    id: str
    question: str
    why: str
    evidence: list[dict[str, Any]]
    right_when: str
    concept: str
    sure: bool  # False is shown as “worth checking”


def _point(text: str, file: str, line: int) -> dict[str, Any]:
    return {"text": text, "file": file, "line": line}


def find_cards(graph: Graph) -> list[Card]:
    return [*_simple_graph(graph), *_blocking(graph), *_secrets(graph), *_model_errors(graph), *_unused(graph)]


def _simple_graph(graph: Graph) -> list[Card]:
    cards = []
    for item in graph.of_kind("graph"):
        attrs = item.attrs
        if not attrs["complete"] or attrs["prebuilt"] or attrs["checkpointer"] is not False or attrs.get("test"):
            continue
        steps = [e for n in graph.nodes.values() if n.id.startswith(f"{item.id}#")
                 for e in graph.out.get(n.id, []) if e.kind == "next"]
        targets: dict[str, list[str]] = {}
        for edge in steps:
            targets.setdefault(edge.src, []).append(edge.dst)
        # One way out of every step, and nothing with two ways in, means no branch and no loop.
        ends = [edge.dst for edge in steps]
        if not steps or any(len(t) > 1 for t in targets.values()) or len(ends) != len(set(ends)):
            continue
        cards.append(Card(
            f"simple_graph:{item.id}", f"Your graph “{item.name}” always runs the same steps in the same order. "
            "Why not plain function calls?",
            "It has no branch, no loop and no saved state. Those are the main reasons to use LangGraph.",
            [_point(f"{graph.nodes[e.src].name} always goes to {graph.nodes[e.dst].name}", e.file, e.line)
             for e in steps][:MAX_EVIDENCE],
            "You plan to add a branch, a loop or a human check soon, or you use its streaming or tracing.",
            "langgraph", True,
        ))
    return cards


def _blocking(graph: Graph) -> list[Card]:
    """Slow calls that run on the event loop: inside an async function, or in a normal function it calls."""
    startup = {e.dst for n in graph.of_kind("entry") if n.attrs.get("entry_type") == "startup"
               for e in graph.out.get(n.id, [])}  # nobody waits yet while the app starts
    sleeps = [f for f in graph.facts if f["kind"] == "blocking"]
    found: dict[tuple[str, int], tuple[list[dict[str, Any]], str]] = {}
    for start in graph.of_kind("function"):
        if not start.attrs["async"] or start.attrs.get("test") or start.id in startup:
            continue
        queue: deque[tuple[str, list[dict[str, Any]]]] = deque([(start.id, [])])
        seen = {start.id}
        while queue:
            ident, path = queue.popleft()
            for fact in sleeps:
                if fact["src"] == ident:
                    text = f"{graph.nodes[ident].name} calls {fact['text']}"
                    found.setdefault((fact["file"], fact["line"]),
                                     ([*path, _point(text, fact["file"], fact["line"])], start.name))
            for edge in graph.out.get(ident, []):
                if edge.kind != "calls" or not edge.certain or edge.attrs.get("deferred"):
                    continue
                target, name = graph.nodes[edge.dst], graph.nodes[ident].name
                api = str(edge.attrs.get("api", ""))
                if target.kind == "package" and BLOCKING.match(api):
                    here = _point(f"{name} calls {api.replace('()', '')}", edge.file, edge.line)
                    found.setdefault((edge.file, edge.line), ([*path, here], start.name))
                elif target.kind == "graph" and re.search(r"\.(invoke|stream)\(\)", edge.how):
                    here = _point(f"{name} {edge.how}", edge.file, edge.line)
                    found.setdefault((edge.file, edge.line), ([*path, here], start.name))
                elif target.kind == "function" and not target.attrs["async"] and target.id not in seen:
                    seen.add(target.id)
                    here = _point(f"{name} calls {target.name}", edge.file, edge.line)
                    queue.append((target.id, [*path, here]))
    if not found:
        return []
    paths = sorted(found.values(), key=lambda item: (len(item[0]), item[0][0]["file"], item[0][0]["line"]))
    names = list(dict.fromkeys(name for _, name in paths))
    listed = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
    return [Card(
        "blocking_async", f"{listed} {'is' if len(names) == 1 else 'are'} async, but "
        f"{'calls' if len(names) == 1 else 'call'} code that blocks. What happens to other requests?",
        "While a blocking call runs, the event loop cannot do anything else. All other requests to this process wait.",
        [step for steps, _ in paths for step in steps][:MAX_EVIDENCE],
        "Only one person uses the app at a time, or the call is so short that nobody notices.",
        "python_async", True,
    )]


def _secrets(graph: Graph) -> list[Card]:
    found = [s for s in graph.secrets if not is_test(s["file"])]  # tests are full of made-up keys
    if not found:
        return []
    return [Card(
        "secret", "There seems to be a secret written in your code. What would you do now?",
        "Everyone who can read the repository can use it. Git keeps old versions, so deleting the line is not enough. "
        "Replace the key, then read the new one from the environment.",
        [_point(f"Looks like: {s['kind']}", s["file"], s["line"]) for s in found][:MAX_EVIDENCE],
        "It is a made-up value for a test or an example. Say so in a comment.",
        "llm_api", False,
    )]


def _guarded_above(graph: Graph, ident: str, seen: set[str]) -> bool:
    """Is some way to this function inside try/except?"""
    if ident in seen:
        return False
    seen.add(ident)
    return any(
        e.attrs.get("guarded") or _guarded_above(graph, e.src, seen)
        for e in graph.into.get(ident, []) if e.kind in {"calls", "handles"}
    )


def _model_errors(graph: Graph) -> list[Card]:
    open_calls: list[Edge] = []
    for edge in graph.edges:
        source = graph.nodes[edge.src]
        if edge.kind == "calls" and calls_model(str(edge.attrs.get("api", ""))) and not source.attrs.get("test"):
            if not edge.attrs.get("guarded") and not _guarded_above(graph, edge.src, set()):
                open_calls.append(edge)
    if not open_calls:
        return []
    return [Card(
        "model_errors", "What does the user see when the model call fails?",
        "Model calls fail in normal life: too many requests, timeouts, refusals. We found no try/except around "
        f"{'this call' if len(open_calls) == 1 else 'these calls'}.",
        [_point(f"{graph.nodes[e.src].name} calls the model", e.file, e.line) for e in open_calls][:MAX_EVIDENCE],
        "Errors are handled in one place that we do not see, such as an exception handler of the app.",
        "llm_api", False,
    )]


def _unused(graph: Graph) -> list[Card]:
    used = {n.name.split(".")[0].lower() for n in graph.of_kind("package")}
    used |= {str(e.attrs.get("api", "")).split(".")[0].lower() for e in graph.edges if e.dst.startswith("pkg:")}
    if graph.errors:
        return []  # a file we cannot read may use it
    unused = []
    for item in graph.declared:
        name = item["name"].lower().replace("-", "_").replace(".", "_")
        if NOT_IMPORTED.match(name) or DEV_FILE.search(item["file"]):
            continue
        if IMPORT_NAMES.get(name, name).split(".")[0].lower() not in used:
            unused.append(item)
    if not unused:
        return []
    names = ", ".join(i["name"] for i in unused[:3]) + (f" and {len(unused) - 3} more" if len(unused) > 3 else "")
    return [Card(
        "unused", f"What do you use {names} for?",
        "It is listed as a dependency, but no Python file here imports it. Each extra package makes installs slower "
        "and updates harder.",
        [_point(f"{i['name']} is listed here", i["file"], i["line"]) for i in unused][:MAX_EVIDENCE],
        "Another package needs it at run time, or a command line tool uses it.",
        "", False,
    )]
