# DrugMyth AI — Project Status

**Current Phase:** Phases 0–6 Complete (Ready for Review on `feature/drugmyth-full-build`)
**Active Branch:** `feature/drugmyth-full-build`
**Last Updated:** 2026-12-17

## Completed Items
- [x] **Phase 0 (Foundation):** Repo governance, `.gitignore`, `.env.example`, `README.md`, FastAPI `/api/health`, React/Tailwind shell, CI workflow.
- [x] **Phase 1 (Runnable RAG MVP):** SQLAlchemy/Alembic schema, approved source manifest (`approved_sources.yaml`), 6 synthetic fixtures (EN + ML), idempotent SHA-256 ingestion CLI (`scripts.seed_and_ingest`), ChromaDB + BM25 + RRF hybrid retriever, `LLMProvider` (`mock`, `groq`, `gemini`).
- [x] **Phase 2 (Agentic Verification):** Bounded adaptive state machine (`AgenticVerifier`), atomic claim decomposition, evidence assessment, contradiction check, deterministic citation validator, HTTP 503 provider-failure handling, public trace UI.
- [x] **Phase 3 (Multilingual & Provenance Graph):** English/Malayalam/Manglish language detection with uncertainty & code-mix flag, ambiguity-preserving Manglish normalizer & cross-lingual query expander, NetworkX provenance graph with `extraction_method`/`verification_status`/`source_span`, source-group deduplication, and `ENABLE_PROVENANCE_GRAPH` ablation toggle.
- [x] **Phase 4 (Security & Admin):** PBKDF2 + JWT auth & least-privilege RBAC, ephemeral non-consented run storage with deletion & purge CLI (`scripts.purge_expired`), prompt-injection delimiters & SSRF URL guard, urgent-medical & harmful-howto safe routing, rate limiting, Admin Knowledge Governance UI & audit logs.
- [x] **Phase 5 (Research Evaluation):** Literature review, methodology, ethics docs (`research/`), split-controlled benchmark (`datasets/benchmark/pilot_claims.json`), 5-system evaluation harness (`scripts.run_eval`), real-data Research Dashboard (`/dashboard`).
- [x] **Phase 6 (Demo & Hardening):** Verified live E2E browser flows across all 5 tabs, updated `docs/KNOWN_LIMITATIONS.md`, `docs/DEMO_SCRIPT.md`, `docs/api.md`, `.agent/workflows/`.

## Verified Commands
- **Backend (`cd backend`):**
  - `.venv/bin/alembic upgrade head`
  - `.venv/bin/python -m scripts.seed_and_ingest`
  - `.venv/bin/python -m scripts.run_eval`
  - `.venv/bin/python -m scripts.purge_expired`
  - `.venv/bin/ruff check app tests && .venv/bin/mypy app tests && .venv/bin/pytest -v -m "not live"`
- **Frontend (`cd frontend`):**
  - `npm run typecheck && npm run lint && npm test && npm run build`

## Open Issues / Incomplete Extensions
- See `docs/KNOWN_LIMITATIONS.md` (clinician-adjudicated 150–300 benchmark expansion, optional `sentence-transformers` download, OCR/URL extensions, and Docker Compose).
