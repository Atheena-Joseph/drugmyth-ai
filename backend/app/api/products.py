"""Medicine / product image OCR, CV, and regulatory screening API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.product.verifier import load_regulatory_registry, verify_medicine_product
from app.product.vision import ImageValidationError
from app.schemas.products import ProductVerificationResponse
from app.services.runtime import AppRuntime, get_runtime

router = APIRouter(prefix="/api/v1/products", tags=["products"])


@router.get("/alerts")
def list_regulatory_alerts() -> dict[str, object]:
    """Browse curated CDSCO, WHO, and openFDA regulatory alert sources and fixtures."""
    return load_regulatory_registry()


@router.post("/analyze", response_model=ProductVerificationResponse)
async def analyze_medicine_product(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Annotated[AppRuntime, Depends(get_runtime)],
    file: Annotated[UploadFile | None, File()] = None,
    product_name: Annotated[str | None, Form()] = None,
    manufacturer: Annotated[str | None, Form()] = None,
    batch_number: Annotated[str | None, Form()] = None,
    manufacturing_date: Annotated[str | None, Form()] = None,
    expiry_date: Annotated[str | None, Form()] = None,
    barcode_or_qr: Annotated[str | None, Form()] = None,
) -> ProductVerificationResponse | JSONResponse:
    """Analyze a medicine package image via CV/OCR/barcode and screen regulatory alerts."""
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
    if file is not None:
        raw_bytes = await file.read()
        filename = file.filename or "product.png"
    elif not any([product_name, manufacturer, batch_number]):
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
        "barcode_or_qr": barcode_or_qr,
    }

    try:
        return verify_medicine_product(
            settings=settings,
            raw_bytes=raw_bytes,
            filename=filename,
            overrides=overrides,
        )
    except ImageValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
