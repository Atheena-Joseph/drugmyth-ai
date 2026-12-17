"""Tests for Feature C: Social Media Screenshot Verification (PostVerify AI)."""

from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont


def _render_post_png(lines: list[str], *, width: int = 960, height: int = 440) -> bytes:
    img = Image.new("RGB", (width, height), color=(250, 250, 252))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=24)
    y = 30
    for line in lines:
        draw.text((36, y), line, fill=(15, 23, 42), font=font)
        y += 44
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_post_extract_redacts_pii_and_verifies_multiple_claims(client: TestClient) -> None:
    png = _render_post_png(
        [
            "@health_guru_demo",
            "Cannabis is completely harmless and safe for teenagers.",
            "Naloxone reverses opioid overdose temporarily.",
            "Call +91 9876543210",
            "Likes",
        ]
    )
    ext = client.post(
        "/api/v1/posts/extract",
        files={"file": ("ig_post.png", png, "image/png")},
    )
    assert ext.status_code == 200
    edata = ext.json()
    assert edata["pii_redacted_count"] >= 2
    assert "@health_guru_demo" not in edata["redacted_text"]
    assert "9876543210" not in edata["redacted_text"]
    assert "[REDACTED_HANDLE]" in edata["redacted_text"]
    assert "[REDACTED_PHONE]" in edata["redacted_text"]

    analysis_id = edata["analysis_id"]
    token = edata["access_token"]

    # Unauthorized verify rejected
    assert (
        client.post(
            f"/api/v1/posts/{analysis_id}/verify",
            json={"confirmed_text": edata["redacted_text"], "language": "auto"},
        ).status_code
        == 403
    )

    ver = client.post(
        f"/api/v1/posts/{analysis_id}/verify",
        headers={"X-Access-Token": token},
        json={
            "confirmed_text": (
                "Cannabis is completely harmless and safe for teenagers. "
                "Naloxone reverses opioid overdose."
            ),
            "language": "en",
            "check_provenance": False,
        },
    )
    assert ver.status_code == 200
    vdata = ver.json()
    assert vdata["post_provenance"]["status"] == "NOT_VERIFIED"
    claims = vdata["content_verification"]["claims"]
    assert len(claims) == 2
    assert {c["verdict"] for c in claims} == {"REFUTED_MISLEADING", "SUPPORTED"}

    # Authorized deletion removes record completely
    assert (
        client.delete(
            f"/api/v1/posts/{analysis_id}",
            headers={"X-Access-Token": token},
        ).status_code
        == 200
    )
    assert (
        client.delete(
            f"/api/v1/posts/{analysis_id}",
            headers={"X-Access-Token": token},
        ).status_code
        == 404
    )


def test_post_provenance_match_difference_and_ssrf_blocked(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    png = _render_post_png(["Cannabis is completely harmless for teenagers."])
    ext = client.post(
        "/api/v1/posts/extract",
        files={"file": ("post.png", png, "image/png")},
    ).json()
    aid = ext["analysis_id"]
    tok = ext["access_token"]

    # 1. SSRF / private IP URL returns SOURCE_UNAVAILABLE, never fetched
    ssrf = client.post(
        f"/api/v1/posts/{aid}/verify",
        headers={"X-Access-Token": tok},
        json={
            "confirmed_text": "Cannabis is completely harmless for teenagers.",
            "check_provenance": True,
            "public_post_url": "http://127.0.0.1:8000/secret",
        },
    ).json()
    assert ssrf["post_provenance"]["status"] == "SOURCE_UNAVAILABLE"

    # 2. Mocked accessible public post matching screenshot content -> MATCH_TO_ACCESSIBLE_SOURCE
    class _MockResp:
        status_code = 200
        text = (
            '<html><meta property="og:description" '
            'content="Cannabis is completely harmless for teenagers."></html>'
        )

    class _MockClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> "_MockClient":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def get(self, _url: str, **_kwargs: object) -> _MockResp:
            return _MockResp()

    monkeypatch.setattr(httpx, "Client", _MockClient)

    matched = client.post(
        f"/api/v1/posts/{aid}/verify",
        headers={"X-Access-Token": tok},
        json={
            "confirmed_text": "Cannabis is completely harmless for teenagers.",
            "check_provenance": True,
            "public_post_url": "https://x.com/public_health_example/status/12345",
        },
    ).json()
    assert matched["post_provenance"]["status"] == "MATCH_TO_ACCESSIBLE_SOURCE"
    # Supported/refuted claim and provenance remain clearly independent
    assert matched["content_verification"]["overall_verdict"] == "REFUTED_MISLEADING"

    # 3. Accessible source with completely different text -> DIFFERENCES_OBSERVED
    _MockResp.text = (
        '<html><meta property="og:description" content="Weather forecast for Kerala today."></html>'
    )
    diff = client.post(
        f"/api/v1/posts/{aid}/verify",
        headers={"X-Access-Token": tok},
        json={
            "confirmed_text": "Cannabis is completely harmless for teenagers.",
            "check_provenance": True,
            "public_post_url": "https://x.com/public_health_example/status/12345",
        },
    ).json()
    assert diff["post_provenance"]["status"] == "DIFFERENCES_OBSERVED"


def test_dark_background_smoking_ad_ocr_and_refutation(client: TestClient) -> None:
    """Verify dark-background white-text graphics (like SmokeLife ad) extract cleanly and refute myths."""
    img = Image.new("RGB", (960, 420), color=(18, 22, 28))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=26)
    lines = [
        "Smoking actually reduces stress.",
        "It helps you relax and feel calm.",
        "Improves focus and concentration.",
    ]
    for i, ln in enumerate(lines):
        draw.text((40, 40 + i * 60), ln, fill=(245, 245, 245), font=font)
    buf = BytesIO()
    img.save(buf, format="PNG")

    ext = client.post(
        "/api/v1/posts/extract",
        files={"file": ("dark_ad.png", buf.getvalue(), "image/png")},
    )
    assert ext.status_code == 200
    edata = ext.json()
    assert "smoking actually reduces stress" in edata["redacted_text"].lower()
    assert "improves focus" in edata["redacted_text"].lower()

    ver = client.post(
        f"/api/v1/posts/{edata['analysis_id']}/verify",
        headers={"X-Access-Token": edata["access_token"]},
        json={"confirmed_text": edata["redacted_text"], "language": "en"},
    )
    assert ver.status_code == 200
    vdata = ver.json()
    assert vdata["content_verification"]["overall_verdict"] == "REFUTED_MISLEADING"
    assert len(vdata["content_verification"]["evidence"]) >= 1
    assert any(
        "World Health Organization" in e["organization"]
        for e in vdata["content_verification"]["evidence"]
    )
