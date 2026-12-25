from typing import TypedDict


class QAState(TypedDict, total=False):
    question: str
    chunks: list[dict]
    rewrites: int
    answer: str
