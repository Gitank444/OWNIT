from abc import ABC, abstractmethod

from core.errors import not_found
from core.models import Task


class Repo(ABC):
    @abstractmethod
    def all(self): ...

    @abstractmethod
    def get(self, key): ...

    def count(self):
        return len(self.all())


class MemoryRepo(Repo):
    def __init__(self, tasks=None):
        self._tasks = dict(tasks or {})

    def all(self):
        return list(self._tasks.values())

    def get(self, key):
        if key not in self._tasks:
            raise not_found("task", key)
        return self._tasks[key]

    def save(self, task: Task):
        self._tasks[task.title] = task
        return task

    def __len__(self):
        return len(self._tasks)


def sample_tasks():
    yield make("Read chapter 1", "easy")
    yield make("Solve problem set", "hard")


def make(title, level):
    return Task(title, Task.parse_level(level))
