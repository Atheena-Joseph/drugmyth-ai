"""Canonical enums, health schema, and core error contracts."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Verdict(StrEnum):
    """Stable claim-level verdict taxonomy."""

    SUPPORTED = "SUPPORTED"
    REFUTED_MISLEADING = "REFUTED_MISLEADING"
    MIXED_CONTEXT_DEPENDENT = "MIXED_CONTEXT_DEPENDENT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_VERIFIABLE = "NOT_VERIFIABLE"


class LanguageCode(StrEnum):
    """Supported input language modes."""

    AUTO = "auto"
    EN = "en"
    ML = "ml"
    MANGLISH = "manglish"


class EvidenceRelation(StrEnum):
    """Claim-to-passage relationship labels."""

    SUPPORTING = "SUPPORTING"
    REFUTING = "REFUTING"
    CONTEXT_ONLY = "CONTEXT_ONLY"
    INSUFFICIENT = "INSUFFICIENT"


class HealthResponse(BaseModel):
    """Public health status response without secret exposure."""

    status: Literal["ok", "degraded"]
    app: str
    version: str
    environment: str
    mode: Literal["mock", "live"]
    llm_provider: str
    llm_model: str
    save_history_default: bool
    max_retrieval_rounds: int = Field(ge=1)
    enable_provenance_graph: bool


class ModelOptionInfo(BaseModel):
    """Allowlisted server-side LLM option metadata (never includes keys)."""

    provider: Literal["mock", "groq", "gemini"]
    model_id: str
    label: str
    configured: bool
    is_default: bool = False


class TokenUsageStats(BaseModel):
    """Non-sensitive token and latency telemetry for a verification run."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    llm_calls: int = 0


class ErrorResponse(BaseModel):
    """Consistent structured API error body."""

    code: str
    message: str
    retryable: bool = False
