# Contributing to DrugMyth AI

## Branching & Team Workflow
- Work on feature branches (`feature/rag`, `feature/agents`, `feature/backend`, `feature/frontend`, `research/evaluation`).
- Never commit `.env`, databases, Chroma indexes, `node_modules`, `.venv`, or personal data.
- Keep `backend/app/schemas/` and `frontend/src/types/api.ts` synchronized.
- Run all backend (`ruff`, `mypy`, `pytest -m "not live"`) and frontend (`typecheck`, `lint`, `test`, `build`) checks before opening a PR.
