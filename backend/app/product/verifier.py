"""Regulatory alert screening against CDSCO, WHO Medical Product Alerts, and openFDA."""

import json
import time
import uuid
from pathlib import Path
from typing import Any, Literal

import httpx

from app.config import Settings
from app.product.vision import check_packaging_discrepancies, extract_packaging_info
from app.schemas.products import (
    ExtractedPackagingInfo,
    ProductVerdict,
    ProductVerificationResponse,
    RegulatoryAlertMatch,
    RegulatorySourceChecked,
)
from app.schemas.verification import TraceStepResponse
from app.services.runtime import resolve_repo_root


def load_regulatory_registry(repo_root: Path | None = None) -> dict[str, Any]:
    """Load curated CDSCO, WHO, and openFDA regulatory alert fixture registry."""
    root = repo_root or resolve_repo_root()
    path = root / "datasets" / "manifests" / "regulatory_alerts.json"
    if not path.exists():
        return {"sources": [], "alerts": []}
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _norm(val: str | None) -> str:
    if not val:
        return ""
    return " ".join(val.lower().replace("-", "").split())


def _query_live_openfda(
    *,
    product_name: str | None,
    batch_number: str | None,
    timeout_s: float = 5.0,
) -> tuple[list[RegulatoryAlertMatch], str]:
    """Optional read-only query against fixed public openFDA Drug Enforcement API."""
    terms: list[str] = []
    if batch_number:
        safe_b = "".join(ch for ch in batch_number if ch.isalnum())
        if safe_b:
            terms.append(f'code_info:"{safe_b}"')
    if product_name:
        first_word = "".join(ch for ch in product_name.split()[0] if ch.isalnum())
        if len(first_word) >= 4:
            terms.append(f'product_description:"{first_word}"')
    if not terms:
        return [], "skipped_no_query_terms"

    query = " AND ".join(terms) if len(terms) > 1 else terms[0]
    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.get(
                "https://api.fda.gov/drug/enforcement.json",
                params={"search": query, "limit": 3},
            )
        if resp.status_code == 404:
            return [], "live_checked_no_matches"
        if resp.status_code >= 400:
            return [], f"live_http_{resp.status_code}"
        data = resp.json()
        matches: list[RegulatoryAlertMatch] = []
        for row in data.get("results", []):
            matches.append(
                RegulatoryAlertMatch(
                    alert_id=str(row.get("recall_number", "OPENFDA-LIVE")),
                    source_agency="openFDA",
                    match_strength="partial_identifier",
                    product_name=str(row.get("product_description", ""))[:120],
                    manufacturer=str(row.get("recalling_firm", "Unknown")),
                    batch_number=str(row.get("code_info", ""))[:60],
                    reason=str(row.get("reason_for_recall", ""))[:240],
                    issued_date=str(row.get("recall_initiation_date", "")),
                    url="https://open.fda.gov/apis/drug/enforcement/",
                    is_live_api=True,
                )
            )
        return matches, "live_checked"
    except (httpx.TimeoutException, httpx.TransportError):
        return [], "live_unavailable_fallback_to_curated"


