"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings; secrets stay server-side only."""

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DrugMyth AI"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"

    llm_provider: Literal["mock", "groq", "gemini"] = "mock"
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = ""
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    database_url: str = "sqlite:///./data/drugmyth.db"
    chroma_path: str = "./data/chroma"
    frontend_origin: str = "http://localhost:5173"

    max_retrieval_rounds: int = Field(default=3, ge=1, le=5)
    save_history_default: bool = False
    enable_provenance_graph: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
