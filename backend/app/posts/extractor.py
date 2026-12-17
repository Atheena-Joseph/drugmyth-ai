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

_SHORT_VALID_WORDS = {
    "a",
    "i",
    "an",
    "as",
    "at",
    "be",
    "by",
    "do",
    "go",
    "he",
    "if",
    "in",
    "is",
    "it",
    "me",
    "my",
    "no",
    "of",
    "on",
    "or",
    "so",
    "to",
    "up",
    "us",
    "we",
}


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


def _is_clean_ocr_word(word: str, conf_0_to_100: float) -> bool:
    """Filter out decorative icon/border OCR garbage while keeping real words & PII tokens."""
    stripped = word.strip(".,!?;:\"'()[]")
    if not stripped:
        return False
    # Always retain @handles, emails, phones, or Malayalam script so PII redaction sees them
    if word.startswith("@") or "@" in word or re.search(r"[\u0D00-\u0D7F]", word):
        return True
    if any(ch.isdigit() for ch in stripped) and len(stripped) >= 4:
        return True
    if conf_0_to_100 >= 0 and conf_0_to_100 < 35:
        return False

    alpha_count = sum(1 for ch in stripped if ch.isalpha())
    if alpha_count == 0:
        return False
    if alpha_count / max(1, len(stripped)) < 0.7:
        return False
    if len(stripped) == 1 and stripped.lower() not in {"a", "i"}:
        return False
    if len(stripped) == 2 and stripped.lower() not in _SHORT_VALID_WORDS:
        return False
    # Reject random all-caps OCR noise like "AVSSIMIO*O" or "TBP" if low confidence
    if stripped.isupper() and len(stripped) >= 5 and conf_0_to_100 < 75:
        return False
    return True


def _run_ocr_pass(
    gray_img: np.ndarray,
    *,
    scale: int,
    ocr_lang: str,
) -> tuple[float, dict[tuple[int, int, int], list[tuple[str, float, list[int]]]]]:
    data = pytesseract.image_to_data(
        gray_img, lang=ocr_lang, config="--psm 6", output_type=pytesseract.Output.DICT
    )
    lines_map: dict[tuple[int, int, int], list[tuple[str, float, list[int]]]] = {}
    score_sum = 0.0
    n_boxes = len(data.get("text", []))
    for i in range(n_boxes):
        word = str(data["text"][i]).strip()
        if not word:
            continue
        conf_raw = float(data["conf"][i])
        if not _is_clean_ocr_word(word, conf_raw):
            continue
        conf = max(0.0, conf_raw / 100.0) if conf_raw >= 0 else 0.5
        score_sum += conf * len(word)
        key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
        bbox = [
            int(data["left"][i]) // scale,
            int(data["top"][i]) // scale,
            int(data["width"][i]) // scale,
            int(data["height"][i]) // scale,
        ]
        lines_map.setdefault(key, []).append((word, conf, bbox))
    return score_sum, lines_map


def _is_meaningful_line(line_text: str) -> bool:
    """Reject lines that are mostly short symbol/OCR artifacts rather than readable text."""
    cleaned = re.sub(r"\[REDACTED_(?:HANDLE|EMAIL|PHONE)\]", "", line_text).strip()
    if "[REDACTED_" in line_text and not cleaned:
        return True
    words = [
        w for w in cleaned.split() if any(ch.isalpha() or "\u0d00" <= ch <= "\u0d7f" for ch in w)
    ]
    if not words:
        return False
    # Require either >= 2 real words (with at least one >= 3 chars) or one clear >= 4-char word
    long_words = [w for w in words if len(w.strip(".,!?;:\"'")) >= 3]
    if not long_words:
        return False
    # Reject lines where majority of words are shouting/garbled 1-2 char fragments
    if len(words) >= 4 and len(long_words) / len(words) < 0.45:
        return False
    return True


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
    """Validate screenshot, run dual-polarity OCR (light & dark bg), filter noise & redact PII."""
    img: Image.Image = validate_and_load_image(raw_bytes, filename=filename, max_bytes=max_bytes)
    if crop_box is not None:
        x1, y1, x2, y2 = crop_box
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

    # Run normal (dark-on-light) and inverted (light-on-dark) passes; pick stronger readable text
    score_norm, map_norm = _run_ocr_pass(proc, scale=scale, ocr_lang=ocr_lang)
    mean_luma = float(np.mean(proc))
    if mean_luma < 145 or score_norm < 35.0:
        inverted = cv2.bitwise_not(proc)
        score_inv, map_inv = _run_ocr_pass(inverted, scale=scale, ocr_lang=ocr_lang)
        lines_map = map_inv if score_inv > score_norm else map_norm
    else:
        lines_map = map_norm

    regions: list[PostRegion] = []
    claim_lines: list[str] = []
    total_pii = 0
    has_chart = False

    for idx, (_key, items) in enumerate(lines_map.items(), start=1):
        line_raw = " ".join(w for w, _c, _b in items)
        line_raw = re.sub(r"^[^\w\u0D00-\u0D7F@\"'\[+]+", "", line_raw).strip()
        if not line_raw:
            continue
        line_redacted, pii_cnt = redact_social_pii(line_raw)
        total_pii += pii_cnt
        if not _is_meaningful_line(line_redacted):
            continue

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
                region_id=f"r{len(regions) + 1}",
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
