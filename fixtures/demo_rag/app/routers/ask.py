from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.feedback import save_feedback
from app.graph.build import qa_graph
from app.rag.retriever import retrieve

router = APIRouter()


class Question(BaseModel):
    question: str = Field(min_length=3)


class Feedback(Question):
    helpful: bool


def list_sources(chunks: list[dict]) -> list[str]:
    return sorted({chunk["source"] for chunk in chunks})


@router.post("/ask")
async def answer_question(body: Question):
    result = qa_graph.invoke({"question": body.question})
    return {"answer": result["answer"], "sources": list_sources(result["chunks"])}


@router.get("/search")
def search(q: str):
    return {"results": retrieve(q)}


@router.post("/feedback")
def give_feedback(body: Feedback):
    try:
        save_feedback(body.question, body.helpful)
    except OSError:
        return {"saved": False}
    return {"saved": True}
