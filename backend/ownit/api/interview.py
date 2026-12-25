"""Routes for the mock interview. An AI grade is advice: nothing here touches ownership."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ownit.api.projects import Current
from ownit.interview import check_turn, is_finished, plan, visible
from ownit.mentor.mentor import Mentor
from ownit.mentor.provider import MentorError
from ownit.project import Project
from ownit.secrets import mask_secrets
from ownit.store import Store


class NewInterview(BaseModel):
    mode: Literal["self", "ai"]


class SpokenAnswer(BaseModel):
    turn: int = Field(ge=0)
    answer: str = Field(max_length=8000)


class Checks(BaseModel):
    turn: int = Field(ge=0)
    met: list[bool] = Field(max_length=50)


def add_interview_routes(app: FastAPI, store: Store, mentor: Mentor) -> None:
    def load(project: Project, number: int, turn: int) -> tuple[dict[str, Any], dict[str, Any]]:
        found = next((i for i in store.interviews(project.id) if i["id"] == number), None)
        if found is None or turn >= len(found["turns"]):
            raise HTTPException(404, "This interview is not here any more. Start a new one.")
        return found, found["turns"][turn]

    def save(interview: dict[str, Any]) -> dict[str, Any]:
        finished = is_finished(interview["turns"])
        store.save_interview(interview["id"], interview["turns"], finished)
        return visible({**interview, "finished": interview["finished"] or finished})

    @app.get("/api/projects/{ident}/interviews")
    def interviews(project: Current) -> dict[str, Any]:
        return {"interviews": [visible(i) for i in store.interviews(project.id)], "mentor": mentor.status(project)}

    @app.post("/api/projects/{ident}/interviews")
    def start(project: Current, body: NewInterview) -> dict[str, Any]:
        if body.mode == "ai" and not mentor.ready(project):
            raise HTTPException(400, "The AI mentor is off, or you did not allow it for this project.")
        earlier = store.interviews(project.id)
        turns = plan(project.bank(0), seed=len(earlier))
        if not turns:
            raise HTTPException(400, "This project is too small for an interview.")
        number = store.new_interview(project.id, body.mode, turns)
        return visible(load(project, number, 0)[0])

    @app.post("/api/projects/{ident}/interviews/{number}/answer")
    def answer(project: Current, number: int, body: SpokenAnswer) -> dict[str, Any]:
        interview, turn = load(project, number, body.turn)
        said = mask_secrets(body.answer.strip())[0]
        if turn.get("score") is not None and not turn.get("follow_up"):
            raise HTTPException(409, "This question is already answered.")
        if "answer" in turn and turn.get("follow_up") and "follow_up_answer" not in turn:
            turn["follow_up_answer"] = said
        elif "answer" not in turn:
            turn["answer"] = said
        store.save_interview(number, interview["turns"], False)  # an answer is never lost, even if grading fails
        if interview["mode"] == "ai":
            _grade(project, turn)
        return save(interview)

    def _grade(project: Project, turn: dict[str, Any]) -> None:
        second = "follow_up_answer" in turn
        everything = turn["answer"] + (f"\n{turn['follow_up_answer']}" if second else "")
        turn.pop("ai_error", None)
        if not everything.strip():
            check_turn(turn, [False] * len(turn["rubric"]))
            return
        try:
            result = mentor.grade(project, turn, turn["question"], everything)
        except MentorError as error:
            turn["ai_error"] = error.message  # the user can still check the points without AI
            return
        if not second and result["follow_up"]:
            turn["follow_up"] = result["follow_up"]
        turn["ai"] = result
        turn["score"], turn["graded_by"] = result["score"], "ai"

    @app.post("/api/projects/{ident}/interviews/{number}/check")
    def check(project: Current, number: int, body: Checks) -> dict[str, Any]:
        interview, turn = load(project, number, body.turn)
        if "answer" not in turn:
            raise HTTPException(409, "Answer the question first.")
        if len(body.met) != len(turn["rubric"]):
            raise HTTPException(400, "Mark every point.")
        check_turn(turn, body.met)
        return save(interview)
