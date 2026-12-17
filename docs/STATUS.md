# DrugMyth AI — Project Status

**Current Phase:** Evidence & Product Verification Update Complete (Live on `http://localhost:5180`)
**Active Branch:** `feature/drugmyth-full-build`
**Last Updated:** 2026-12-17

## Completed Items
- [x] **Phases 0–6 Base Platform:** FastAPI API, SQLAlchemy/Alembic, ChromaDB + BM25 + RRF hybrid RAG, bounded adaptive multi-agent orchestrator, multilingual English/Malayalam/Manglish support, NetworkX provenance graph, PBKDF2/JWT RBAC, privacy-by-default persistence & deletion, 5-system evaluation harness, and 5-tab React/Tailwind UI.
- [x] **Evidence-Based Claim Synthesis Upgrade:** `AgenticVerifier` & `LLMProvider` synthesize detailed scientific explanations directly from retrieved passages and return separated `supporting_evidence_ids`, `contradictory_evidence_ids`, and `contextual_evidence_ids`.
- [x] **Medicine / Product Image Verification (`backend/app/product/`, `POST /api/v1/products/analyze`, `GET /api/v1/products/alerts`):**
  - Safe JPG/JPEG/PNG/WebP validation, OpenCV Laplacian sharpness check, `zxing-cpp` + OpenCV barcode/QR decoding, Tesseract 5.5.0 OCR (`pytesseract`), and deterministic pharmaceutical label parsing (`product_name`, `manufacturer`, `batch_number`, `manufacturing_date`, `expiry_date`, `barcode_or_qr`).
  - Packaging discrepancy detection (`EXPIRY_BEFORE_MANUFACTURE`, `PRODUCT_EXPIRED`, `BARCODE_BATCH_MISMATCH`, `MISSING_IDENTIFIERS`, `LOW_IMAGE_RESOLUTION`, `BLURRY_IMAGE`).
  - Official regulatory screening across curated CDSCO, WHO Medical Product Alerts, and openFDA records (`datasets/manifests/regulatory_alerts.json`) + optional live openFDA API (`ENABLE_LIVE_OPENFDA=true`).
  - Mandatory WHO non-authenticity screening notice.
- [x] **Functional `Clear` and `Clear Image` Buttons:** Both abort pending requests via `AbortController`, clear inputs/results/errors/loading states, return focus to the respective input, and remain strictly isolated from each other.

## Verified Commands
- **Backend (`cd backend`):**
  - `.venv/bin/ruff check app tests && .venv/bin/mypy app tests && .venv/bin/pytest -v -m "not live"` (`23 passed`)
- **Frontend (`cd frontend`):**
  - `npm run typecheck && npm run lint && npm test && npm run build` (`4 passed`, Vite build green)
