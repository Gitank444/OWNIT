"""Find likely secrets in text and mask them. The secret value itself is never stored or returned."""

from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass


@dataclass(frozen=True)
class SecretHit:
    line: int
    kind: str


# These run on files from strangers, and nothing can interrupt a regular expression. So a match may start only at the
# start of a word, or has a limited length: one very long line must not take minutes.
_TOKENS: list[tuple[str, re.Pattern[str]]] = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)")),
    ("API key", re.compile(r"\b(?:sk|pk|rk)(?:-(?=[\w-]{0,200}\d)[\w-]{16,}|_(?:live|test)_\w{10,})")),
    ("AWS key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("Google key", re.compile(r"\bAIza[A-Za-z0-9_-]{30,}")),
    ("Slack token", re.compile(r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}")),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{20,}")),
    ("Groq key", re.compile(r"\bgsk_[A-Za-z0-9]{20,}")),
    ("Tavily key", re.compile(r"\btvly-[A-Za-z0-9-]{16,}")),
    ("Telegram bot token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
    ("JSON web token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,1000}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
]

# A name that ends in key/secret/token/password, then a quoted value:  API_KEY: str = "..."
#   "password": "..."      getenv("API_KEY", "...")      environ["TOKEN"] = "..."
_NAMED = re.compile(
    r"""(?i)(?<![\w.-])[\w.-]*(?:api_?key|secret(?:_?key)?|token|passw(?:or)?d|pwd|access_?key|private_?key|credentials?)
        (?:["']?\]?(?:\s*:\s*[\w\[\]][\w\[\]. |]{0,80}?)?\s*(?:=|:)|["']\s*,)
        \s*[rbu]?(?P<q>["'])(?P<value>[^"'\s{}]{8,})(?P=q)""",
    re.VERBOSE,
)
_URL_PASSWORD = re.compile(r"\b[a-z][a-z0-9+]{0,20}://[^\s:/@\"']+:(?P<value>[^\s@/\"'{}]{3,})@", re.IGNORECASE)
_PLACEHOLDER = re.compile(
    r"(?i)^(?:your|my|xxx|\*+|change|example|placeholder|dummy|insert|replace|enter|todo|<|/|\.|https?:)|"
    r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$"
)


def _blank(text: str) -> str:
    """Same length and same line breaks, so line numbers and columns do not move."""
    return re.sub(r"[^\n]", "*", text)


def mask_secrets(text: str) -> tuple[str, list[SecretHit]]:
    hits: dict[int, str] = {}
    breaks = [match.start() for match in re.finditer("\n", text)]

    def record(start: int, kind: str) -> None:
        hits.setdefault(bisect_left(breaks, start) + 1, kind)

    masked = text
    for kind, pattern in _TOKENS:
        def replace_token(match: re.Match[str], kind: str = kind) -> str:
            record(match.start(), kind)
            return _blank(match.group(0))

        masked = pattern.sub(replace_token, masked)

    def replace_value(match: re.Match[str]) -> str:
        value = match.group("value")
        if _PLACEHOLDER.search(value):
            return match.group(0)
        record(match.start("value"), "password or key")
        offset = match.start("value") - match.start()
        whole = match.group(0)
        return whole[:offset] + "*" * len(value) + whole[offset + len(value):]

    masked = _NAMED.sub(replace_value, masked)
    masked = _URL_PASSWORD.sub(replace_value, masked)
    return masked, [SecretHit(line, kind) for line, kind in sorted(hits.items())]
