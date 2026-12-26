"""Analysis runs in a background thread. The page polls for real progress."""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import asdict, dataclass
from typing import Any

from ownit.ingest import IngestError
from ownit.project import Library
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


class Jobs:
    def __init__(self, library: Library) -> None:
        self.library = library
        self._jobs: dict[str, Job] = {}
        self._stops: dict[str, Stop] = {}
        self._one_at_a_time = threading.Lock()

    def start(self, kind: str, source: str) -> Job:
        source = self.library.normal_source(kind, source)  # a bad link fails right away
        job = Job(uuid.uuid4().hex)
        self._jobs[job.id], self._stops[job.id] = job, Stop()
        threading.Thread(target=self._run, args=(job, kind, source), daemon=True).start()
        return job

    def _run(self, job: Job, kind: str, source: str) -> None:
        def progress(step: str, done: int, total: int) -> None:
            job.step, job.done, job.total = step, done, total

        try:
            stop = self._stops[job.id]
            while not self._one_at_a_time.acquire(timeout=0.2):
                stop.check()  # a waiting analysis can be stopped too
            try:
                with watching(stop):
                    job.project = self.library.add(kind, source, progress).id
            finally:
                self._one_at_a_time.release()
            job.state = "done"
        except (IngestError, Stopped) as error:
            job.error = {"code": error.code, "message": error.message}
            job.state = "failed"
        except Exception as error:  # the last line of defence: report it, never hang the page
            log.error("analysis failed: %s", type(error).__name__, exc_info=True)
            job.error = {"code": "analysis", "message": "OwnIt could not analyse this project. This is a bug in OwnIt."}
            job.state = "failed"

    def cancel(self, ident: str) -> dict[str, Any] | None:
        """Ask it to stop. It ends at its next checkpoint, so the page keeps polling."""
        if ident in self._stops:
            self._stops[ident].cancel()
        return self.get(ident)

    def get(self, ident: str) -> dict[str, Any] | None:
        job = self._jobs.get(ident)
        return asdict(job) if job else None
