"""Ambiguity-preserving Romanized Malayalam (Manglish) normalizer & query expander."""

import re
from dataclasses import dataclass

# Maps Romanized variants to preserved alternatives (Malayalam + English concepts)
# without silently collapsing ambiguous tokens to a single guess.
MANGLISH_LEXICON: dict[str, list[str]] = {
    "lahari": ["ലഹരി", "substance", "drug", "dependence"],
    "kanjavu": ["കഞ്ചാവ്", "cannabis", "thc"],
    "kanjav": ["കഞ്ചാവ്", "cannabis", "thc"],
    "kanjaavu": ["കഞ്ചാവ്", "cannabis", "thc"],
    "ganja": ["കഞ്ചാവ്", "cannabis"],
    "marunnu": ["മരുന്ന്", "medication", "drug", "remedy"],
    "vedana": ["വേദന", "pain", "painkiller"],
    "vedanashamhari": ["വേദനസംഹാരി", "painkiller", "opioid"],
    "ashrithathwam": ["ആശ്രിതത്വം", "dependence", "addiction"],
    "asakthi": ["ആസക്തി", "dependence", "addiction"],
    "ottamooli": ["ഒറ്റമൂലി", "miracle cure", "herbal remedy"],
    "ottakk": ["ഒറ്റ", "single", "alone"],
    "chikilsa": ["ചികിത്സ", "treatment", "therapy"],
    "thalachor": ["തലച്ചോറ്", "brain"],
    "kuttikal": ["കുട്ടികൾ", "adolescents", "youth", "teenagers"],
    "koumaraprayam": ["കൗമാരപ്രായക്കാർ", "adolescents", "teenagers"],
    "surakshitam": ["സുരക്ഷിതം", "safe", "harmless"],
    "apakatam": ["അപകടം", "danger", "harm", "risk"],
    "apakadam": ["അപകടം", "danger", "harm", "risk"],
    "doshakaram": ["ദോഷകരം", "harmful"],
    "pukavali": ["പുകവലി", "smoking", "cigarettes"],
    "madyam": ["മദ്യം", "alcohol"],
    "madhyam": ["മദ്യം", "alcohol"],
    "illa": ["ഇല്ല", "not", "no"],
    "alla": ["അല്ല", "is not", "not"],
    "vendaa": ["വേണ്ട", "do not", "avoid"],
    "sheriyano": ["ശരിയാണോ", "is it true"],
    "nirthan": ["നിർത്താൻ", "stop", "withdrawal"],
    "aashupathri": ["ആശുപത്രി", "hospital", "medical supervision"],
}

_ENGLISH_TO_ML_BRIDGE: dict[str, list[str]] = {
    "cannabis": ["കഞ്ചാവ്"],
    "marijuana": ["കഞ്ചാവ്"],
    "dependence": ["ആശ്രിതത്വം", "ലഹരി"],
    "addiction": ["ആശ്രിതത്വം", "ലഹരി"],
    "opioid": ["ഒപിയോയിഡ്", "വേദനസംഹാരി"],
    "painkiller": ["വേദനസംഹാരി"],
    "miracle": ["ഒറ്റമൂലി", "അത്ഭുത"],
    "brain": ["തലച്ചോറ്"],
    "adolescent": ["കൗമാരപ്രായക്കാർ"],
    "teenager": ["കൗമാരപ്രായക്കാർ"],
    "treatment": ["ചികിത്സ"],
    "helpline": ["14446", "ഹെൽപ്പ്‌ലൈൻ"],
}

_ML_TO_EN_BRIDGE: dict[str, list[str]] = {
    "ലഹരി": ["substance", "dependence"],
    "ആശ്രിതത്വം": ["dependence", "addiction", "health condition"],
    "കഞ്ചാവ്": ["cannabis", "adolescent", "thc"],
    "കൗമാരപ്രായക്കാർ": ["adolescents", "brain", "youth"],
    "തലച്ചോറ്": ["brain", "memory"],
    "വേദനസംഹാരി": ["opioid", "painkillers", "prescription"],
    "ഒപിയോയിഡ്": ["opioid", "prescription", "overdose"],
    "ഒറ്റമൂലി": ["miracle cure", "herbal"],
    "ചികിത്സ": ["treatment", "counseling"],
    "മദ്യം": ["alcohol", "withdrawal"],
    "സുരക്ഷിതം": ["safe", "harmless"],
}

_WORD_RE = re.compile(r"[\u0D00-\u0D7F]+|[A-Za-z0-9]+")


@dataclass(frozen=True)
class NormalizedMultilingualText:
    """Original and normalized representations preserving ambiguous alternatives."""

    original: str
    normalized: str
    ambiguous_alternatives: dict[str, list[str]]
    cross_lingual_queries: list[str]


def normalize_and_expand(text: str, language: str) -> NormalizedMultilingualText:
    """Normalize Manglish/Malayalam while keeping ambiguity alternatives and numbers."""
    tokens = _WORD_RE.findall(text)
    alternatives: dict[str, list[str]] = {}
    en_expansions: list[str] = []
    ml_expansions: list[str] = []

    for tok in tokens:
        low = tok.lower()
        if low in MANGLISH_LEXICON:
            alts = MANGLISH_LEXICON[low]
            alternatives[tok] = alts
            ml_expansions.append(alts[0])
            en_expansions.extend(alts[1:])
        if low in _ENGLISH_TO_ML_BRIDGE:
            ml_expansions.extend(_ENGLISH_TO_ML_BRIDGE[low])
        if tok in _ML_TO_EN_BRIDGE:
            en_expansions.extend(_ML_TO_EN_BRIDGE[tok])

    # Normalized form keeps original tokens plus bracketed alternatives for retrieval clarity
    norm_parts: list[str] = [text.strip()]
    if en_expansions:
        norm_parts.append(" ".join(dict.fromkeys(en_expansions)))
    normalized = " | ".join(norm_parts) if len(norm_parts) > 1 else text.strip()

    queries: list[str] = [text.strip()]
    if en_expansions:
        queries.append(f"{text.strip()} {' '.join(dict.fromkeys(en_expansions))}")
    if ml_expansions:
        queries.append(f"{text.strip()} {' '.join(dict.fromkeys(ml_expansions))}")

    # Deduplicate queries preserving order
    unique_queries = list(dict.fromkeys(q for q in queries if q))

    return NormalizedMultilingualText(
        original=text,
        normalized=normalized,
        ambiguous_alternatives=alternatives,
        cross_lingual_queries=unique_queries,
    )
