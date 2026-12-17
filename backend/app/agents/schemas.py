"""Typed intermediate schemas and explicit state for multi-agent orchestration."""

from pydantic import BaseModel, Field

from app.schemas.common import EvidenceRelation, Verdict


class ExtractedClaimItem(BaseModel):
    """Single atomic claim extracted from user input."""

    claim_id: str
    text: str
    original_span: str
    verifiable: bool = True
    clarification_question: str | None = None
    has_negation: bool = False


class ClaimExtractionOutput(BaseModel):
    """Structured output of Claim Extraction Agent."""

    claims: list[ExtractedClaimItem] = Field(default_factory=list)
    note: str = ""


class QueryPlanOutput(BaseModel):
    """Structured output of Query Planning Agent."""

    queries: list[str] = Field(default_factory=list)
    reason_code: str = "initial_cross_lingual"


class PassageAssessmentItem(BaseModel):
    """Evidence Assessment label for a retrieved chunk."""

    chunk_id: str
    relation: EvidenceRelation
    rationale: str


class EvidenceAssessmentOutput(BaseModel):
    """Structured output of Evidence Assessment Agent."""

    assessments: list[PassageAssessmentItem] = Field(default_factory=list)


class ReportSynthesisOutput(BaseModel):
    """Structured output of Report & Citation Agent before deterministic validation."""

    verdict: Verdict
    explanation: str
    evidence_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
