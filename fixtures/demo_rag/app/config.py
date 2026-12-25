import os

DATA_DIR = os.getenv("DATA_DIR", "data")

# Splitting
CHUNK_SIZE = 220
CHUNK_OVERLAP = 40

# Retrieval
TOP_K = 4
MIN_SCORE = 0.12
MAX_REWRITES = 1

# Model
MODEL_NAME = "campus-small"
TEMPERATURE = 0.2
LLM_API_KEY = "sk-campus-4f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c"
