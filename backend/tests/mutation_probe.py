"""Runs in a subprocess, inside a temp copy of one of OUR fixtures. Prints what really failed as JSON.

Usage: python mutation_probe.py <spec.json>...   (never used on a repo we did not write)

Several specs share one process so that fastapi and langgraph are only imported once. Between specs all
modules of the fixture are dropped. `python -m tests.mutation --isolated` uses one process per change; both
ways must give the same result.
"""

import contextlib
import gc
import importlib
import io
import json
import os
import runpy
import sys
from collections import Counter
from pathlib import Path

root = ""

started: Counter[str] = Counter()
fresh: list[str] = []  # functions in the order they first started, for one request
unwound: Counter[str] = Counter()
mon = sys.monitoring
TOOL = 3


def ident(code):
    if not code.co_filename.startswith(root):
        return None
    path = os.path.relpath(code.co_filename, root).replace("\\", "/")
    return f"{path}::{code.co_qualname.replace('.<locals>', '')}"


def on_start(code, offset):
    name = ident(code)
    if name is None:
        return mon.DISABLE
    started[name] += 1
    if name not in fresh:
        fresh.append(name)


def on_unwind(code, offset, error):
    name = ident(code)
    if name and not isinstance(error, (GeneratorExit, StopIteration, StopAsyncIteration)):
        unwound[name] += 1


mon.use_tool_id(TOOL, "ownit")
mon.register_callback(TOOL, mon.events.PY_START, on_start)
mon.register_callback(TOOL, mon.events.PY_UNWIND, on_unwind)


def forget():
    for name, item in list(sys.modules.items()):
        if (getattr(item, "__file__", None) or "").startswith(root):
            del sys.modules[name]


def observe(spec):
    global root
    root = spec["root"]
    os.chdir(root)
    sys.path.insert(0, root)
    importlib.invalidate_caches()
    started.clear()
    unwound.clear()
    mon.set_events(TOOL, mon.events.PY_START | mon.events.PY_UNWIND)
    result = {"endpoints": [], "orders": [], "files": {}, "entries": {}, "started_error": None}
    module, _, attribute = spec["app"].partition(":")
    try:
        from fastapi.testclient import TestClient

        app = getattr(importlib.import_module(module), attribute)
        with TestClient(app, raise_server_exceptions=False) as client:
            for name, url, kwargs in spec["requests"]:
                fresh.clear()
                response = client.request(name.split()[0], url, **kwargs)
                result["endpoints"].append([name, response.status_code, response.text])
                result["orders"].append([name, list(fresh)])
    except BaseException as error:  # noqa: BLE001 - any failure to start is a result here
        result["started_error"] = f"{type(error).__name__}: {error}"[:300]
        result["endpoints"] = [[name, 0, ""] for name, _, _ in spec["requests"]]

    mon.set_events(TOOL, 0)


    for path in spec["files"]:
        forget()
        name = path[:-3].replace("/", ".").removesuffix(".__init__")
        try:
            importlib.import_module(name)
            result["files"][path] = True
        except Exception:  # noqa: BLE001 - any failure to load is a result here
            result["files"][path] = False

    for entry in spec["entries"]:
        forget()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                runpy.run_path(entry.removeprefix("main:"), run_name="__main__")
            result["entries"][entry] = True
        except Exception:  # noqa: BLE001
            result["entries"][entry] = False

    result["started"], result["unwound"] = dict(started), dict(unwound)
    forget()
    sys.path.remove(root)
    return result


def observe_change(spec):
    """Put the changed file in place, observe, then put everything back."""
    if not spec["change"]:
        return observe(spec)
    path = Path(spec["root"], spec["change"][0])
    original = path.read_bytes()
    path.write_text(spec["change"][1], encoding="utf-8")
    try:
        return observe(spec)
    finally:
        path.write_bytes(original)


for argument in sys.argv[1:]:
    item = json.loads(Path(argument).read_text(encoding="utf-8"))
    print("RESULT" + json.dumps(observe_change(item)), flush=True)
    gc.collect()  # closes database files the app left open
    for pattern in item["made"]:
        for made in Path(item["root"]).glob(pattern):
            made.unlink()
