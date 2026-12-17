---
description: Run all backend and frontend lint, typecheck, unit tests, and production build
---
1. In `backend/`: run `.venv/bin/ruff check app tests && .venv/bin/mypy app tests && .venv/bin/pytest -v -m "not live"`
2. In `frontend/`: run `npm run typecheck && npm run lint && npm test && npm run build`
