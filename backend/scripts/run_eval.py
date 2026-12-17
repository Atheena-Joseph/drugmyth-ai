"""CLI to run the controlled 5-system evaluation harness."""

import json

from app.config import get_settings
from app.models.database import Base, get_engine, get_session_factory
from app.services.evaluation_runner import run_evaluation_suite
from app.services.llm import build_llm_provider
from app.services.runtime import get_runtime, resolve_repo_root, seed_default_corpus_if_empty


def main() -> None:
    settings = get_settings()
    Base.metadata.create_all(bind=get_engine())
    factory = get_session_factory()
    runtime = get_runtime()
    repo_root = resolve_repo_root()
    benchmark_path = repo_root / "datasets" / "benchmark" / "pilot_claims.json"

    with factory() as db:
        seed_default_corpus_if_empty(db, runtime)
        llm = build_llm_provider(settings)
        runs = run_evaluation_suite(
            db,
            settings=settings,
            llm=llm,
            retriever=runtime.retriever,
            benchmark_path=benchmark_path,
            systems=[
                "llm_no_rag",
                "single_pass_semantic",
                "hybrid_single_pass",
                "adaptive_agent_rag",
                "graph_enhanced_rag",
            ],
            split_id="test",
            seed=42,
        )
        for r in runs:
            print(f"{r.system_name} ({r.id}): {json.loads(r.metrics_json)}")


if __name__ == "__main__":
    main()
