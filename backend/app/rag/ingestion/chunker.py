"""Section-aware deterministic chunker."""

import hashlib
from dataclasses import dataclass

from app.rag.ingestion.parser import ParsedSection


@dataclass(frozen=True)
class ChunkDraft:
    """Chunk output prior to DB/vector persistence."""

    chunk_id: str
    chunk_index: int
    page_or_section: str
    start_offset: int
    end_offset: int
    text: str


def make_chunk_id(
    *,
    document_id: str,
    version: int,
    chunk_index: int,
    start_offset: int,
    end_offset: int,
) -> str:
    """Generate deterministic chunk ID so re-ingestion never creates duplicates."""
    raw = f"{document_id}:v{version}:{chunk_index}:{start_offset}:{end_offset}"
    return f"chk_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]}"


def chunk_sections(
    sections: list[ParsedSection],
    *,
    document_id: str,
    version: int,
    target_chars: int = 1600,
    overlap_chars: int = 150,
) -> list[ChunkDraft]:
    """Chunk parsed sections without splitting paragraphs mid-meaning when avoidable."""
    drafts: list[ChunkDraft] = []
    chunk_idx = 0

    for sec in sections:
        paragraphs = [p.strip() for p in sec.text.split("\n\n") if p.strip()]
        if not paragraphs:
            continue

        current_parts: list[str] = []
        current_len = 0
        chunk_start = sec.start_offset

        for para in paragraphs:
            if current_parts and current_len + len(para) + 2 > target_chars:
                joined = "\n\n".join(current_parts)
                chunk_end = chunk_start + len(joined)
                drafts.append(
                    ChunkDraft(
                        chunk_id=make_chunk_id(
                            document_id=document_id,
                            version=version,
                            chunk_index=chunk_idx,
                            start_offset=chunk_start,
                            end_offset=chunk_end,
                        ),
                        chunk_index=chunk_idx,
                        page_or_section=sec.page_or_section,
                        start_offset=chunk_start,
                        end_offset=chunk_end,
                        text=joined,
                    )
                )
                chunk_idx += 1

                tail = joined[-overlap_chars:] if overlap_chars > 0 else ""
                current_parts = [tail, para] if tail else [para]
                current_len = sum(len(p) for p in current_parts)
                chunk_start = max(sec.start_offset, chunk_end - len(tail))
            else:
                current_parts.append(para)
                current_len += len(para) + 2

        if current_parts:
            joined = "\n\n".join(current_parts)
            chunk_end = min(sec.end_offset, chunk_start + len(joined))
            drafts.append(
                ChunkDraft(
                    chunk_id=make_chunk_id(
                        document_id=document_id,
                        version=version,
                        chunk_index=chunk_idx,
                        start_offset=chunk_start,
                        end_offset=chunk_end,
                    ),
                    chunk_index=chunk_idx,
                    page_or_section=sec.page_or_section,
                    start_offset=chunk_start,
                    end_offset=chunk_end,
                    text=joined,
                )
            )
            chunk_idx += 1

    return drafts
