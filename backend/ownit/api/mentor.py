"""Routes for the optional AI mentor, its traces, and the export of interview data."""

from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ownit.api.projects import Current, known_node
from ownit.mentor.mentor import Mentor
from ownit.secrets import mask_secrets
from ownit.store import Store


class Consent(BaseModel):
    given: bool


class Ask(BaseModel):
    node: str
    question: str = Field(default="", max_length=1000)


def add_mentor_routes(app: FastAPI, store: Store, mentor: Mentor, shared: bool) -> None:
    @app.get("/api/projects/{ident}/mentor")
    def status(project: Current) -> dict[str, Any]:
        return mentor.status(project)

    @app.post("/api/projects/{ident}/mentor/consent")
    def consent(project: Current, body: Consent) -> dict[str, Any]:
        mentor.consent(project, body.given)
        return mentor.status(project)

    @app.post("/api/projects/{ident}/mentor/explain")
    def explain(project: Current, body: Ask) -> dict[str, Any]:
        return mentor.explain(project, known_node(project, body.node), body.question)

    if shared:
        return  # what follows shows or changes something for everybody at once

    @app.get("/api/traces")
    def traces() -> dict[str, Any]:
        return {"mentor": mentor.status(), "traces": store.traces()}

    @app.get("/api/settings")
    def settings() -> dict[str, bool]:
        return {"export": store.flag("export")}

    @app.post("/api/settings")
    def change_settings(body: Consent) -> dict[str, bool]:
        store.set_flag("export", body.given)
        return {"export": store.flag("export")}

    @app.get("/api/export.jsonl")
    def export() -> PlainTextResponse:
        if not store.flag("export"):
            raise HTTPException(403, "The export is off. Turn it on first.")
        lines = [json.dumps(row, ensure_ascii=False) for row in _rows(store)]
        return PlainTextResponse("\n".join(lines) + "\n", media_type="application/x-ndjson; charset=utf-8",
                                 headers={"Content-Disposition": 'attachment; filename="ownit-interviews.jsonl"'})


def _rows(store: Store) -> list[dict[str, Any]]:
    """Answered interview questions with rubric and grades. No code, no project name, secrets masked again."""
    rows = []
    for project in store.projects():
        for interview in store.interviews(project["id"]):
            for turn in interview["turns"]:
                if "answer" not in turn:
                    continue
                ai = turn.get("ai") or {}
                rows.append({
                    "mode": interview["mode"], "kind": turn["kind"], "question": _safe(turn["question"]),
                    "rubric": [_safe(p["text"]) for p in turn["rubric"]], "answer": _safe(turn["answer"]),
                    "follow_up": _safe(turn.get("follow_up", "")),
                    "follow_up_answer": _safe(turn.get("follow_up_answer", "")),
                    "ai_marks": [m["met"] for m in ai.get("marks", [])], "user_marks": turn.get("checked", []),
                    "user_corrected_ai": bool(turn.get("corrected")), "score": turn.get("score"),
                })
    return rows


def _safe(text: str) -> str:
    return mask_secrets(text)[0]
