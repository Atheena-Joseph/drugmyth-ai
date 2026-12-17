"""Proposed core service & orchestration interfaces for Phase 1+ implementation."""

from typing import Protocol, TypeVar

from pydantic import BaseModel

TModel = TypeVar("TModel", bound=BaseModel)


class LLMProvider(Protocol):
    """Boundary for structured LLM generation (mock, Groq, Gemini)."""

    @property
    def provider_name(self) -> str:
        """Identifier of the backing provider."""
        ...

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_content: str,
        schema: type[TModel],
        timeout_seconds: float = 30.0,
    ) -> TModel:
        """Populate a validated Pydantic schema from bounded prompt inputs."""
        ...


class RetrievedChunk(BaseModel):
    """Traceable retrieved passage metadata (never LLM-invented)."""

    chunk_id: str
    document_id: str
    source_id: str
    title: str
    organization: str
    url: str
    language: str
    page_or_section: str
    date: str | None = None
    text: str
    relevance_score: float


class HybridRetriever(Protocol):
    """Boundary for hybrid semantic + lexical retrieval."""

    def search(
        self,
        query: str,
        *,
        top_k: int = 8,
        language: str | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve ranked, deduplicated, traceable chunks."""
        ...
