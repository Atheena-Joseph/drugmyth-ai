"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ALLOWED_MODELS_BY_PROVIDER: dict[str, list[str]] = {
    "mock": ["deterministic-mock-v1"],
    "groq": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"],
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
    ],
}


class Settings(BaseSettings):
    """Typed application settings; secrets stay server-side only."""

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DrugMyth AI"
    app_version: str = "0.3.0"
    app_env: Literal["development", "test", "production"] = "development"

    llm_provider: Literal["mock", "groq", "gemini"] = "mock"
    groq_api_key: str = Field(default="", repr=False)
    groq_model: str = "openai/gpt-oss-120b"
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = ""
    embedding_backend: Literal["hashed_multilingual", "sentence_transformers"] = (
        "hashed_multilingual"
    )
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    database_url: str = "sqlite:///./data/drugmyth.db"
    chroma_path: str = "./data/chroma"
    frontend_origin: str = "http://localhost:5173"

    admin_jwt_secret: str = Field(default="dev-only-change-in-production", repr=False)
    admin_username: str = "admin"
    admin_password: str = Field(default="admin-dev-password", repr=False)

    max_retrieval_rounds: int = Field(default=3, ge=1, le=5)
    max_retrieved_chunks: int = Field(default=18, ge=3, le=50)
    request_timeout_seconds: float = Field(default=30.0, ge=2.0, le=120.0)
    save_history_default: bool = False
    enable_provenance_graph: bool = True
    ephemeral_ttl_hours: int = Field(default=24, ge=1, le=168)
    rate_limit_per_minute: int = Field(default=60, ge=5, le=1000)
    enable_live_openfda: bool = False
    max_image_bytes: int = Field(default=8 * 1024 * 1024, ge=102400, le=20 * 1024 * 1024)

    def resolve_api_key(self, provider: str | None = None) -> str:
        """Resolve server-side API key for the requested provider without exposing it."""
        target = provider or self.llm_provider
        if target == "groq":
            return self.groq_api_key or self.llm_api_key
        if target == "gemini":
            return self.llm_api_key
        return ""

    def resolve_model_name(
        self, provider: str | None = None, override_model: str | None = None
    ) -> str:
        """Resolve effective model ID for a provider."""
        target = provider or self.llm_provider
        if override_model:
            return override_model
        if target == "groq":
            return self.groq_model or self.llm_model or "openai/gpt-oss-120b"
        if target == "gemini":
            return self.llm_model or "gemini-3.5-flash-lite"
        return "deterministic-mock-v1"


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
