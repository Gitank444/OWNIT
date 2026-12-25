SYSTEM = "You are a helpful campus assistant. Answer only from the notes."


def format_context(chunks: list[dict]) -> str:
    return "\n---\n".join(f"[{chunk['source']}] {chunk['text']}" for chunk in chunks)


def build_prompt(question: str, chunks: list[dict]) -> str:
    context = format_context(chunks)
    return f"{SYSTEM}\n\nNotes:\n{context}\n\nQuestion: {question}\nAnswer:"
