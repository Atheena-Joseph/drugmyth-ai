"""Hybrid semantic + lexical retrieval using Reciprocal Rank Fusion (RRF)."""

from sqlalchemy.orm import Session

from app.rag.retrieval.lexical_store import IndexedChunkMeta, LexicalStore
from app.rag.retrieval.vector_store import VectorStore
from app.schemas.interfaces import RetrievedChunk


class HybridRetrieverService:
    """Fuses ChromaDB semantic vectors and BM25 lexical matches via RRF."""

    def __init__(
        self,
        *,
        vector_store: VectorStore,
        lexical_store: LexicalStore,
        rrf_k: int = 60,
    ) -> None:
        self._vector = vector_store
        self._lexical = lexical_store
        self._rrf_k = rrf_k

    def refresh_lexical(self, db: Session) -> int:
        """Sync lexical store with current database chunks."""
        return self._lexical.rebuild(db)

    def search(
        self,
        query: str,
        *,
        top_k: int = 8,
        language: str | None = None,
        mode: str = "hybrid",
    ) -> list[RetrievedChunk]:
        """Execute semantic, lexical, or hybrid RRF search returning traceable chunks."""
        if not query.strip():
            return []

        candidate_k = max(top_k * 2, 12)
        semantic_hits = (
            self._vector.query(query, top_k=candidate_k, language=language)
            if mode in {"hybrid", "semantic"}
            else []
        )
        lexical_hits = (
            self._lexical.query(query, top_k=candidate_k, language=language)
            if mode in {"hybrid", "lexical"}
            else []
        )

        rrf_scores: dict[str, float] = {}
        sem_ranks: dict[str, int] = {}
        lex_ranks: dict[str, int] = {}
        sem_sims: dict[str, float] = {}

        for rank, (cid, sim) in enumerate(semantic_hits, start=1):
            sem_ranks[cid] = rank
            sem_sims[cid] = sim
            # Only include semantic hit if similarity passes minimal noise floor or lexical agrees
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (self._rrf_k + rank))

        for rank, (cid, _bm25) in enumerate(lexical_hits, start=1):
            lex_ranks[cid] = rank
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (self._rrf_k + rank))

        sorted_ids = sorted(
            rrf_scores.keys(),
            key=lambda cid: rrf_scores[cid],
            reverse=True,
        )

        results: list[RetrievedChunk] = []
        seen_texts: set[str] = set()
        for cid in sorted_ids:
            meta: IndexedChunkMeta | None = self._lexical.get_meta(cid)
            if meta is None:
                continue
            # Filter out weak vector-only noise when there is zero lexical overlap and low cosine sim
            if cid not in lex_ranks and sem_sims.get(cid, 0.0) < 0.20:
                continue
            norm_text = " ".join(meta.text.lower().split())[:200]
            if norm_text in seen_texts:
                continue
            seen_texts.add(norm_text)

            results.append(
                RetrievedChunk(
                    chunk_id=meta.chunk_id,
                    document_id=meta.document_id,
                    source_id=meta.source_id,
                    title=meta.title,
                    organization=meta.organization,
                    url=meta.url,
                    language=meta.language,
                    page_or_section=meta.page_or_section,
                    date=meta.date,
                    text=meta.text,
                    relevance_score=round(rrf_scores[cid], 6),
                )
            )
            if len(results) >= top_k:
                break

        return results
