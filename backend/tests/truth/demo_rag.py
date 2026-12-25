"""Expected facts for fixtures/demo_rag, written by reading the code (not by copying analyser output)."""

_N: set[str] = set()
_NODES, _STORE = "app/graph/nodes.py::", "app/rag/store.py::"
_EMB, _ASK, _DOC = "app/rag/embeddings.py::", "app/routers/ask.py::", "app/routers/documents.py::"
GRAPH = "graph:app/graph/build.py::graph"

ENDPOINTS = {
    "GET /health": "app/main.py::health",
    "POST /ask": _ASK + "answer_question",
    "GET /search": _ASK + "search",
    "POST /feedback": _ASK + "give_feedback",
    "GET /documents": _DOC + "list_documents",
    "POST /documents": _DOC + "add_document",
}
ALL = set(ENDPOINTS)

CERTAIN_CALLS = {
    "app/ingest/loader.py::load_documents": {"app/ingest/loader.py::read_file"},
    "app/ingest/splitter.py::split_documents": {"app/ingest/splitter.py::split_text"},
    _EMB + "HashEmbedder.embed_query": {_EMB + "tokenize"},
    _EMB + "HashEmbedder.embed_documents": {_EMB + "HashEmbedder.embed_query"},
    _STORE + "VectorStore.__init__": {_EMB + "HashEmbedder"},
    _STORE + "VectorStore.add": {_EMB + "HashEmbedder.embed_documents"},
    _STORE + "VectorStore.search": {_EMB + "HashEmbedder.embed_query", _STORE + "cosine"},
    "app/rag/store.py": {_STORE + "VectorStore", _STORE + "VectorStore.__init__"},
    _STORE + "build_index": {
        _STORE + "VectorStore.add", "app/ingest/splitter.py::split_documents",
        "app/ingest/loader.py::load_documents",
    },
    "app/rag/retriever.py::retrieve": {_STORE + "VectorStore.search"},
    "app/rag/prompts.py::build_prompt": {"app/rag/prompts.py::format_context"},
    "app/llm.py": {"app/llm.py::CampusModel", "app/llm.py::CampusModel.__init__"},
    "app/llm.py::ask_model": {"app/llm.py::CampusModel.generate"},
    _NODES + "retrieve_node": {"app/rag/retriever.py::retrieve"},
    _NODES + "rewrite_node": {_NODES + "expand_words"},
    _NODES + "generate_node": {"app/rag/prompts.py::build_prompt", "app/llm.py::ask_model"},
    "app/graph/build.py": {"app/graph/build.py::build_graph"},
    "app/feedback.py::save_feedback": {"app/feedback.py::make_record"},
    _ASK + "answer_question": {GRAPH, _ASK + "list_sources"},
    _ASK + "search": {"app/rag/retriever.py::retrieve"},
    _ASK + "give_feedback": {"app/feedback.py::save_feedback"},
    _DOC + "list_documents": {_STORE + "VectorStore.sources"},
    _DOC + "add_document": {_STORE + "VectorStore.add", "app/ingest/splitter.py::split_documents"},
    "app/main.py::lifespan": {_STORE + "build_index"},
    "scripts/rebuild_index.py::main": {_STORE + "build_index"},
    "main:scripts/rebuild_index.py": {"scripts/rebuild_index.py::main"},
    "tests/test_splitter.py::test_split_text_covers_everything": {"app/ingest/splitter.py::split_text"},
}
POSSIBLE_CALLS: dict[str, set[str]] = {}

DEPENDS = {
    (_DOC + "list_documents", _DOC + "get_store"),
    (_DOC + "add_document", _DOC + "get_store"),
}
INHERITS = {("app/routers/ask.py::Feedback", "app/routers/ask.py::Question")}

LG_NODES = {
    "retrieve": _NODES + "retrieve_node", "grade": _NODES + "grade_node", "rewrite": _NODES + "rewrite_node",
    "generate": _NODES + "generate_node", "give_up": _NODES + "give_up_node",
}
LG_ROUTERS = {"grade": _NODES + "route_after_grade"}
LG_NEXT = {
    ("START", "retrieve"), ("retrieve", "grade"), ("grade", "generate"), ("grade", "rewrite"),
    ("grade", "give_up"), ("rewrite", "retrieve"), ("generate", "END"), ("give_up", "END"),
}

