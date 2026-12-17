"""Schemas for claim verification requests, results, and public traces."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import EvidenceRelation, LanguageCode, TokenUsageStats, Verdict


class VerifyRequest(BaseModel):
    """Claim verification submission payload."""

    text: str = Field(min_length=1, max_length=4000)
    language: LanguageCode = LanguageCode.AUTO
    save_history: bool = False
    llm_provider: Literal["mock", "groq", "gemini"] | None = None
    llm_model: str | None = None


class EvidenceItemResponse(BaseModel):
    """Traceable retrieved passage mapped to a stored corpus chunk."""

    chunk_id: str
    document_id: str
    source_id: str
    title: str
    organization: str
    url: str
    language: str
    page_or_section: str
    date: str | None = None
    excerpt: str
    source_group_id: str
    relevance_score: float
    relation: EvidenceRelation = EvidenceRelation.CONTEXT_ONLY
    translation_note: str | None = None


class ClaimResultResponse(BaseModel):
    """Claim-level verdict with grounded citations and explicit limitations."""

    claim_id: str
    text: str
    verdict: Verdict
    explanation: str
    evidence_ids: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradictory_evidence_ids: list[str] = Field(default_factory=list)
    contextual_evidence_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    confidence: float | None = None
    clarification_question: str | None = None


class TraceStepResponse(BaseModel):
    """Public-safe execution trace event (no hidden chain-of-thought or secrets)."""

    step: str
    status: str
    reason_code: str = "ok"
    duration_ms: int = 0


class GraphEdgeSummary(BaseModel):
    """Provenance graph edge surfaced for auditability."""

    source_node_id: str
    target_node_id: str
    edge_type: str
    extraction_method: str
    verification_status: Literal["verified", "tentative"]
    source_span: str


class VerificationResponse(BaseModel):
    """Complete structured verification report."""

    id: str
    status: Literal["completed", "queued", "processing", "failed"] = "completed"
    language: str
    detected_language: str
    is_code_mixed: bool = False
    language_alternatives: list[str] = Field(default_factory=list)
    overall_verdict: Verdict
    claims: list[ClaimResultResponse]
    evidence: list[EvidenceItemResponse]
    trace: list[TraceStepResponse]
    retrieval_rounds: int = 0
    corpus_version: str
    mode: Literal["mock", "live"]
    llm_provider: str = "mock"
    llm_model: str = "deterministic-mock-v1"
    token_usage: TokenUsageStats = Field(default_factory=TokenUsageStats)
    safety_notice: str | None = None
    save_history: bool = False
    access_token: str | None = None
    graph_edges: list[GraphEdgeSummary] = Field(default_factory=list)
    disclaimer: str = (
        "Research and educational tool; not medical advice. "
        "Verdicts are provisional and bounded by the approved corpus."
    )


class HistoryItemSummary(BaseModel):
    """Summary entry for opt-in user history."""

    id: str
    language: str
    overall_verdict: Verdict
    corpus_version: str
    mode: Literal["mock", "live"]
    created_at: str
    preview: str
