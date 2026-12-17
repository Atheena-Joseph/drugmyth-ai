# DrugMyth AI — Project Status

**Current Phase:** Features A, B, C, D + OpenAI GPT-OSS 120B (GroqCloud) Integration Complete
**Active Branch:** `feature/drugmyth-full-build`
**Last Updated:** 2026-12-17

## Completed Items
- [x] **Feature A — Evidence-Based Claim Verification:** Real ChromaDB + BM25 + RRF retrieval, bounded adaptive agent orchestrator, empty-corpus guard (`Knowledge base is unavailable or empty; verification cannot be performed.`), detailed `"What the evidence says"` explanations with clickable inline `[1]`/`[2]` citation links, separated supporting/opposing evidence, and `GET /api/v1/requests/{id}` alias.
- [x] **Feature B — Medicine Product Screening:** Two-step `POST /api/v1/products/extract` -> editable confirmation -> `POST /api/v1/products/{id}/verify` -> `DELETE /api/v1/products/{id}` (plus `/analyze`), primary + optional secondary image mismatch detection (`TWO_IMAGE_BATCH_MISMATCH`), QR/barcode prompt-injection defense, social-screenshot misclassification redirect banner, `SOURCE_UNAVAILABLE` status, and curated CDSCO/WHO/openFDA + optional live openFDA screening.
- [x] **Feature C — Social Media Screenshot Verification (`PostVerify AI`):** `POST /api/v1/posts/extract` -> editable redacted text review -> `POST /api/v1/posts/{id}/verify` -> `DELETE /api/v1/posts/{id}`. Automatic PII scrubbing (`@handles`, emails, phones), local crop sliders, layout region segmentation (`caption`, `overlay_text`, `chart_label`, `quoted_text`, `ui_chrome`), shared RAG content verification, and independent optional read-only public-URL provenance comparison (`MATCH_TO_ACCESSIBLE_SOURCE`, `DIFFERENCES_OBSERVED`, `NOT_VERIFIED`, `SOURCE_UNAVAILABLE`).
- [x] **Feature D — Race-Safe Clear Controls:** Independent `Clear`, `Clear Image`, and `Clear Screenshot` buttons with `AbortController` + generation-counter stale-response guards, focus restoration, and cross-tab state isolation.
- [x] **OpenAI GPT-OSS 120B Integration (`openai/gpt-oss-120b` via GroqCloud):** Official `groq` Python SDK service (`app/services/llm.py`), server-side model allowlist (`GET /api/v1/models`), optional per-request `llm_provider`/`llm_model` overrides across Claim Verification, Product Screening (text-only packaging/alert summary, never passing image bytes), and PostVerify AI, `TokenUsageStats` telemetry (`prompt_tokens`, `completion_tokens`, `total_tokens`, `latency_ms`), distinct `503 PROVIDER_UNAVAILABLE` / `422 DISALLOWED_MODEL` handling, header Model selector UI, `scripts/check_groq.py` probe, and mocked SDK unit tests.
- [x] **Evaluation & Multimodal Benchmarks:** `scripts.run_eval` (`pilot_claims.json`) + `scripts.run_multimodal_eval` (`product_and_post_eval.json`).

## Verified Commands
- **Backend (`cd backend`):**
  - `.venv/bin/alembic upgrade head`
  - `.venv/bin/ruff check app tests scripts && .venv/bin/ruff format --check app tests scripts && .venv/bin/mypy app tests scripts && .venv/bin/pytest -v -m "not live"` (`34 passed`)
  - `.venv/bin/python -m scripts.run_multimodal_eval`
  - *(Note: Live connectivity check `.venv/bin/python -m scripts.check_groq` requires `GROQ_API_KEY` in `.env`.)*
- **Frontend (`cd frontend`):**
  - `npm run typecheck && npm run lint && npm test -- --run && npm run build` (`6 passed`, Vite build green)
