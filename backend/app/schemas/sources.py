"""Schemas for knowledge-library sources, admin management, and evaluations."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceSummary(BaseModel):
    """Public source metadata record."""

    id: str
    canonical_url: str
    title: str
    organization: str
    language: str
    jurisdiction: str
    topic: str
    source_group_id: str
    issued_at: str | None
    reviewed_at: str | None
    license: str
    approval_status: str
    enabled: bool
    current_version: int | None = None
    chunk_count: int = 0
    ingest_status: str = "unindexed"
    last_error: str | None = None


class SourceCreateRequest(BaseModel):
    """Admin request to register a candidate source for review."""

    id: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9_]+$")
    canonical_url: str = Field(min_length=8, max_length=512)
    title: str = Field(min_length=3, max_length=512)
    organization: str = Field(min_length=2, max_length=256)
    language: str = Field(min_length=2, max_length=16)
    jurisdiction: str = "global"
    topic: str = "substance_use"
    source_group_id: str = "independent"
    source_quality_score: float = Field(default=0.85, ge=0.0, le=1.0)
    issued_at: str | None = None
    license: str = "public-health-educational"
    relevance_notes: str = ""


class SourcePatchRequest(BaseModel):
    """Admin update to source approval, enabled status, or metadata."""

    approval_status: Literal["approved", "pending", "disabled"] | None = None
    enabled: bool | None = None
    title: str | None = None
    relevance_notes: str | None = None


class AdminTokenRequest(BaseModel):
    """Login request for admin/research endpoints."""

    username: str
    password: str


class AdminTokenResponse(BaseModel):
    """Bearer token response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    role: str


class EvaluationRequest(BaseModel):
    """Admin request to launch a benchmark evaluation run."""

    systems: list[str] = Field(
        default_factory=lambda: [
            "llm_no_rag",
            "single_pass_semantic",
            "hybrid_single_pass",
            "adaptive_agent_rag",
            "graph_enhanced_rag",
        ]
    )
    split_id: str = "test"
    seed: int = 42


class EvaluationRunResponse(BaseModel):
    """Persisted real evaluation run output."""

    id: str
    system_name: str
    dataset_version: str
    split_id: str
    corpus_hash: str
    seed: int
    model_id: str
    metrics: dict[str, Any]
    parameters: dict[str, Any]
    created_at: str
