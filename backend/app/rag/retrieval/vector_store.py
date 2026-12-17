"""ChromaDB persistent vector store wrapper."""

import logging
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.rag.embeddings.embedder import EmbeddingProvider

# Suppress posthog mismatch warning noise when anonymized_telemetry=False
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)

COLLECTION_NAME = "drugmyth_chunks"


class VectorStore:
    """Manages persistent ChromaDB vectors with retrieval eligibility filters."""

    def __init__(self, persist_path: str, embedder: EmbeddingProvider) -> None:
        Path(persist_path).mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=persist_path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self._embedder = embedder

    def upsert_chunks(
        self,
        *,
        chunk_ids: list[str],
        texts: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        """Upsert chunk embeddings and metadata idempotently."""
        if not chunk_ids:
            return
        embeddings = self._embedder.embed_texts(texts)
        self._collection.upsert(
            ids=chunk_ids,
            documents=texts,
            embeddings=embeddings,  # type: ignore[arg-type]
            metadatas=metadatas,  # type: ignore[arg-type]
        )

    def set_eligibility(self, chunk_ids: list[str], eligible: bool) -> None:
        """Update retrieval_eligible metadata on existing chunks (e.g., superseded/disabled)."""
        if not chunk_ids:
            return
        existing = self._collection.get(ids=chunk_ids, include=["metadatas"])  # type: ignore[list-item]
        found_ids: list[str] = existing.get("ids") or []
        found_metas: list[dict[str, Any]] = existing.get("metadatas") or []  # type: ignore[assignment]
        if not found_ids:
            return
        updated_metas: list[dict[str, Any]] = []
        for meta in found_metas:
            copied = dict(meta or {})
            copied["retrieval_eligible"] = eligible
            updated_metas.append(copied)
        self._collection.update(ids=found_ids, metadatas=updated_metas)  # type: ignore[arg-type]

    def delete_chunks(self, chunk_ids: list[str]) -> None:
        """Delete chunks by ID."""
        if not chunk_ids:
            return
        self._collection.delete(ids=chunk_ids)

    def query(
        self,
        query_text: str,
        *,
        top_k: int = 10,
        language: str | None = None,
    ) -> list[tuple[str, float]]:
        """Query eligible chunks returning (chunk_id, similarity_score)."""
        total = self._collection.count()
        if total == 0:
            return []

        where_filter: dict[str, Any]
        if language and language not in {"auto", "manglish"}:
            where_filter = {
                "$and": [
                    {"retrieval_eligible": True},
                    {"language": language},
                ]
            }
        else:
            where_filter = {"retrieval_eligible": True}

        q_vec = self._embedder.embed_texts([query_text])
        result = self._collection.query(
            query_embeddings=q_vec,  # type: ignore[arg-type]
            n_results=min(top_k, total),
            where=where_filter,
            include=["distances"],  # type: ignore[list-item]
        )
        ids = (result.get("ids") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        scored: list[tuple[str, float]] = []
        for cid, dist in zip(ids, distances, strict=False):
            # Cosine distance in [0, 2]; convert to bounded similarity in [0, 1]
            sim = max(0.0, 1.0 - float(dist))
            scored.append((cid, sim))
        return scored
