"""Optional read-only public post provenance checker (never bypasses auth or blames forgery)."""

import html
import re
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx

from app.rag.embeddings.embedder import tokenize_multilingual
from app.safety.guards import validate_safe_public_url
from app.schemas.posts import PostProvenanceResult, ProvenanceStatus

_ALLOWED_PROVENANCE_DOMAINS = {
    "instagram.com",
    "www.instagram.com",
    "x.com",
    "twitter.com",
    "www.facebook.com",
    "facebook.com",
    "www.threads.net",
    "threads.net",
    "www.youtube.com",
    "youtube.com",
    "www.who.int",
    "nida.nih.gov",
    "www.unodc.org",
    "socialjustice.gov.in",
    "pubmed.ncbi.nlm.nih.gov",
}

_TAG_RE = re.compile(r"<[^>]+>")
_OG_DESC_RE = re.compile(
    r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']',
    re.I,
)


def is_allowlisted_public_post_url(url: str) -> bool:
    """Validate SSRF safety and check public platform/official-agency allowlist."""
    if not validate_safe_public_url(url):
        return False
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return host in _ALLOWED_PROVENANCE_DOMAINS or any(
        host.endswith(f".{d}") for d in _ALLOWED_PROVENANCE_DOMAINS
    )


def _extract_visible_public_text(raw_html: str) -> str:
    og_m = _OG_DESC_RE.search(raw_html)
    if og_m:
        return html.unescape(og_m.group(1)).strip()
    stripped = _TAG_RE.sub(" ", raw_html)
    return " ".join(html.unescape(stripped).split())[:2000]


def compare_post_with_public_url(
    *,
    screenshot_text: str,
    public_post_url: str | None,
    check_provenance: bool,
    timeout_s: float = 5.0,
) -> PostProvenanceResult:
    """Compare screenshot text with an accessible public post URL only when requested."""
    if not check_provenance or not public_post_url or not public_post_url.strip():
        return PostProvenanceResult(
            status=ProvenanceStatus.NOT_VERIFIED,
            explanation=(
                "An original accessible source URL was not provided or provenance check was not requested. "
                "Content factuality is evaluated independently."
            ),
            source_url=None,
            retrieved_at=None,
            observed_differences=[],
        )

    url = public_post_url.strip()
    if not is_allowlisted_public_post_url(url):
        return PostProvenanceResult(
            status=ProvenanceStatus.SOURCE_UNAVAILABLE,
            explanation=(
                "Provided URL is outside the allowlisted public-post / official-agency domains "
                "or failed SSRF safety validation."
            ),
            source_url=url,
            retrieved_at=datetime.now(UTC).isoformat(),
            observed_differences=[],
        )

    now_iso = datetime.now(UTC).isoformat()
    try:
        with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
            resp = client.get(url, headers={"Accept": "text/html,application/json"})
    except (httpx.TimeoutException, httpx.TransportError) as exc:
        return PostProvenanceResult(
            status=ProvenanceStatus.SOURCE_UNAVAILABLE,
            explanation=f"Could not reach public source ({exc}).",
            source_url=url,
            retrieved_at=now_iso,
            observed_differences=[],
        )

    if resp.status_code in {301, 302, 303, 307, 308}:
        return PostProvenanceResult(
            status=ProvenanceStatus.SOURCE_UNAVAILABLE,
            explanation="Source redirected (possible login wall or region redirect); not followed automatically.",
            source_url=url,
            retrieved_at=now_iso,
            observed_differences=[],
        )

    if resp.status_code in {401, 403, 404, 429} or resp.status_code >= 500:
        return PostProvenanceResult(
            status=ProvenanceStatus.SOURCE_UNAVAILABLE,
            explanation=f"Public source is inaccessible or gated (HTTP {resp.status_code}).",
            source_url=url,
            retrieved_at=now_iso,
            observed_differences=[],
        )

    source_text = _extract_visible_public_text(resp.text)
    if len(source_text) < 10:
        return PostProvenanceResult(
            status=ProvenanceStatus.SOURCE_UNAVAILABLE,
            explanation="Public page returned no readable post text (may require JavaScript or login).",
            source_url=url,
            retrieved_at=now_iso,
            observed_differences=[],
        )

    s_toks = set(tokenize_multilingual(screenshot_text))
    p_toks = set(tokenize_multilingual(source_text))
    if not s_toks:
        return PostProvenanceResult(
            status=ProvenanceStatus.NOT_VERIFIED,
            explanation="No readable screenshot text available for comparison.",
            source_url=url,
            retrieved_at=now_iso,
            observed_differences=[],
        )

    overlap_ratio = len(s_toks & p_toks) / len(s_toks)
    if overlap_ratio >= 0.55:
        return PostProvenanceResult(
            status=ProvenanceStatus.MATCH_TO_ACCESSIBLE_SOURCE,
            explanation=(
                f"Compared screenshot text appears consistent with the accessible public source "
                f"(token overlap {overlap_ratio:.0%}) at retrieval time. Note: this is not proof "
                "of authorship or screenshot originality."
            ),
            source_url=url,
            retrieved_at=now_iso,
            observed_differences=[],
        )

    missing_in_source = sorted(s_toks - p_toks)[:8]
    return PostProvenanceResult(
        status=ProvenanceStatus.DIFFERENCES_OBSERVED,
        explanation=(
            f"Accessible public source text differed materially from screenshot text "
            f"(overlap {overlap_ratio:.0%}). Differences may reflect post edits, partial crops, "
            "or OCR transcription variance."
        ),
        source_url=url,
        retrieved_at=now_iso,
        observed_differences=[
            f"Screenshot tokens not found in accessible source excerpt: {', '.join(missing_in_source)}"
        ]
        if missing_in_source
        else ["Text wording differed from accessible source."],
    )
