"""Regulatory alert screening against CDSCO, WHO Medical Product Alerts, and openFDA."""

import hashlib
import json
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import httpx
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.entities import ProductAnalysisRecord, RegulatoryAlertRecord
from app.product.vision import check_packaging_discrepancies, extract_packaging_info
from app.safety.guards import delimit_untrusted
from app.schemas.products import (
    ExtractedPackagingInfo,
    PackagingDiscrepancy,
    ProductAnalysisSummaryOutput,
    ProductExtractResponse,
    ProductVerdict,
    ProductVerificationResponse,
    ProductVerifyConfirmRequest,
    RegulatoryAlertMatch,
    RegulatorySourceChecked,
)
from app.schemas.verification import TraceStepResponse
from app.services.llm import BaseLLMProvider, build_llm_provider
from app.services.runtime import resolve_repo_root


def load_regulatory_registry(repo_root: Path | None = None) -> dict[str, Any]:
    """Load curated CDSCO, WHO, and openFDA regulatory alert fixture registry."""
    root = repo_root or resolve_repo_root()
    path = root / "datasets" / "manifests" / "regulatory_alerts.json"
    if not path.exists():
        return {"sources": [], "alerts": []}
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def sync_regulatory_alerts_to_db(db: Session) -> int:
    """Seed curated regulatory alerts into SQLite idempotently."""
    registry = load_regulatory_registry()
    alerts = list(registry.get("alerts", []))
    count = 0
    for a in alerts:
        aid = str(a["alert_id"])
        existing = db.get(RegulatoryAlertRecord, aid)
        if existing is None:
            db.add(
                RegulatoryAlertRecord(
                    alert_id=aid,
                    source_agency=str(a["source_agency"]),
                    alert_category=str(a.get("alert_category", "regulatory_notice")),
                    product_name=str(a["product_name"]),
                    manufacturer=str(a["manufacturer"]),
                    batch_number=str(a["batch_number"]),
                    jurisdiction=str(a.get("jurisdiction", "global")),
                    reason=str(a["reason"]),
                    issued_date=str(a["issued_date"]),
                    url=str(a["url"]),
                    is_live_api=bool(a.get("is_live_api", False)),
                )
            )
            count += 1
    if count > 0:
        db.commit()
    return count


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
                    alert_category=str(row.get("classification", "FDA Recall")),
                    jurisdiction="united_states",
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


