"""Recognise RAG stages and service libraries from the calls a project really makes."""

from __future__ import annotations

import re

STAGES = ["load", "split", "embed", "store", "retrieve", "prompt", "model"]

# A call that sends a request to a language model.
CALLS_MODEL = (
    r"(chat\.completions\.create|completions\.create|responses\.create|messages\.(create|stream)|"
    r"generate_content|litellm\.a?completion|ollama\.(chat|generate))$|"
    r"\.(Chat[A-Z]\w+|init_chat_model|HuggingFacePipeline|OllamaLLM|OpenAI)\(\)"
    r"(\.(bind_tools|with_structured_output)\(\))?\.(a?invoke|a?stream|a?batch)$"
)

_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("load", re.compile(r"(Loader|PdfReader|SimpleDirectoryReader)\(?\)?$|DocumentConverter")),
    ("split", re.compile(r"(TextSplitter|SentenceSplitter|split_documents|split_text|from_tiktoken_encoder)$")),
    ("embed", re.compile(r"(Embeddings?|SentenceTransformer|embeddings\.create|embed_documents|embed_query|"
                         r"embed_content|TextEmbedding)$")),
    ("retrieve", re.compile(r"(as_retriever|similarity_search\w*|max_marginal_relevance_search|query_points|"
                            r"get_relevant_documents|as_query_engine|Retriever|CrossEncoder)$|"
                            r"^(chromadb|faiss|pinecone|qdrant_client|weaviate)\..*\.(query|search)$")),
    ("store", re.compile(r"^langchain\w*\..*\b(Chroma|FAISS|Pinecone\w*|Qdrant\w*|Weaviate\w*|InMemoryVectorStore|"
                         r"PGVector|Milvus)(\.(from_\w+|load_local))?$|^chromadb\.\w*Client$|"
                         r"^faiss\.(Index\w*|read_index)|VectorStoreIndex")),
    ("prompt", re.compile(r"PromptTemplate(\.from_\w+)?$|hub\.pull$")),
    ("model", re.compile(r"\.(Chat(OpenAI|Anthropic|Groq|Ollama|GoogleGenerativeAI|Mistral\w*|Cohere|HuggingFace)|"
                         r"init_chat_model|OllamaLLM)$|" + CALLS_MODEL)),
]

SERVICES = {
    "database": {"sqlite3", "sqlalchemy", "sqlmodel", "psycopg", "psycopg2", "asyncpg", "pymongo", "motor", "redis",
                 "supabase", "peewee", "tortoise", "aiosqlite", "databases", "pymysql", "mysql", "firebase_admin",
                 "boto3", "beanie", "neo4j", "duckdb"},
    "vector store": {"chromadb", "faiss", "pinecone", "qdrant_client", "weaviate", "lancedb", "langchain_chroma",
                     "langchain_pinecone", "langchain_qdrant", "pgvector", "milvus", "pymilvus"},
    "http": {"requests", "httpx", "aiohttp", "urllib", "urllib3", "http", "tavily", "websockets", "smtplib",
             "duckduckgo_search", "serpapi", "bs4", "selenium", "playwright"},
    "model": {"openai", "anthropic", "groq", "litellm", "ollama", "google.generativeai", "google.genai", "cohere",
              "mistralai", "transformers", "sentence_transformers", "langchain_openai", "langchain_anthropic",
              "langchain_groq", "langchain_ollama", "langchain_google_genai", "langchain_huggingface", "together",
              "huggingface_hub", "langchain_mistralai", "langchain_cohere", "replicate"},
}


def stage_of(ref: str) -> str | None:
    """The RAG stage of an outside call, for example langchain_openai.OpenAIEmbeddings -> embed."""
    text = ref.replace("()", "") if ref.endswith("()") else ref
    if ref.startswith(("re.", "str.", "?", "torch", "tensorflow", "keras", "jax", "flax", "jinja2")):
        return None  # torch.nn.Embedding and DataLoader are not RAG stages
    for stage, pattern in _RULES:
        if pattern.search(text):
            return stage
    return None


def calls_model(ref: str) -> bool:
    return re.search(CALLS_MODEL, ref.removesuffix("()")) is not None


def service_of(package: str) -> str | None:
    for service, names in SERVICES.items():
        if package in names:
            return service
    return None


_OWN_NAMES: list[tuple[str, re.Pattern[str]]] = [
    ("load", re.compile(r"^(load|read)_.*(doc|file|pdf|page|text|corpus)")),
    ("split", re.compile(r"(^|_)(split|chunk)")),
    ("embed", re.compile(r"(^|_)embed")),
    ("retrieve", re.compile(r"^(retrieve|similarity_search|search_(docs|documents|chunks|index))")),
    ("prompt", re.compile(r"(build|make|create|format)_.*prompt")),
    ("model", re.compile(r"^(ask|call|query)_(model|llm|gpt|openai|claude|gemini)$|^generate_(answer|response)$")),
]


def own_stage(name: str) -> str | None:
    """A guess for the project's own functions, from the name. Always shown as "possible"."""
    for stage, pattern in _OWN_NAMES:
        if pattern.search(name):
            return stage
    return None
