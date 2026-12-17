"""Language identification with uncertainty, code-mix detection, and override."""

import re
from dataclasses import dataclass

_MALAYALAM_CHAR_RE = re.compile(r"[\u0D00-\u0D7F]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]+")

_MANGLISH_MARKERS = {
    "lahari",
    "kanjavu",
    "kanjav",
    "kanjaavu",
    "marunnu",
    "madyam",
    "madhyam",
    "ashrithathwam",
    "asakthi",
    "apakatam",
    "apakadam",
    "kooduthal",
    "illa",
    "alla",
    "aanu",
    "anu",
    "aano",
    "sheriyano",
    "sheri",
    "thanne",
    "oru",
    "chikilsa",
    "ottamooli",
    "ottakk",
    "nirthan",
    "thalachor",
    "vedana",
    "cheyyamo",
    "pukavali",
    "kuttikal",
    "kaaranam",
    "upayogam",
    "surakshitam",
    "doshakaram",
    "padichu",
    "kittum",
    "mathi",
    "venam",
    "vendaa",
    "thettanu",
    "sathyam",
}


@dataclass(frozen=True)
class LanguageDetectionResult:
    """Language ID output preserving uncertainty and mixed-script signal."""

    chosen_language: str
    detected_language: str
    confidence: float
    is_code_mixed: bool
    alternatives: list[str]


def detect_language(text: str, user_override: str = "auto") -> LanguageDetectionResult:
    """Detect English, Malayalam, Manglish, or code-mixed text with explicit uncertainty."""
    ml_chars = len(_MALAYALAM_CHAR_RE.findall(text))
    latin_words = [w.lower() for w in _LATIN_WORD_RE.findall(text)]
    manglish_hits = [w for w in latin_words if w in _MANGLISH_MARKERS]

    has_ml_script = ml_chars >= 2
    has_latin_words = len(latin_words) >= 2
    is_code_mixed = (has_ml_script and has_latin_words) or (
        len(manglish_hits) >= 1 and len(latin_words) > len(manglish_hits)
    )

    if has_ml_script and not has_latin_words:
        detected = "ml"
        confidence = 0.95
        alts = ["ml"]
    elif has_ml_script and has_latin_words:
        detected = "ml"
        confidence = 0.72
        alts = ["ml", "en", "manglish"]
    elif len(manglish_hits) >= 2 or (len(manglish_hits) == 1 and len(latin_words) <= 6):
        detected = "manglish"
        confidence = 0.80 if len(manglish_hits) >= 2 else 0.58
        alts = ["manglish", "en"]
    elif len(manglish_hits) == 1:
        detected = "manglish"
        confidence = 0.52
        alts = ["manglish", "en"]
    else:
        detected = "en"
        confidence = 0.90 if latin_words else 0.40
        alts = ["en"] if latin_words else ["en", "manglish", "ml"]

    chosen = detected if user_override == "auto" else user_override
    return LanguageDetectionResult(
        chosen_language=chosen,
        detected_language=detected,
        confidence=round(confidence, 2),
        is_code_mixed=is_code_mixed,
        alternatives=alts,
    )
