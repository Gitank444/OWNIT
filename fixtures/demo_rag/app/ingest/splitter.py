from langchain_core.documents import Document

from app.config import CHUNK_OVERLAP, CHUNK_SIZE


def split_text(text: str, size: int, overlap: int) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + size])
        start += size - overlap
    return chunks


def split_documents(documents: list[Document]) -> list[Document]:
    chunks = []
    for document in documents:
        for part in split_text(document.page_content, CHUNK_SIZE, CHUNK_OVERLAP):
            chunks.append(Document(page_content=part, metadata=document.metadata))
    return chunks
