"""Tests for official Groq SDK GPT-OSS 120B integration, allowlist, token usage, and 503 semantics."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.schemas.products import ProductAnalysisSummaryOutput
from app.services.llm import (
    DisallowedModelError,
    GroqLLMProvider,
    ProviderError,
    build_llm_provider,
)


def test_models_endpoint_lists_gpt_oss_120b_without_secrets(client: TestClient) -> None:
    resp = client.get("/api/v1/models")
    assert resp.status_code == 200
    items = resp.json()
    groq_oss = next(m for m in items if m["model_id"] == "openai/gpt-oss-120b")
    assert groq_oss["provider"] == "groq"
    assert groq_oss["configured"] is False
    assert "api_key" not in json.dumps(items)


def test_missing_groq_key_returns_503_never_silent_mock_fallback(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/verify",
        json={
            "text": "Naloxone reverses opioid overdose.",
            "language": "en",
            "llm_provider": "groq",
            "llm_model": "openai/gpt-oss-120b",
        },
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["code"] == "PROVIDER_UNAVAILABLE"


def test_disallowed_model_rejected_with_422(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/verify",
        json={
            "text": "Naloxone reverses opioid overdose.",
            "language": "en",
            "llm_provider": "groq",
            "llm_model": "arbitrary-unapproved-model",
        },
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "DISALLOWED_MODEL"


def test_groq_sdk_gpt_oss_120b_structured_output_and_usage_tracking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_calls: list[dict[str, object]] = []

    class _FakeCompletions:
        def create(self, **kwargs: object) -> object:
            captured_calls.append(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {
                                    "summary": "Text-only regulatory screening summary for APX2409B.",
                                    "limitations": ["Image cannot confirm chemical authenticity."],
                                }
                            )
                        )
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=120, completion_tokens=35, total_tokens=155),
            )

    class _FakeGroq:
        def __init__(self, api_key: str, timeout: float = 30.0) -> None:
            assert api_key == "test-groq-key"
            self.chat = SimpleNamespace(completions=_FakeCompletions())

    monkeypatch.setattr("app.services.llm.Groq", _FakeGroq)
    settings = Settings(
        llm_provider="groq",
        groq_api_key="test-groq-key",
        groq_model="openai/gpt-oss-120b",
    )
    provider = build_llm_provider(settings)
    assert isinstance(provider, GroqLLMProvider)
    assert provider.model_name == "openai/gpt-oss-120b"

    out = provider.generate_structured(
        task_name="analyze_product",
        payload={"batch_number": "APX2409B"},
        schema=ProductAnalysisSummaryOutput,
    )
    assert "APX2409B" in out.summary
    assert provider.usage.total_tokens == 155
    assert provider.usage.llm_calls == 1
    assert captured_calls[0]["model"] == "openai/gpt-oss-120b"
    assert captured_calls[0]["response_format"] == {"type": "json_object"}


def test_build_llm_provider_rejects_unlisted_model() -> None:
    settings = Settings(llm_provider="groq", groq_api_key="k", groq_model="not-in-allowlist")
    with pytest.raises(DisallowedModelError):
        build_llm_provider(settings)
    with pytest.raises(ProviderError):
        GroqLLMProvider(
            Settings(
                llm_provider="groq",
                groq_api_key="",
                llm_api_key="",
                groq_model="openai/gpt-oss-120b",
            )
        )
