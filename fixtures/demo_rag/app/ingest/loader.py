from pathlib import Path

from langchain_core.documents import Document


def read_file(path: Path) -> Document:
    text = path.read_text(encoding="utf-8")
    return Document(page_content=text, metadata={"source": path.name})


def load_documents(folder: str) -> list[Document]:
    paths = sorted(Path(folder).glob("*.md"))
    return [read_file(path) for path in paths]
