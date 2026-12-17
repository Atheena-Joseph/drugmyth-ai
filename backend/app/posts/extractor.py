"""Multimodal social-media screenshot OCR, PII redaction, and region segmentation."""

import re
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np
import pytesseract
from PIL import Image

from app.nlp.language import detect_language
from app.product.vision import compute_sharpness, validate_and_load_image
from app.schemas.posts import PostRegion

_HANDLE_RE = re.compile(r"(?<![A-Za-z0-9._])@[A-Za-z0-9_.]{2,30}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{3,5}\)?[\s\-]?)?\d{3,5}[\s\-]?\d{4}")

_UI_CHROME_RE = re.compile(
    r"^(?:like|likes|comment|comments|share|shares|reply|repost|retweet|forwarded|sponsored|follow|view all|\d+[hm]\s*ago|\d+:\d+\s*(?:am|pm)?)$",
    re.I,
)
_CHART_CUE_RE = re.compile(r"(?:%|fig\.|chart|graph|source:|axis|rate|vs\.|percent)", re.I)
_QUOTE_CUE_RE = re.compile(r"(?:^[\"“']|reposted|quoted)", re.I)


def redact_social_pii(text: str) -> tuple[str, int]:
    """Scrub @handles, emails, and phone numbers from screenshot OCR output."""
    count = 0

    def _sub_handle(_m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return "[REDACTED_HANDLE]"

    def _sub_email(_m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return "[REDACTED_EMAIL]"

    def _sub_phone(m: re.Match[str]) -> str:
        nonlocal count
        # Avoid redacting short years or helpline 14446
        digits = re.sub(r"\D", "", m.group(0))
        if len(digits) < 7 or digits == "14446":
            return m.group(0)
        count += 1
        return "[REDACTED_PHONE]"

    out = _EMAIL_RE.sub(_sub_email, text)
    out = _HANDLE_RE.sub(_sub_handle, out)
    out = _PHONE_RE.sub(_sub_phone, out)
    return out, count


def _resolve_ocr_lang() -> str:
    try:
        langs = set(pytesseract.get_languages(config=""))
        if "mal" in langs:
            return "eng+mal"
    except Exception:
        pass
    return "eng"


@dataclass(frozen=True)
class ScreenshotExtraction:
    """Structured OCR, region segmentation, language, and quality output."""

    redacted_text: str
    regions: list[PostRegion]
    detected_language: str
    is_code_mixed: bool
    extraction_quality: str
    pii_redacted_count: int
    contains_chart_or_infographic: bool
    image_width: int
    image_height: int
    sharpness_score: float


def extract_social_screenshot(
    raw_bytes: bytes,
    *,
    filename: str,
    max_bytes: int = 10 * 1024 * 1024,
    crop_box: tuple[float, float, float, float] | None = None,
) -> ScreenshotExtraction:
    """Validate screenshot, optionally apply normalized crop, extract regions & redact PII."""
    img: Image.Image = validate_and_load_image(raw_bytes, filename=filename, max_bytes=max_bytes)
    if crop_box is not None:
        x1, y1, x2, y2 = crop_box
        # Support normalized [0..1] crop coordinates safely clamped
        left = max(0, min(img.width - 10, int(x1 * img.width)))
        top = max(0, min(img.height - 10, int(y1 * img.height)))
        right = max(left + 10, min(img.width, int(x2 * img.width)))
        bottom = max(top + 10, min(img.height, int(y2 * img.height)))
        img = img.crop((left, top, right, bottom))

    rgb = np.array(img)
    sharpness = compute_sharpness(rgb)

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape[:2]
    scale = 2 if w < 900 else 1
    proc = (
        cv2.resize(gray, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
        if scale > 1
        else gray
    )
    ocr_lang = _resolve_ocr_lang()
    data = pytesseract.image_to_data(
        proc, lang=ocr_lang, config="--psm 6", output_type=pytesseract.Output.DICT
    )

    lines_map: dict[tuple[int, int, int], list[tuple[str, float, list[int]]]] = {}
    n_boxes = len(data.get("text", []))
    for i in range(n_boxes):
        word = str(data["text"][i]).strip()
        if not word:
            continue
        conf_raw = float(data["conf"][i])
        conf = max(0.0, conf_raw / 100.0) if conf_raw >= 0 else 0.0
        key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
        bbox = [
            int(data["left"][i]) // scale,
            int(data["top"][i]) // scale,
            int(data["width"][i]) // scale,
            int(data["height"][i]) // scale,
        ]
        lines_map.setdefault(key, []).append((word, conf, bbox))

    regions: list[PostRegion] = []
    claim_lines: list[str] = []
    total_pii = 0
    has_chart = False

    for idx, (_key, items) in enumerate(lines_map.items(), start=1):
        line_raw = " ".join(w for w, _c, _b in items)
        line_redacted, pii_cnt = redact_social_pii(line_raw)
        total_pii += pii_cnt

        confs = [c for _w, c, _b in items if c > 0]
        avg_conf = round(sum(confs) / len(confs), 2) if confs else None

        xs = [b[0] for _w, _c, b in items]
        ys = [b[1] for _w, _c, b in items]
        x2s = [b[0] + b[2] for _w, _c, b in items]
        y2s = [b[1] + b[3] for _w, _c, b in items]
        line_bbox = [min(xs), min(ys), max(x2s) - min(xs), max(y2s) - min(ys)]

        rtype: Literal["caption", "overlay_text", "chart_label", "quoted_text", "ui_chrome"]
        if _UI_CHROME_RE.match(line_redacted.strip()):
            rtype = "ui_chrome"
        elif _CHART_CUE_RE.search(line_redacted):
            rtype = "chart_label"
            has_chart = True
            claim_lines.append(line_redacted)
        elif _QUOTE_CUE_RE.search(line_redacted):
            rtype = "quoted_text"
            claim_lines.append(line_redacted)
        else:
            rtype = "caption" if idx <= 3 else "overlay_text"
            claim_lines.append(line_redacted)

        regions.append(
            PostRegion(
                region_id=f"r{idx}",
                region_type=rtype,
                text=line_redacted,
                ocr_confidence=avg_conf,
                bbox=line_bbox,
            )
        )

    joined_redacted = "\n".join(claim_lines).strip()
    lang_res = detect_language(joined_redacted)

    if len(joined_redacted) < 8:
        quality = "unreadable"
    elif img.width < 200 or sharpness < 20.0:
        quality = "low_resolution_or_blurry"
    else:
        quality = "good"

    return ScreenshotExtraction(
        redacted_text=joined_redacted,
        regions=regions,
        detected_language=lang_res.detected_language,
        is_code_mixed=lang_res.is_code_mixed,
        extraction_quality=quality,
        pii_redacted_count=total_pii,
        contains_chart_or_infographic=has_chart,
        image_width=img.width,
        image_height=img.height,
        sharpness_score=round(sharpness, 2),
    )
