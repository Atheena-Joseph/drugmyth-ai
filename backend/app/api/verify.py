"""Verification, polling, opt-in history, and deletion endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgenticVerifier
from app.config import Settings, get_settings
from app.models.database import get_db
from app.schemas.verification import HistoryItemSummary, VerificationResponse, VerifyRequest
from app.services.auth import (
    AuthenticatedActor,
    get_optional_actor,
    require_authenticated_actor,
)
from app.services.llm import DisallowedModelError, ProviderError, build_llm_provider
from app.services.persistence import (
    delete_authorized_run,
    get_authorized_run,
    list_user_history,
    persist_verification_run,
)
from app.services.runtime import AppRuntime, get_runtime, seed_default_corpus_if_empty

router = APIRouter(prefix="/api/v1", tags=["verification"])


@router.post("/verify", response_model=VerificationResponse)
def verify_claim(
    request: Request,
    payload: VerifyRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
) -> VerificationResponse | JSONResponse:
    """Verify a submitted claim with bounded adaptive RAG and deterministic citation checks."""
    client_host = request.client.host if request.client else "unknown"
    if not runtime.rate_limiter.allow(client_host):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "code": "RATE_LIMITED",
                "message": "Too many verification requests; please retry shortly.",
                "retryable": True,
            },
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
        verifier = AgenticVerifier(
            settings=settings,
            llm=llm,
            retriever=runtime.retriever,
        )
        result = verifier.run(
            db,
            text=payload.text,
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
        # Invariant I-4: service/provider failure surfaces as 503, never as a verdict
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "code": "PROVIDER_UNAVAILABLE",
                "message": str(exc),
                "retryable": exc.retryable,
            },
        )

    persisted = persist_verification_run(
        db,
        result=result,
        raw_text=payload.text,
        owner_id=actor.user_id if actor else None,
        save_history=payload.save_history,
        ephemeral_ttl_hours=settings.ephemeral_ttl_hours,
    )
    return persisted


@router.get("/verifications/{run_id}", response_model=VerificationResponse)
@router.get("/requests/{run_id}", response_model=VerificationResponse)
def get_verification(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    x_access_token: Annotated[str | None, Header()] = None,
) -> VerificationResponse:
    """Retrieve a verification run with ownership or ephemeral access-token verification."""
    try:
        result = get_authorized_run(
            db,
            run_id=run_id,
            actor_id=actor.user_id if actor else None,
            actor_role=actor.role if actor else None,
            access_token=x_access_token,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": str(exc)},
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Verification run not found or expired."},
        )
    return result


@router.get("/history", response_model=list[HistoryItemSummary])
def get_history(
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[AuthenticatedActor, Depends(require_authenticated_actor)],
) -> list[HistoryItemSummary]:
    """Return opt-in saved history strictly for the authenticated user."""
    return list_user_history(db, owner_id=actor.user_id)


@router.delete("/verifications/{run_id}")
def delete_verification(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    x_access_token: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    """Delete an authorized verification run and all cascading claims/events."""
    try:
        deleted = delete_authorized_run(
            db,
            run_id=run_id,
            actor_id=actor.user_id if actor else None,
            actor_role=actor.role if actor else None,
            access_token=x_access_token,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": str(exc)},
        ) from exc

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Verification run not found."},
        )
    return {"deleted": True, "id": run_id}
