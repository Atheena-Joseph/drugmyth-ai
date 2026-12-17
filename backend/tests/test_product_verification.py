"""Tests for medicine product CV/OCR/barcode extraction and regulatory alert screening."""

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont


def _render_label_png(lines: list[str], *, width: int = 900, height: int = 360) -> bytes:
    """Create a crisp synthetic pharmaceutical packaging label image for real OCR testing."""
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=26)
    y = 30
    for line in lines:
        draw.text((40, y), line, fill=(10, 10, 10), font=font)
        y += 48
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_product_ocr_matches_cdsco_regulatory_alert(client: TestClient) -> None:
    png_bytes = _render_label_png(
        [
            "Paracetamol Tablets IP 500mg",
            "Batch No: APX2409B",
            "Mfg Date: 01/2025",
            "Exp Date: 12/2027",
            "Mfd by: Apex Remedies Pvt Ltd",
        ]
    )
    resp = client.post(
        "/api/v1/products/analyze",
        files={"file": ("label.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "REGULATORY_ALERT_MATCH"
    assert data["extracted"]["batch_number"] == "APX2409B"
    assert len(data["matched_alerts"]) >= 1
    assert data["matched_alerts"][0]["source_agency"] == "CDSCO"
    assert "cannot conclusively establish" in data["non_authenticity_notice"].lower()


def test_product_packaging_discrepancy_detected_on_inverted_dates(client: TestClient) -> None:
    png_bytes = _render_label_png(
        [
            "Ibuprofen Tablets 400mg",
            "Batch No: IBU9001",
            "Mfg Date: 06/2026",
            "Exp Date: 01/2025",
            "Mfd by: CleanCare Pharma",
        ]
    )
    resp = client.post(
        "/api/v1/products/analyze",
        files={"file": ("bad_dates.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "PACKAGING_DISCREPANCY"
    codes = {d["code"] for d in data["discrepancies"]}
    assert "EXPIRY_BEFORE_MANUFACTURE" in codes


def test_product_no_matching_alert_still_warns_non_authenticity(client: TestClient) -> None:
    png_bytes = _render_label_png(
        [
            "Vitamin C Ascorbic Acid 500mg",
            "Batch No: VIT88412",
            "Mfg Date: 02/2026",
            "Exp Date: 02/2029",
            "Mfd by: Standard Health Labs",
        ]
    )
    resp = client.post(
        "/api/v1/products/analyze",
        files={"file": ("clean_label.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "NO_MATCHING_ALERT"
    assert len(data["sources_checked"]) == 3
    assert "not an authenticity guarantee" in data["non_authenticity_notice"].lower()


def test_product_blank_image_returns_insufficient_information(client: TestClient) -> None:
    blank = _render_label_png([], width=320, height=200)
    resp = client.post(
        "/api/v1/products/analyze",
        files={"file": ("blank.png", blank, "image/png")},
    )
    assert resp.status_code == 200
    assert resp.json()["verdict"] == "INSUFFICIENT_INFORMATION"


def test_product_rejects_unsupported_file_type(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/products/analyze",
        files={"file": ("script.svg", b"<svg></svg>", "image/svg+xml")},
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_IMAGE_TYPE"


def test_product_two_step_extract_confirm_and_two_image_mismatch(client: TestClient) -> None:
    side1 = _render_label_png(
        [
            "Paracetamol Tablets IP 500mg",
            "Batch No: APX2409B",
            "Mfg Date: 01/2025",
            "Exp Date: 12/2027",
        ]
    )
    side2 = _render_label_png(
        [
            "Paracetamol Tablets IP 500mg",
            "Batch No: ZZZ9999K",
        ]
    )
    ext = client.post(
        "/api/v1/products/extract",
        files=[
            ("file", ("front.png", side1, "image/png")),
            ("secondary_file", ("back.png", side2, "image/png")),
        ],
    )
    assert ext.status_code == 200
    edata = ext.json()
    codes = {d["code"] for d in edata["discrepancies"]}
    assert "TWO_IMAGE_BATCH_MISMATCH" in codes

    aid = edata["analysis_id"]
    tok = edata["access_token"]
    ver = client.post(
        f"/api/v1/products/{aid}/verify",
        headers={"X-Access-Token": tok},
        json={
            "product_name": "Paracetamol Tablets IP 500mg",
            "manufacturer": "Apex Remedies Pvt Ltd",
            "batch_number": "APX2409B",
        },
    )
    assert ver.status_code == 200
    vdata = ver.json()
    assert vdata["verdict"] == "REGULATORY_ALERT_MATCH"
    assert "manufacturer" in vdata["extracted"]["corrected_fields"]
    assert (
        client.delete(f"/api/v1/products/{aid}", headers={"X-Access-Token": tok}).status_code == 200
    )


def test_product_flags_social_screenshot_uploaded_by_mistake(client: TestClient) -> None:
    social = _render_label_png(
        [
            "@viral_account",
            "Cannabis is harmless!",
            "Likes Comments Forwarded",
        ]
    )
    ext = client.post(
        "/api/v1/products/extract",
        files={"file": ("social.png", social, "image/png")},
    )
    assert ext.status_code == 200
    assert ext.json()["looks_like_social_screenshot"] is True
