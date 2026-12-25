from fastapi import APIRouter, Depends
from langchain_core.documents import Document
from pydantic import BaseModel

from app.ingest.splitter import split_documents
from app.rag.store import VectorStore, store

router = APIRouter(prefix="/documents")


class NewDocument(BaseModel):
    title: str
    text: str


def get_store() -> VectorStore:
    return store


@router.get("")
def list_documents(db: VectorStore = Depends(get_store)):
    return {"documents": db.sources()}


@router.post("", status_code=201)
def add_document(body: NewDocument, db: VectorStore = Depends(get_store)):
    document = Document(page_content=body.text, metadata={"source": body.title})
    return {"chunks": db.add(split_documents([document]))}
