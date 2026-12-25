"""The web app: local API plus the built frontend, from one process."""

from __future__ import annotations

from fastapi import FastAPI

from ownit import __version__
from ownit.config import Settings, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="OwnIt", version=__version__)
    app.state.settings = settings

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app
