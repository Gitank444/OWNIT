from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from .errors import PlannerError
from .models import Task
from .tools import forgiving, logged, quiet, timer

if TYPE_CHECKING:
    from .repo import Repo


class Strategy:
    name = "base"

    def pick(self, tasks):
        raise NotImplementedError


class HardFirst(Strategy):
    name = "hard"

    def pick(self, tasks):
        return sorted(tasks, reverse=True)


class ShortFirst(Strategy):
    name = "short"

    def pick(self, tasks):
        return sorted(tasks, key=minutes_of)


def minutes_of(task):
    return task.minutes


STRATEGIES = {cls.name: cls for cls in (HardFirst, ShortFirst)}


class Planner:
    def __init__(self, repo: Repo, strategy: Strategy | None = None):
        self.repo = repo
        self.strategy = strategy or HardFirst()

    @logged
    def plan(self):
        with timer("plan"):
            ordered = self.strategy.pick(self.repo.all())
        return [self._line(n, task) for n, task in enumerate(ordered, 1)]

    def _line(self, number, task):
        return f"{number}. {task.title}"

    @quiet(default=0)
    def average(self):
        return self.total() / self.repo.count()

    def total(self):
        return sum(t.minutes for t in self.repo.all())

    def ratio(self, parts):
        result = None
        with forgiving():
            result = self.total() / parts
        return result

    async def remind(self, title):
        task = self.repo.get(title)
        await asyncio.sleep(0)
        return await send(f"Do: {task.title}")


async def send(text):
    return {"sent": text}


async def send_all(texts):
    return await asyncio.gather(*[send(t) for t in texts])


def strategy_for(name):
    try:
        return STRATEGIES[name]()
    except KeyError:
        raise PlannerError(f"unknown strategy {name}")


def add_quick(repo, title):
    task = Task.quick(title)
    return repo.save(task)
