import json
from datetime import datetime
from pathlib import Path

FEEDBACK_FILE = Path("feedback.jsonl")


def make_record(question: str, helpful: bool) -> dict:
    return {"question": question, "helpful": helpful, "at": datetime.now().isoformat()}


def save_feedback(question: str, helpful: bool) -> None:
    record = make_record(question, helpful)
    with FEEDBACK_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")
