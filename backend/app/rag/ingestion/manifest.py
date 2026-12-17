"""Approved source manifest validation and loading."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class ManifestSourceEntry(BaseModel):
    """Validated manifest record for a curated public-health source."""

    id: str
    canonical_url: str
    title: str
    organization: str
    language: str
    jurisdiction: str = "global"
    topic: str = "substance_use"
    source_group_id: str = "independent"
    source_quality_score: float = Field(default=0.85, ge=0.0, le=1.0)
    issued_at: str | None = None
    reviewed_at: str | None = None
    license: str = "public-health-educational"
    approval_status: Literal["approved", "pending", "disabled"] = "approved"
    enabled: bool = True
    fixture_file: str | None = None
    relevance_notes: str = ""


class SourceManifest(BaseModel):
    """Root manifest schema."""

    corpus_version: str
    sources: list[ManifestSourceEntry]


def load_manifest(manifest_path: Path) -> SourceManifest:
    """Read and validate YAML source manifest."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Source manifest not found: {manifest_path}")
    raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    return SourceManifest.model_validate(raw)
