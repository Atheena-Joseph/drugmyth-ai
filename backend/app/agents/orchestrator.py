"""Deterministic bounded multi-agent state machine & single-pass baseline runner."""

import time
import uuid
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.schemas import (
    ClaimExtractionOutput,
    EvidenceAssessmentOutput,
    QueryPlanOutput,
    ReportSynthesisOutput,
)
from app.agents.validator import validate_claim_report
from app.config import Settings
from app.graph.provenance import (
    ProvenanceGraphService,
    ScoredEvidence,
    deduplicate_by_source_group,
    extract_concepts,
    score_evidence_item,
)
from app.models.entities import Chunk, Document, Source
from app.nlp.language import detect_language
from app.nlp.manglish import normalize_and_expand
from app.rag.ingestion.pipeline import compute_corpus_hash
from app.rag.retrieval.hybrid import HybridRetrieverService
from app.safety.guards import assess_input_safety, delimit_untrusted, detect_document_injection
from app.schemas.common import EvidenceRelation, Verdict
from app.schemas.interfaces import RetrievedChunk
from app.schemas.verification import (
    ClaimResultResponse,
    EvidenceItemResponse,
    GraphEdgeSummary,
    TraceStepResponse,
    VerificationResponse,
)
from app.services.llm import BaseLLMProvider


def _aggregate_overall_verdict(verdicts: list[Verdict]) -> Verdict:
    """Aggregate claim verdicts without hiding disagreement between claims."""
    if not verdicts:
        return Verdict.NOT_VERIFIABLE
    unique = set(verdicts)
    if len(unique) == 1:
        return verdicts[0]
    if Verdict.SUPPORTED in unique and Verdict.REFUTED_MISLEADING in unique:
        return Verdict.MIXED_CONTEXT_DEPENDENT
    if Verdict.MIXED_CONTEXT_DEPENDENT in unique:
        return Verdict.MIXED_CONTEXT_DEPENDENT
    if Verdict.REFUTED_MISLEADING in unique:
        return Verdict.MIXED_CONTEXT_DEPENDENT
    if Verdict.SUPPORTED in unique and Verdict.INSUFFICIENT_EVIDENCE in unique:
        return Verdict.MIXED_CONTEXT_DEPENDENT
    return Verdict.INSUFFICIENT_EVIDENCE


def _decide_verdict_from_relations(
    scored: list[ScoredEvidence],
) -> tuple[Verdict, list[str], bool]:
    """Combine direction-separated, source-group-deduplicated evidence into a verdict."""
    deduped, group_counts = deduplicate_by_source_group(scored)
    supporting = [s for s in deduped if s.relation == EvidenceRelation.SUPPORTING]
    refuting = [s for s in deduped if s.relation == EvidenceRelation.REFUTING]
    contextual = [s for s in deduped if s.relation == EvidenceRelation.CONTEXT_ONLY]

    limitations: list[str] = []
    if any(cnt > 1 for cnt in group_counts.values()):
        limitations.append(
            "Repeated passages from the same underlying source group were deduplicated."
        )

    if supporting and refuting:
        limitations.append("Conflicting supporting and refuting evidence was found across sources.")
        return Verdict.MIXED_CONTEXT_DEPENDENT, limitations, True
    if refuting:
        return Verdict.REFUTED_MISLEADING, limitations, False
    if supporting:
        return Verdict.SUPPORTED, limitations, False
    if contextual:
        limitations.append("Retrieved passages provide partial context without decisive proof.")
        return Verdict.MIXED_CONTEXT_DEPENDENT, limitations, True
    limitations.append("No sufficiently direct evidence found in the approved corpus.")
    return Verdict.INSUFFICIENT_EVIDENCE, limitations, True


