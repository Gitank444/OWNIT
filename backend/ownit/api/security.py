"""Only the page we serve may talk to this API.

The server listens on 127.0.0.1, but any website open in the same browser can still send requests there.
Checking Host stops DNS rebinding; checking Origin and Sec-Fetch-Site stops cross-site requests.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse

LOCAL_NAMES = {"127.0.0.1", "localhost"}
CSP = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
    "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
Next = Callable[[Request], Awaitable[Response]]


def refusal(request: Request, dev_origins: tuple[str, ...]) -> str | None:
    host = request.headers.get("host", "")
    if urlsplit(f"//{host}").hostname not in LOCAL_NAMES:
        return "This address is not allowed. Open http://127.0.0.1 instead."
    origin = request.headers.get("origin")
    if origin and origin not in dev_origins and urlsplit(origin).netloc != host:
        return "Requests from other websites are not allowed."
    if request.headers.get("sec-fetch-site") == "cross-site" and request.url.path.startswith("/api"):
        return "Requests from other websites are not allowed."
    return None


def local_only(dev_origins: tuple[str, ...]) -> Callable[[Request, Next], Awaitable[Response]]:
    async def check(request: Request, call_next: Next) -> Response:
        reason = refusal(request, dev_origins)
        if reason:
            return JSONResponse({"error": {"code": "forbidden", "message": reason}}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    return check
