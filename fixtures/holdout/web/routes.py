from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse

import core
from core import planner as planning
from core.errors import not_found
from core.tools import note

from .deps import Page, PlannerDep, RepoDep


def build_router():
    router = APIRouter()

    @router.get("/plan")
    def plan(planner: PlannerDep):
        return planner.plan()

    @router.get("/stats")
    def stats(planner: PlannerDep, repo: RepoDep):
        return {"avg": planner.average(), "half": planner.ratio(2), "size": len(repo), "v": core.get_version()}

    @router.get("/tasks")
    def tasks(repo: RepoDep, page: Page = Depends()):
        return [t.title for t in repo.all()][: page.size]

    @router.get("/tasks/{title}")
    def one(title: str, repo: RepoDep):
        found = repo.get(title)
        return {"title": found.title, "score": found.score}

    @router.post("/tasks/{title}")
    def add(title: str, repo: RepoDep, jobs: BackgroundTasks):
        task = planning.add_quick(repo, title)
        jobs.add_task(note, title)
        return {"saved": task.title}

    @router.get("/remind/{title}")
    async def remind(title: str, planner: PlannerDep):
        first = await planner.remind(title)
        rest = await planning.send_all(["water", "sleep"])
        return [first, *rest]

    @router.get("/missing")
    def missing(strict: bool = False):
        problem = not_found("page", "x")
        if strict:
            raise problem
        return problem.as_dict()

    @router.get("/stream")
    def stream(repo: RepoDep):
        return StreamingResponse(lines(repo.all()), media_type="text/plain")

    return router


def lines(tasks):
    for task in tasks:
        yield format_line(task) + "\n"


format_line = lambda task: f"{task.title} ({task.minutes} min)"  # noqa: E731
