"""Computer vision, OCR (Tesseract), barcode/QR decoding, and packaging checks."""

import re
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import pytesseract
import zxingcpp
from PIL import Image, ImageOps

from app.schemas.products import ExtractedPackagingInfo, PackagingDiscrepancy

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


class ImageValidationError(ValueError):
    """Raised when an uploaded image fails MIME/format/size checks."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def validate_and_load_image(
    raw_bytes: bytes,
    *,
    filename: str,
    max_bytes: int = 8 * 1024 * 1024,
) -> Image.Image:
    """Validate image magic bytes, extension, and size before decoding."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ImageValidationError(
            "UNSUPPORTED_IMAGE_TYPE",
            f"Unsupported image extension '{ext}'. Allowed: JPG, JPEG, PNG, or WebP.",
        )
    if not raw_bytes:
        raise ImageValidationError("EMPTY_IMAGE", "Uploaded image is empty.")
    if len(raw_bytes) > max_bytes:
        raise ImageValidationError(
            "IMAGE_TOO_LARGE",
            f"Uploaded image exceeds maximum limit ({max_bytes} bytes).",
        )

    try:
        probe = Image.open(BytesIO(raw_bytes))
        probe.verify()
        loaded: Image.Image = Image.open(BytesIO(raw_bytes))
        transposed = ImageOps.exif_transpose(loaded)
        img: Image.Image = (transposed if transposed is not None else loaded).convert("RGB")
    except Exception as exc:
        raise ImageValidationError(
            "INVALID_IMAGE_FILE",
            f"Could not decode image file safely: {exc}",
        ) from exc

    if img.format and img.format.upper() not in {"JPEG", "PNG", "WEBP"}:
        # Note: after convert("RGB"), img.format may be None; already verified via img.verify()
        raise ImageValidationError(
            "UNSUPPORTED_IMAGE_FORMAT",
            f"Image format '{img.format}' is not supported.",
        )
    return img


def _compute_sharpness(rgb_array: np.ndarray) -> float:
    gray = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _decode_barcodes(img: Image.Image, rgb_array: np.ndarray) -> tuple[str | None, str | None]:
    """Decode 1D/2D barcodes & QR codes via zxing-cpp with OpenCV QR fallback."""
    try:
        results = zxingcpp.read_barcodes(img)
        if results:
            first = results[0]
            return str(first.text).strip(), str(first.format.name)
    except Exception:
        pass

    try:
        detector = cv2.QRCodeDetector()
        data, _bbox, _ = detector.detectAndDecode(rgb_array)
        if data and data.strip():
            return data.strip(), "QRCode"
    except Exception:
        pass

    return None, None


