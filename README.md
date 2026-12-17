# DrugMyth AI

A multilingual (English, Malayalam, Manglish), knowledge-graph-enhanced multi-agent RAG framework for drug-related misinformation detection and evidence verification.

> **Disclaimer:** DrugMyth AI is a research and educational tool — **not** medical advice, clinical diagnosis, or prescribing guidance.

---

## Prerequisites

- **Python 3.13+** (tested on Python 3.13.3)
- **Node.js 20+** and **npm 10+** (tested on Node v26.5.0 / npm 11.17.0)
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

By default, `LLM_PROVIDER=mock` runs the entire application offline in clearly labelled demo mode with zero API keys required.

### 2. Backend Setup & Run (Terminal 1)

- **macOS / Linux:**
  ```bash
  cd backend
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  uvicorn app.main:app --reload --port 8000
  ```
- **Windows (PowerShell):**
  ```powershell
  cd backend
  python -m venv .venv
  .venv\Scripts\Activate.ps1
  pip install -r requirements.txt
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

## Project Structure

- `backend/` — FastAPI application, typed schemas, safety/RAG/agent/graph modules, pytest suite
- `frontend/` — React + Vite + TypeScript (strict) + Tailwind CSS web app
- `docs/` — Architecture, API notes, `MASTER_PROMPT.md`, and `STATUS.md`
- `.agent/` — Antigravity operating rules (`rules/drugmyth.md`)
- `.github/workflows/` — CI checks for lint, typecheck, tests, and build
