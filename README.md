# DrugMyth AI

A multilingual (English, Malayalam, Manglish), knowledge-graph-enhanced multi-agent RAG framework for drug-related misinformation detection and evidence verification.

> **Disclaimer:** DrugMyth AI is a research and educational tool — **not** medical advice, clinical diagnosis, or prescribing guidance.

---

## Prerequisites

- **Python 3.13+** (verified on Python 3.13.3)
- **Node.js 20+** and **npm 10+** (verified on Node v26.5.0 / npm 11.17.0)
- **Git**

---

## Quick Start (Local Development)

### 1. Environment Configuration

Copy the template environment file at the repository root:

- **macOS / Linux:**
  ```bash
  cp .env.example .env
  ```
- **Windows (PowerShell):**
  ```powershell
  Copy-Item .env.example .env
  ```

By default, `LLM_PROVIDER=mock` runs the entire application offline in clearly labelled `mock` demo mode with zero API keys required. To enable **OpenAI GPT-OSS 120B** reasoning via GroqCloud, set `LLM_PROVIDER=groq`, `GROQ_API_KEY=<your-key>`, and `GROQ_MODEL=openai/gpt-oss-120b` in `.env` (kept strictly server-side; never committed). The UI header also provides a runtime **Model** selector backed by `GET /api/v1/models` and a server-side allowlist.

### 2. Backend Setup, Migrations, Seeding & Run (Terminal 1)

- **macOS / Linux:**
  ```bash
  cd backend
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  alembic upgrade head
  python -m scripts.seed_and_ingest
  uvicorn app.main:app --reload --port 8000
  ```
- **Windows (PowerShell):**
  ```powershell
  cd backend
  python -m venv .venv
  .venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  alembic upgrade head
  python -m scripts.seed_and_ingest
  uvicorn app.main:app --reload --port 8000
  ```

Verify the health endpoint at `http://localhost:8000/api/health` and OpenAPI docs at `http://localhost:8000/docs`.

### 3. Frontend Setup & Run (Terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## CLI Operations (`cd backend`)

- **Verify live GroqCloud GPT-OSS 120B connectivity (requires `GROQ_API_KEY` in `.env`):**
  ```bash
  .venv/bin/python -m scripts.check_groq
  ```
- **Seed manifest sources & ingest fixture corpus (idempotent):**
  ```bash
  .venv/bin/python -m scripts.seed_and_ingest
  ```
- **Run controlled 5-system research evaluation on `pilot_claims.json`:**
  ```bash
  .venv/bin/python -m scripts.run_eval
  ```
- **Purge expired ephemeral verification runs:**
  ```bash
  .venv/bin/python -m scripts.purge_expired
  ```

Default local development login accounts (seeded automatically for local testing; override `ADMIN_PASSWORD` and `ADMIN_JWT_SECRET` in `.env` outside local dev):
- Admin: `admin` / `admin-dev-password`
- Standard user (opt-in history): `researcher` / `researcher-dev-password`

---

## Verification & Quality Checks

### Backend (`cd backend`)
```bash
.venv/bin/ruff check app tests
.venv/bin/mypy app tests
.venv/bin/pytest -v -m "not live"
```
*(On Windows PowerShell, replace `.venv/bin/` with `.venv\Scripts\`.)*

### Frontend (`cd frontend`)
```bash
npm run typecheck
npm run lint
npm test
npm run build
```

---

## Repository Structure

- `backend/` — FastAPI API, SQLAlchemy/Alembic DB, ChromaDB + BM25 hybrid RAG, bounded agent orchestrator, safety/SSRF guards, NetworkX provenance graph, evaluation harness, pytest suite
- `frontend/` — React + Vite + TypeScript (strict) + Tailwind CSS UI (Verify, Knowledge Library, Research Dashboard, Admin & Account, About & Methodology)
- `datasets/` — Curated source manifest (`manifests/approved_sources.yaml`), synthetic fixtures (`fixtures/`), and split-controlled benchmark (`benchmark/pilot_claims.json`)
- `evaluation/` — Evaluation documentation and experiment design
- `research/` — `literature-review.md`, `methodology.md`, `ethics-and-limitations.md`
- `docs/` — `architecture.md`, `api.md`, `KNOWN_LIMITATIONS.md`, `DEMO_SCRIPT.md`, `CONTRIBUTING.md`, `STATUS.md`, `MASTER_PROMPT.md`
- `.agent/` — Antigravity operating rules (`rules/drugmyth.md`) and workflows (`workflows/`)
- `.github/workflows/` — CI pipeline
