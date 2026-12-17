"""Smoke tests for health endpoint and configuration safety."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok_without_secrets() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["mode"] == "mock"
    assert payload["llm_provider"] == "mock"
    assert payload["save_history_default"] is False
    assert "llm_api_key" not in payload


def test_settings_redacts_api_key_in_repr() -> None:
    settings = Settings(llm_api_key="super-secret-value")
    assert "super-secret-value" not in repr(settings)
