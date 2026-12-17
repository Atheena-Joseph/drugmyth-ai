"""BM25 lexical retriever over eligible database chunks."""

from dataclasses import dataclass

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Chunk, Document, Source
from app.rag.embeddings.embedder import tokenize_multilingual


@dataclass(frozen=True)
class IndexedChunkMeta:
    """Metadata needed for lexical retrieval and traceable citation construction."""

    chunk_id: str
    document_id: str
    source_id: str
    title: str
    organization: str
    url: str
    language: str
    jurisdiction: str
    source_group_id: str
    source_quality_score: float
    page_or_section: str
    date: str | None
    text: str


class LexicalStore:
    """In-memory BM25 index synced cleanly from eligible SQLite chunks."""

    def __init__(self) -> None:
        self._bm25: BM25Okapi | None = None
        self._records: list[IndexedChunkMeta] = []
        self._by_id: dict[str, IndexedChunkMeta] = {}

    def rebuild(self, db: Session) -> int:
        """Rebuild BM25 corpus from all currently eligible, approved, enabled chunks."""
        stmt = (
            select(Chunk, Document, Source)
            .join(Document, Chunk.document_id == Document.id)
            .join(Source, Document.source_id == Source.id)
            .where(
                Chunk.retrieval_eligible.is_(True),
                Document.is_current.is_(True),
                Source.enabled.is_(True),
                Source.approval_status == "approved",
            )
        )
        rows = db.execute(stmt).all()
        records: list[IndexedChunkMeta] = []
        tokenized_corpus: list[list[str]] = []

        for chunk, doc, src in rows:
            meta = IndexedChunkMeta(
                chunk_id=chunk.id,
                document_id=doc.id,
                source_id=src.id,
                title=src.title,
                organization=src.organization,
                url=src.canonical_url,
                language=src.language,
                jurisdiction=src.jurisdiction,
                source_group_id=src.source_group_id,
                source_quality_score=src.source_quality_score,
                page_or_section=chunk.page_or_section,
                date=src.issued_at,
                text=chunk.text,
            )
            records.append(meta)
            tokenized_corpus.append(tokenize_multilingual(f"{src.title} {chunk.text}"))

        self._records = records
        self._by_id = {r.chunk_id: r for r in records}
        self._bm25 = BM25Okapi(tokenized_corpus) if tokenized_corpus else None
        return len(records)

    def get_meta(self, chunk_id: str) -> IndexedChunkMeta | None:
        """Look up metadata for a chunk ID."""
        return self._by_id.get(chunk_id)

    def query(
        self,
        query_text: str,
        *,
        top_k: int = 10,
        language: str | None = None,
    ) -> list[tuple[str, float]]:
        """Return top-k (chunk_id, bm25_score) for matching tokens."""
        if self._bm25 is None or not self._records:
            return []
        tokens = tokenize_multilingual(query_text)
        if not tokens:
            return []

        scores = self._bm25.get_scores(tokens)
        ranked: list[tuple[str, float]] = []
        for idx, score in enumerate(scores):
            if score <= 0.0:
                continue
            rec = self._records[idx]
            if language and language not in {"auto", "manglish"} and rec.language != language:
                continue
            ranked.append((rec.chunk_id, float(score)))

        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked[:top_k]
