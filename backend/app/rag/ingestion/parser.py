"""Document validation and section/page-preserving text extraction."""

import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB limit
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf"}
PARSER_VERSION = "drugmyth-parser-v1"


class IngestionParseError(ValueError):
    """Raised when a document fails validation or text extraction."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ParsedSection:
    """Extracted document segment with preserved section/page and byte/char offsets."""

    page_or_section: str
    text: str
    start_offset: int
    end_offset: int


@dataclass(frozen=True)
class ParsedDocument:
    """Result of parsing and hashing a document."""

    sha256: str
    sections: list[ParsedSection]
    parser_version: str = PARSER_VERSION


def compute_sha256(raw_bytes: bytes) -> str:
    """Compute SHA-256 hex digest of raw content."""
    return hashlib.sha256(raw_bytes).hexdigest()


def parse_document_bytes(
    raw_bytes: bytes,
    *,
    filename: str,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> ParsedDocument:
    """Validate file extension/size and extract normalized sections."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise IngestionParseError(
            "UNSUPPORTED_FILE_TYPE",
            f"Unsupported extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )
    if len(raw_bytes) == 0:
        raise IngestionParseError("EMPTY_FILE", "Document file is empty.")
    if len(raw_bytes) > max_bytes:
        raise IngestionParseError(
            "FILE_TOO_LARGE",
            f"Document exceeds maximum allowed size ({max_bytes} bytes).",
        )

    sha = compute_sha256(raw_bytes)

    if ext in {".txt", ".md"}:
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise IngestionParseError("INVALID_UTF8", "Text file must be valid UTF-8.") from exc
        sections = _split_markdown_sections(text)
    else:
        sections = _extract_pdf_sections(raw_bytes)

    if not sections or all(not s.text.strip() for s in sections):
        raise IngestionParseError(
            "EMPTY_OR_SCANNED_CONTENT",
            "No extractable text found; scanned PDFs require OCR review.",
        )

    return ParsedDocument(sha256=sha, sections=sections)


def _split_markdown_sections(text: str) -> list[ParsedSection]:
    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        return []

    sections: list[ParsedSection] = []
    current_heading = "Document Body"
    buffer: list[str] = []
    section_start = 0
    cursor = 0

    for line in normalized.split("\n"):
        line_len = len(line) + 1
        stripped = line.strip()
        if stripped.startswith("#"):
            body = "\n".join(buffer).strip()
            if body:
                sections.append(
                    ParsedSection(
                        page_or_section=current_heading,
                        text=body,
                        start_offset=section_start,
                        end_offset=cursor,
                    )
                )
            current_heading = stripped.lstrip("#").strip() or "Untitled Section"
            buffer = []
            section_start = cursor + line_len
        else:
            buffer.append(line)
        cursor += line_len

    tail = "\n".join(buffer).strip()
    if tail:
        sections.append(
            ParsedSection(
                page_or_section=current_heading,
                text=tail,
                start_offset=section_start,
                end_offset=len(normalized),
            )
        )
    return sections


def _extract_pdf_sections(raw_bytes: bytes) -> list[ParsedSection]:
    try:
        reader = PdfReader(BytesIO(raw_bytes))
    except Exception as exc:
        raise IngestionParseError("PDF_PARSE_FAILED", f"Invalid PDF file: {exc}") from exc

    sections: list[ParsedSection] = []
    offset = 0
    for idx, page in enumerate(reader.pages, start=1):
        extracted = (page.extract_text() or "").strip()
        if extracted:
            end = offset + len(extracted)
            sections.append(
                ParsedSection(
                    page_or_section=f"Page {idx}",
                    text=extracted,
                    start_offset=offset,
                    end_offset=end,
                )
            )
            offset = end + 1
    return sections