def verify_medicine_product(
    *,
    settings: Settings,
    raw_bytes: bytes | None = None,
    filename: str | None = None,
    overrides: dict[str, str | None] | None = None,
) -> ProductVerificationResponse:
    """Extract packaging metadata via CV/OCR and screen against regulatory alerts."""
    run_id = f"prod_{uuid.uuid4().hex[:14]}"
    trace: list[TraceStepResponse] = []
    t0 = time.monotonic()

    if raw_bytes is not None and filename is not None:
        extracted = extract_packaging_info(
            raw_bytes, filename=filename, max_bytes=settings.max_image_bytes
        )
        trace.append(
            TraceStepResponse(
                step="cv_ocr_barcode_extraction",
                status="completed",
                reason_code="extracted_from_image",
                duration_ms=int((time.monotonic() - t0) * 1000),
            )
        )
    else:
        extracted = ExtractedPackagingInfo()
        trace.append(
            TraceStepResponse(
                step="cv_ocr_barcode_extraction",
                status="skipped",
                reason_code="manual_fields_only",
            )
        )

    ov = overrides or {}
    merged = extracted.model_copy(
        update={
            k: v.strip()
            for k, v in ov.items()
            if v is not None and v.strip() and k in ExtractedPackagingInfo.model_fields
        }
    )

    t1 = time.monotonic()
    discrepancies = check_packaging_discrepancies(merged)
    trace.append(
        TraceStepResponse(
            step="packaging_consistency_check",
            status="completed",
            reason_code=f"discrepancies_{len(discrepancies)}",
            duration_ms=int((time.monotonic() - t1) * 1000),
        )
    )

    t2 = time.monotonic()
    registry = load_regulatory_registry()
    alerts_data: list[dict[str, Any]] = list(registry.get("alerts", []))
    sources_checked = [
        RegulatorySourceChecked(
            agency=str(s["agency"]),
            name=str(s["name"]),
            url=str(s["url"]),
            status="curated_registry_checked",
        )
        for s in registry.get("sources", [])
    ]

    norm_prod = _norm(merged.product_name)
    norm_mfg = _norm(merged.manufacturer)
    norm_batch = _norm(merged.batch_number)

    matched: list[RegulatoryAlertMatch] = []
    for alert in alerts_data:
        a_prod = _norm(alert.get("product_name"))
        a_mfg = _norm(alert.get("manufacturer"))
        a_batch = _norm(alert.get("batch_number"))

        batch_hit = bool(norm_batch and a_batch and (norm_batch == a_batch or norm_batch in a_batch))
        prod_hit = bool(
            norm_prod
            and a_prod
            and (
                norm_prod in a_prod
                or a_prod in norm_prod
                or len(set(norm_prod.split()) & set(a_prod.split())) >= 2
            )
        )
        mfg_hit = bool(norm_mfg and a_mfg and (norm_mfg in a_mfg or a_mfg in norm_mfg))

        if batch_hit and (prod_hit or mfg_hit):
            matched.append(
                RegulatoryAlertMatch(
                    alert_id=str(alert["alert_id"]),
                    source_agency=alert["source_agency"],
                    match_strength="exact_batch_and_product",
                    product_name=str(alert["product_name"]),
                    manufacturer=str(alert["manufacturer"]),
                    batch_number=str(alert["batch_number"]),
                    reason=str(alert["reason"]),
                    issued_date=str(alert["issued_date"]),
                    url=str(alert["url"]),
                    is_live_api=False,
                )
            )
        elif batch_hit or (prod_hit and mfg_hit) or prod_hit:
            matched.append(
                RegulatoryAlertMatch(
                    alert_id=str(alert["alert_id"]),
                    source_agency=alert["source_agency"],
                    match_strength="partial_identifier",
                    product_name=str(alert["product_name"]),
                    manufacturer=str(alert["manufacturer"]),
                    batch_number=str(alert["batch_number"]),
                    reason=str(alert["reason"]),
                    issued_date=str(alert["issued_date"]),
                    url=str(alert["url"]),
                    is_live_api=False,
                )
            )

    if settings.enable_live_openfda and (merged.product_name or merged.batch_number):
        live_hits, live_status = _query_live_openfda(
            product_name=merged.product_name,
            batch_number=merged.batch_number,
        )
        matched.extend(live_hits)
        for src in sources_checked:
            if src.agency == "openFDA":
                src.status = live_status

    trace.append(
        TraceStepResponse(
            step="regulatory_alert_screening",
            status="completed",
            reason_code=f"matches_{len(matched)}",
            duration_ms=int((time.monotonic() - t2) * 1000),
        )
    )

    exact_matches = [m for m in matched if m.match_strength == "exact_batch_and_product"]
    critical_discrepancies = [d for d in discrepancies if d.severity == "critical"]
    has_sufficient_id = bool(merged.product_name and (merged.batch_number or merged.manufacturer))

    limitations = [
        "Curated CDSCO/WHO/openFDA fixture records are screened offline; enable live openFDA for real-time US recall queries.",
        "Visual packaging inspection cannot detect counterfeit medicines with identical external printing.",
    ]

    if exact_matches:
        verdict = ProductVerdict.REGULATORY_ALERT_MATCH
        summary = (
            f"Product and batch identifier matched {len(exact_matches)} official regulatory alert(s) "
            f"({', '.join(m.alert_id for m in exact_matches)}). Do not consume without pharmacist/regulator verification."
        )
    elif matched:
        verdict = ProductVerdict.POSSIBLE_MATCH
        summary = (
            f"Partial identifier match found against {len(matched)} regulatory record(s). "
            "Confirm exact batch number, manufacturer, and dosage strength before acting."
        )
    elif critical_discrepancies:
        verdict = ProductVerdict.PACKAGING_DISCREPANCY
        summary = (
            "Packaging inconsistencies (such as expiry/manufacture date inversion or barcode mismatch) "
            "were detected and require physical inspection."
        )
    elif not has_sufficient_id:
        verdict = ProductVerdict.INSUFFICIENT_INFORMATION
        summary = (
            "Insufficient readable identifiers (product name, batch number, or manufacturer) "
            "were extracted to screen this product reliably. Upload a sharper image or confirm fields manually."
        )
    else:
        verdict = ProductVerdict.NO_MATCHING_ALERT
        summary = (
            "No matching regulatory alert was found in the checked CDSCO, WHO, and openFDA records. "
            "Absence of an alert does NOT guarantee authenticity."
        )

    mode: Literal["mock", "live"] = "mock" if settings.llm_provider == "mock" else "live"
    return ProductVerificationResponse(
        id=run_id,
        verdict=verdict,
        summary=summary,
        extracted=merged,
        discrepancies=discrepancies,
        matched_alerts=matched,
        sources_checked=sources_checked,
        limitations=limitations,
        trace=trace,
        mode=mode,
    )
