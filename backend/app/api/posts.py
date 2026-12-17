"""Social Media Screenshot Verification (PostVerify AI) API endpoints."""

import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgenticVerifier
from app.config import Settings, get_settings
from app.models.database import get_db
from app.models.entities import PostAnalysisRecord
from app.posts.extractor import extract_social_screenshot
from app.posts.provenance import compare_post_with_public_url
from app.product.vision import ImageValidationError
from app.schemas.posts import (
    PostExtractResponse,
    PostRegion,
    PostVerifyRequest,
    PostVerifyResponse,
)
from app.schemas.verification import TraceStepResponse
from app.services.auth import AuthenticatedActor, get_optional_actor
from app.services.llm import DisallowedModelError, ProviderError, build_llm_provider
from app.services.persistence import persist_verification_run
from app.services.runtime import AppRuntime, get_runtime, seed_default_corpus_if_empty

router = APIRouter(prefix="/api/v1/posts", tags=["posts"])


def _authorize_post_record(
    rec: PostAnalysisRecord,
    *,
    actor: AuthenticatedActor | None,
    access_token: str | None,
) -> bool:
    if actor and actor.role == "admin":
        return True
    if actor and rec.owner_id == actor.user_id:
        return True
    if access_token:
        digest = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, rec.ephemeral_token_hash)
    return False


@router.post("/extract", response_model=PostExtractResponse)
async def extract_post_screenshot(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    file: Annotated[UploadFile, File()],
    crop_x1: Annotated[float | None, Form()] = None,
    crop_y1: Annotated[float | None, Form()] = None,
    crop_x2: Annotated[float | None, Form()] = None,
    crop_y2: Annotated[float | None, Form()] = None,
) -> PostExtractResponse | JSONResponse:
    """Validate screenshot, optionally crop, redact PII, and return editable text + regions."""
    client_host = request.client.host if request.client else "unknown"
    if not runtime.rate_limiter.allow(client_host):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"code": "RATE_LIMITED", "message": "Too many requests.", "retryable": True},
        )

    raw_bytes = await file.read()
    crop_box = None
    if None not in (crop_x1, crop_y1, crop_x2, crop_y2):
        crop_box = (float(crop_x1), float(crop_y1), float(crop_x2), float(crop_y2))  # type: ignore[arg-type]

    try:
        ext = extract_social_screenshot(
            raw_bytes,
            filename=file.filename or "screenshot.png",
            max_bytes=settings.max_image_bytes,
            crop_box=crop_box,
        )
    except ImageValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    import time
    import uuid

    t0 = time.monotonic()
    analysis_id = f"post_{uuid.uuid4().hex[:14]}"
    access_token = secrets.token_urlsafe(24)
    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()

    rec = PostAnalysisRecord(
        id=analysis_id,
        owner_id=actor.user_id if actor else None,
        ephemeral_token_hash=token_hash,
        detected_language=ext.detected_language,
        redacted_text=ext.redacted_text,
        regions_json=json.dumps([r.model_dump() for r in ext.regions]),
        extraction_quality=ext.extraction_quality,
        expires_at=datetime.now(UTC) + timedelta(hours=settings.ephemeral_ttl_hours),
    )
    db.add(rec)
    db.commit()

    quality_lit: Literal["good", "low_resolution_or_blurry", "unreadable"] = (
        "unreadable"
        if ext.extraction_quality == "unreadable"
        else (
            "low_resolution_or_blurry"
            if ext.extraction_quality == "low_resolution_or_blurry"
            else "good"
        )
    )
    return PostExtractResponse(
        analysis_id=analysis_id,
        access_token=access_token,
        redacted_text=ext.redacted_text,
        regions=ext.regions,
        detected_language=ext.detected_language,
        is_code_mixed=ext.is_code_mixed,
        extraction_quality=quality_lit,
        pii_redacted_count=ext.pii_redacted_count,
        contains_chart_or_infographic=ext.contains_chart_or_infographic,
        image_width=ext.image_width,
        image_height=ext.image_height,
        sharpness_score=ext.sharpness_score,
        trace=[
            TraceStepResponse(
                step="screenshot_intake_and_ocr",
                status="completed",
                reason_code=f"regions_{len(ext.regions)}_pii_redacted_{ext.pii_redacted_count}",
                duration_ms=int((time.monotonic() - t0) * 1000),
            )
        ],
    )


