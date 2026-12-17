"""Admin-protected knowledge management and controlled evaluation endpoints."""

import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sources import to_source_summary
from app.config import Settings, get_settings
from app.models.database import get_db
from app.models.entities import AuditLog, Chunk, Document, EvaluationRun, Source
from app.rag.ingestion.manifest import load_manifest
from app.rag.ingestion.pipeline import ingest_document_bytes
from app.safety.guards import validate_safe_public_url
from app.schemas.sources import (
    EvaluationRequest,
    EvaluationRunResponse,
    SourceCreateRequest,
    SourcePatchRequest,
    SourceSummary,
)
from app.services.auth import AuthenticatedActor, require_admin
from app.services.evaluation_runner import run_evaluation_suite
from app.services.llm import ProviderError, build_llm_provider
from app.services.runtime import (
    AppRuntime,
    get_runtime,
    resolve_repo_root,
    seed_default_corpus_if_empty,
)

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _record_audit(
    db: Session,
    *,
    actor: AuthenticatedActor,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, object],
) -> None:
    db.add(
        AuditLog(
            id=f"aud_{uuid.uuid4().hex[:14]}",
            actor_id=actor.user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details_json=json.dumps(details),
        )
    )


@router.get("/sources", response_model=list[SourceSummary])
def admin_list_sources(
    db: Annotated[Session, Depends(get_db)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    _admin: Annotated[AuthenticatedActor, Depends(require_admin)],
) -> list[SourceSummary]:
    """List all sources including pending/disabled and parser errors."""
    seed_default_corpus_if_empty(db, runtime)
    rows = db.scalars(select(Source).order_by(Source.created_at.desc())).all()
    return [to_source_summary(r) for r in rows]


@router.post("/sources", response_model=SourceSummary, status_code=status.HTTP_201_CREATED)
def admin_create_source(
    payload: SourceCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[AuthenticatedActor, Depends(require_admin)],
) -> SourceSummary:
    """Register a candidate source for review with SSRF URL validation."""
    if not validate_safe_public_url(payload.canonical_url):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "UNSAFE_URL",
                "message": "Canonical URL must be a valid public HTTP(S) URL.",
            },
        )
    if db.get(Source, payload.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_SOURCE", "message": "Source ID already exists."},
        )

    src = Source(
        id=payload.id,
        canonical_url=payload.canonical_url,
        title=payload.title,
        organization=payload.organization,
        language=payload.language,
        jurisdiction=payload.jurisdiction,
        topic=payload.topic,
        source_group_id=payload.source_group_id,
        source_quality_score=payload.source_quality_score,
        issued_at=payload.issued_at,
        license=payload.license,
        approval_status="pending",
        enabled=True,
        relevance_notes=payload.relevance_notes,
    )
    db.add(src)
    _record_audit(
        db,
        actor=admin,
        action="register_source",
        target_type="source",
        target_id=src.id,
        details={"canonical_url": src.canonical_url},
    )
    db.commit()
    db.refresh(src)
    return to_source_summary(src)


@router.post("/sources/{source_id}/ingest")
async def admin_ingest_source(
    source_id: str,
    db: Annotated[Session, Depends(get_db)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    admin: Annotated[AuthenticatedActor, Depends(require_admin)],
    file: Annotated[UploadFile | None, File()] = None,
) -> dict[str, object]:
    """Ingest an authorized uploaded file (or manifest fixture) for a source."""
    src = db.get(Source, source_id)
    if src is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SOURCE_NOT_FOUND", "message": "Source not found."},
        )

    if file is not None:
        raw_bytes = await file.read()
        filename = file.filename or "upload.txt"
    else:
        repo_root = resolve_repo_root()
        manifest_path = repo_root / "datasets" / "manifests" / "approved_sources.yaml"
        manifest = load_manifest(manifest_path)
        entry = next((m for m in manifest.sources if m.id == source_id), None)
        if entry is None or not entry.fixture_file:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "NO_CONTENT_SUPPLIED",
                    "message": "Provide a file upload or register a manifest fixture.",
                },
            )
        fp = (repo_root / entry.fixture_file).resolve()
        raw_bytes = fp.read_bytes()
        filename = fp.name

    outcome = ingest_document_bytes(
        db,
        source=src,
        raw_bytes=raw_bytes,
        filename=filename,
        vector_store=runtime.vector_store,
        lexical_store=runtime.lexical_store,
    )
    _record_audit(
        db,
        actor=admin,
        action="ingest_source",
        target_type="document",
        target_id=outcome.document_id,
        details={
            "source_id": source_id,
            "status": outcome.status,
            "chunk_count": len(outcome.chunk_ids),
            "error": outcome.error_message,
        },
    )
    db.commit()

    if outcome.status == "failed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INGEST_PARSE_ERROR",
                "message": outcome.error_message or "Parse failed",
            },
        )

    return {
        "source_id": outcome.source_id,
        "document_id": outcome.document_id,
        "version": outcome.version,
        "status": outcome.status,
        "chunk_count": len(outcome.chunk_ids),
    }