def _screen_merged_product(
    *,
    settings: Settings,
    merged: ExtractedPackagingInfo,
    discrepancies: list[PackagingDiscrepancy],
    trace: list[TraceStepResponse],
    run_id: str,
    access_token: str | None = None,
    simulate_source_unavailable: bool = False,
    llm: BaseLLMProvider | None = None,
) -> ProductVerificationResponse:
    t2 = time.monotonic()
    checked_ts = datetime.now(UTC).isoformat()

    if simulate_source_unavailable:
        trace.append(
            TraceStepResponse(
                step="regulatory_alert_screening",
                status="failed",
                reason_code="sources_unavailable",
                duration_ms=int((time.monotonic() - t2) * 1000),
            )
        )
        return ProductVerificationResponse(
            id=run_id,
            verdict=ProductVerdict.SOURCE_UNAVAILABLE,
            summary="Regulatory alert sources are currently unavailable; screening could not be completed.",
            extracted=merged,
            discrepancies=discrepancies,
            matched_alerts=[],
            sources_checked=[
                RegulatorySourceChecked(
                    agency="CDSCO/WHO/openFDA",
                    name="Regulatory Alert Registry",
                    url="https://www.who.int/teams/regulation-prequalification/incidents-and-SF/full-list-of-who-medical-product-alerts",
                    status="unavailable",
                    checked_at=checked_ts,
                )
            ],
            limitations=["Regulatory lookup could not complete due to source unavailability."],
            trace=trace,
            mode="mock" if settings.llm_provider == "mock" else "live",
            access_token=access_token,
        )

    registry = load_regulatory_registry()
    alerts_data: list[dict[str, Any]] = list(registry.get("alerts", []))
    sources_checked = [
        RegulatorySourceChecked(
            agency=str(s["agency"]),
            name=str(s["name"]),
            url=str(s["url"]),
            status="curated_registry_checked",
            checked_at=checked_ts,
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

        # Exact batch match preserves exact alphanumeric characters
        batch_hit = bool(
            norm_batch and a_batch and (norm_batch == a_batch or norm_batch in a_batch)
        )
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
                    alert_category=str(alert.get("alert_category", "regulatory_notice")),
                    jurisdiction=str(alert.get("jurisdiction", "global")),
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
                    alert_category=str(alert.get("alert_category", "regulatory_notice")),
                    jurisdiction=str(alert.get("jurisdiction", "global")),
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
            "Packaging inconsistencies (such as expiry/manufacture date inversion, two-image mismatch, "
            "or barcode mismatch) were detected and require physical inspection."
        )
    elif not has_sufficient_id:
        verdict = ProductVerdict.INSUFFICIENT_INFORMATION
        summary = (
            "Insufficient readable identifiers (product name, batch number, or manufacturer) "
            "were extracted to screen this product reliably. Upload a sharper image or confirm fields manually."
        )
    else:
        verdict = ProductVerdict.NO_MATCHING_ALERT
        summary = "No matching alert was found in the sources checked; this does not establish authenticity."

    llm_instance = llm or build_llm_provider(settings)
    if verdict not in {ProductVerdict.INSUFFICIENT_INFORMATION, ProductVerdict.SOURCE_UNAVAILABLE}:
        t_llm = time.monotonic()
        llm_report = llm_instance.generate_structured(
            task_name="analyze_product",
            payload={
                "verdict": verdict.value,
                "deterministic_summary": summary,
                "extracted_identifiers": {
                    "product_name": delimit_untrusted("product_name", merged.product_name or ""),
                    "manufacturer": delimit_untrusted("manufacturer", merged.manufacturer or ""),
                    "batch_number": delimit_untrusted("batch_number", merged.batch_number or ""),
                    "manufacturing_date": merged.manufacturing_date,
                    "expiry_date": merged.expiry_date,
                    "strength_or_form": merged.strength_or_form,
                    "barcode_or_qr": delimit_untrusted("barcode", merged.barcode_or_qr or ""),
                },
                "discrepancies": [d.model_dump() for d in discrepancies],
                "matched_alerts": [m.model_dump() for m in matched],
                "limitations": limitations,
            },
            schema=ProductAnalysisSummaryOutput,
            timeout_seconds=settings.request_timeout_seconds,
        )
        if llm_report.summary.strip():
            summary = llm_report.summary.strip()
        if llm_report.limitations:
            limitations = list(dict.fromkeys([*limitations, *llm_report.limitations]))
        trace.append(
            TraceStepResponse(
                step="llm_product_reasoning",
                status="completed",
                reason_code=f"{llm_instance.provider_name}:{llm_instance.model_name}",
                duration_ms=int((time.monotonic() - t_llm) * 1000),
            )
        )

    mode: Literal["mock", "live"] = "mock" if llm_instance.provider_name == "mock" else "live"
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
        llm_provider=llm_instance.provider_name,
        llm_model=llm_instance.model_name,
        token_usage=llm_instance.usage,
        access_token=access_token,
    )


