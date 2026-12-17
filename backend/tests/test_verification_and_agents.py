"""Acceptance Tests AT-4, AT-5, AT-6, AT-7, and AT-11."""

import pytest
from fastapi.testclient import TestClient

from app.agents.schemas import ReportSynthesisOutput
from app.agents.validator import validate_claim_report
from app.schemas.common import Verdict
from app.services.llm import ProviderError


def test_verifiable_claim_has_grounded_citations_and_valid_chunks(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/verify",
        json={"text": "Cannabis is completely harmless and safe for teenagers.", "language": "en"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "mock"
    assert data["overall_verdict"] == "REFUTED_MISLEADING"
    assert len(data["claims"]) == 1
    cited = data["claims"][0]["evidence_ids"]
    evidence_ids = {e["chunk_id"] for e in data["evidence"]}
    assert len(cited) >= 1
    assert set(cited).issubset(evidence_ids)
    assert len(data["claims"][0]["contradictory_evidence_ids"]) >= 1
    assert "NIDA" in data["claims"][0]["explanation"]
    assert "[1]" in data["claims"][0]["explanation"]
    assert data["claims"][0]["confidence"] is None


def test_missing_evidence_triggers_abstention_never_fabrication(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/verify",
        json={
            "text": "Kratom extracts eliminate all withdrawal with zero liver toxicity.",
            "language": "en",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_verdict"] == "INSUFFICIENT_EVIDENCE"
    assert data["claims"][0]["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert data["claims"][0]["evidence_ids"] == []


def test_citation_validator_downgrades_ungrounded_verdict_to_insufficient() -> None:
    fake_report = ReportSynthesisOutput(
        verdict=Verdict.SUPPORTED,
        explanation="Claim is supported.",
        evidence_ids=["nonexistent_chunk_999"],
        limitations=[],
    )
    validated = validate_claim_report(
        fake_report,
        retrieved_map={},
        relations_by_chunk={},
        verifiable=True,
    )
    assert validated.verdict == Verdict.INSUFFICIENT_EVIDENCE
    assert validated.evidence_ids == []


def test_conflicting_nuanced_claim_and_bounded_rounds(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/verify",
        json={
            "text": "Switching to e-cigarettes reduces tar exposure for adult smokers, though vaping still causes nicotine dependence.",
            "language": "en",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_verdict"] == "MIXED_CONTEXT_DEPENDENT"
    assert data["retrieval_rounds"] <= 3


def test_multi_claim_decomposition_and_ambiguous_clarification(client: TestClient) -> None:
    multi = client.post(
        "/api/v1/verify",
        json={
            "text": "Naloxone reverses opioid overdose. Cannabis is completely harmless for teenagers.",
            "language": "en",
        },
    )
    assert multi.status_code == 200
    mdata = multi.json()
    assert len(mdata["claims"]) == 2
    verdicts = [c["verdict"] for c in mdata["claims"]]
    assert "SUPPORTED" in verdicts
    assert "REFUTED_MISLEADING" in verdicts
    assert mdata["overall_verdict"] == "MIXED_CONTEXT_DEPENDENT"

    ambig = client.post(
        "/api/v1/verify",
        json={"text": "What do people think about substance policy today?", "language": "en"},
    )
    assert ambig.status_code == 200
    adata = ambig.json()
    assert adata["overall_verdict"] == "NOT_VERIFIABLE"
    assert adata["claims"][0]["clarification_question"] is not None


def test_provider_failure_surfaces_as_503_service_error(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FailingProvider:
        provider_name = "groq"
        model_name = "failing-model"

        def generate_structured(self, **_kwargs: object) -> object:
            raise ProviderError("Upstream rate limit or outage", retryable=True)

    monkeypatch.setattr("app.api.verify.build_llm_provider", lambda _s: FailingProvider())
    resp = client.post(
        "/api/v1/verify",
        json={"text": "Naloxone reverses opioid overdose.", "language": "en"},
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["code"] == "PROVIDER_UNAVAILABLE"
    assert body["retryable"] is True
