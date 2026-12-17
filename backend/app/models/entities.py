"""Relational ORM entities matching DrugMyth AI data and privacy model."""

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class User(Base):
    """Registered user or admin account."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(32), default="user")
    auth_hash: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Source(Base):
    """Manually reviewed public-health source record."""

    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    canonical_url: Mapped[str] = mapped_column(String(512), unique=True)
    title: Mapped[str] = mapped_column(String(512))
    organization: Mapped[str] = mapped_column(String(256), index=True)
    language: Mapped[str] = mapped_column(String(32), index=True)
    jurisdiction: Mapped[str] = mapped_column(String(128), default="global")
    topic: Mapped[str] = mapped_column(String(128), default="substance_use")
    source_group_id: Mapped[str] = mapped_column(String(128), default="independent")
    source_quality_score: Mapped[float] = mapped_column(Float, default=0.85)
    issued_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reviewed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    license: Mapped[str] = mapped_column(String(256), default="public-health-educational")
    approval_status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    relevance_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    documents: Mapped[list["Document"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )


class Document(Base):
    """Versioned ingested document belonging to an approved source."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("sources.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    ingest_status: Mapped[str] = mapped_column(String(32), default="pending")
    parser_version: Mapped[str] = mapped_column(String(32), default="v1")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    source: Mapped[Source] = relationship(back_populates="documents")
    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )


class Chunk(Base):
    """Traceable text passage indexed in ChromaDB and BM25."""

    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    page_or_section: Mapped[str] = mapped_column(String(128))
    start_offset: Mapped[int] = mapped_column(Integer)
    end_offset: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    index_status: Mapped[str] = mapped_column(String(32), default="indexed")
    retrieval_eligible: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    document: Mapped[Document] = relationship(back_populates="chunks")


class GraphNode(Base):
    """Provenance graph node persisted for inspection & traversal."""

    __tablename__ = "graph_nodes"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    node_type: Mapped[str] = mapped_column(String(64), index=True)
    label: Mapped[str] = mapped_column(String(256))
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")


class GraphEdge(Base):
    """Provenance graph edge with extraction method, status, and span."""

    __tablename__ = "graph_edges"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    source_node_id: Mapped[str] = mapped_column(String(128), index=True)
    target_node_id: Mapped[str] = mapped_column(String(128), index=True)
    edge_type: Mapped[str] = mapped_column(String(64), index=True)
    extraction_method: Mapped[str] = mapped_column(String(64))
    verification_status: Mapped[str] = mapped_column(String(32), default="tentative")
    source_span: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class VerificationRun(Base):
    """Verification run record; avoids storing raw text unless user opts in."""

    __tablename__ = "verification_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    ephemeral_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="completed", index=True)
    language: Mapped[str] = mapped_column(String(32))
    corpus_version: Mapped[str] = mapped_column(String(64))
    overall_verdict: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(32), default="mock")
    retrieval_rounds: Mapped[int] = mapped_column(Integer, default=0)
    save_history: Mapped[bool] = mapped_column(Boolean, default=False)
    consented_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    claims: Mapped[list["ClaimRecord"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )
    events: Mapped[list["AgentEvent"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )


class ClaimRecord(Base):
    """Claim-level verification outcome."""

    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("verification_runs.id", ondelete="CASCADE"), index=True
    )
    claim_id: Mapped[str] = mapped_column(String(32))
    text_if_consented: Mapped[str | None] = mapped_column(Text, nullable=True)
    verdict: Mapped[str] = mapped_column(String(64))
    limitations_json: Mapped[str] = mapped_column(Text, default="[]")

    run: Mapped[VerificationRun] = relationship(back_populates="claims")
    evidence_relations: Mapped[list["EvidenceRelationRecord"]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
    )


class EvidenceRelationRecord(Base):
    """Link between an extracted claim and a stored corpus chunk."""

    __tablename__ = "evidence_relations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    claim_record_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("claims.id", ondelete="CASCADE"), index=True
    )
    chunk_id: Mapped[str] = mapped_column(String(64), index=True)
    relation: Mapped[str] = mapped_column(String(32))
    source_group_id: Mapped[str] = mapped_column(String(128))
    verifier_version: Mapped[str] = mapped_column(String(32), default="v1")

    claim: Mapped[ClaimRecord] = relationship(back_populates="evidence_relations")


class AgentEvent(Base):
    """Public-safe structured trace event (never chain-of-thought or secrets)."""

    __tablename__ = "agent_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("verification_runs.id", ondelete="CASCADE"), index=True
    )
    step_name: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))
    reason_code: Mapped[str] = mapped_column(String(64), default="ok")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    run: Mapped[VerificationRun] = relationship(back_populates="events")


class AuditLog(Base):
    """Admin action audit trail."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64))
    target_type: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[str] = mapped_column(String(64))
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EvaluationRun(Base):
    """Recorded experiment evaluation results (never fabricated)."""

    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    system_name: Mapped[str] = mapped_column(String(64), index=True)
    dataset_version: Mapped[str] = mapped_column(String(64))
    split_id: Mapped[str] = mapped_column(String(32), default="test")
    corpus_hash: Mapped[str] = mapped_column(String(64))
    seed: Mapped[int] = mapped_column(Integer, default=42)
    model_id: Mapped[str] = mapped_column(String(128))
    metrics_json: Mapped[str] = mapped_column(Text)
    parameters_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RegulatoryAlertRecord(Base):
    """Persisted official or curated regulatory alert notices (CDSCO/WHO/openFDA)."""

    __tablename__ = "regulatory_alerts"

    alert_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    source_agency: Mapped[str] = mapped_column(String(32), index=True)
    alert_category: Mapped[str] = mapped_column(String(64), default="quality_alert")
    product_name: Mapped[str] = mapped_column(String(256), index=True)
    manufacturer: Mapped[str] = mapped_column(String(256))
    batch_number: Mapped[str] = mapped_column(String(128), index=True)
    jurisdiction: Mapped[str] = mapped_column(String(64), default="global")
    reason: Mapped[str] = mapped_column(Text)
    issued_date: Mapped[str] = mapped_column(String(32))
    url: Mapped[str] = mapped_column(String(512))
    is_live_api: Mapped[bool] = mapped_column(Boolean, default=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProductAnalysisRecord(Base):
    """Temporary ephemeral record for two-step medicine packaging extraction & screening."""

    __tablename__ = "product_analyses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    ephemeral_token_hash: Mapped[str] = mapped_column(String(64))
    extracted_json: Mapped[str] = mapped_column(Text)
    discrepancies_json: Mapped[str] = mapped_column(Text, default="[]")
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PostAnalysisRecord(Base):
    """Temporary ephemeral record for redacted social-media screenshot extraction & verification."""

    __tablename__ = "post_analyses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    ephemeral_token_hash: Mapped[str] = mapped_column(String(64))
    detected_language: Mapped[str] = mapped_column(String(32), default="en")
    redacted_text: Mapped[str] = mapped_column(Text, default="")
    regions_json: Mapped[str] = mapped_column(Text, default="[]")
    extraction_quality: Mapped[str] = mapped_column(String(64), default="ok")
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
