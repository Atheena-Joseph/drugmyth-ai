"""Medicine / product image OCR, CV, two-step confirmation, and regulatory screening routes."""

import hashlib
import hmac
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.database import get_db
from app.models.entities import ProductAnalysisRecord
from app.product.verifier import (
    create_ephemeral_product_extraction,
    load_regulatory_registry,
    sync_regulatory_alerts_to_db,
    verify_extracted_product,
    verify_medicine_product,
)
from app.product.vision import ImageValidationError
from app.schemas.products import (
    ProductExtractResponse,
    ProductVerificationResponse,
    ProductVerifyConfirmRequest,
)
from app.services.auth import AuthenticatedActor, get_optional_actor
from app.services.llm import DisallowedModelError, ProviderError, build_llm_provider
from app.services.runtime import AppRuntime, get_runtime

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def _authorize_product_record(
    rec: ProductAnalysisRecord,
    *,
    actor: AuthenticatedActor | None,
    access_token: str | None,
) -> bool:
    if actor and actor.role == "admin":
        return True
    if actor and rec.owner_id == actor.user_id:
        return True
    if access_token:
        digest = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, rec.ephemeral_token_hash)
    return False


@router.get("/alerts")
def list_regulatory_alerts(
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    """Browse curated CDSCO, WHO, and openFDA regulatory alert sources and fixtures."""
    sync_regulatory_alerts_to_db(db)
    return load_regulatory_registry()


@router.post("/extract", response_model=ProductExtractResponse)
async def extract_medicine_product(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    file: Annotated[UploadFile, File()],
    secondary_file: Annotated[UploadFile | None, File()] = None,
) -> ProductExtractResponse | JSONResponse:
    """Step 1: Validate primary (+ optional secondary) image and extract editable fields."""
    client_host = request.client.host if request.client else "unknown"
    if not runtime.rate_limiter.allow(client_host):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"code": "RATE_LIMITED", "message": "Too many requests.", "retryable": True},
        )

    raw_bytes = await file.read()
    sec_bytes = await secondary_file.read() if secondary_file is not None else None
    sec_name = secondary_file.filename if secondary_file is not None else None
    try:
        return create_ephemeral_product_extraction(
            db,
            settings=settings,
            raw_bytes=raw_bytes,
            filename=file.filename or "product.png",
            secondary_bytes=sec_bytes,
            secondary_filename=sec_name,
            owner_id=actor.user_id if actor else None,
        )
    except ImageValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc


@router.post("/{analysis_id}/verify", response_model=ProductVerificationResponse)
def verify_confirmed_product(
    analysis_id: str,
    payload: ProductVerifyConfirmRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    x_access_token: Annotated[str | None, Header()] = None,
) -> ProductVerificationResponse:
    """Step 2: Screen confirmed/edited product fields against CDSCO, WHO, and openFDA."""
    rec = db.get(ProductAnalysisRecord, analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Product analysis not found."},
        )
    if not _authorize_product_record(rec, actor=actor, access_token=x_access_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "Not authorized for this analysis."},
        )
    sync_regulatory_alerts_to_db(db)
    try:
        return verify_extracted_product(
            db, settings=settings, analysis_id=analysis_id, confirm=payload
        )
    except DisallowedModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "DISALLOWED_MODEL", "message": str(exc)},
        ) from exc
    except ProviderError as exc:
        return JSONResponse(  # type: ignore[return-value]
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "code": "PROVIDER_UNAVAILABLE",
                "message": str(exc),
                "retryable": exc.retryable,
            },
        )


@router.delete("/{analysis_id}")
def delete_product_analysis(
    analysis_id: str,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
    x_access_token: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    """Authorized purge of temporary product analysis record."""
    rec = db.get(ProductAnalysisRecord, analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Product analysis not found."},
        )
    if not _authorize_product_record(rec, actor=actor, access_token=x_access_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "Not authorized to delete this analysis."},
        )
    db.delete(rec)
    db.commit()
    return {"deleted": True, "id": analysis_id}


@router.post("/analyze", response_model=ProductVerificationResponse)
async def analyze_medicine_product(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    file: Annotated[UploadFile | None, File()] = None,
    secondary_file: Annotated[UploadFile | None, File()] = None,
    product_name: Annotated[str | None, Form()] = None,
    manufacturer: Annotated[str | None, Form()] = None,
    batch_number: Annotated[str | None, Form()] = None,
    manufacturing_date: Annotated[str | None, Form()] = None,
    expiry_date: Annotated[str | None, Form()] = None,
    strength_or_form: Annotated[str | None, Form()] = None,
    country_market: Annotated[str | None, Form()] = None,
    barcode_or_qr: Annotated[str | None, Form()] = None,
    llm_provider: Annotated[str | None, Form()] = None,
    llm_model: Annotated[str | None, Form()] = None,
) -> ProductVerificationResponse | JSONResponse:
    """One-step endpoint combining image extraction + regulatory screening."""
    client_host = request.client.host if request.client else "unknown"
    if not runtime.rate_limiter.allow(client_host):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "code": "RATE_LIMITED",
                "message": "Too many requests; please retry shortly.",
                "retryable": True,
            },
        )

    raw_bytes: bytes | None = None
    filename: str | None = None
    sec_bytes: bytes | None = None
    sec_name: str | None = None
    if file is not None:
        raw_bytes = await file.read()
        filename = file.filename or "product.png"
    if secondary_file is not None:
        sec_bytes = await secondary_file.read()
        sec_name = secondary_file.filename or "product_side2.png"

    if file is None and not any([product_name, manufacturer, batch_number]):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "NO_IMAGE_OR_FIELDS",
                "message": "Upload a medicine product image or enter packaging identifiers.",
            },
        )

    overrides = {
        "product_name": product_name,
        "manufacturer": manufacturer,
        "batch_number": batch_number,
        "manufacturing_date": manufacturing_date,
        "expiry_date": expiry_date,
        "strength_or_form": strength_or_form,
        "country_market": country_market,
        "barcode_or_qr": barcode_or_qr,
    }

    try:
        llm = (
            build_llm_provider(
                settings,
                provider_override=llm_provider,
                model_override=llm_model,
            )
            if (llm_provider is not None or llm_model is not None)
            else build_llm_provider(settings)
        )
        return verify_medicine_product(
            settings=settings,
            raw_bytes=raw_bytes,
            filename=filename,
            secondary_bytes=sec_bytes,
            secondary_filename=sec_name,
            overrides=overrides,
            llm=llm,
        )
    except DisallowedModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "DISALLOWED_MODEL", "message": str(exc)},
        ) from exc
    except ProviderError as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "code": "PROVIDER_UNAVAILABLE",
                "message": str(exc),
                "retryable": exc.retryable,
            },
        )
    except ImageValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
