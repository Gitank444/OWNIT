from app.config import MIN_SCORE
from app.rag.store import store


def retrieve(question: str, k: int = 8) -> list[dict]:
    """Return the best chunks for a question, without the very weak ones."""
    matches = store.search(question, k)
    return [
        {"text": document.page_content, "source": document.metadata["source"], "score": round(score, 3)}
        for score, document in matches
        if score >= MIN_SCORE
    ]
