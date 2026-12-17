"""Public knowledge-library source browsing endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.models.entities import Source
from app.schemas.sources import SourceSummary
from app.services.runtime import AppRuntime, get_runtime, seed_default_corpus_if_empty

router = APIRouter(prefix="/api/v1/sources", tags=["sources"])


def to_source_summary(src: Source) -> SourceSummary:
    """Convert ORM Source + current Document into public SourceSummary."""
    docs = sorted(src.documents, key=lambda d: d.version, reverse=True)
    current = next((d for d in docs if d.is_current), docs[0] if docs else None)
    last_err = next((d.error_message for d in docs if d.error_message), None)
    return SourceSummary(
        id=src.id,
        canonical_url=src.canonical_url,
        title=src.title,
        organization=src.organization,
        language=src.language,
        jurisdiction=src.jurisdiction,
        topic=src.topic,
        source_group_id=src.source_group_id,
        issued_at=src.issued_at,
        reviewed_at=src.reviewed_at,
        license=src.license,
        approval_status=src.approval_status,
        enabled=src.enabled,
        current_version=current.version if current else None,
        chunk_count=len(current.chunks) if current else 0,
        ingest_status=current.ingest_status if current else "unindexed",
        last_error=last_err,
    )


@router.get("", response_model=list[SourceSummary])
def list_public_sources(
    db: Annotated[Session, Depends(get_db)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    language: Annotated[str | None, Query()] = None,
    organization: Annotated[str | None, Query()] = None,
    topic: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
) -> list[SourceSummary]:
    """Browse approved, enabled knowledge-base source metadata."""
    seed_default_corpus_if_empty(db, runtime)
    stmt = select(Source).where(
        Source.approval_status == "approved",
        Source.enabled.is_(True),
    )
    if language:
        stmt = stmt.where(Source.language == language)
    if organization:
        stmt = stmt.where(Source.organization.ilike(f"%{organization}%"))
    if topic:
        stmt = stmt.where(Source.topic == topic)

    rows = db.scalars(stmt.order_by(Source.organization.asc(), Source.title.asc())).all()
    summaries = [to_source_summary(r) for r in rows]
    if q:
        needle = q.lower()
        summaries = [
            s
            for s in summaries
            if needle in s.title.lower()
            or needle in s.organization.lower()
            or needle in s.topic.lower()
        ]
    return summaries


@router.get("/{source_id}", response_model=SourceSummary)
def get_source_detail(
    source_id: str,
    db: Annotated[Session, Depends(get_db)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
) -> SourceSummary:
    """Return provenance metadata for a single approved source."""
    seed_default_corpus_if_empty(db, runtime)
    src = db.get(Source, source_id)
    if src is None or src.approval_status != "approved" or not src.enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SOURCE_NOT_FOUND", "message": "Source not found."},
        )
    return to_source_summary(src)