@router.patch("/sources/{source_id}", response_model=SourceSummary)
def admin_patch_source(
    source_id: str,
    payload: SourcePatchRequest,
    db: Annotated[Session, Depends(get_db)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    admin: Annotated[AuthenticatedActor, Depends(require_admin)],
) -> SourceSummary:
    """Approve, disable, or update metadata and sync retrieval eligibility."""
    src = db.get(Source, source_id)
    if src is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SOURCE_NOT_FOUND", "message": "Source not found."},
        )

    changes: dict[str, object] = {}
    if payload.approval_status is not None:
        src.approval_status = payload.approval_status
        changes["approval_status"] = payload.approval_status
    if payload.enabled is not None:
        src.enabled = payload.enabled
        changes["enabled"] = payload.enabled
    if payload.title is not None:
        src.title = payload.title
        changes["title"] = payload.title
    if payload.relevance_notes is not None:
        src.relevance_notes = payload.relevance_notes
        changes["relevance_notes"] = payload.relevance_notes

    eligible = src.enabled and src.approval_status == "approved"
    chunk_ids: list[str] = []
    for doc in db.scalars(
        select(Document).where(Document.source_id == src.id, Document.is_current.is_(True))
    ).all():
        for ch in db.scalars(select(Chunk).where(Chunk.document_id == doc.id)).all():
            ch.retrieval_eligible = eligible
            chunk_ids.append(ch.id)

    _record_audit(
        db,
        actor=admin,
        action="update_source",
        target_type="source",
        target_id=src.id,
        details=changes,
    )
    db.commit()

    if chunk_ids:
        runtime.vector_store.set_eligibility(chunk_ids, eligible)
    runtime.sync_lexical(db)
    db.refresh(src)
    return to_source_summary(src)


@router.get("/audit-logs")
def admin_audit_logs(
    db: Annotated[Session, Depends(get_db)],
    _admin: Annotated[AuthenticatedActor, Depends(require_admin)],
) -> list[dict[str, object]]:
    """Return recent admin audit log entries."""
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(50)).all()
    return [
        {
            "id": r.id,
            "actor_id": r.actor_id,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "details": json.loads(r.details_json),
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def to_eval_response(row: EvaluationRun) -> EvaluationRunResponse:
    return EvaluationRunResponse(
        id=row.id,
        system_name=row.system_name,
        dataset_version=row.dataset_version,
        split_id=row.split_id,
        corpus_hash=row.corpus_hash,
        seed=row.seed,
        model_id=row.model_id,
        metrics=json.loads(row.metrics_json),
        parameters=json.loads(row.parameters_json),
        created_at=row.created_at.isoformat(),
    )


@router.post("/evaluations", response_model=list[EvaluationRunResponse])
def admin_launch_evaluation(
    payload: EvaluationRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    admin: Annotated[AuthenticatedActor, Depends(require_admin)],
) -> list[EvaluationRunResponse]:
    """Run controlled evaluation across selected baselines and persist real results."""
    seed_default_corpus_if_empty(db, runtime)
    runtime.sync_lexical(db)
    repo_root = resolve_repo_root()
    benchmark_path = repo_root / "datasets" / "benchmark" / "pilot_claims.json"
    if not benchmark_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BENCHMARK_MISSING", "message": "Benchmark file not found."},
        )

    try:
        llm = build_llm_provider(settings)
        runs = run_evaluation_suite(
            db,
            settings=settings,
            llm=llm,
            retriever=runtime.retriever,
            benchmark_path=benchmark_path,
            systems=payload.systems,
            split_id=payload.split_id,
            seed=payload.seed,
        )
    except ProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "PROVIDER_UNAVAILABLE", "message": str(exc)},
        ) from exc

    _record_audit(
        db,
        actor=admin,
        action="launch_evaluation",
        target_type="evaluation",
        target_id=runs[0].id if runs else "none",
        details={"systems": payload.systems, "split_id": payload.split_id, "seed": payload.seed},
    )
    db.commit()
    return [to_eval_response(r) for r in runs]


@router.get("/evaluations/{eval_id}", response_model=EvaluationRunResponse)
def admin_get_evaluation(
    eval_id: str,
    db: Annotated[Session, Depends(get_db)],
    _admin: Annotated[AuthenticatedActor, Depends(require_admin)],
) -> EvaluationRunResponse:
    """Fetch measured evaluation run details."""
    row = db.get(EvaluationRun, eval_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Evaluation run not found."},
        )
    return to_eval_response(row)
