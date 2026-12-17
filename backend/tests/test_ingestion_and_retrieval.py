"""Acceptance Tests AT-2 (idempotent ingestion) and AT-3 (hybrid semantic+lexical retrieval)."""

from sqlalchemy import func, select

from app.config import Settings
from app.models.database import get_session_factory
from app.models.entities import Chunk, Source
from app.rag.ingestion.pipeline import ingest_document_bytes, ingest_from_manifest
from app.services.runtime import get_runtime, resolve_repo_root


def test_idempotent_manifest_ingestion_produces_stable_ids_and_no_duplicates(
    isolated_env: Settings,
) -> None:
    runtime = get_runtime()
    repo_root = resolve_repo_root()
    manifest_path = repo_root / "datasets" / "manifests" / "approved_sources.yaml"

    with get_session_factory()() as db:
        first = ingest_from_manifest(
            db,
            manifest_path=manifest_path,
            repo_root=repo_root,
            vector_store=runtime.vector_store,
            lexical_store=runtime.lexical_store,
        )
        chunk_count_1 = db.scalar(select(func.count()).select_from(Chunk)) or 0
        first_ids = [cid for out in first for cid in out.chunk_ids]
        assert chunk_count_1 > 0
        assert all(out.status == "indexed" for out in first)

        # Second run on identical corpus must skip unchanged and create zero duplicate chunks
        second = ingest_from_manifest(
            db,
            manifest_path=manifest_path,
            repo_root=repo_root,
            vector_store=runtime.vector_store,
            lexical_store=runtime.lexical_store,
        )
        chunk_count_2 = db.scalar(select(func.count()).select_from(Chunk)) or 0
        second_ids = [cid for out in second for cid in out.chunk_ids]
        assert chunk_count_2 == chunk_count_1
        assert second_ids == first_ids
        assert all(out.status == "skipped_unchanged" for out in second)


def test_version_supersession_disables_old_chunks(isolated_env: Settings) -> None:
    runtime = get_runtime()
    with get_session_factory()() as db:
        src = Source(
            id="src_ver_test",
            canonical_url="https://www.who.int/test-versioning",
            title="Versioning Test Source",
            organization="WHO",
            language="en",
            approval_status="approved",
            enabled=True,
        )
        db.add(src)
        db.commit()

        out1 = ingest_document_bytes(
            db,
            source=src,
            raw_bytes=b"# Sec 1\nOld version guidance text about naloxone.",
            filename="v1.txt",
            vector_store=runtime.vector_store,
            lexical_store=runtime.lexical_store,
        )
        out2 = ingest_document_bytes(
            db,
            source=src,
            raw_bytes=b"# Sec 1\nUpdated v2 guidance text about naloxone reversal.",
            filename="v2.txt",
            vector_store=runtime.vector_store,
            lexical_store=runtime.lexical_store,
        )
        assert out2.version == 2
        old_chunk = db.get(Chunk, out1.chunk_ids[0])
        new_chunk = db.get(Chunk, out2.chunk_ids[0])
        assert old_chunk is not None and old_chunk.retrieval_eligible is False
        assert new_chunk is not None and new_chunk.retrieval_eligible is True


def test_hybrid_retrieval_queries_both_indexes_and_returns_traceable_metadata(
    isolated_env: Settings,
) -> None:
    runtime = get_runtime()
    repo_root = resolve_repo_root()
    manifest_path = repo_root / "datasets" / "manifests" / "approved_sources.yaml"

    with get_session_factory()() as db:
        ingest_from_manifest(
            db,
            manifest_path=manifest_path,
            repo_root=repo_root,
            vector_store=runtime.vector_store,
            lexical_store=runtime.lexical_store,
        )

    sem_hits = runtime.retriever.search("naloxone opioid overdose", mode="semantic", top_k=5)
    lex_hits = runtime.retriever.search("naloxone opioid overdose", mode="lexical", top_k=5)
    hyb_hits = runtime.retriever.search("naloxone opioid overdose", mode="hybrid", top_k=5)

    assert len(sem_hits) > 0
    assert len(lex_hits) > 0
    assert len(hyb_hits) > 0
    top = hyb_hits[0]
    assert top.chunk_id.startswith("chk_")
    assert top.url.startswith("https://")
    assert top.organization
    assert top.page_or_section
