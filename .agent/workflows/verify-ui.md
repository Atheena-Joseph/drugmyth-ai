---
description: Smoke test the live UI across Verify, Library, Dashboard, Admin, and About pages
---
1. Start backend (`uvicorn app.main:app --port 8000`) and frontend (`npm run dev`).
2. Use the browser agent on `http://localhost:5173` to verify API health, English/Malayalam verification, Knowledge Library, Research Dashboard, and responsive rendering.