def _run_ocr(rgb_array: np.ndarray) -> str:
    """Run grayscale + upscaled Tesseract OCR on packaging image."""
    gray = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape[:2]
    if w < 900:
        scale = 2
        gray = cv2.resize(gray, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
    # Mild contrast normalization preserves printed drug label characters
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    text = pytesseract.image_to_string(enhanced, config="--psm 6")
    return str(text).strip()


_BATCH_RE = re.compile(
    r"(?:batch\s*(?:no\.?|number)?|b\.?\s*no\.?|lot\s*(?:no\.?)?)\s*[:#\-]?\s*([A-Z0-9\-/]{3,20})",
    re.I,
)
_MFG_RE = re.compile(
    r"(?:mfg\.?\s*(?:date|dt\.?)?|mfd\.?)\s*[:\-]?\s*([0-9]{1,2}[/\-][0-9]{2,4}|[A-Za-z]{3,9}\s*[0-9]{4})",
    re.I,
)
_EXP_RE = re.compile(
    r"(?:exp\.?\s*(?:date|dt\.?)?|expiry)\s*[:\-]?\s*([0-9]{1,2}[/\-][0-9]{2,4}|[A-Za-z]{3,9}\s*[0-9]{4})",
    re.I,
)
_MFG_BY_RE = re.compile(
    r"(?:mfd\.?\s*by|manufactured\s*by|manufacturer)\s*[:\-]?\s*([^\n\r]{3,80})",
    re.I,
)


def parse_label_fields(ocr_text: str) -> dict[str, str | None]:
    """Extract structured pharmaceutical packaging identifiers from raw OCR text."""
    lines = [ln.strip() for ln in ocr_text.splitlines() if ln.strip()]
    batch_m = _BATCH_RE.search(ocr_text)
    mfg_m = _MFG_RE.search(ocr_text)
    exp_m = _EXP_RE.search(ocr_text)
    by_m = _MFG_BY_RE.search(ocr_text)

    product_name: str | None = None
    for ln in lines:
        if any(
            skip in ln.lower()
            for skip in ("batch", "b.no", "lot", "mfg", "mfd", "exp", "manufactured by")
        ):
            continue
        if len(ln) >= 3:
            product_name = ln[:120]
            break

    return {
        "product_name": product_name,
        "manufacturer": by_m.group(1).strip() if by_m else None,
        "batch_number": batch_m.group(1).strip().upper() if batch_m else None,
        "manufacturing_date": mfg_m.group(1).strip() if mfg_m else None,
        "expiry_date": exp_m.group(1).strip() if exp_m else None,
    }


def _parse_month_year(raw: str | None) -> date | None:
    if not raw:
        return None
    cleaned = raw.strip().replace("-", "/")
    for fmt in ("%m/%Y", "%m/%y", "%d/%m/%Y", "%Y/%m", "%b %Y", "%B %Y"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return date(dt.year, dt.month, 1)
        except ValueError:
            continue
    return None


def check_packaging_discrepancies(
    info: ExtractedPackagingInfo,
) -> list[PackagingDiscrepancy]:
    """Detect date inversions, expired labels, barcode mismatches, and poor image quality."""
    discrepancies: list[PackagingDiscrepancy] = []

    if info.image_width > 0 and (info.image_width < 180 or info.image_height < 120):
        discrepancies.append(
            PackagingDiscrepancy(
                code="LOW_IMAGE_RESOLUTION",
                severity="warning",
                description=(
                    f"Image resolution ({info.image_width}x{info.image_height}) is low; "
                    "small batch/date print may be misread."
                ),
            )
        )
    elif info.image_width > 0 and info.sharpness_score < 20.0:
        discrepancies.append(
            PackagingDiscrepancy(
                code="BLURRY_IMAGE",
                severity="warning",
                description="Image sharpness is low (blurry), reducing OCR reliability.",
            )
        )

    mfg_dt = _parse_month_year(info.manufacturing_date)
    exp_dt = _parse_month_year(info.expiry_date)
    if mfg_dt and exp_dt and exp_dt <= mfg_dt:
        discrepancies.append(
            PackagingDiscrepancy(
                code="EXPIRY_BEFORE_MANUFACTURE",
                severity="critical",
                description=(
                    f"Expiry date ({info.expiry_date}) is on or before manufacturing "
                    f"date ({info.manufacturing_date})."
                ),
            )
        )

    today = datetime.now(UTC).date()
    if exp_dt and (exp_dt.year, exp_dt.month) < (today.year, today.month):
        discrepancies.append(
            PackagingDiscrepancy(
                code="PRODUCT_EXPIRED",
                severity="warning",
                description=f"Printed expiry date ({info.expiry_date}) has passed.",
            )
        )

    if info.barcode_or_qr and info.batch_number:
        bc_up = info.barcode_or_qr.upper()
        # Check if barcode explicitly carries a BATCH:/LOT: tag that disagrees with printed batch
        m = re.search(r"(?:BATCH|LOT)\s*[:=]\s*([A-Z0-9\-/]+)", bc_up)
        if m and m.group(1) != info.batch_number.upper():
            discrepancies.append(
                PackagingDiscrepancy(
                    code="BARCODE_BATCH_MISMATCH",
                    severity="critical",
                    description=(
                        f"Barcode batch identifier ({m.group(1)}) differs from printed "
                        f"batch number ({info.batch_number})."
                    ),
                )
            )

    if not info.batch_number or not info.manufacturer:
        missing = []
        if not info.batch_number:
            missing.append("batch number")
        if not info.manufacturer:
            missing.append("manufacturer")
        discrepancies.append(
            PackagingDiscrepancy(
                code="MISSING_IDENTIFIERS",
                severity="warning",
                description=(
                    f"Could not extract {', '.join(missing)} from image; confirm fields "
                    "or upload a clearer close-up of the label."
                ),
            )
        )

    return discrepancies


def extract_packaging_info(
    raw_bytes: bytes,
    *,
    filename: str,
    max_bytes: int = 8 * 1024 * 1024,
) -> ExtractedPackagingInfo:
    """Run CV quality check, barcode/QR decoding, and Tesseract OCR on an uploaded image."""
    img = validate_and_load_image(raw_bytes, filename=filename, max_bytes=max_bytes)
    rgb = np.array(img)
    sharpness = _compute_sharpness(rgb)
    barcode_val, barcode_fmt = _decode_barcodes(img, rgb)
    ocr_text = _run_ocr(rgb)
    fields = parse_label_fields(ocr_text)

    return ExtractedPackagingInfo(
        product_name=fields["product_name"],
        manufacturer=fields["manufacturer"],
        batch_number=fields["batch_number"],
        manufacturing_date=fields["manufacturing_date"],
        expiry_date=fields["expiry_date"],
        barcode_or_qr=barcode_val,
        barcode_format=barcode_fmt,
        raw_ocr_text=ocr_text,
        image_width=img.width,
        image_height=img.height,
        sharpness_score=round(sharpness, 2),
    )
