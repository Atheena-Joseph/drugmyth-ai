"""Provenance-aware NetworkX graph, source-group deduplication, and scoring."""

from dataclasses import dataclass

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Source
from app.schemas.common import EvidenceRelation
from app.schemas.interfaces import RetrievedChunk
from app.schemas.verification import GraphEdgeSummary

DEFAULT_WEIGHTS = {
    "w_r": 0.30,  # passage relevance
    "w_s": 0.25,  # source quality
    "w_a": 0.20,  # scope/jurisdiction applicability
    "w_e": 0.25,  # evidence relation strength
}

_SUBSTANCE_CONCEPTS: dict[str, list[str]] = {
    "cannabis": ["cannabis", "thc", "marijuana", "കഞ്ചാവ്", "kanjavu", "kanjav"],
    "opioid": [
        "opioid",
        "fentanyl",
        "painkiller",
        "naloxone",
        "methadone",
        "buprenorphine",
        "ഒപിയോയിഡ്",
        "വേദനസംഹാരി",
    ],
    "alcohol": ["alcohol", "withdrawal", "delirium", "മദ്യം", "madyam"],
    "nicotine_vaping": ["nicotine", "vaping", "e-cigarette", "cigarette", "പുകവലി"],
    "tobacco_smoking": [
        "smoking",
        "smoke",
        "cigarette",
        "tobacco",
        "stress",
        "focus",
        "calm",
        "relax",
    ],
    "dependence_treatment": [
        "dependence",
        "addiction",
        "treatment",
        "counseling",
        "14446",
        "ആശ്രിതത്വം",
        "ചികിത്സ",
        "ലഹരി",
    ],
}


@dataclass(frozen=True)
class ScoredEvidence:
    """Ranked evidence item keeping direction separate from ranking score."""

    chunk: RetrievedChunk
    relation: EvidenceRelation
    source_group_id: str
    rank_score: float
    source_quality: float
    applicability: float


def extract_concepts(text: str) -> list[str]:
    """Extract canonical public-health concepts present in text."""
    low = text.lower()
    matched: list[str] = []
    for concept, triggers in _SUBSTANCE_CONCEPTS.items():
        if any(t in low for t in triggers):
            matched.append(concept)
    return matched


def score_evidence_item(
    chunk: RetrievedChunk,
    *,
    relation: EvidenceRelation,
    source_quality: float = 0.85,
    claim_concepts: list[str] | None = None,
    weights: dict[str, float] | None = None,
) -> float:
    """Interpretable linear ranking score (ranking signal only, never probability)."""
    w = weights or DEFAULT_WEIGHTS
    norm_rel = min(1.0, chunk.relevance_score * 25.0)
    chunk_concepts = set(extract_concepts(chunk.text))
    target_concepts = set(claim_concepts or [])
    if target_concepts:
        overlap = len(chunk_concepts & target_concepts) / len(target_concepts)
        applicability = 0.4 + 0.6 * overlap
    else:
        applicability = 0.6

    rel_strength = {
        EvidenceRelation.SUPPORTING: 1.0,
        EvidenceRelation.REFUTING: 1.0,
        EvidenceRelation.CONTEXT_ONLY: 0.55,
        EvidenceRelation.INSUFFICIENT: 0.10,
    }[relation]

    score = (
        w["w_r"] * norm_rel
        + w["w_s"] * source_quality
        + w["w_a"] * applicability
        + w["w_e"] * rel_strength
    )
    return round(score, 4)