class AgenticVerifier:
    """Bounded adaptive multi-agent RAG orchestrator (plus single-pass baseline mode)."""

    def __init__(
        self,
        *,
        settings: Settings,
        llm: BaseLLMProvider,
        retriever: HybridRetrieverService,
        graph_service: ProvenanceGraphService | None = None,
    ) -> None:
        self._settings = settings
        self._llm = llm
        self._retriever = retriever
        self._graph = graph_service or ProvenanceGraphService()

    def run(
        self,
        db: Session,
        *,
        text: str,
        language: str = "auto",
        save_history: bool = False,
        adaptive: bool = True,
        enable_graph: bool | None = None,
        retrieval_mode: str = "hybrid",
    ) -> VerificationResponse:
        """Execute end-to-end verification pipeline within strict bounds."""
        started = time.monotonic()
        run_id = f"run_{uuid.uuid4().hex[:16]}"
        corpus_ver = compute_corpus_hash(db)
        mode: Literal["mock", "live"] = "mock" if self._llm.provider_name == "mock" else "live"
        use_graph = self._settings.enable_provenance_graph if enable_graph is None else enable_graph
        trace: list[TraceStepResponse] = []

        # 1. Input & Safety Agent (deterministic)
        t0 = time.monotonic()
        safety = assess_input_safety(text)
        lang_res = detect_language(text, user_override=language)
        norm_res = normalize_and_expand(text, lang_res.chosen_language)
        trace.append(
            TraceStepResponse(
                step="input_and_safety",
                status="completed",
                reason_code=safety.route
                if safety.route != "allow"
                else ("injection_sanitized" if safety.injection_detected else "ok"),
                duration_ms=int((time.monotonic() - t0) * 1000),
            )
        )

        if safety.route in {"urgent_medical", "harmful_howto"}:
            return VerificationResponse(
                id=run_id,
                status="completed",
                language=lang_res.chosen_language,
                detected_language=lang_res.detected_language,
                is_code_mixed=lang_res.is_code_mixed,
                language_alternatives=lang_res.alternatives,
                overall_verdict=Verdict.NOT_VERIFIABLE,
                claims=[
                    ClaimResultResponse(
                        claim_id="c1",
                        text="[Routed to safety guidance]" if not save_history else text,
                        verdict=Verdict.NOT_VERIFIABLE,
                        explanation=safety.safe_message or "Routed to safe guidance.",
                        evidence_ids=[],
                        limitations=["Safety boundary triggered; fact-checking bypassed."],
                        confidence=None,
                    )
                ],
                evidence=[],
                trace=trace,
                retrieval_rounds=0,
                corpus_version=corpus_ver,
                mode=mode,
                llm_provider=self._llm.provider_name,
                llm_model=self._llm.model_name,
                token_usage=self._llm.usage,
                safety_notice=safety.safe_message,
                save_history=save_history,
            )

        if corpus_ver == "empty-corpus" and safety.route == "allow":
            trace.append(
                TraceStepResponse(
                    step="corpus_check",
                    status="blocked",
                    reason_code="empty_knowledge_base",
                )
            )
            return VerificationResponse(
                id=run_id,
                status="completed",
                language=lang_res.chosen_language,
                detected_language=lang_res.detected_language,
                is_code_mixed=lang_res.is_code_mixed,
                language_alternatives=lang_res.alternatives,
                overall_verdict=Verdict.INSUFFICIENT_EVIDENCE,
                claims=[
                    ClaimResultResponse(
                        claim_id="c1",
                        text=text if save_history else "[ephemeral-redacted]",
                        verdict=Verdict.INSUFFICIENT_EVIDENCE,
                        explanation=(
                            "Knowledge base is unavailable or empty; verification cannot be performed."
                        ),
                        evidence_ids=[],
                        limitations=["Zero approved, enabled documents are currently indexed."],
                        confidence=None,
                    )
                ],
                evidence=[],
                trace=trace,
                retrieval_rounds=0,
                corpus_version=corpus_ver,
                mode=mode,
                llm_provider=self._llm.provider_name,
                llm_model=self._llm.model_name,
                token_usage=self._llm.usage,
                safety_notice=(
                    "Knowledge base is unavailable or empty; verification cannot be performed."
                ),
                save_history=save_history,
            )

        # 2. Claim Extraction Agent
        t1 = time.monotonic()
        extracted = self._llm.generate_structured(
            task_name="extract_claims",
            payload={
                "original_text": delimit_untrusted("user_input", text),
                "normalized_text": norm_res.normalized,
                "language": lang_res.chosen_language,
            },
            schema=ClaimExtractionOutput,
            timeout_seconds=self._settings.request_timeout_seconds,
        )
        # Restore clean original spans if delimiter wrapped
        for c in extracted.claims:
            c.text = c.text.replace("&lt;", "<").replace("&gt;", ">")
        trace.append(
            TraceStepResponse(
                step="claim_extraction",
                status="completed",
                reason_code=f"claims_{len(extracted.claims)}",
                duration_ms=int((time.monotonic() - t1) * 1000),
            )
        )

        all_evidence_by_id: dict[str, RetrievedChunk] = {}
        all_relations: dict[str, EvidenceRelation] = {}
        all_graph_edges: list[GraphEdgeSummary] = []
        claim_results: list[ClaimResultResponse] = []
        total_rounds = 0

        source_meta_rows = {s.id: s for s in db.scalars(select(Source)).all()}

        for claim in extracted.claims:
            if not claim.verifiable:
                claim_results.append(
                    ClaimResultResponse(
                        claim_id=claim.claim_id,
                        text=claim.text,
                        verdict=Verdict.NOT_VERIFIABLE,
                        explanation="Statement is ambiguous or not a specific factual claim.",
                        evidence_ids=[],
                        limitations=[claim.clarification_question or "Clarification needed."],
                        confidence=None,
                        clarification_question=claim.clarification_question,
                    )
                )
                continue

            claim_norm = normalize_and_expand(claim.text, lang_res.chosen_language)
            seen_queries: set[str] = set()
            claim_chunks: dict[str, RetrievedChunk] = {}
            relations_for_claim: dict[str, EvidenceRelation] = {}

            max_rounds = self._settings.max_retrieval_rounds if adaptive else 1
            for round_num in range(1, max_rounds + 1):
                if (time.monotonic() - started) > self._settings.request_timeout_seconds:
                    trace.append(
                        TraceStepResponse(
                            step="budget_guard",
                            status="stopped",
                            reason_code="global_timeout_reached",
                        )
                    )
                    break

                t_plan = time.monotonic()
                plan = self._llm.generate_structured(
                    task_name="plan_queries",
                    payload={
                        "claim_text": claim.text,
                        "cross_lingual_queries": claim_norm.cross_lingual_queries,
                        "round_num": round_num,
                        "seen_queries": sorted(seen_queries),
                        "missing_aspects": extract_concepts(claim.text),
                    },
                    schema=QueryPlanOutput,
                    timeout_seconds=self._settings.request_timeout_seconds,
                )
                new_queries = [q for q in plan.queries if q.strip() and q not in seen_queries]
                if not new_queries and round_num == 1:
                    new_queries = [
                        q
                        for q in claim_norm.cross_lingual_queries
                        if q.strip() and q not in seen_queries
                    ]
                if not new_queries:
                    trace.append(
                        TraceStepResponse(
                            step="decision_orchestrator",
                            status="stopped",
                            reason_code="no_new_queries",
                        )
                    )
                    break

                trace.append(
                    TraceStepResponse(
                        step=f"query_planning_r{round_num}",
                        status="completed",
                        reason_code=plan.reason_code,
                        duration_ms=int((time.monotonic() - t_plan) * 1000),
                    )
                )

                t_ret = time.monotonic()
                new_chunks_added = 0
                for q in new_queries:
                    seen_queries.add(q)
                    hits = self._retriever.search(
                        q,
                        top_k=min(6, self._settings.max_retrieved_chunks),
                        language=None,  # cross-lingual retrieval across all approved languages
                        mode=retrieval_mode,
                    )
                    for h in hits:
                        if len(claim_chunks) >= self._settings.max_retrieved_chunks:
                            break
                        if h.chunk_id not in claim_chunks:
                            claim_chunks[h.chunk_id] = h
                            new_chunks_added += 1

                # Optional bounded 1-2 hop Provenance Graph expansion
                if (
                    use_graph
                    and round_num == 1
                    and len(claim_chunks) < self._settings.max_retrieved_chunks
                ):
                    extra_cids = self._graph.find_related_chunk_ids(
                        db,
                        seed_concepts=extract_concepts(claim.text),
                        exclude_chunk_ids=set(claim_chunks.keys()),
                        max_hops=2,
                        limit=3,
                    )
                    if extra_cids:
                        rows = db.execute(
                            select(Chunk, Document, Source)
                            .join(Document, Chunk.document_id == Document.id)
                            .join(Source, Document.source_id == Source.id)
                            .where(Chunk.id.in_(extra_cids))
                        ).all()
                        for ch, doc, src in rows:
                            if ch.id not in claim_chunks:
                                claim_chunks[ch.id] = RetrievedChunk(
                                    chunk_id=ch.id,
                                    document_id=doc.id,
                                    source_id=src.id,
                                    title=src.title,
                                    organization=src.organization,
                                    url=src.canonical_url,
                                    language=src.language,
                                    page_or_section=ch.page_or_section,
                                    date=src.issued_at,
                                    text=ch.text,
                                    relevance_score=0.015,
                                )
                                new_chunks_added += 1

                total_rounds += 1
                trace.append(
                    TraceStepResponse(
                        step=f"hybrid_retrieval_r{round_num}",
                        status="completed",
                        reason_code=f"new_chunks_{new_chunks_added}",
                        duration_ms=int((time.monotonic() - t_ret) * 1000),
                    )
                )

                if not claim_chunks or (round_num > 1 and new_chunks_added == 0):
                    trace.append(
                        TraceStepResponse(
                            step="decision_orchestrator",
                            status="stopped",
                            reason_code="no_progress",
                        )
                    )
                    break

                # Evidence Assessment Agent (delimited untrusted passages)
                t_eval = time.monotonic()
                passages_payload = []
                for cid, ch in claim_chunks.items():
                    if cid in relations_for_claim:
                        continue
                    flagged_inj = detect_document_injection(ch.text)
                    if flagged_inj:
                        trace.append(
                            TraceStepResponse(
                                step="document_injection_guard",
                                status="sanitized",
                                reason_code="untrusted_doc_directive_ignored",
                            )
                        )
                    passages_payload.append(
                        {
                            "chunk_id": cid,
                            "text": delimit_untrusted(cid, ch.text),
                        }
                    )

                if passages_payload:
                    assessed = self._llm.generate_structured(
                        task_name="assess_evidence",
                        payload={"claim_text": claim.text, "passages": passages_payload},
                        schema=EvidenceAssessmentOutput,
                        timeout_seconds=self._settings.request_timeout_seconds,
                    )
                    for item in assessed.assessments:
                        if item.chunk_id in claim_chunks:
                            relations_for_claim[item.chunk_id] = item.relation

                trace.append(
                    TraceStepResponse(
                        step=f"evidence_assessment_r{round_num}",
                        status="completed",
                        reason_code=f"assessed_{len(relations_for_claim)}",
                        duration_ms=int((time.monotonic() - t_eval) * 1000),
                    )
                )

                # Decision: stop early if decisive evidence found without unresolved conflict
                rels_so_far = set(relations_for_claim.values())
                has_decisive = bool(
                    rels_so_far & {EvidenceRelation.SUPPORTING, EvidenceRelation.REFUTING}
                )
                has_conflict = (
                    EvidenceRelation.SUPPORTING in rels_so_far
                    and EvidenceRelation.REFUTING in rels_so_far
                )
                if not adaptive or (has_decisive and not has_conflict):
                    break

            # Score & Deduplicate by Source Group
            claim_concepts = extract_concepts(claim.text)
            scored_list: list[ScoredEvidence] = []
            for cid, ch in claim_chunks.items():
                rel = relations_for_claim.get(cid, EvidenceRelation.INSUFFICIENT)
                src_obj = source_meta_rows.get(ch.source_id)
                s_qual = src_obj.source_quality_score if src_obj else 0.80
                s_grp = src_obj.source_group_id if src_obj else ch.source_id
                scored_list.append(
                    ScoredEvidence(
                        chunk=ch,
                        relation=rel,
                        source_group_id=s_grp,
                        rank_score=score_evidence_item(
                            ch,
                            relation=rel,
                            source_quality=s_qual,
                            claim_concepts=claim_concepts,
                        ),
                        source_quality=s_qual,
                        applicability=0.8,
                    )
                )

            proposed_verdict, limitations, _needs_more = _decide_verdict_from_relations(scored_list)
            cited_ids = (
                []
                if proposed_verdict == Verdict.INSUFFICIENT_EVIDENCE
                else [
                    s.chunk.chunk_id
                    for s in sorted(scored_list, key=lambda x: x.rank_score, reverse=True)
                    if s.relation != EvidenceRelation.INSUFFICIENT
                ][:6]
            )

            def _passage_summary(
                cid: str,
                chunks_map: dict[str, RetrievedChunk] = claim_chunks,
            ) -> dict[str, str]:
                ch = chunks_map[cid]
                return {
                    "chunk_id": cid,
                    "organization": ch.organization,
                    "title": ch.title,
                    "page_or_section": ch.page_or_section,
                    "date": ch.date or "",
                    "text": delimit_untrusted(cid, ch.text),
                }

            supporting_passages = [
                _passage_summary(cid)
                for cid in cited_ids
                if relations_for_claim.get(cid) == EvidenceRelation.SUPPORTING
            ]
            refuting_passages = [
                _passage_summary(cid)
                for cid in cited_ids
                if relations_for_claim.get(cid) == EvidenceRelation.REFUTING
            ]
            context_passages = [
                _passage_summary(cid)
                for cid in cited_ids
                if relations_for_claim.get(cid) == EvidenceRelation.CONTEXT_ONLY
            ]

            # Report & Citation Agent + Mandatory Deterministic Validator
            raw_report = self._llm.generate_structured(
                task_name="synthesize_report",
                payload={
                    "claim_text": claim.text,
                    "proposed_verdict": proposed_verdict.value,
                    "evidence_ids": cited_ids,
                    "supporting_passages": supporting_passages,
                    "refuting_passages": refuting_passages,
                    "context_passages": context_passages,
                    "language": lang_res.chosen_language,
                    "limitations": limitations,
                    "mode": mode,
                },
                schema=ReportSynthesisOutput,
                timeout_seconds=self._settings.request_timeout_seconds,
            )
            validated = validate_claim_report(
                raw_report,
                retrieved_map=claim_chunks,
                relations_by_chunk=relations_for_claim,
                verifiable=True,
            )

            for cid in validated.evidence_ids:
                all_evidence_by_id[cid] = claim_chunks[cid]
                all_relations[cid] = relations_for_claim.get(cid, EvidenceRelation.CONTEXT_ONLY)

            if use_graph:
                rel_pairs = [
                    (claim_chunks[cid], relations_for_claim[cid])
                    for cid in validated.evidence_ids
                    if cid in relations_for_claim
                ]
                supp_cids = [
                    cid
                    for cid in validated.evidence_ids
                    if relations_for_claim.get(cid) == EvidenceRelation.SUPPORTING
                ]
                ref_cids = [
                    cid
                    for cid in validated.evidence_ids
                    if relations_for_claim.get(cid) == EvidenceRelation.REFUTING
                ]
                conflict_pairs = [
                    (s, r, "Supporting vs refuting evidence")
                    for s in supp_cids[:2]
                    for r in ref_cids[:2]
                ]
                all_graph_edges.extend(
                    self._graph.build_claim_edges(
                        claim_id=claim.claim_id,
                        claim_text=claim.text,
                        evidence_relations=rel_pairs,
                        conflicts=conflict_pairs,
                    )
                )

            supp_ids = [
                cid
                for cid in validated.evidence_ids
                if relations_for_claim.get(cid) == EvidenceRelation.SUPPORTING
            ]
            ref_ids = [
                cid
                for cid in validated.evidence_ids
                if relations_for_claim.get(cid) == EvidenceRelation.REFUTING
            ]
            ctx_ids = [
                cid
                for cid in validated.evidence_ids
                if relations_for_claim.get(cid) == EvidenceRelation.CONTEXT_ONLY
            ]

            claim_results.append(
                ClaimResultResponse(
                    claim_id=claim.claim_id,
                    text=claim.text,
                    verdict=validated.verdict,
                    explanation=validated.explanation,
                    evidence_ids=validated.evidence_ids,
                    supporting_evidence_ids=supp_ids,
                    contradictory_evidence_ids=ref_ids,
                    contextual_evidence_ids=ctx_ids,
                    limitations=validated.limitations,
                    confidence=None,
                )
            )

        evidence_items: list[EvidenceItemResponse] = []
        for cid, ch in all_evidence_by_id.items():
            src_obj = source_meta_rows.get(ch.source_id)
            t_note = (
                f"Source original language: {ch.language} (cross-lingual retrieval)"
                if ch.language != lang_res.chosen_language and lang_res.chosen_language != "auto"
                else None
            )
            evidence_items.append(
                EvidenceItemResponse(
                    chunk_id=ch.chunk_id,
                    document_id=ch.document_id,
                    source_id=ch.source_id,
                    title=ch.title,
                    organization=ch.organization,
                    url=ch.url,
                    language=ch.language,
                    page_or_section=ch.page_or_section,
                    date=ch.date,
                    excerpt=ch.text[:600],
                    source_group_id=src_obj.source_group_id if src_obj else ch.source_id,
                    relevance_score=ch.relevance_score,
                    relation=all_relations.get(cid, EvidenceRelation.CONTEXT_ONLY),
                    translation_note=t_note,
                )
            )

        overall = _aggregate_overall_verdict([c.verdict for c in claim_results])
        trace.append(
            TraceStepResponse(
                step="citation_validation",
                status="completed",
                reason_code="all_citations_verified",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )

        return VerificationResponse(
            id=run_id,
            status="completed",
            language=lang_res.chosen_language,
            detected_language=lang_res.detected_language,
            is_code_mixed=lang_res.is_code_mixed,
            language_alternatives=lang_res.alternatives,
            overall_verdict=overall,
            claims=claim_results,
            evidence=evidence_items,
            trace=trace,
            retrieval_rounds=total_rounds,
            corpus_version=corpus_ver,
            mode=mode,
            llm_provider=self._llm.provider_name,
            llm_model=self._llm.model_name,
            token_usage=self._llm.usage,
            save_history=save_history,
            graph_edges=all_graph_edges,
        )
