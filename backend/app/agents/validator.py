"""Mandatory deterministic citation and grounding validator (Invariants I-1, I-2)."""

from app.agents.schemas import ReportSynthesisOutput
from app.schemas.common import EvidenceRelation, Verdict
from app.schemas.interfaces import RetrievedChunk


def validate_claim_report(
    report: ReportSynthesisOutput,
    *,
    retrieved_map: dict[str, RetrievedChunk],
    relations_by_chunk: dict[str, EvidenceRelation],
    verifiable: bool,
) -> ReportSynthesisOutput:
    """Enforce that every cited chunk_id exists and factual verdicts have real evidence."""
    valid_ids = [cid for cid in report.evidence_ids if cid in retrieved_map]

    if not verifiable or report.verdict == Verdict.NOT_VERIFIABLE:
        return ReportSynthesisOutput(
            verdict=Verdict.NOT_VERIFIABLE,
            explanation=report.explanation,
            evidence_ids=[],
            limitations=report.limitations,
        )

    grounded_ids = [
        cid
        for cid in valid_ids
        if relations_by_chunk.get(cid)
        in {
            EvidenceRelation.SUPPORTING,
            EvidenceRelation.REFUTING,
            EvidenceRelation.CONTEXT_ONLY,
        }
    ]

    if (
        report.verdict
        in {
            Verdict.SUPPORTED,
            Verdict.REFUTED_MISLEADING,
            Verdict.MIXED_CONTEXT_DEPENDENT,
        }
        and not grounded_ids
    ):
        return ReportSynthesisOutput(
            verdict=Verdict.INSUFFICIENT_EVIDENCE,
            explanation=(
                "Insufficient verifiable evidence in the approved corpus to substantiate this claim."
            ),
            evidence_ids=[],
            limitations=[
                *report.limitations,
                "Citation validator downgraded unsupported verdict to INSUFFICIENT_EVIDENCE.",
            ],
        )

    return ReportSynthesisOutput(
        verdict=report.verdict,
        explanation=report.explanation,
        evidence_ids=grounded_ids,
        limitations=report.limitations,
    )
