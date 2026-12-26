"""All settings in one place. Everything can be overridden with environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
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
    max_repo_bytes: int = 300_000_000
    clone_timeout_s: int = 120
    analysis_timeout_s: int = 120  # after the download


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


def load_settings() -> Settings:
    env = os.environ
    base = Settings()
    dev = env.get("OWNIT_DEV_ORIGIN", "")
    return Settings(
        port=_env_int("OWNIT_PORT", base.port),
        data_dir=Path(env.get("OWNIT_DATA_DIR", str(base.data_dir))),
        web_dir=Path(env.get("OWNIT_WEB_DIR", str(base.web_dir))),
        limits=Limits(analysis_timeout_s=_env_int("OWNIT_ANALYSIS_SECONDS", base.limits.analysis_timeout_s)),
        llm_provider=env.get("OWNIT_LLM", base.llm_provider),
        llm_model=env.get("OWNIT_MODEL", base.llm_model),
        llm_session_token_limit=_env_int("OWNIT_SESSION_TOKENS", base.llm_session_token_limit),
        dev_origins=(dev,) if dev else (),
    )
