# DrugMyth AI — Architecture Overview

## Control vs Generation Separation
- **Deterministic Control Plane:** State transitions, safety routing, retrieval round budgets (`MAX_RETRIEVAL_ROUNDS`), chunk caps, tool authorization, and citation validation run in deterministic Python code.
- **Typed LLM Slots (`LLMProvider`):** `MockLLMProvider`, `GroqLLMProvider`, and `GeminiLLMProvider` populate Pydantic schemas only inside bounded steps. Keys remain server-side only.

## Core Proposed Interfaces (`backend/app/schemas/`)
- `Verdict` (`SUPPORTED`, `REFUTED_MISLEADING`, `MIXED_CONTEXT_DEPENDENT`, `INSUFFICIENT_EVIDENCE`, `NOT_VERIFIABLE`)
- `LanguageCode` (`auto`, `en`, `ml`, `manglish`)
- `EvidenceRelation` (`SUPPORTING`, `REFUTING`, `CONTEXT_ONLY`, `INSUFFICIENT`)
- `LLMProvider` Protocol (`generate_structured(...) -> TModel`)
- `HybridRetriever` Protocol (`search(...) -> list[RetrievedChunk]`)

## Phase Roadmap
- **Phase 0 (Current):** Repo foundation, config, `/api/health`, React/Tailwind shell, CI.
- **Phase 1:** Source manifest, idempotent ingestion CLI, ChromaDB + BM25 + RRF, single-pass RAG baseline.
- **Phase 2:** Bounded adaptive multi-agent state machine & deterministic citation validator.
- **Phase 3:** Malayalam/Manglish normalizer & toggleable provenance graph.
- **Phase 4:** Admin RBAC, privacy/deletion, injection & SSRF hardening.
- **Phase 5:** 150–300 claim benchmark, 5-system evaluation harness & real-data dashboard.
- **Phase 6:** E2E browser tests, accessibility audit, clean-clone verification.
