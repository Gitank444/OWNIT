import math
import re
import zlib

from langchain_core.embeddings import Embeddings

SIZE = 256
STOP_WORDS = {"the", "a", "an", "is", "are", "to", "of", "in", "for", "and", "i", "can", "what", "when", "do"}


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [word for word in words if word not in STOP_WORDS]


class HashEmbedder(Embeddings):
    """Turns text into a vector by counting hashed words. Offline and very simple."""

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * SIZE
        for token in tokenize(text):
            vector[zlib.crc32(token.encode()) % SIZE] += 1.0
        length = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / length for value in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]
