# DrugMyth AI — Project Status

**Current Phase:** Features A, B, C, and D Complete & Verified (Live on `http://localhost:5180`)
**Active Branch:** `feature/drugmyth-full-build`
**Last Updated:** 2026-12-17

## Completed Items
- [x] **Feature A — Evidence-Based Claim Verification:** Real ChromaDB + BM25 + RRF retrieval, bounded adaptive agent orchestrator, empty-corpus guard (`Knowledge base is unavailable or empty; verification cannot be performed.`), detailed `"What the evidence says"` explanations with clickable inline `[1]`/`[2]` citation links, separated supporting/opposing evidence, and `GET /api/v1/requests/{id}` alias.
- [x] **Feature B — Medicine Product Screening:** Two-step `POST /api/v1/products/extract` -> editable confirmation -> `POST /api/v1/products/{id}/verify` -> `DELETE /api/v1/products/{id}` (plus `/analyze`), primary + optional secondary image mismatch detection (`TWO_IMAGE_BATCH_MISMATCH`), QR/barcode prompt-injection defense, social-screenshot misclassification redirect banner, `SOURCE_UNAVAILABLE` status, and curated CDSCO/WHO/openFDA + optional live openFDA screening.
- [x] **Feature C — Social Media Screenshot Verification (`PostVerify AI`):** `POST /api/v1/posts/extract` -> editable redacted text review -> `POST /api/v1/posts/{id}/verify` -> `DELETE /api/v1/posts/{id}`. Automatic PII scrubbing (`@handles`, emails, phones), local crop sliders, layout region segmentation (`caption`, `overlay_text`, `chart_label`, `quoted_text`, `ui_chrome`), shared RAG content verification, and independent optional read-only public-URL provenance comparison (`MATCH_TO_ACCESSIBLE_SOURCE`, `DIFFERENCES_OBSERVED`, `NOT_VERIFIED`, `SOURCE_UNAVAILABLE`).
- [x] **Feature D — Race-Safe Clear Controls:** Independent `Clear`, `Clear Image`, and `Clear Screenshot` buttons with `AbortController` + generation-counter stale-response guards, focus restoration, and cross-tab state isolation.
- [x] **Evaluation & Multimodal Benchmarks:** `scripts.run_eval` (`pilot_claims.json`) + `scripts.run_multimodal_eval` (`product_and_post_eval.json`).

## Verified Commands
- **Backend (`cd backend`):**
  - `.venv/bin/alembic upgrade head`
  - `.venv/bin/ruff check app tests scripts && .venv/bin/mypy app tests scripts && .venv/bin/pytest -v -m "not live"` (`28 passed`)
  - `.venv/bin/python -m scripts.run_multimodal_eval`
- **Frontend (`cd frontend`):**
  - `npm run typecheck && npm run lint && npm test && npm run build` (`6 passed`, Vite build green)
