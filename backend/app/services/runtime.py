"""Shared runtime container for RAG indexes, retriever, and rate limiter."""

from pathlib import Path

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.rag.embeddings.embedder import build_embedder
from app.rag.ingestion.pipeline import ingest_from_manifest
from app.rag.retrieval.hybrid import HybridRetrieverService
from app.rag.retrieval.lexical_store import LexicalStore
from app.rag.retrieval.vector_store import VectorStore
from app.safety.guards import SlidingWindowRateLimiter


class AppRuntime:
    """Holds singleton RAG index handles and rate limiter for the current process."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.embedder = build_embedder(settings.embedding_backend, settings.embedding_model)
        self.vector_store = VectorStore(settings.chroma_path, self.embedder)
        self.lexical_store = LexicalStore()
        self.retriever = HybridRetrieverService(
            vector_store=self.vector_store,
            lexical_store=self.lexical_store,
        )
        self.rate_limiter = SlidingWindowRateLimiter(
            max_requests=settings.rate_limit_per_minute,
            window_seconds=60.0,
        )
        self.seeded = False

    def sync_lexical(self, db: Session) -> int:
        return self.lexical_store.rebuild(db)


_runtime: AppRuntime | None = None


def get_runtime() -> AppRuntime:
    """Return lazily initialized AppRuntime singleton."""
    global _runtime
    if _runtime is None:
        _runtime = AppRuntime(get_settings())
    return _runtime


def reset_runtime(settings: Settings | None = None) -> AppRuntime:
    """Reset runtime singleton (used in tests with temporary paths)."""
    global _runtime
    _runtime = AppRuntime(settings or get_settings())
    return _runtime


def resolve_repo_root() -> Path:
    """Locate repository root relative to backend/app/services/runtime.py."""
    return Path(__file__).resolve().parents[3]


def seed_default_corpus_if_empty(db: Session, runtime: AppRuntime) -> None:
    """Populate approved manifest & fixtures if no sources exist yet."""
    from sqlalchemy import func, select

    from app.models.entities import Source

    count = db.scalar(select(func.count()).select_from(Source)) or 0
    if count == 0:
        repo_root = resolve_repo_root()
        manifest_path = repo_root / "datasets" / "manifests" / "approved_sources.yaml"
        if manifest_path.exists():
            ingest_from_manifest(
                db,
                manifest_path=manifest_path,
                repo_root=repo_root,
                vector_store=runtime.vector_store,
                lexical_store=runtime.lexical_store,
            )
    else:
        runtime.sync_lexical(db)
    runtime.seeded = True
