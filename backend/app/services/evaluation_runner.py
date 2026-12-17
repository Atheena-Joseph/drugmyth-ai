"""5-system controlled evaluation runner persisting real EvaluationRun records."""

import json
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgenticVerifier
from app.agents.schemas import EvidenceAssessmentOutput
from app.config import Settings
from app.models.entities import Chunk, EvaluationRun
from app.rag.ingestion.pipeline import compute_corpus_hash
from app.rag.retrieval.hybrid import HybridRetrieverService
from app.schemas.common import Verdict
from app.services.eval_metrics import compute_benchmark_metrics
from app.services.llm import BaseLLMProvider


def load_benchmark_claims(
    benchmark_path: Path, *, split_id: str = "test"
) -> tuple[str, list[dict[str, Any]]]:
    """Load split-isolated benchmark claims."""
    raw = json.loads(benchmark_path.read_text(encoding="utf-8"))
    version = str(raw.get("dataset_version", "unknown"))
    claims = [c for c in raw.get("claims", []) if c.get("split_id") == split_id]
    return version, claims


def run_evaluation_suite(
    db: Session,
    *,
    settings: Settings,
    llm: BaseLLMProvider,
    retriever: HybridRetrieverService,
    benchmark_path: Path,
    systems: list[str],
    split_id: str = "test",
    seed: int = 42,
) -> list[EvaluationRun]:
    """Execute specified baseline/proposed systems and save measured EvaluationRun rows."""
    dataset_version, claims = load_benchmark_claims(benchmark_path, split_id=split_id)
    corpus_hash = compute_corpus_hash(db)
    valid_chunk_ids = set(db.scalars(select(Chunk.id)).all())

    verifier = AgenticVerifier(settings=settings, llm=llm, retriever=retriever)
    saved_runs: list[EvaluationRun] = []

    for sys_name in systems:
        records: list[dict[str, Any]] = []
        for item in claims:
            t0 = time.monotonic()
            if sys_name == "llm_no_rag":
                # No retrieval: assessment against empty passages forces honest abstention or parametric guess
                assessed = llm.generate_structured(
                    task_name="assess_evidence",
                    payload={"claim_text": item["text"], "passages": []},
                    schema=EvidenceAssessmentOutput,
                )
                pred = (
                    Verdict.INSUFFICIENT_EVIDENCE.value
                    if not assessed.assessments
                    else Verdict.NOT_VERIFIABLE.value
                )
                retrieved_sources: list[str] = []
                cited_ids: list[str] = []
                rounds = 0
            elif sys_name == "single_pass_semantic":
                res = verifier.run(
                    db,
                    text=item["text"],
                    language=item["language"],
                    adaptive=False,
                    enable_graph=False,
                    retrieval_mode="semantic",
                )
                pred = res.overall_verdict.value
                retrieved_sources = [e.source_id for e in res.evidence]
                cited_ids = [cid for c in res.claims for cid in c.evidence_ids]
                rounds = res.retrieval_rounds
            elif sys_name == "hybrid_single_pass":
                res = verifier.run(
                    db,
                    text=item["text"],
                    language=item["language"],
                    adaptive=False,
                    enable_graph=False,
                    retrieval_mode="hybrid",
                )
                pred = res.overall_verdict.value
                retrieved_sources = [e.source_id for e in res.evidence]
                cited_ids = [cid for c in res.claims for cid in c.evidence_ids]
                rounds = res.retrieval_rounds
            elif sys_name == "adaptive_agent_rag":
                res = verifier.run(
                    db,
                    text=item["text"],
                    language=item["language"],
                    adaptive=True,
                    enable_graph=False,
                    retrieval_mode="hybrid",
                )
                pred = res.overall_verdict.value
                retrieved_sources = [e.source_id for e in res.evidence]
                cited_ids = [cid for c in res.claims for cid in c.evidence_ids]
                rounds = res.retrieval_rounds
            else:  # graph_enhanced_rag
                res = verifier.run(
                    db,
                    text=item["text"],
                    language=item["language"],
                    adaptive=True,
                    enable_graph=True,
                    retrieval_mode="hybrid",
                )
                pred = res.overall_verdict.value
                retrieved_sources = [e.source_id for e in res.evidence]
                cited_ids = [cid for c in res.claims for cid in c.evidence_ids]
                rounds = res.retrieval_rounds

            elapsed_ms = (time.monotonic() - t0) * 1000.0
            records.append(
                {
                    "claim_id": item["claim_id"],
                    "language": item["language"],
                    "gold_label": item["label"],
                    "pred_label": pred,
                    "expected_source_ids": item.get("expected_source_ids", []),
                    "retrieved_source_ids": retrieved_sources,
                    "cited_ids": cited_ids,
                    "valid_cited_count": sum(1 for cid in cited_ids if cid in valid_chunk_ids),
                    "retrieval_rounds": rounds,
                    "latency_ms": elapsed_ms,
                }
            )

        metrics = compute_benchmark_metrics(records)
        metrics["token_usage"] = llm.usage.model_dump()
        run_row = EvaluationRun(
            id=f"eval_{sys_name}_{uuid.uuid4().hex[:8]}",
            system_name=sys_name,
            dataset_version=dataset_version,
            split_id=split_id,
            corpus_hash=corpus_hash,
            seed=seed,
            model_id=f"{llm.provider_name}:{llm.model_name}",
            metrics_json=json.dumps(metrics),
            parameters_json=json.dumps(
                {
                    "max_retrieval_rounds": settings.max_retrieval_rounds,
                    "max_retrieved_chunks": settings.max_retrieved_chunks,
                    "embedding_backend": settings.embedding_backend,
                }
            ),
        )
        db.add(run_row)
        saved_runs.append(run_row)

    db.commit()
    return saved_runs
