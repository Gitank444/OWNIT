"""Core package. Exposes the planner lazily."""

from core.errors import PlannerError

VERSION = "1.2"


def get_version():
    return VERSION
