"""Check how well the AI grades interview answers: python -m ownit.mentor.evaluate

It compares grades with a hand-written golden set. It costs money with a real key, so it always asks first.
"""

from __future__ import annotations

import sys
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from ownit.config import ROOT, load_settings
from ownit.mentor.mentor import Mentor
from ownit.mentor.provider import MentorError, Provider, create
from ownit.project import Library
from ownit.store import Store

GOLDEN = ROOT / "backend" / "evals" / "golden.toml"


def load_golden(path: Path = GOLDEN) -> list[dict[str, Any]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [{"question": q, **a} for q in data["question"] for a in q["answer"]]


def evaluate(provider: Provider | None = None, ask: Callable[[str], str] = input,
             say: Callable[[str], None] = print) -> int:
    settings = load_settings()
    provider = provider or create(settings)
    if provider is None:
        say("No AI provider is set up. Set ANTHROPIC_API_KEY, or OWNIT_LLM=claude after `ant auth login`.")
        return 2
    cases = load_golden()
    most = len(cases) * (settings.llm_max_steps + 2)
    say(f"{provider.name}, model {provider.model}: {len(cases)} answers to grade.")
    say(f"This makes at least {len(cases)} and at most {most} calls, and stops at "
        f"{settings.llm_session_token_limit:,} tokens. You pay for them.")
    if ask("Type yes to start: ").strip().lower() != "yes":
        say("Stopped. Nothing was sent.")
        return 1
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        store = Store(Path(folder))
        project = Library(replace(settings, data_dir=Path(folder)), store).add("demo", "")
        mentor = Mentor(settings, store, provider)
        mentor.consent(project, True)
        return _grade_all(mentor, project, cases, say)


def _grade_all(mentor: Mentor, project: Any, cases: list[dict[str, Any]], say: Callable[[str], None]) -> int:
    good = 0
    for case in cases:
        question = case["question"]
        turn = {"rubric": [{"text": p, "file": "", "line": 0} for p in question["points"]]}
        label = f"{question['id']:14} {case['kind']:20}"
        try:
            score = mentor.grade(project, turn, question["text"], case["text"])["score"]
        except MentorError as error:
            say(f"ERROR {label} {error.message}")
            if error.code in {"limit", "no_key"}:
                break
            continue
        fits = case["low"] <= score <= case["high"]
        good += fits
        say(f"{'ok   ' if fits else 'WRONG'} {label} {score:.2f}, expected {case['low']:.2f} to {case['high']:.2f}")
    say(f"{good} of {len(cases)} grades are in the expected range. {mentor.used:,} tokens used.")
    return 0 if good == len(cases) else 1


if __name__ == "__main__":
    sys.exit(evaluate())
