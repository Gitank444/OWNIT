"""Lets the user stop a long analysis, and stops one that takes too long.

Long loops call `checkpoint()`. Outside of an analysis it does nothing.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager


class Stopped(Exception):
    """The analysis ended early, for a reason the user can understand."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class Stop:
    def __init__(self) -> None:
        self._cancelled = threading.Event()
        self._deadline: float | None = None
        self._seconds = 0

    def cancel(self) -> None:
        self._cancelled.set()

    def limit(self, seconds: int) -> None:
        """From now on, allow this many seconds."""
        self._seconds, self._deadline = seconds, time.monotonic() + seconds

    def check(self) -> None:
        if self._cancelled.is_set():
            raise Stopped("cancelled", "You stopped the analysis.")
        if self._deadline is not None and time.monotonic() >= self._deadline:
            raise Stopped("too_slow", f"This project is too large for OwnIt. It was not ready after {self._seconds} "
                          "seconds. Download it and open one smaller folder, for example only the backend.")


_current = threading.local()


@contextmanager
def watching(stop: Stop) -> Iterator[None]:
    """Checkpoints in this thread listen to `stop`."""
    _current.stop = stop
    try:
        yield
    finally:
        _current.stop = None


def checkpoint() -> None:
    stop: Stop | None = getattr(_current, "stop", None)
    if stop is not None:
        stop.check()


def limit(seconds: int) -> None:
    stop: Stop | None = getattr(_current, "stop", None)
    if stop is not None:
        stop.limit(seconds)
