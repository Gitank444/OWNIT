from langchain_core.documents import Document

from app.config import DATA_DIR
from app.ingest.loader import load_documents
from app.ingest.splitter import split_documents
from app.rag.embeddings import HashEmbedder


def cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


class VectorStore:
    def __init__(self):
        self.embedder = HashEmbedder()
        self.rows: list[tuple[list[float], Document]] = []

    def add(self, documents: list[Document]) -> int:
        vectors = self.embedder.embed_documents([doc.page_content for doc in documents])
        self.rows.extend(zip(vectors, documents))
        return len(documents)

    def search(self, question: str, k: int) -> list[tuple[float, Document]]:
        query = self.embedder.embed_query(question)
        scored = [(cosine(query, vector), document) for vector, document in self.rows]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return scored[:k]

    def sources(self) -> list[str]:
        return sorted({document.metadata["source"] for _, document in self.rows})


store = VectorStore()


def build_index() -> int:
    store.rows.clear()
    return store.add(split_documents(load_documents(DATA_DIR)))