FILE_IMPORTS = {
    "app/graph/build.py": {
        "app/__init__.py", "app/graph/__init__.py", "app/graph/nodes.py", "app/graph/state.py",
    },
    "app/rag/retriever.py": {"app/__init__.py", "app/config.py", "app/rag/__init__.py", "app/rag/store.py"},
}

FLOWS = {
    "GET /search": [
        _ASK + "search", "app/rag/retriever.py::retrieve", _STORE + "VectorStore.search",
        _EMB + "HashEmbedder.embed_query", _EMB + "tokenize", _STORE + "cosine",
    ],
    "POST /ask": [
        _ASK + "answer_question", GRAPH, _NODES + "retrieve_node", "app/rag/retriever.py::retrieve",
        _STORE + "VectorStore.search", _EMB + "HashEmbedder.embed_query", _EMB + "tokenize", _STORE + "cosine",
        _NODES + "grade_node", _NODES + "route_after_grade",
        _NODES + "generate_node", "app/rag/prompts.py::build_prompt", "app/rag/prompts.py::format_context",
        "app/llm.py::ask_model", "app/llm.py::CampusModel.generate",
        _NODES + "rewrite_node", _NODES + "expand_words", _NODES + "give_up_node",
        _ASK + "list_sources",
    ],
}

# (caller, function, parameter): value that is really passed
VALUES = {
    ("app/ingest/splitter.py::split_documents", "app/ingest/splitter.py::split_text", "size"): "220",
    ("app/ingest/splitter.py::split_documents", "app/ingest/splitter.py::split_text", "overlap"): "40",
    (_NODES + "retrieve_node", "app/rag/retriever.py::retrieve", "k"): "4",
}

_RAG = {"POST /ask", "GET /search"}
_CHAIN = {"app/graph/nodes.py", "app/graph/build.py", "app/routers/ask.py", "app/main.py"}
IMPACT = {
    ("crash", "app/rag/retriever.py::retrieve"): (_RAG, _N, _N, _N),
    ("crash", "app/rag/prompts.py::build_prompt"): (_N, {"POST /ask"}, _N, _N),  # only on the generate route
    ("crash", _NODES + "give_up_node"): (_N, {"POST /ask"}, _N, _N),
    ("crash", _NODES + "grade_node"): ({"POST /ask"}, _N, _N, _N),
    ("crash", _NODES + "route_after_grade"): ({"POST /ask"}, _N, _N, _N),
    ("crash", "app/feedback.py::save_feedback"): (_N, {"POST /feedback"}, _N, _N),
    ("crash", _ASK + "list_sources"): ({"POST /ask"}, _N, _N, _N),
    # Searching always embeds the question. At startup it only runs if there are documents.
    ("crash", _EMB + "tokenize"): (_RAG, ALL - _RAG, _N, _N),
    ("crash", "app/ingest/loader.py::load_documents"): (ALL, _N, _N, _N),
    ("crash", _DOC + "get_store"): ({"GET /documents", "POST /documents"}, _N, _N, _N),
    ("crash", _EMB + "HashEmbedder.embed_documents"): (ALL, _N, _N, _N),
    # build_graph() runs while build.py is being imported.
    ("crash", "app/graph/build.py::build_graph"): (
        ALL, _N, {"app/graph/build.py", "app/routers/ask.py", "app/main.py"}, _N,
    ),
    ("delete", "app/rag/retriever.py::retrieve"): (ALL, _N, _CHAIN, _N),
    ("delete", _NODES + "grade_node"): (
        ALL, _N, {"app/graph/build.py", "app/routers/ask.py", "app/main.py"}, _N,
    ),
    ("delete", _EMB + "tokenize"): (_RAG, ALL - _RAG, _N, _N),
    ("delete", "app/graph/state.py::QAState"): (ALL, _N, _CHAIN, _N),
    ("signature", "app/rag/retriever.py::retrieve"): (_RAG, _N, _N, _N),
    ("signature", _NODES + "retrieve_node"): ({"POST /ask"}, _N, _N, _N),
    ("signature", _ASK + "answer_question"): ({"POST /ask"}, _N, _N, _N),
    ("signature", "app/llm.py::CampusModel.__init__"): (ALL, _N, {"app/llm.py"} | _CHAIN, _N),
    ("signature", _STORE + "cosine"): (_N, _RAG, _N, _N),
    ("signature", _STORE + "build_index"): (ALL, _N, _N, _N),
}
