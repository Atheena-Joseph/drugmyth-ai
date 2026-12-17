"""CLI to seed approved manifest sources and ingest fixtures idempotently."""

from app.config import get_settings
from app.models.database import Base, get_engine, get_session_factory
from app.rag.ingestion.pipeline import ingest_from_manifest
from app.services.auth import ensure_users_seeded
from app.services.runtime import get_runtime, resolve_repo_root


def main() -> None:
    settings = get_settings()
    Base.metadata.create_all(bind=get_engine())
    factory = get_session_factory()
    runtime = get_runtime()
    repo_root = resolve_repo_root()
    manifest_path = repo_root / "datasets" / "manifests" / "approved_sources.yaml"

    with factory() as db:
        ensure_users_seeded(db, settings)
        outcomes = ingest_from_manifest(
            db,
            manifest_path=manifest_path,
            repo_root=repo_root,
            vector_store=runtime.vector_store,
            lexical_store=runtime.lexical_store,
        )

    for out in outcomes:
        print(
            f"{out.source_id}: status={out.status} doc={out.document_id} "
            f"v{out.version} chunks={len(out.chunk_ids)}"
        )


if __name__ == "__main__":
    main()
