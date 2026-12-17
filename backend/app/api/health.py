"""Health check endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse)
def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return service health and non-secret runtime configuration."""
    mode = "mock" if settings.llm_provider == "mock" else "live"
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        mode=mode,
        llm_provider=settings.llm_provider,
        save_history_default=settings.save_history_default,
        max_retrieval_rounds=settings.max_retrieval_rounds,
        enable_provenance_graph=settings.enable_provenance_graph,
    )