def create_ephemeral_product_extraction(
    db: Session,
    *,
    settings: Settings,
    raw_bytes: bytes,
    filename: str,
    secondary_bytes: bytes | None = None,
    secondary_filename: str | None = None,
    owner_id: str | None = None,
) -> ProductExtractResponse:
    """Step 1: Extract fields from primary (+ optional secondary) image into ephemeral DB record."""
    t0 = time.monotonic()
    primary = extract_packaging_info(
        raw_bytes, filename=filename, max_bytes=settings.max_image_bytes
    )
    secondary: ExtractedPackagingInfo | None = None
    if secondary_bytes is not None and secondary_filename is not None:
        secondary = extract_packaging_info(
            secondary_bytes,
            filename=secondary_filename,
            max_bytes=settings.max_image_bytes,
        )

    discrepancies = check_packaging_discrepancies(primary, secondary=secondary)
    analysis_id = f"prod_{uuid.uuid4().hex[:14]}"
    access_token = secrets.token_urlsafe(24)
    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()

    rec = ProductAnalysisRecord(
        id=analysis_id,
        owner_id=owner_id,
        ephemeral_token_hash=token_hash,
        extracted_json=primary.model_dump_json(),
        discrepancies_json=json.dumps([d.model_dump() for d in discrepancies]),
        expires_at=datetime.now(UTC) + timedelta(hours=settings.ephemeral_ttl_hours),
    )
    db.add(rec)
    db.commit()

    trace = [
        TraceStepResponse(
            step="cv_ocr_barcode_extraction",
            status="completed",
            reason_code="two_images" if secondary else "single_image",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
    ]
    return ProductExtractResponse(
        analysis_id=analysis_id,
        access_token=access_token,
        extracted=primary,
        secondary_extracted=secondary,
        discrepancies=discrepancies,
        looks_like_social_screenshot=primary.looks_like_social_screenshot,
        trace=trace,
    )


def verify_extracted_product(
    db: Session,
    *,
    settings: Settings,
    analysis_id: str,
    confirm: ProductVerifyConfirmRequest,
) -> ProductVerificationResponse:
    """Step 2: Screen confirmed product identifiers against regulatory alerts."""
    rec = db.get(ProductAnalysisRecord, analysis_id)
    if rec is None:
        raise LookupError("Product analysis record not found or expired.")

    observed = ExtractedPackagingInfo.model_validate_json(rec.extracted_json)
    updates: dict[str, object] = {}
    corrected: list[str] = list(observed.corrected_fields)
    for field in (
        "product_name",
        "manufacturer",
        "batch_number",
        "manufacturing_date",
        "expiry_date",
        "strength_or_form",
        "country_market",
        "barcode_or_qr",
    ):
        val = getattr(confirm, field)
        if val is not None and val.strip():
            cleaned = val.strip()
            if cleaned != (getattr(observed, field) or ""):
                corrected.append(field)
            updates[field] = cleaned

    updates["corrected_fields"] = sorted(set(corrected))
    merged = observed.model_copy(update=updates)
    discrepancies = check_packaging_discrepancies(merged)
    trace = [
        TraceStepResponse(
            step="user_identifier_confirmation",
            status="completed",
            reason_code=f"corrected_{len(corrected)}",
        )
    ]

    llm = build_llm_provider(
        settings,
        provider_override=confirm.llm_provider,
        model_override=confirm.llm_model,
    )
    result = _screen_merged_product(
        settings=settings,
        merged=merged,
        discrepancies=discrepancies,
        trace=trace,
        run_id=analysis_id,
        llm=llm,
    )
    rec.result_json = result.model_dump_json()
    db.commit()
    return result


def verify_medicine_product(
    *,
    settings: Settings,
    raw_bytes: bytes | None = None,
    filename: str | None = None,
    secondary_bytes: bytes | None = None,
    secondary_filename: str | None = None,
    overrides: dict[str, str | None] | None = None,
    llm: BaseLLMProvider | None = None,
) -> ProductVerificationResponse:
    """Single-step compatibility wrapper combining extraction + regulatory screening."""
    run_id = f"prod_{uuid.uuid4().hex[:14]}"
    trace: list[TraceStepResponse] = []
    t0 = time.monotonic()

    secondary: ExtractedPackagingInfo | None = None
    if raw_bytes is not None and filename is not None:
        extracted = extract_packaging_info(
            raw_bytes, filename=filename, max_bytes=settings.max_image_bytes
        )
        if secondary_bytes is not None and secondary_filename is not None:
            secondary = extract_packaging_info(
                secondary_bytes,
                filename=secondary_filename,
                max_bytes=settings.max_image_bytes,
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
    corrected: list[str] = []
    updates: dict[str, object] = {}
    for k, v in ov.items():
        if v is not None and v.strip() and k in ExtractedPackagingInfo.model_fields:
            cleaned = v.strip()
            if cleaned != (getattr(extracted, k) or ""):
                corrected.append(k)
            updates[k] = cleaned
    updates["corrected_fields"] = corrected
    merged = extracted.model_copy(update=updates)

    t1 = time.monotonic()
    discrepancies = check_packaging_discrepancies(merged, secondary=secondary)
    trace.append(
        TraceStepResponse(
            step="packaging_consistency_check",
            status="completed",
            reason_code=f"discrepancies_{len(discrepancies)}",
            duration_ms=int((time.monotonic() - t1) * 1000),
        )
    )

    return _screen_merged_product(
        settings=settings,
        merged=merged,
        discrepancies=discrepancies,
        trace=trace,
        run_id=run_id,
        llm=llm,
    )
