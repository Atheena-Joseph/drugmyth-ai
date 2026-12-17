---
description: Seed manifest sources and ingest fixture corpus idempotently
---
1. In `backend/`: run `.venv/bin/alembic upgrade head && .venv/bin/python -m scripts.seed_and_ingest`
