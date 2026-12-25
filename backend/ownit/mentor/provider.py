"""The small interface every model provider implements. A new provider is one new file plus one line in `create`."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol

from ownit.config import Settings


class MentorError(Exception):
    """A problem the user should read about in plain words."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class Reply:
    text: str = ""
    calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


class Chat(Protocol):
    """One conversation. The provider keeps the history in its own format and only ever adds to it."""

    def send(self, text: str) -> Reply: ...

    def give_results(self, results: list[tuple[str, str, bool]]) -> Reply:
        """(call id, content, is_error) for every tool call of the last reply."""
        ...


class Provider(Protocol):
    name: str
    model: str

    def start(self, system: str, tools: list[dict[str, Any]], schema: dict[str, Any]) -> Chat: ...


def create(settings: Settings) -> Provider | None:
    """None means the mentor is off."""
    choice = settings.llm_provider
    if choice == "auto":
        choice = "claude" if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") else "off"
    if choice == "claude":
        from ownit.mentor.claude import ClaudeProvider

        return ClaudeProvider(settings)
    if choice == "fake":
        from ownit.mentor.fake import FakeProvider

        return FakeProvider()
    return None