@router.post("/{analysis_id}/verify", response_model=PostVerifyResponse)
def verify_post_screenshot(
    analysis_id: str,
    payload: PostVerifyRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    x_access_token: Annotated[str | None, Header()] = None,
) -> PostVerifyResponse | JSONResponse:
    """Verify confirmed screenshot claims via RAG & optionally check accessible public URL."""
    rec = db.get(PostAnalysisRecord, analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Post analysis not found or expired."},
        )
    if not _authorize_post_record(rec, actor=actor, access_token=x_access_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "Not authorized for this post analysis."},
        )

    if payload.save_history and actor is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_REQUIRED_FOR_HISTORY",
                "message": "Sign in to save verification history.",
            },
        )

    seed_default_corpus_if_empty(db, runtime)
    runtime.sync_lexical(db)

    combined_text = payload.confirmed_text.strip()
    if payload.user_context and payload.user_context.strip():
        combined_text = f"{combined_text}. {payload.user_context.strip()}"

    try:
        llm = (
            build_llm_provider(
                settings,
                provider_override=payload.llm_provider,
                model_override=payload.llm_model,
            )
            if (payload.llm_provider is not None or payload.llm_model is not None)
            else build_llm_provider(settings)
        )
        verifier = AgenticVerifier(settings=settings, llm=llm, retriever=runtime.retriever)
        content_res = verifier.run(
            db,
            text=combined_text,
            language=payload.language.value,
            save_history=payload.save_history,
            adaptive=True,
        )
    except DisallowedModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "DISALLOWED_MODEL", "message": str(exc)},
        ) from exc
    except ProviderError as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "code": "PROVIDER_UNAVAILABLE",
                "message": str(exc),
                "retryable": exc.retryable,
            },
        )

    persisted_content = persist_verification_run(
        db,
        result=content_res,
        raw_text=combined_text,
        owner_id=actor.user_id if actor else None,
        save_history=payload.save_history,
        ephemeral_ttl_hours=settings.ephemeral_ttl_hours,
    )

    regions = [PostRegion.model_validate(r) for r in json.loads(rec.regions_json)]
    claim_region_map: dict[str, str] = {}
    for c in persisted_content.claims:
        matched_reg = next(
            (r.region_id for r in regions if c.text[:25].lower() in r.text.lower()),
            regions[0].region_id if regions else "r1",
        )
        claim_region_map[c.claim_id] = matched_reg

    provenance = compare_post_with_public_url(
        screenshot_text=payload.confirmed_text,
        public_post_url=payload.public_post_url,
        check_provenance=payload.check_provenance,
    )

    report = PostVerifyResponse(
        id=analysis_id,
        content_verification=persisted_content,
        claim_region_map=claim_region_map,
        post_provenance=provenance,
        extraction_quality=rec.extraction_quality,
        redacted_preview_text=payload.confirmed_text,
    )
    rec.result_json = report.model_dump_json()
    db.commit()
    return report


@router.delete("/{analysis_id}")
def delete_post_analysis(
    analysis_id: str,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    x_access_token: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    """Authorized purge of temporary social-media screenshot extraction/results."""
    rec = db.get(PostAnalysisRecord, analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Post analysis not found."},
        )
    if not _authorize_post_record(rec, actor=actor, access_token=x_access_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "Not authorized to delete this analysis."},
        )
    db.delete(rec)
    db.commit()
    return {"deleted": True, "id": analysis_id}
