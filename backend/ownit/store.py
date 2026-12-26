"""Everything OwnIt remembers, in one SQLite file. Source text is stored with secrets already masked."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ownit.analyzer.model import Graph
from ownit.mastery import Answer

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, graph BLOB NOT NULL, sources BLOB NOT NULL,
    owner TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    question TEXT NOT NULL, kind TEXT NOT NULL, prompt TEXT NOT NULL, given TEXT NOT NULL, expected TEXT NOT NULL,
    correct INTEGER NOT NULL, hashes TEXT NOT NULL, origin TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS seen (
    project TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    node TEXT NOT NULL, hash TEXT NOT NULL, PRIMARY KEY (project, node)
);
CREATE TABLE IF NOT EXISTS interviews (
    id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    mode TEXT NOT NULL, created REAL NOT NULL, finished REAL, turns TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS traces (
    id INTEGER PRIMARY KEY, project TEXT, purpose TEXT NOT NULL, created REAL NOT NULL, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS flags (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS consent (
    project TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, provider TEXT NOT NULL, created REAL NOT NULL,
    PRIMARY KEY (project, provider)
);
CREATE INDEX IF NOT EXISTS answers_by_project ON answers (project, id);
"""


def _pack(value: Any) -> bytes:
    return zlib.compress(json.dumps(value).encode("utf-8"), 6)


def _unpack(blob: bytes) -> Any:
    return json.loads(zlib.decompress(blob))


