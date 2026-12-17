"""Health check and allowlisted model-selection endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends

from app.config import ALLOWED_MODELS_BY_PROVIDER, Settings, get_settings
from app.schemas.common import HealthResponse, ModelOptionInfo

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse)
def health_check(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Return service health and non-secret runtime configuration."""
    mode: Literal["mock", "live"] = "mock" if settings.llm_provider == "mock" else "live"
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        mode=mode,
        llm_provider=settings.llm_provider,
        llm_model=settings.resolve_model_name(),
        save_history_default=settings.save_history_default,
        max_retrieval_rounds=settings.max_retrieval_rounds,
        enable_provenance_graph=settings.enable_provenance_graph,
    )


@router.get("/api/v1/models", response_model=list[ModelOptionInfo])
def list_available_models(
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[ModelOptionInfo]:
    """Return server-allowlisted LLM options and server-side configuration availability."""
    groq_ok = bool(settings.resolve_api_key("groq"))
    gemini_ok = bool(settings.resolve_api_key("gemini"))
    default_provider = settings.llm_provider
    default_model = settings.resolve_model_name()

    return [
        ModelOptionInfo(
            provider="groq",
            model_id="openai/gpt-oss-120b",
            label="GPT-OSS 120B (GroqCloud)",
            configured=groq_ok,
            is_default=(default_provider == "groq" and default_model == "openai/gpt-oss-120b"),
        ),
        ModelOptionInfo(
            provider="groq",
            model_id="llama-3.3-70b-versatile",
            label="Llama 3.3 70B (GroqCloud)",
            configured=groq_ok,
            is_default=(default_provider == "groq" and default_model == "llama-3.3-70b-versatile"),
        ),
        ModelOptionInfo(
            provider="gemini",
            model_id="gemini-3.5-flash-lite",
            label="Gemini 3.5 Flash-Lite (Optional)",
            configured=gemini_ok,
            is_default=(default_provider == "gemini" and default_model == "gemini-3.5-flash-lite"),
        ),
        ModelOptionInfo(
            provider="mock",
            model_id=ALLOWED_MODELS_BY_PROVIDER["mock"][0],
            label="Offline Deterministic Demo (Mock)",
            configured=True,
            is_default=(default_provider == "mock"),
        ),
    ]
