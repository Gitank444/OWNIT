"""Analysis runs in a background thread. The page polls for real progress."""

from __future__ import annotations

import logging
import threading
import uuid
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass
from typing import Any

from ownit.ingest import IngestError
from ownit.project import Library, project_id
from ownit.stop import Stop, Stopped, watching

log = logging.getLogger("ownit")


@dataclass
class Job:
    id: str
    state: str = "running"  # running, done, failed
    step: str = "Starting"
    done: int = 0
    total: int = 0
    project: str | None = None
    error: dict[str, str] | None = None


class Busy(Exception):
    """The public website cannot take this analysis now."""


KEPT = 300  # finished jobs we still answer about
AT_HOME = "OwnIt on your own computer has no such limit."
PUBLIC_TEXT = {  # the usual words offer to open a folder, which only works at home
    "too_slow": f"This project is too large for this website. {AT_HOME}",
    "no_network": "This website could not reach GitHub. Try again in a minute.",
    "clone_failed": "This website could not download the repo. Try again in a minute, or try another one.",
    "no_git": "This website cannot open links right now. The demo project still works.",
}


class Jobs:
    def __init__(self, library: Library) -> None:
        self.library = library
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._owners: dict[str, str] = {}
        self._lock = threading.Lock()
        self._stops: dict[str, Stop] = {}
        self._one_at_a_time = threading.Lock()

    def start(self, kind: str, source: str, owner: str = "") -> Job:
        source = self.library.normal_source(kind, source)  # a bad link fails right away
        job = Job(uuid.uuid4().hex)
        with self._lock:
            if owner:
                self._check_room(kind, source, owner)
            self._jobs[job.id], self._stops[job.id], self._owners[job.id] = job, Stop(), owner
            for old in [i for i, j in self._jobs.items() if j.state != "running"][:max(0, len(self._jobs) - KEPT)]:
                del self._jobs[old], self._stops[old], self._owners[old]
        threading.Thread(target=self._run, args=(job, kind, source, owner), daemon=True).start()
        return job

    def _check_room(self, kind: str, source: str, owner: str) -> None:
        limits = self.library.settings.limits
        running = [i for i, j in self._jobs.items() if j.state == "running"]
        if any(self._owners[i] == owner for i in running):
            raise Busy("One of your projects is still being read. Wait for it, or cancel it.")
        if len(running) > limits.waiting:
            raise Busy("Many projects are being read right now. Try again in a few minutes.")
        have = {p["id"] for p in self.library.store.projects(owner)}
        if len(have) >= limits.projects_per_visitor and project_id(kind, source, owner) not in have:
            raise Busy(f"You can keep {limits.projects_per_visitor} projects here. Remove one first.")

    def _run(self, job: Job, kind: str, source: str, owner: str) -> None:
        def progress(step: str, done: int, total: int) -> None:
            job.step, job.done, job.total = step, done, total

        try:
            stop = self._stops[job.id]
            turn = nullcontext() if kind == "demo" else self._turn(job, stop)  # the demo is small, it need not wait
            with turn, watching(stop):
                job.project = self.library.add(kind, source, progress, owner).id
            if owner:
                self.library.tidy()
            job.state = "done"
        except (IngestError, Stopped) as error:
            message = PUBLIC_TEXT.get(error.code, error.message) if owner else error.message
            job.error = {"code": error.code, "message": message}
            job.state = "failed"
        except Exception as error:  # the last line of defence: report it, never hang the page
            log.error("analysis failed: %s", type(error).__name__, exc_info=True)
            job.error = {"code": "analysis", "message": "OwnIt could not analyse this project. This is a bug in OwnIt."}
            job.state = "failed"

    @contextmanager
    def _turn(self, job: Job, stop: Stop) -> Iterator[None]:
        while not self._one_at_a_time.acquire(timeout=0.2):
            job.step = "Waiting for another project to finish"
            stop.check()  # a waiting analysis can be stopped too
        try:
            yield
        finally:
            self._one_at_a_time.release()

    def cancel(self, ident: str, owner: str = "") -> dict[str, Any] | None:
        """Ask it to stop. It ends at its next checkpoint, so the page keeps polling."""
        stop = self._stops.get(ident)
        if stop and self._owners.get(ident) == owner:
            stop.cancel()
        return self.get(ident, owner)

    def get(self, ident: str, owner: str = "") -> dict[str, Any] | None:
        job = self._jobs.get(ident)
        return asdict(job) if job and self._owners.get(ident) == owner else None
