"""Claude through the official SDK (Messages API)."""

from __future__ import annotations

from typing import Any

import anthropic

from ownit.config import Settings
from ownit.mentor.provider import MentorError, Reply, ToolCall

# If the model declines for safety reasons, the API tries a fallback model in the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ClaudeProvider:
    name = "Claude"

    def __init__(self, settings: Settings, client: Any = None) -> None:
        self.model = settings.llm_model
        self.max_tokens = settings.llm_max_output_tokens
        try:
            self.client = client or anthropic.Anthropic(timeout=settings.llm_timeout_s, max_retries=2)
        except anthropic.AnthropicError as error:
            raise MentorError("no_key", "No working Claude sign-in was found.") from error

    def start(self, system: str, tools: list[dict[str, Any]], schema: dict[str, Any]) -> ClaudeChat:
        return ClaudeChat(self, system, tools, schema)


class ClaudeChat:
    def __init__(self, provider: ClaudeProvider, system: str, tools: list[dict[str, Any]],
                 schema: dict[str, Any]) -> None:
        self.provider = provider
        self.request: dict[str, Any] = {
            "model": provider.model, "max_tokens": provider.max_tokens, "system": system,
            "tools": [{**tool, "strict": True} for tool in tools],
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
            "cache_control": {"type": "ephemeral"}, "betas": [FALLBACK_BETA], "fallbacks": "default",
        }
        self.messages: list[dict[str, Any]] = []

    def send(self, text: str) -> Reply:
        return self._ask(text)

    def give_results(self, results: list[tuple[str, str, bool]]) -> Reply:
        return self._ask([{"type": "tool_result", "tool_use_id": ident, "content": content, "is_error": failed}
                          for ident, content, failed in results])

    def _ask(self, content: Any) -> Reply:
        self.messages.append({"role": "user", "content": content})
        response = self._call()
        self.messages.append({"role": "assistant", "content": response.content})
        usage = response.usage
        reply = Reply(
            input_tokens=usage.input_tokens + (usage.cache_read_input_tokens or 0)
            + (usage.cache_creation_input_tokens or 0),
            output_tokens=usage.output_tokens,
        )
        if response.stop_reason == "tool_use":
            reply.calls = [ToolCall(b.id, b.name, dict(b.input)) for b in response.content if b.type == "tool_use"]
        elif response.stop_reason == "end_turn":
            reply.text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
        elif response.stop_reason == "refusal":
            raise MentorError("refused", "The model declined to answer this.")
        elif response.stop_reason == "max_tokens":
            raise MentorError("cut", "The answer was too long and was cut off.")
        else:
            raise MentorError("invalid", "The model sent an answer we cannot use.")
        return reply

    def _call(self) -> Any:
        try:
            return self.provider.client.beta.messages.create(**self.request, messages=self.messages)  # type: ignore[arg-type]
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            raise MentorError("no_key", "Claude did not accept the key. Check ANTHROPIC_API_KEY.") from error
        except anthropic.RateLimitError as error:
            raise MentorError("busy", "Too many requests right now. Wait a minute, then try again.") from error
        except anthropic.APITimeoutError as error:
            raise MentorError("timeout", "Claude took too long to answer. Try again.") from error
        except anthropic.APIConnectionError as error:
            raise MentorError("offline", "Claude could not be reached. Check your internet connection.") from error
        except anthropic.APIStatusError as error:
            if error.status_code >= 500:
                raise MentorError("busy", "Claude has a problem right now. Try again later.") from error
            raise MentorError("rejected", f"Claude rejected the request (error {error.status_code}).") from error
        except TypeError as error:  # the SDK raises this when it finds no credentials at all
            raise MentorError("no_key", "No key for Claude was found. Set ANTHROPIC_API_KEY.") from error
