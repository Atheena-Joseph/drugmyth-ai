"""Schemas for Social Media Screenshot Verification (PostVerify AI)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import LanguageCode
from app.schemas.verification import TraceStepResponse, VerificationResponse


class ProvenanceStatus(StrEnum):
    """Independent post provenance outcomes (never conflated with content factuality)."""

    MATCH_TO_ACCESSIBLE_SOURCE = "MATCH_TO_ACCESSIBLE_SOURCE"
    DIFFERENCES_OBSERVED = "DIFFERENCES_OBSERVED"
    NOT_VERIFIED = "NOT_VERIFIED"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"


class PostRegion(BaseModel):
    """OCR-segmented region from a social media screenshot."""

    region_id: str
    region_type: Literal["caption", "overlay_text", "chart_label", "quoted_text", "ui_chrome"]
    text: str
    ocr_confidence: float | None = None
    bbox: list[int] = Field(default_factory=list)


class PostExtractResponse(BaseModel):
    """Step 1 response: redacted extracted text & segmented regions for user review."""

    analysis_id: str
    access_token: str
    redacted_text: str
    regions: list[PostRegion] = Field(default_factory=list)
    detected_language: str
    is_code_mixed: bool = False
    extraction_quality: Literal["good", "low_resolution_or_blurry", "unreadable"]
    pii_redacted_count: int = 0
    contains_chart_or_infographic: bool = False
    image_width: int = 0
    image_height: int = 0
    sharpness_score: float = 0.0
    trace: list[TraceStepResponse] = Field(default_factory=list)


class PostVerifyRequest(BaseModel):
    """Step 2 request: user-confirmed text, optional context, and optional public URL."""

    confirmed_text: str = Field(min_length=1, max_length=4000)
    user_context: str | None = Field(default=None, max_length=1000)
    language: LanguageCode = LanguageCode.AUTO
    public_post_url: str | None = Field(default=None, max_length=512)
    check_provenance: bool = False
    save_history: bool = False
    llm_provider: Literal["mock", "groq", "gemini"] | None = None
    llm_model: str | None = None


class PostProvenanceResult(BaseModel):
    """Separate provenance assessment (never equates unverified source with false content)."""

    status: ProvenanceStatus
    explanation: str
    source_url: str | None = None
    retrieved_at: str | None = None
    observed_differences: list[str] = Field(default_factory=list)


class PostVerifyResponse(BaseModel):
    """Complete PostVerify report separating content verification from post provenance."""

    id: str
    content_verification: VerificationResponse
    claim_region_map: dict[str, str] = Field(default_factory=dict)
    post_provenance: PostProvenanceResult
    extraction_quality: str
    redacted_preview_text: str
    disclaimer: str = (
        "Content factuality and post provenance are evaluated independently. "
        "A screenshot alone cannot prove authorship or originality."
    )
