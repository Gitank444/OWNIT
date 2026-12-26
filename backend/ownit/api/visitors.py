"""The public website: who is asking, and how much one visitor may ask for.

A visitor is a long random cookie. Only its hash is stored, so the database alone opens nobody's projects.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time

from fastapi import Request, Response

COOKIE = "__Host-ownit"  # the browser accepts this name only with Secure, Path=/ and no Domain
COOKIE_DAYS = 30
MAX_BODY = 200_000
_KEY = re.compile(r"[A-Za-z0-9_-]{43}")


class Limiter:
    """At most `most` hits a minute for one name."""

    def __init__(self, most: int) -> None:
        self.most = most
        self._lock = threading.Lock()
        self._minute, self._hits = 0, dict[str, int]()

    def allow(self, name: str) -> bool:
        minute = int(time.monotonic() // 60)
        with self._lock:
            if minute != self._minute:
                self._minute, self._hits = minute, {}
            self._hits[name] = self._hits.get(name, 0) + 1
            return self._hits[name] <= self.most


class Visitors:
    def __init__(self) -> None:
        self.requests, self.writes = Limiter(900), Limiter(120)
        self.new_projects = Limiter(40)  # for everybody together

    def recognise(self, request: Request) -> str | None:
        """Sets who owns this request. Returns a new key when the visitor has none yet."""
        key = request.cookies.get(COOKIE, "")
        fresh = None if _KEY.fullmatch(key) else secrets.token_urlsafe(32)
        request.state.owner = hashlib.sha256((fresh or key).encode()).hexdigest()
        return fresh

    def refusal(self, request: Request) -> tuple[int, str] | None:
        if not request.url.path.startswith("/api/"):
            return None
        writes = request.method not in {"GET", "HEAD"}
        if writes and "transfer-encoding" in request.headers:
            return 411, "This request has no length."
        length = request.headers.get("content-length", "0")
        if not length.isdecimal() or int(length) > MAX_BODY:
            return 413, "This is too long."
        owner = request.state.owner
        if not self.requests.allow(owner) or writes and not self.writes.allow(owner):
            return 429, "That was a lot at once. Wait a minute, then try again."
        if writes and request.url.path == "/api/projects" and not self.new_projects.allow("all"):
            return 429, "Many people are starting projects right now. Wait a minute, then try again."
        return None


def remember(response: Response, key: str) -> None:
    response.set_cookie(COOKIE, key, max_age=COOKIE_DAYS * 86_400, path="/", secure=True, httponly=True, samesite="lax")


def owner_of(request: Request) -> str:
    """Empty on your own computer, where everything belongs to one person."""
    return getattr(request.state, "owner", "")
