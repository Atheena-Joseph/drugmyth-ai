"""Shared offline test fixtures using isolated temporary SQLite and ChromaDB paths."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app
from app.models.database import Base, get_engine, reset_db_engine
from app.services.runtime import reset_runtime


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Settings]:
    """Provide isolated DB, ChromaDB, and mock-mode settings per test."""
    db_path = tmp_path / "test_drugmyth.db"
    chroma_dir = tmp_path / "test_chroma"
    settings = Settings(
        app_env="test",
        llm_provider="mock",
        database_url=f"sqlite:///{db_path}",
        chroma_path=str(chroma_dir),
        admin_jwt_secret="test-jwt-secret-key-at-least-32-bytes-long",
        admin_username="admin",
        admin_password="test-admin-password",
        max_retrieval_rounds=3,
        save_history_default=False,
        enable_provenance_graph=True,
    )
    get_settings.cache_clear()
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    monkeypatch.setenv("CHROMA_PATH", settings.chroma_path)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("LLM_MODEL", "")
    monkeypatch.setenv("ADMIN_JWT_SECRET", settings.admin_jwt_secret)
    monkeypatch.setenv("ADMIN_PASSWORD", settings.admin_password)

    reset_db_engine(settings.database_url)
    Base.metadata.create_all(bind=get_engine())
    reset_runtime(settings)
    yield settings
    get_settings.cache_clear()


@pytest.fixture()
def client(isolated_env: Settings) -> Generator[TestClient]:
    """FastAPI TestClient backed by isolated temporary database and indexes."""
    app = create_app()
    with TestClient(app) as tc:
        yield tc
