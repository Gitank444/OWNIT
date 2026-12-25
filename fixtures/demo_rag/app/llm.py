import re

from app.config import LLM_API_KEY, MODEL_NAME, TEMPERATURE


class CampusModel:
    """Stands in for a hosted model. It picks the note that shares the most words."""

    def __init__(self, name: str, api_key: str, temperature: float):
        self.name = name
        self.api_key = api_key
        self.temperature = temperature

    def generate(self, prompt: str) -> str:
        notes, _, question = prompt.partition("Question:")
        wanted = set(re.findall(r"[a-z]{4,}", question.lower()))
        sentences = re.split(r"(?<=[.])\s+", notes)
        best = max(sentences, key=lambda s: len(wanted & set(re.findall(r"[a-z]{4,}", s.lower()))))
        return best.strip()


model = CampusModel(MODEL_NAME, LLM_API_KEY, TEMPERATURE)


def ask_model(prompt: str) -> str:
    return model.generate(prompt)
