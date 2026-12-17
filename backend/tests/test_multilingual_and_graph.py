"""Acceptance Test AT-8 (multilingual English/Malayalam/Manglish) and Provenance Graph checks."""

from fastapi.testclient import TestClient

from app.agents.orchestrator import AgenticVerifier
from app.config import Settings
from app.models.database import get_session_factory
from app.nlp.language import detect_language
from app.nlp.manglish import normalize_and_expand
from app.services.llm import MockLLMProvider
from app.services.runtime import get_runtime, seed_default_corpus_if_empty


def test_language_detection_and_manglish_alternative_preservation() -> None:
    ml = detect_language("കഞ്ചാവ് കൗമാരപ്രായക്കാർക്ക് സുരക്ഷിതമല്ല.")
    assert ml.detected_language == "ml"

    mg = detect_language("Kanjavu kuttikalkku surakshitam aanu")
    assert mg.detected_language == "manglish"

    norm = normalize_and_expand("Kanjavu kuttikalkku surakshitam alla", "manglish")
    assert "Kanjavu" in norm.ambiguous_alternatives
    assert "കഞ്ചാവ്" in norm.ambiguous_alternatives["Kanjavu"]
    assert len(norm.cross_lingual_queries) >= 2


def test_malayalam_and_manglish_end_to_end_verification(client: TestClient) -> None:
    ml_resp = client.post(
        "/api/v1/verify",
        json={
            "text": "കഞ്ചാവ് കൗമാരപ്രായക്കാർക്ക് പൂർണ്ണമായും സുരക്ഷിതമാണ്.",
            "language": "auto",
        },
    )
    assert ml_resp.status_code == 200
    ml_data = ml_resp.json()
    assert ml_data["detected_language"] == "ml"
    assert ml_data["overall_verdict"] == "REFUTED_MISLEADING"
    assert len(ml_data["evidence"]) >= 1

    mg_resp = client.post(
        "/api/v1/verify",
        json={
            "text": "Kanjavu kuttikalkku poornamayum surakshitam aanu.",
            "language": "auto",
        },
    )
    assert mg_resp.status_code == 200
    mg_data = mg_resp.json()
    assert mg_data["detected_language"] == "manglish"
    assert mg_data["overall_verdict"] == "REFUTED_MISLEADING"
    assert len(mg_data["evidence"]) >= 1


def test_provenance_graph_edges_and_ablation_toggle(isolated_env: Settings) -> None:
    runtime = get_runtime()
    with get_session_factory()() as db:
        seed_default_corpus_if_empty(db, runtime)
        verifier = AgenticVerifier(
            settings=isolated_env,
            llm=MockLLMProvider(),
            retriever=runtime.retriever,
        )
        with_graph = verifier.run(
            db,
            text="Naloxone reverses opioid overdose.",
            enable_graph=True,
        )
        without_graph = verifier.run(
            db,
            text="Naloxone reverses opioid overdose.",
            enable_graph=False,
        )

    assert len(with_graph.graph_edges) > 0
    for edge in with_graph.graph_edges:
        assert edge.extraction_method
        assert edge.verification_status in {"verified", "tentative"}
        assert edge.source_span
    assert without_graph.graph_edges == []
