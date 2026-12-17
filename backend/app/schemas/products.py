"""Schemas for medicine/product image OCR, CV inspection, and regulatory screening."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import TokenUsageStats
from app.schemas.verification import TraceStepResponse


class ProductVerdict(StrEnum):
    """Evidence-based medicine product screening taxonomy (not authenticity proof)."""

    REGULATORY_ALERT_MATCH = "REGULATORY_ALERT_MATCH"
    POSSIBLE_MATCH = "POSSIBLE_MATCH"
    PACKAGING_DISCREPANCY = "PACKAGING_DISCREPANCY"
    NO_MATCHING_ALERT = "NO_MATCHING_ALERT"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"


class ExtractedPackagingInfo(BaseModel):
    """OCR, barcode/QR, and CV quality metadata extracted from a medicine package image."""

    product_name: str | None = None
    manufacturer: str | None = None
    batch_number: str | None = None
    manufacturing_date: str | None = None
    expiry_date: str | None = None
    strength_or_form: str | None = None
    country_market: str | None = None
    barcode_or_qr: str | None = None
    barcode_format: str | None = None
    raw_ocr_text: str = ""
    image_width: int = 0
    image_height: int = 0
    sharpness_score: float = 0.0
    ocr_confidence_note: str = "Tesseract OCR recognition indicator (not authenticity probability)"
    looks_like_social_screenshot: bool = False
    corrected_fields: list[str] = Field(default_factory=list)


class PackagingDiscrepancy(BaseModel):
    """Detected packaging, date, barcode, or image-quality anomaly."""

    code: str
    severity: Literal["warning", "critical"]
    description: str


class RegulatoryAlertMatch(BaseModel):
    """Matched record from CDSCO, WHO Medical Product Alerts, or openFDA."""

    alert_id: str
    source_agency: Literal["CDSCO", "WHO", "openFDA"]
    alert_category: str = "regulatory_notice"
    jurisdiction: str = "global"
    match_strength: Literal["exact_batch_and_product", "partial_identifier"]
    product_name: str
    manufacturer: str
    batch_number: str
    reason: str
    issued_date: str
    url: str
    is_live_api: bool = False


class RegulatorySourceChecked(BaseModel):
    """Regulatory source queried during product screening."""

    agency: str
    name: str
    url: str
    status: str
    checked_at: str | None = None


class ProductExtractResponse(BaseModel):
    """Step 1 response: extracted packaging fields awaiting optional user confirmation."""

    analysis_id: str
    access_token: str
    extracted: ExtractedPackagingInfo
    secondary_extracted: ExtractedPackagingInfo | None = None
    discrepancies: list[PackagingDiscrepancy] = Field(default_factory=list)
    looks_like_social_screenshot: bool = False
    trace: list[TraceStepResponse] = Field(default_factory=list)


class ProductVerifyConfirmRequest(BaseModel):
    """Step 2 request: user-confirmed or manually corrected product identifiers."""

    product_name: str | None = None
    manufacturer: str | None = None
    batch_number: str | None = None
    manufacturing_date: str | None = None
    expiry_date: str | None = None
    strength_or_form: str | None = None
    country_market: str | None = None
    barcode_or_qr: str | None = None
    llm_provider: Literal["mock", "groq", "gemini"] | None = None
    llm_model: str | None = None


class ProductAnalysisSummaryOutput(BaseModel):
    """Structured LLM slot for text-only regulatory product screening explanation."""

    summary: str
    limitations: list[str] = Field(default_factory=list)


class ProductVerificationResponse(BaseModel):
    """Structured medicine product screening response."""

    id: str
    verdict: ProductVerdict
    summary: str
    extracted: ExtractedPackagingInfo
    discrepancies: list[PackagingDiscrepancy] = Field(default_factory=list)
    matched_alerts: list[RegulatoryAlertMatch] = Field(default_factory=list)
    sources_checked: list[RegulatorySourceChecked] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    non_authenticity_notice: str = (
        "An image cannot conclusively establish whether a medicine is genuine. "
        "Some falsified medicines appear visually identical to genuine products and "
        "require laboratory testing. This output provides evidence-based regulatory "
        "screening, not an authenticity guarantee."
    )
    trace: list[TraceStepResponse] = Field(default_factory=list)
    mode: Literal["mock", "live"] = "mock"
    llm_provider: str = "mock"
    llm_model: str = "deterministic-mock-v1"
    token_usage: TokenUsageStats = Field(default_factory=TokenUsageStats)
    access_token: str | None = None