class ProvenanceGraphService:
    """Builds and queries bounded 1-2 hop provenance subgraphs over approved corpus records."""

    def build_corpus_graph(self, db: Session) -> nx.DiGraph:
        """Construct NetworkX DiGraph from approved documents, chunks, orgs, and versions."""
        g = nx.DiGraph()

        sources = db.scalars(
            select(Source).where(Source.enabled.is_(True), Source.approval_status == "approved")
        ).all()
        for src in sources:
            org_node = f"org:{src.organization}"
            g.add_node(org_node, node_type="Organization", label=src.organization)

            docs = sorted(src.documents, key=lambda d: d.version)
            prev_doc_node: str | None = None
            for doc in docs:
                doc_node = f"doc:{doc.id}"
                g.add_node(
                    doc_node,
                    node_type="Document",
                    label=f"{src.title} (v{doc.version})",
                    is_current=doc.is_current,
                    source_group_id=src.source_group_id,
                )
                g.add_edge(
                    org_node,
                    doc_node,
                    edge_type="DOCUMENT_DERIVED_FROM_DOCUMENT",
                    extraction_method="manifest_metadata",
                    verification_status="verified",
                    source_span=src.canonical_url,
                )
                if prev_doc_node is not None:
                    g.add_edge(
                        doc_node,
                        prev_doc_node,
                        edge_type="DOCUMENT_SUPERSEDES_DOCUMENT",
                        extraction_method="version_history",
                        verification_status="verified",
                        source_span=f"v{doc.version} supersedes v{doc.version - 1}",
                    )
                prev_doc_node = doc_node

                if doc.is_current:
                    for ch in doc.chunks:
                        if not ch.retrieval_eligible:
                            continue
                        chk_node = f"chunk:{ch.id}"
                        g.add_node(
                            chk_node,
                            node_type="EvidenceChunk",
                            label=ch.page_or_section,
                            source_group_id=src.source_group_id,
                        )
                        g.add_edge(
                            doc_node,
                            chk_node,
                            edge_type="DOCUMENT_CONTAINS_EVIDENCE",
                            extraction_method="deterministic_chunker",
                            verification_status="verified",
                            source_span=f"{ch.page_or_section} [{ch.start_offset}:{ch.end_offset}]",
                        )
                        for concept in extract_concepts(ch.text):
                            c_node = f"concept:{concept}"
                            g.add_node(c_node, node_type="Concept", label=concept)
                            g.add_edge(
                                chk_node,
                                c_node,
                                edge_type="CLAIM_MENTIONS_CONCEPT",
                                extraction_method="lexicon_linker",
                                verification_status="tentative",
                                source_span=ch.page_or_section,
                            )
        return g

    def find_related_chunk_ids(
        self,
        db: Session,
        *,
        seed_concepts: list[str],
        exclude_chunk_ids: set[str],
        max_hops: int = 2,
        limit: int = 4,
    ) -> list[str]:
        """Bounded 1-2 hop traversal over approved corpus graph to surface missed evidence."""
        if not seed_concepts or max_hops < 1:
            return []
        g = self.build_corpus_graph(db)
        found: list[str] = []
        for concept in seed_concepts:
            c_node = f"concept:{concept}"
            if c_node not in g:
                continue
            # Concept <- Chunk (in-edges), bounded 1-2 hops via shared Document
            for neighbor in g.predecessors(c_node):
                if neighbor.startswith("chunk:"):
                    cid = neighbor.removeprefix("chunk:")
                    if cid not in exclude_chunk_ids and cid not in found:
                        found.append(cid)
                        if len(found) >= limit:
                            return found
        return found

    def build_claim_edges(
        self,
        *,
        claim_id: str,
        claim_text: str,
        evidence_relations: list[tuple[RetrievedChunk, EvidenceRelation]],
        conflicts: list[tuple[str, str, str]],
    ) -> list[GraphEdgeSummary]:
        """Produce provenance-tagged graph edges for a verified claim."""
        edges: list[GraphEdgeSummary] = []
        for concept in extract_concepts(claim_text):
            edges.append(
                GraphEdgeSummary(
                    source_node_id=f"claim:{claim_id}",
                    target_node_id=f"concept:{concept}",
                    edge_type="CLAIM_MENTIONS_CONCEPT",
                    extraction_method="lexicon_linker",
                    verification_status="tentative",
                    source_span=claim_text[:120],
                )
            )

        for chunk, rel in evidence_relations:
            edge_type = {
                EvidenceRelation.SUPPORTING: "EVIDENCE_SUPPORTS_CLAIM",
                EvidenceRelation.REFUTING: "EVIDENCE_REFUTES_CLAIM",
                EvidenceRelation.CONTEXT_ONLY: "EVIDENCE_CONTEXTUALIZES_CLAIM",
                EvidenceRelation.INSUFFICIENT: "EVIDENCE_CONTEXTUALIZES_CLAIM",
            }[rel]
            edges.append(
                GraphEdgeSummary(
                    source_node_id=f"chunk:{chunk.chunk_id}",
                    target_node_id=f"claim:{claim_id}",
                    edge_type=edge_type,
                    extraction_method="evidence_assessor_v1",
                    verification_status="verified"
                    if rel != EvidenceRelation.INSUFFICIENT
                    else "tentative",
                    source_span=f"{chunk.document_id} {chunk.page_or_section}",
                )
            )

        for cid_a, cid_b, reason in conflicts:
            edges.append(
                GraphEdgeSummary(
                    source_node_id=f"chunk:{cid_a}",
                    target_node_id=f"chunk:{cid_b}",
                    edge_type="EVIDENCE_CONTRADICTS_EVIDENCE",
                    extraction_method="contradiction_detector_v1",
                    verification_status="tentative",
                    source_span=reason[:120],
                )
            )
        return edges


def deduplicate_by_source_group(
    scored: list[ScoredEvidence],
) -> tuple[list[ScoredEvidence], dict[str, int]]:
    """Group passages by underlying original source so copies cannot inflate support."""
    by_group: dict[str, list[ScoredEvidence]] = {}
    for item in scored:
        by_group.setdefault(item.source_group_id, []).append(item)

    representatives: list[ScoredEvidence] = []
    group_counts: dict[str, int] = {}
    for gid, items in by_group.items():
        items.sort(key=lambda x: x.rank_score, reverse=True)
        representatives.append(items[0])
        group_counts[gid] = len(items)
    representatives.sort(key=lambda x: x.rank_score, reverse=True)
    return representatives, group_counts
