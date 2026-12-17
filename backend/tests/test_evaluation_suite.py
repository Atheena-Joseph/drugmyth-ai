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


def test_multimodal_product_and_screenshot_eval(isolated_env: object) -> None:
    from app.services.runtime import resolve_repo_root
    from scripts.run_multimodal_eval import run_multimodal_benchmark

    path = resolve_repo_root() / "datasets" / "benchmark" / "product_and_post_eval.json"
    report = run_multimodal_benchmark(path)
    assert report["product_batch_exact_match"] == 1.0
    assert report["product_verdict_accuracy"] == 1.0
    assert report["screenshot_pii_redaction_accuracy"] == 1.0
    assert report["screenshot_claim_verdict_accuracy"] == 1.0
