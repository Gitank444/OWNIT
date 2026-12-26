"""Find the project a request is about."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from ownit.api.visitors import owner_of
from ownit.project import Project


def find_project(ident: str, request: Request) -> Project:
    project = request.app.state.library.get(ident)
    if project is None or project.owner != owner_of(request):
        raise HTTPException(404, "This project is not here any more. Go back to the start page.")
    return project  # type: ignore[no-any-return]


Current = Annotated[Project, Depends(find_project)]


def known_node(project: Project, ident: str) -> str:
    if ident not in project.graph.nodes:
        raise HTTPException(404, "This part of the code was not found. It may have changed.")
    return ident
