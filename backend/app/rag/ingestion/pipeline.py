"""Idempotent, versioned corpus ingestion pipeline."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Chunk, Document, Source
from app.rag.ingestion.chunker import chunk_sections
from app.rag.ingestion.manifest import ManifestSourceEntry, load_manifest
from app.rag.ingestion.parser import IngestionParseError, parse_document_bytes
from app.rag.retrieval.lexical_store import LexicalStore
from app.rag.retrieval.vector_store import VectorStore


@dataclass(frozen=True)
class IngestOutcome:
    """Structured result of ingesting a single document."""

    source_id: str
    document_id: str
    version: int
    status: str  # "indexed", "skipped_unchanged", "failed"
    chunk_ids: list[str]
    error_message: str | None = None


def compute_corpus_hash(db: Session) -> str:
    """Deterministic hash of all currently eligible documents & chunks."""
    stmt = (
        select(Chunk.id, Document.sha256)
        .join(Document, Chunk.document_id == Document.id)
        .join(Source, Document.source_id == Source.id)
        .where(
            Chunk.retrieval_eligible.is_(True),
            Document.is_current.is_(True),
            Source.enabled.is_(True),
            Source.approval_status == "approved",
        )
        .order_by(Chunk.id.asc())
    )
    rows = db.execute(stmt).all()
    if not rows:
        return "empty-corpus"
    h = hashlib.sha256()
    for cid, sha in rows:
        h.update(f"{cid}:{sha}\n".encode())
    return f"corpus-{h.hexdigest()[:12]}"


def upsert_source_from_manifest(db: Session, entry: ManifestSourceEntry) -> Source:
    """Create or update source metadata from manifest."""
    src = db.get(Source, entry.id)
    if src is None:
        src = Source(
            id=entry.id,
            canonical_url=entry.canonical_url,
            title=entry.title,
            organization=entry.organization,
            language=entry.language,
            jurisdiction=entry.jurisdiction,
            topic=entry.topic,
            source_group_id=entry.source_group_id,
            source_quality_score=entry.source_quality_score,
            issued_at=entry.issued_at,
            reviewed_at=entry.reviewed_at,
            license=entry.license,
            approval_status=entry.approval_status,
            enabled=entry.enabled,
            relevance_notes=entry.relevance_notes,
        )
        db.add(src)
    else:
        src.title = entry.title
        src.organization = entry.organization
        src.language = entry.language
        src.jurisdiction = entry.jurisdiction
        src.topic = entry.topic
        src.source_group_id = entry.source_group_id
        src.source_quality_score = entry.source_quality_score
        src.issued_at = entry.issued_at
        src.reviewed_at = entry.reviewed_at
        src.license = entry.license
        src.approval_status = entry.approval_status
        src.enabled = entry.enabled
        src.relevance_notes = entry.relevance_notes
    db.commit()
    return src


def ingest_document_bytes(
    db: Session,
    *,
    source: Source,
    raw_bytes: bytes,
    filename: str,
    vector_store: VectorStore,
    lexical_store: LexicalStore,
) -> IngestOutcome:
    """Parse, chunk, store, and index a document idempotently."""
    try:
        parsed = parse_document_bytes(raw_bytes, filename=filename)
    except IngestionParseError as exc:
        doc_id = f"doc_{source.id}_err_{len(source.documents) + 1}"
        failed_doc = Document(
            id=doc_id,
            source_id=source.id,
            version=(max((d.version for d in source.documents), default=0) + 1),
            sha256="invalid",
            ingest_status="failed",
            parser_version="drugmyth-parser-v1",
            error_message=f"{exc.code}: {exc}",
            is_current=False,
        )
        db.add(failed_doc)
        db.commit()
        return IngestOutcome(
            source_id=source.id,
            document_id=doc_id,
            version=failed_doc.version,
            status="failed",
            chunk_ids=[],
            error_message=failed_doc.error_message,
        )

    existing_doc = db.scalar(
        select(Document).where(
            Document.source_id == source.id,
            Document.sha256 == parsed.sha256,
            Document.ingest_status == "indexed",
            Document.is_current.is_(True),
        )
    )
    if existing_doc is not None:
        existing_cids = [
            c.id
            for c in db.scalars(
                select(Chunk)
                .where(Chunk.document_id == existing_doc.id)
                .order_by(Chunk.chunk_index.asc())
            ).all()
        ]
        # Ensure vector store & lexical store have these chunks (idempotent upsert)
        return IngestOutcome(
            source_id=source.id,
            document_id=existing_doc.id,
            version=existing_doc.version,
            status="skipped_unchanged",
            chunk_ids=existing_cids,
        )

    prev_docs = db.scalars(
        select(Document).where(Document.source_id == source.id, Document.is_current.is_(True))
    ).all()
    next_version = (
        max(
            (
                d.version
                for d in db.scalars(select(Document).where(Document.source_id == source.id)).all()
            ),
            default=0,
        )
        + 1
    )

    superseded_chunk_ids: list[str] = []
    for prev in prev_docs:
        prev.is_current = False
        for c in prev.chunks:
            c.retrieval_eligible = False
            superseded_chunk_ids.append(c.id)

    doc_id = f"doc_{source.id}_v{next_version}"
    new_doc = Document(
        id=doc_id,
        source_id=source.id,
        version=next_version,
        sha256=parsed.sha256,
        ingest_status="indexed",
        parser_version=parsed.parser_version,
        is_current=True,
    )
    db.add(new_doc)
    db.flush()

    drafts = chunk_sections(parsed.sections, document_id=doc_id, version=next_version)
    eligible = source.enabled and source.approval_status == "approved"

    chunk_ids: list[str] = []
    texts: list[str] = []
    metadatas: list[dict[str, object]] = []
    for draft in drafts:
        chunk_row = Chunk(
            id=draft.chunk_id,
            document_id=doc_id,
            chunk_index=draft.chunk_index,
            page_or_section=draft.page_or_section,
            start_offset=draft.start_offset,
            end_offset=draft.end_offset,
            text=draft.text,
            index_status="indexed",
            retrieval_eligible=eligible,
        )
        db.add(chunk_row)
        chunk_ids.append(draft.chunk_id)
        texts.append(draft.text)
        metadatas.append(
            {
                "document_id": doc_id,
                "source_id": source.id,
                "language": source.language,
                "jurisdiction": source.jurisdiction,
                "retrieval_eligible": eligible,
                "page_or_section": draft.page_or_section,
            }
        )

    db.commit()

    if superseded_chunk_ids:
        vector_store.set_eligibility(superseded_chunk_ids, False)
    vector_store.upsert_chunks(chunk_ids=chunk_ids, texts=texts, metadatas=metadatas)
    lexical_store.rebuild(db)

    return IngestOutcome(
        source_id=source.id,
        document_id=doc_id,
        version=next_version,
        status="indexed",
        chunk_ids=chunk_ids,
    )


def ingest_from_manifest(
    db: Session,
    *,
    manifest_path: Path,
    repo_root: Path,
    vector_store: VectorStore,
    lexical_store: LexicalStore,
) -> list[IngestOutcome]:
    """Seed manifest sources and ingest all fixture files idempotently."""
    manifest = load_manifest(manifest_path)
    outcomes: list[IngestOutcome] = []
    for entry in manifest.sources:
        src = upsert_source_from_manifest(db, entry)
        if not entry.fixture_file:
            continue
        file_path = (repo_root / entry.fixture_file).resolve()
        if not file_path.exists():
            continue
        raw = file_path.read_bytes()
        outcome = ingest_document_bytes(
            db,
            source=src,
            raw_bytes=raw,
            filename=file_path.name,
            vector_store=vector_store,
            lexical_store=lexical_store,
        )
        outcomes.append(outcome)
    lexical_store.rebuild(db)
    return outcomes