class Store:
    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "ownit.db"
        self._lock = threading.Lock()  # one writer at a time; SQLite handles the readers
        with self._open() as db:
            db.executescript(SCHEMA)
            if "owner" not in {row["name"] for row in db.execute("PRAGMA table_info(projects)")}:  # made before 1.1
                db.execute("ALTER TABLE projects ADD COLUMN owner TEXT NOT NULL DEFAULT ''")

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def _write(self, sql: str, values: tuple[Any, ...]) -> int:
        with self._lock, self._open() as db:
            return db.execute(sql, values).lastrowid or 0

    def _read(self, sql: str, values: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._open() as db:
            return db.execute(sql, values).fetchall()

    # --- projects --------------------------------------------------------------------------

    def save_project(self, ident: str, kind: str, source: str, graph: Graph, sources: dict[str, str],
                     owner: str = "") -> None:
        now = time.time()
        self._write(
            "INSERT INTO projects (id, name, kind, source, created, updated, graph, sources, owner) "
            "VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, updated=excluded.updated, graph=excluded.graph, "
            "sources=excluded.sources",
            (ident, graph.name, kind, source, now, now, _pack(graph.to_dict()), _pack(sources), owner),
        )

    def projects(self, owner: str = "") -> list[dict[str, Any]]:
        rows = self._read("SELECT id, name, kind, source, created, updated FROM projects WHERE owner = ? "
                          "ORDER BY updated DESC", (owner,))
        return [dict(row) for row in rows]

    def project(self, ident: str) -> dict[str, Any] | None:
        rows = self._read("SELECT * FROM projects WHERE id = ?", (ident,))
        if not rows:
            return None
        row = dict(rows[0])
        row["graph"] = Graph.from_dict(_unpack(row["graph"]))
        row["sources"] = _unpack(row["sources"])
        return row

    def delete_project(self, ident: str) -> None:
        self._write("DELETE FROM traces WHERE project = ?", (ident,))
        self._write("DELETE FROM projects WHERE id = ?", (ident,))

    def outdated(self, most: int, days: int) -> list[str]:
        """The public website keeps projects for some days, and only so many."""
        rows = self._read("SELECT id FROM projects WHERE updated < ? UNION SELECT id FROM "
                          "(SELECT id FROM projects ORDER BY updated DESC LIMIT -1 OFFSET ?)",
                          (time.time() - days * 86_400, most))
        return [row["id"] for row in rows]

    # --- progress --------------------------------------------------------------------------

    def add_answer(self, project: str, *, question: str, kind: str, prompt: str, given: list[str],
                   expected: list[str], correct: bool, hashes: dict[str, str], origin: str) -> None:
        self._write(
            "INSERT INTO answers (project, question, kind, prompt, given, expected, correct, hashes, origin, created) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (project, question, kind, prompt, json.dumps(given), json.dumps(expected), int(correct),
             json.dumps(hashes), origin, time.time()),
        )

    def answer_rows(self, project: str) -> list[dict[str, Any]]:
        rows = self._read("SELECT * FROM answers WHERE project = ? ORDER BY id", (project,))
        return [{**dict(r), "given": json.loads(r["given"]), "expected": json.loads(r["expected"]),
                 "hashes": json.loads(r["hashes"]), "correct": bool(r["correct"])} for r in rows]

    def answers(self, project: str) -> list[Answer]:
        return [Answer(r["question"], r["kind"], r["correct"], r["hashes"]) for r in self.answer_rows(project)]

    def mark_seen(self, project: str, node: str, digest: str) -> None:
        self._write("INSERT OR REPLACE INTO seen (project, node, hash) VALUES (?,?,?)", (project, node, digest))

    def seen(self, project: str) -> dict[str, str]:
        return {r["node"]: r["hash"] for r in self._read("SELECT node, hash FROM seen WHERE project = ?", (project,))}

    # --- interviews ------------------------------------------------------------------------

    def new_interview(self, project: str, mode: str, turns: list[dict[str, Any]]) -> int:
        return self._write("INSERT INTO interviews (project, mode, created, turns) VALUES (?,?,?,?)",
                           (project, mode, time.time(), json.dumps(turns)))

    def save_interview(self, ident: int, turns: list[dict[str, Any]], finished: bool) -> None:
        self._write("UPDATE interviews SET turns = ?, finished = COALESCE(finished, ?) WHERE id = ?",
                    (json.dumps(turns), time.time() if finished else None, ident))

    def interviews(self, project: str) -> list[dict[str, Any]]:
        rows = self._read("SELECT * FROM interviews WHERE project = ? ORDER BY id DESC", (project,))
        return [{**dict(r), "turns": json.loads(r["turns"])} for r in rows]

    # --- mentor ----------------------------------------------------------------------------

    def add_trace(self, project: str | None, purpose: str, data: dict[str, Any]) -> None:
        self._write("INSERT INTO traces (project, purpose, created, data) VALUES (?,?,?,?)",
                    (project, purpose, time.time(), json.dumps(data)))

    def traces(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._read("SELECT * FROM traces ORDER BY id DESC LIMIT ?", (limit,))
        return [{**json.loads(r["data"]), "id": r["id"], "project": r["project"], "purpose": r["purpose"],
                 "created": r["created"]} for r in rows]

    def cached(self, key: str) -> Any | None:
        rows = self._read("SELECT value FROM llm_cache WHERE key = ?", (key,))
        return json.loads(rows[0]["value"]) if rows else None

    def cache(self, key: str, value: Any) -> None:
        self._write("INSERT OR REPLACE INTO llm_cache (key, value, created) VALUES (?,?,?)",
                    (key, json.dumps(value), time.time()))

    def has_consent(self, project: str, provider: str) -> bool:
        return bool(self._read("SELECT 1 FROM consent WHERE project = ? AND provider = ?", (project, provider)))

    def set_consent(self, project: str, provider: str, given: bool) -> None:
        if given:
            self._write("INSERT OR REPLACE INTO consent VALUES (?,?,?)", (project, provider, time.time()))
        else:
            self._write("DELETE FROM consent WHERE project = ? AND provider = ?", (project, provider))

    def flag(self, name: str) -> bool:
        rows = self._read("SELECT value FROM flags WHERE name = ?", (name,))
        return bool(rows and rows[0]["value"])

    def set_flag(self, name: str, on: bool) -> None:
        self._write("INSERT OR REPLACE INTO flags (name, value) VALUES (?,?)", (name, int(on)))
