from typing import Annotated

from fastapi import Depends, Query

from core.planner import Planner, strategy_for
from core.repo import MemoryRepo, sample_tasks

_repo = None


def get_repo() -> MemoryRepo:
    global _repo
    if _repo is None:
        _repo = MemoryRepo({t.title: t for t in sample_tasks()})
    return _repo


RepoDep = Annotated[MemoryRepo, Depends(get_repo)]


def get_planner(repo: RepoDep, order: str = Query("hard")) -> Planner:
    return Planner(repo, strategy_for(order))


class Page:
    def __init__(self, size: int = 10):
        self.size = clamp(size)


def clamp(size):
    return max(1, min(size, 50))


PlannerDep = Annotated[Planner, Depends(get_planner)]
