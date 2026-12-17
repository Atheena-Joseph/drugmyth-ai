"""Privacy-by-default verification persistence, ownership enforcement, and purge."""

import hashlib
import hmac
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import (
    AgentEvent,
    ClaimRecord,
    EvidenceRelationRecord,
    PostAnalysisRecord,
    ProductAnalysisRecord,
    VerificationRun,
)
from app.schemas.common import EvidenceRelation, Verdict
from app.schemas.verification import HistoryItemSummary, VerificationResponse


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def persist_verification_run(
    db: Session,
    *,
    result: VerificationResponse,
    raw_text: str,
    owner_id: str | None,
    save_history: bool,
    ephemeral_ttl_hours: int = 24,
) -> VerificationResponse:
    """Persist verification run honoring opt-in consent and ephemeral TTL."""
    access_token = secrets.token_urlsafe(24)
    token_hash = _hash_token(access_token)
    expires_at = None if save_history else datetime.now(UTC) + timedelta(hours=ephemeral_ttl_hours)

    # Privacy Invariant I-9: do not store raw claim text unless user opted into save_history
    stored_payload = result.model_copy(
        update={
            "access_token": None,
            "claims": [
                c.model_copy(update={"text": c.text if save_history else "[ephemeral-redacted]"})
                for c in result.claims
            ],
        }
    )

    run_row = VerificationRun(
        id=result.id,
        owner_id=owner_id,
        ephemeral_token_hash=token_hash,
        status=result.status,
        language=result.language,
        corpus_version=result.corpus_version,
        overall_verdict=result.overall_verdict.value,
        mode=result.mode,
        retrieval_rounds=result.retrieval_rounds,
        save_history=save_history,
        consented_text=raw_text if save_history else None,
        result_json=stored_payload.model_dump_json()
        if save_history
        else result.model_copy(update={"access_token": None}).model_dump_json(),
        expires_at=expires_at,
    )
    db.add(run_row)
    db.flush()

    ev_rel_map = {e.chunk_id: e for e in result.evidence}
    for claim in result.claims:
        c_row = ClaimRecord(
            id=f"cr_{uuid.uuid4().hex[:14]}",
            run_id=result.id,
            claim_id=claim.claim_id,
            text_if_consented=claim.text if save_history else None,
            verdict=claim.verdict.value,
            limitations_json=json.dumps(claim.limitations),
        )
        db.add(c_row)
        db.flush()
        for cid in claim.evidence_ids:
            ev = ev_rel_map.get(cid)
            db.add(
                EvidenceRelationRecord(
                    id=f"er_{uuid.uuid4().hex[:14]}",
                    claim_record_id=c_row.id,
                    chunk_id=cid,
                    relation=(ev.relation.value if ev else EvidenceRelation.CONTEXT_ONLY.value),
                    source_group_id=(ev.source_group_id if ev else "unknown"),
                    verifier_version="v1",
                )
            )

    for step in result.trace:
        db.add(
            AgentEvent(
                id=f"ae_{uuid.uuid4().hex[:14]}",
                run_id=result.id,
                step_name=step.step,
                status=step.status,
                reason_code=step.reason_code,
                duration_ms=step.duration_ms,
            )
        )

    db.commit()
    return result.model_copy(update={"access_token": access_token})


def authorize_run_access(
    run_row: VerificationRun,
    *,
    actor_id: str | None,
    actor_role: str | None,
    access_token: str | None,
) -> bool:
    """Verify ownership or matching ephemeral access token."""
    if actor_role == "admin":
        return True
    if actor_id is not None and run_row.owner_id == actor_id:
        return True
    if access_token and run_row.ephemeral_token_hash:
        return hmac.compare_digest(_hash_token(access_token), run_row.ephemeral_token_hash)
    return False


def get_authorized_run(
    db: Session,
    *,
    run_id: str,
    actor_id: str | None,
    actor_role: str | None,
    access_token: str | None,
) -> VerificationResponse | None:
    """Fetch run if it exists and caller is authorized; raise PermissionError if denied."""
    run_row = db.get(VerificationRun, run_id)
    if run_row is None:
        return None
    if run_row.expires_at is not None:
        exp = (
            run_row.expires_at.replace(tzinfo=UTC)
            if run_row.expires_at.tzinfo is None
            else run_row.expires_at
        )
        if exp < datetime.now(UTC):
            return None
    if not authorize_run_access(
        run_row, actor_id=actor_id, actor_role=actor_role, access_token=access_token
    ):
        raise PermissionError("Not authorized to access this verification run.")
    if not run_row.result_json:
        return None
    return VerificationResponse.model_validate_json(run_row.result_json)


def list_user_history(db: Session, *, owner_id: str) -> list[HistoryItemSummary]:
    """List opt-in saved history for the authenticated owner."""
    rows = db.scalars(
        select(VerificationRun)
        .where(
            VerificationRun.owner_id == owner_id,
            VerificationRun.save_history.is_(True),
        )
        .order_by(VerificationRun.created_at.desc())
    ).all()
    items: list[HistoryItemSummary] = []
    for r in rows:
        items.append(
            HistoryItemSummary(
                id=r.id,
                language=r.language,
                overall_verdict=Verdict(r.overall_verdict),
                corpus_version=r.corpus_version,
                mode="mock" if r.mode == "mock" else "live",
                created_at=r.created_at.isoformat(),
                preview=(r.consented_text or "")[:120],
            )
        )
    return items


def delete_authorized_run(
    db: Session,
    *,
    run_id: str,
    actor_id: str | None,
    actor_role: str | None,
    access_token: str | None,
) -> bool:
    """Delete verification run and cascading claims/events if authorized."""
    run_row = db.get(VerificationRun, run_id)
    if run_row is None:
        return False
    if not authorize_run_access(
        run_row, actor_id=actor_id, actor_role=actor_role, access_token=access_token
    ):
        raise PermissionError("Not authorized to delete this verification run.")
    db.delete(run_row)
    db.commit()
    return True


def purge_expired_runs(db: Session) -> int:
    """Purge expired ephemeral verification, product, and post analysis runs."""
    now = datetime.now(UTC)
    total = 0
    for model in (VerificationRun, ProductAnalysisRecord, PostAnalysisRecord):
        stmt = delete(model).where(
            model.expires_at.is_not(None),
            model.expires_at < now,
        )
        res = db.execute(stmt)
        total += int(res.rowcount or 0)
    db.commit()
    return total
