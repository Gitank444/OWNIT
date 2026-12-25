"""The web app: local API plus the built frontend, from one process."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ownit import __version__
from ownit.api import views
from ownit.api.jobs import Jobs
from ownit.api.security import local_only
from ownit.config import Settings, load_settings
from ownit.impact import SCENARIOS, Scenario
from ownit.ingest import IngestError
from ownit.project import Library, Project
from ownit.store import Store


class NewProject(BaseModel):
    kind: Literal["github", "folder", "demo"]
    source: str = Field(default="", max_length=1000)


class GivenAnswer(BaseModel):
    question: str
    seed: int = 0
    answer: list[str] = Field(max_length=200)


class Prediction(BaseModel):
    target: str
    scenario: Scenario
    prediction: list[str] = Field(max_length=2000)


class Seen(BaseModel):
    node: str


def find_project(ident: str, request: Request) -> Project:
    project = request.app.state.library.get(ident)
    if project is None:
        raise HTTPException(404, "This project is not here any more. Go back to the start page.")
    return project  # type: ignore[no-any-return]


Current = Annotated[Project, Depends(find_project)]


def known_node(project: Project, ident: str) -> str:
    if ident not in project.graph.nodes:
        raise HTTPException(404, "This part of the code was not found. It may have changed.")
    return ident


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="OwnIt", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(settings.data_dir)
    library = Library(settings, store)
    jobs = Jobs(library)
    app.state.settings, app.state.store, app.state.library = settings, store, library
    app.middleware("http")(local_only(settings.dev_origins))

    @app.exception_handler(IngestError)
    def ingest_error(_request: Request, error: IngestError) -> JSONResponse:
        return JSONResponse({"error": {"code": error.code, "message": error.message}}, status_code=400)

    @app.exception_handler(HTTPException)
    def http_error(_request: Request, error: HTTPException) -> JSONResponse:
        return JSONResponse({"error": {"code": str(error.status_code), "message": error.detail}}, error.status_code)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    # --- projects --------------------------------------------------------------------------

    @app.get("/api/projects")
    def list_projects() -> list[dict[str, Any]]:
        return store.projects()

    @app.post("/api/projects", status_code=202)
    def add_project(body: NewProject) -> dict[str, Any]:
        return asdict(jobs.start(body.kind, body.source))

    @app.get("/api/jobs/{ident}")
    def job(ident: str) -> dict[str, Any]:
        found = jobs.get(ident)
        if found is None:
            raise HTTPException(404, "This analysis is not running any more. Start it again.")
        return found

    @app.get("/api/projects/{ident}")
    def project_summary(project: Current) -> dict[str, Any]:
        return views.summary(project)

    @app.post("/api/projects/{ident}/refresh", status_code=202)
    def refresh(project: Current) -> dict[str, Any]:
        return asdict(jobs.start(project.kind, project.source))

    @app.delete("/api/projects/{ident}")
    def delete_project(project: Current) -> dict[str, bool]:
        library.forget(project.id)
        return {"deleted": True}

    # --- map and flow ----------------------------------------------------------------------

    @app.get("/api/projects/{ident}/map")
    def project_map(project: Current) -> dict[str, Any]:
        return views.map_data(project)

    @app.get("/api/projects/{ident}/node")
    def node(project: Current, id: str) -> dict[str, Any]:
        return views.node_detail(project, known_node(project, id))

    @app.post("/api/projects/{ident}/seen")
    def seen(project: Current, body: Seen) -> dict[str, bool]:
        project.see(known_node(project, body.node))
        return {"seen": True}

    @app.get("/api/projects/{ident}/code")
    def code(project: Current, file: str, start: int = 1, end: int = 400) -> dict[str, Any]:
        if file not in project.sources:
            raise HTTPException(404, "This file was not analysed.")
        return views.code(project, file, start, min(end, start + 2000))

    @app.get("/api/projects/{ident}/flow")
    def flow(project: Current, entry: str) -> dict[str, Any]:
        return asdict(project.flow(known_node(project, entry)))

    # --- break it --------------------------------------------------------------------------

    @app.get("/api/projects/{ident}/break")
    def break_targets(project: Current) -> dict[str, Any]:
        ranked = project.bank(0).ranked
        found = []
        for ident in ranked:
            item = project.graph.nodes[ident]
            scenarios = [s for s in SCENARIOS if project.engine.supports(s, item)]
            if scenarios:
                found.append({**views.node_brief(project, item), "scenarios": scenarios})
        return {"targets": found[:400], "options": [views.node_brief(project, n) for n in project.starts]}

    @app.post("/api/projects/{ident}/break")
    def break_it(project: Current, body: Prediction) -> dict[str, Any]:
        target = project.graph.nodes[known_node(project, body.target)]
        if not project.engine.supports(body.scenario, target):
            raise HTTPException(400, "This change cannot be simulated for this code. Pick another one.")
        question, impact, counts = project.break_question(body.scenario, body.target)
        offered = {o["id"] for o in question.options}
        if not body.prediction or not set(body.prediction) <= offered:
            raise HTTPException(400, "Choose what you think will fail first.")
        result = project.answer(question, body.prediction, "break")
        project.see(target.id)
        return {**result, "impact": views.impact_view(project, impact), "counts": counts}

    # --- practice --------------------------------------------------------------------------

    @app.get("/api/projects/{ident}/practice")
    def practice(project: Current, size: int = 5, node: str | None = None) -> dict[str, Any]:
        seed, questions = project.session(max(1, min(size, 20)), node)
        return {"seed": seed, "questions": [q.public() for q in questions]}

    @app.post("/api/projects/{ident}/answer")
    def answer(project: Current, body: GivenAnswer) -> dict[str, Any]:
        if not 0 <= body.seed <= 10_000:
            raise HTTPException(400, "This question is too old. Start a new session.")
        question = project.bank(body.seed).all.get(body.question)
        if question is None:
            raise HTTPException(404, "This question no longer fits your code. Start a new session.")
        if not body.answer or not set(body.answer) <= {o["id"] for o in question.options}:
            raise HTTPException(400, "Choose an answer first.")
        return project.answer(question, body.answer, "practice")

    if (settings.web_dir / "index.html").exists():
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")
    return app
