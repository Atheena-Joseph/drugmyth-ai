"""Multilingual CPU-capable embedding providers."""

import hashlib
import math
import re
from typing import Protocol

_TOKEN_RE = re.compile(r"[\u0D00-\u0D7F]+|[A-Za-z0-9]+")


def tokenize_multilingual(text: str) -> list[str]:
    """Tokenize English, Malayalam Unicode (preserving vowel signs), and Manglish."""
    return _TOKEN_RE.findall(text.lower())


class EmbeddingProvider(Protocol):
    """Protocol for dense text embedders."""

    @property
    def dimension(self) -> int:
        """Vector dimensionality."""
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts into L2-normalized dense vectors."""
        ...


class MultilingualHashEmbedder:
    """Deterministic zero-download multilingual n-gram + token projection embedder.

    Uses signed feature hashing over word tokens and character 3-5 grams so that
    English, Malayalam Unicode, and Romanized Manglish spelling variants map into
    a shared dense vector space cleanly on CPU without large model downloads.
    """

    def __init__(self, dim: int = 256) -> None:
        self._dim = dim

    @property
    def dimension(self) -> int:
        return self._dim

    def _hash_feature(self, feat: str, weight: float, vec: list[float]) -> None:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % self._dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    def embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = tokenize_multilingual(text)
        for tok in tokens:
            self._hash_feature(f"w:{tok}", 2.0, vec)
            padded = f"^{tok}$"
            for n in (3, 4, 5):
                if len(padded) >= n:
                    for i in range(len(padded) - n + 1):
                        self._hash_feature(f"c{n}:{padded[i : i + n]}", 0.6, vec)

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_one(t) for t in texts]


class SentenceTransformerEmbedder:
    """Optional HuggingFace SentenceTransformers backend (lazy-loaded)."""

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]

        self._model = SentenceTransformer(model_name, device="cpu")
        self._dim = int(self._model.get_sentence_embedding_dimension())

    @property
    def dimension(self) -> int:
        return self._dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vecs = self._model.encode(texts, normalize_embeddings=True)
        return [[float(x) for x in row] for row in vecs]


def build_embedder(backend: str, model_name: str) -> EmbeddingProvider:
    """Factory selecting configured embedding provider."""
    if backend == "sentence_transformers":
        return SentenceTransformerEmbedder(model_name)
    return MultilingualHashEmbedder()
