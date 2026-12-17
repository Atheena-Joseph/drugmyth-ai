# DrugMyth AI — Project Status

**Current Phase:** Phase 0 — Foundation (Complete — Waiting at GATE for Phase 1 approval)
**Active Branch:** `feature/phase-0-foundation`
**Last Updated:** 2026-12-17

## Completed Items
- [x] Inspected local environment (`Python 3.13.3`, `Node v26.5.0`, `npm 11.17.0`, `git 2.52.0`; Docker and `uv` not installed).
- [x] Added governance & config files: `.agent/rules/drugmyth.md`, `docs/MASTER_PROMPT.md`, `docs/architecture.md`, `.gitignore`, `.env.example`, `README.md`, `.github/workflows/ci.yml`.
- [x] Scaffolded FastAPI backend (`backend/app/`) with typed Pydantic settings, proposed `LLMProvider` / `HybridRetriever` interfaces, canonical `Verdict` / `LanguageCode` / `EvidenceRelation` enums, and `GET /api/health`.
- [x] Scaffolded React + Vite + TypeScript (strict) + Tailwind CSS frontend (`frontend/`) with persistent medical disclaimer, Noto Sans + Noto Sans Malayalam typography, and live `/api/health` connection + error handling.
- [x] Verified backend (`ruff`, `mypy`, `pytest`: 2 passed) and frontend (`tsc --noEmit`, `eslint`, `vitest`: 2 passed, `tsc -b && vite build`).
- [x] Verified live running app (`http://localhost:5173` + `http://localhost:8000/api/health`) via browser agent.

## Decisions Made (with Reasons)
1. **Use `python3 -m venv` + `pip`** instead of `uv`: `uv` is not installed locally; standard `venv` works out of the box on Python 3.13.3.
2. **Use an explicit typed Python state machine (Phase 2 default):** avoids Python 3.13 wheel/API churn while keeping orchestration deterministic, bounded, and easily unit-tested.
3. **Keep `main` untouched:** all Phase 0 work committed on `feature/phase-0-foundation`.
4. **Use `Annotated[Settings, Depends(get_settings)]`** in FastAPI dependencies to satisfy `ruff` `B008` cleanly.

## Open Issues / Risks
- Python `3.13.3` wheel compatibility for `chromadb`, `sentence-transformers`, `onnxruntime`, and `pymupdf` must be validated at the start of Phase 1 before pinning ML dependencies.
- `npm install` flagged `esbuild@0.21.5` postinstall script policy under npm 11, though `vite build` and `vitest` both executed cleanly.

## Verified Commands
- **Backend lint, typecheck, tests (`cd backend`):**
  - `.venv/bin/ruff check app tests`
  - `.venv/bin/mypy app tests`
  - `.venv/bin/pytest -v`
- **Backend dev server (`cd backend`):**
  - `.venv/bin/uvicorn app.main:app --port 8000`
- **Frontend checks & build (`cd frontend`):**
  - `npm run typecheck && npm run lint && npm test && npm run build`
- **Frontend dev server (`cd frontend`):**
  - `npm run dev`
