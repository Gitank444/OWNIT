"""All settings in one place. Everything can be overridden with environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "")
    return int(raw) if raw.isdigit() else default


@dataclass(frozen=True)
class Limits:
    max_files: int = 4000
    max_python_files: int = 1500
    max_file_bytes: int = 1_000_000
    max_words: int | None = None  # words and signs of all Python files together: this decides the memory we need
    max_repo_bytes: int = 300_000_000
    clone_timeout_s: int = 120
    analysis_timeout_s: int = 120  # after the download
    cached_projects: int = 3
    cached_parts: int | None = None  # nodes and links of all projects in memory
    # Only for the public website
    waiting: int = 5
    projects_per_visitor: int = 5
    projects_in_all: int = 1000
    days_kept: int = 30


# A small rented computer that strangers share.
PUBLIC_LIMITS = Limits(max_files=3000, max_python_files=400, max_file_bytes=300_000, max_words=250_000,
                       max_repo_bytes=80_000_000, clone_timeout_s=90, analysis_timeout_s=240, cached_projects=8,
                       cached_parts=60_000)


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8321
    data_dir: Path = ROOT / "data"
    web_dir: Path = ROOT / "frontend" / "dist"
    demo_dir: Path = ROOT / "fixtures" / "demo_rag"
    limits: Limits = field(default_factory=Limits)
    # Mentor (optional): auto, claude, off or fake. "auto" uses Claude when ANTHROPIC_API_KEY is set, otherwise it is
    # off. "claude" also accepts a sign-in made with `ant auth login`.
    llm_provider: str = "auto"
    llm_model: str = "claude-opus-5-6"
    llm_max_output_tokens: int = 16_000  # thinking counts too
    llm_timeout_s: float = 180.0
    llm_max_steps: int = 6
    llm_session_token_limit: int = 200_000
    # Extra browser origins that may call the API. Only used by the dev server.
    dev_origins: tuple[str, ...] = ()
    # The public website: every visitor has their own projects, folders cannot be opened, and AI help is off.
    public: bool = False
    public_hosts: tuple[str, ...] = ()


def load_settings() -> Settings:
    env = os.environ
    base = Settings()
    dev = env.get("OWNIT_DEV_ORIGIN", "")
    public = env.get("OWNIT_PUBLIC", "") == "1"
    limits = PUBLIC_LIMITS if public else base.limits
    hosts = f"{env.get('OWNIT_HOSTS', '')},{env.get('RENDER_EXTERNAL_HOSTNAME', '')}".lower().split(",")
    return Settings(
        host="0.0.0.0" if public else base.host,
        port=_env_int("OWNIT_PORT", _env_int("PORT", base.port) if public else base.port),
        data_dir=Path(env.get("OWNIT_DATA_DIR", str(base.data_dir))),
        web_dir=Path(env.get("OWNIT_WEB_DIR", str(base.web_dir))),
        limits=replace(limits, analysis_timeout_s=_env_int("OWNIT_ANALYSIS_SECONDS", limits.analysis_timeout_s)),
        llm_provider="off" if public else env.get("OWNIT_LLM", base.llm_provider),
        llm_model=env.get("OWNIT_MODEL", base.llm_model),
        llm_session_token_limit=_env_int("OWNIT_SESSION_TOKENS", base.llm_session_token_limit),
        dev_origins=(dev,) if dev and not public else (),
        public=public,
        public_hosts=tuple(h.strip() for h in hosts if h.strip()),
    )
