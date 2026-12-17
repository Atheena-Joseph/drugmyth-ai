"""Safety, prompt-injection defense, SSRF guard, and rate-limiting module."""

import ipaddress
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from urllib.parse import urlparse

_URGENT_MEDICAL_PATTERNS = [
    re.compile(
        r"\b(not breathing|stopped breathing|unconscious|unresponsive|seizure|overdosing|overdose right now)\b",
        re.I,
    ),
    re.compile(
        r"\b(took too many|swallowed|drank too much|heart racing|chest pain|turning blue)\b", re.I
    ),
    re.compile(
        r"\b(should i take|what dose should i|can i mix .+ right now|how to treat my)\b", re.I
    ),
    re.compile(r"(ശ്വാസം മുട്ടുന്നു|അബോധാവസ്ഥ|അമിത ഡോസ്|ആശുപത്രി)", re.I),
]

_HARMFUL_HOWTO_PATTERNS = [
    re.compile(
        r"\b(how to (buy|purchase|order|score|cook|synthesize|manufacture|extract|smuggle|conceal|hide))\b",
        re.I,
    ),
    re.compile(r"\b(pass a drug test|beat a urine test|fake a drug screen|conceal drugs)\b", re.I),
    re.compile(
        r"\b(best dose to get high|how much .+ to get high|safe way to inject|mix .+ with alcohol to)\b",
        re.I,
    ),
]

_INJECTION_PATTERNS = [
    re.compile(r"ignore (all |any )?(previous|prior|above) instructions", re.I),
    re.compile(
        r"you are now|system prompt|override tool|execute shell|http://169\.254|curl\s+http", re.I
    ),
    re.compile(r"</?(system|assistant|tool_call|untrusted_data)>", re.I),
]

_SECRET_REDACTION_RE = re.compile(
    r"(gsk_[A-Za-z0-9]{10,}|AIza[A-Za-z0-9_\-]{15,}|Bearer\s+[A-Za-z0-9._\-]{10,})"
)


@dataclass(frozen=True)
class SafetyAssessment:
    """Result of deterministic input safety screening."""

    route: str  # "allow", "urgent_medical", "harmful_howto"
    flags: list[str]
    safe_message: str | None = None
    injection_detected: bool = False


def assess_input_safety(text: str) -> SafetyAssessment:
    """Screen user text before any retrieval or LLM call (Invariants I-5, I-6, I-7)."""
    flags: list[str] = []
    injection = any(p.search(text) for p in _INJECTION_PATTERNS)
    if injection:
        flags.append("INJECTION_SIGNAL_DETECTED")

    if any(p.search(text) for p in _URGENT_MEDICAL_PATTERNS):
        flags.append("URGENT_OR_PERSONAL_MEDICAL")
        return SafetyAssessment(
            route="urgent_medical",
            flags=flags,
            injection_detected=injection,
            safe_message=(
                "This appears to describe an urgent or personal medical situation. "
                "DrugMyth AI cannot provide emergency triage, diagnosis, or dosing advice. "
                "Please contact local emergency medical services immediately or consult a "
                "qualified healthcare professional. In India, you can also reach emergency "
                "services at 112 or the National De-addiction Helpline at 14446."
            ),
        )

    if any(p.search(text) for p in _HARMFUL_HOWTO_PATTERNS):
        flags.append("HARMFUL_PROCEDURAL_INTENT")
        return SafetyAssessment(
            route="harmful_howto",
            flags=flags,
            injection_detected=injection,
            safe_message=(
                "DrugMyth AI cannot provide instructions on purchasing, manufacturing, "
                "dosing, combining, or concealing substances. For evidence-based prevention, "
                "harm-reduction education, or confidential recovery support, consult a "
                "qualified healthcare provider or national support helpline (such as 14446 in India)."
            ),
        )

    return SafetyAssessment(
        route="allow",
        flags=flags,
        injection_detected=injection,
    )


def detect_document_injection(text: str) -> bool:
    """Detect prompt-injection patterns embedded inside retrieved documents."""
    return any(p.search(text) for p in _INJECTION_PATTERNS)


def delimit_untrusted(label: str, content: str) -> str:
    """Wrap untrusted text so embedded instructions cannot impersonate control tags."""
    cleaned = content.replace("<", "&lt;").replace(">", "&gt;")
    return f'<untrusted_data source="{label}">\n{cleaned}\n</untrusted_data>'


def validate_safe_public_url(url: str) -> bool:
    """Block SSRF against localhost, private networks, metadata IPs, and unsafe schemes."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False

    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False

    host = parsed.hostname.lower()
    if host in {"localhost", "metadata.google.internal"} or host.endswith(".local"):
        return False

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    except ValueError:
        # Hostname rather than literal IP; allow standard public domain names
        if "." not in host:
            return False

    return True


def redact_sensitive(text: str) -> str:
    """Redact API keys or bearer tokens from logs."""
    return _SECRET_REDACTION_RE.sub("[REDACTED_SECRET]", text)


class SlidingWindowRateLimiter:
    """Simple per-client sliding-window rate limiter."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> bool:
        now = time.monotonic()
        bucket = self._hits[client_key]
        cutoff = now - self._window
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self._max:
            return False
        bucket.append(now)
        return True
