"""Acceptance Test AT-13: 5-system evaluation harness and honest dashboard data."""

from fastapi.testclient import TestClient


def test_evaluation_endpoint_empty_then_populated_with_real_runs(client: TestClient) -> None:
    # Before any evaluation runs, public endpoint returns empty list (no fake metrics)
    empty = client.get("/api/v1/evaluations")
    assert empty.status_code == 200
    assert empty.json() == []

    # Unauthorized evaluation launch rejected
    assert client.post("/api/v1/admin/evaluations", json={}).status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    admin_token = login.json()["access_token"]

    launch = client.post(
        "/api/v1/admin/evaluations",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "systems": [
                "llm_no_rag",
                "single_pass_semantic",
                "hybrid_single_pass",
                "adaptive_agent_rag",
                "graph_enhanced_rag",
            ],
            "split_id": "test",
            "seed": 42,
        },
    )
    assert launch.status_code == 200
    runs = launch.json()
    assert len(runs) == 5
    for r in runs:
        assert r["corpus_hash"].startswith("corpus-")
        assert r["dataset_version"] == "synthetic-pilot-v1"
        assert "accuracy" in r["metrics"]
        assert "macro_f1" in r["metrics"]
        assert "citation_validity" in r["metrics"]

    listed = client.get("/api/v1/evaluations")
    assert listed.status_code == 200
    assert len(listed.json()) == 5
