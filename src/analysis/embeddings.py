from __future__ import annotations

import hashlib
import math

DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384


class Embedder:
    def __init__(self, model_name: str = DEFAULT_EMBEDDING_MODEL, allow_fallback: bool = True):
        self.model_name = model_name
        self.allow_fallback = allow_fallback
        self._model = None

    def _load_model(self):
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
            return self._model
        except Exception:
            if not self.allow_fallback:
                raise
            self._model = False
            return None

    def encode(self, texts: list[str]) -> list[list[float]]:
        model = self._load_model()
        if model:
            vectors = model.encode(texts, normalize_embeddings=True)
            return [list(map(float, vector)) for vector in vectors]
        return [hash_embedding(text) for text in texts]


def hash_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    vector = [0.0] * dim
    for token in text.lower().split():
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[idx] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    if not norm:
        return vector
    return [value / norm for value in vector]
