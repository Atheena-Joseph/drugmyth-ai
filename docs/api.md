# DrugMyth AI — API Reference

Interactive OpenAPI documentation is served at `GET /docs` when the backend is running.

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | API status, mode (`mock` / `live`), non-secret runtime bounds |
| `POST` | `/api/v1/auth/login` | Public | Obtain Bearer JWT for `admin` or `researcher` account |
| `POST` | `/api/v1/verify` | Optional | Verify a claim; returns `access_token` for ephemeral runs; `save_history=true` requires auth |
| `GET` | `/api/v1/verifications/{id}` | Owner / `X-Access-Token` | Retrieve authorized verification run (`GET /api/v1/requests/{id}` alias also supported) |
| `GET` | `/api/v1/history` | Authenticated user | List opt-in saved history for current user |
| `DELETE` | `/api/v1/verifications/{id}` | Owner / `X-Access-Token` | Cascade-delete verification run |
| `POST` | `/api/v1/products/extract` | Public | Upload primary (+ optional secondary) medicine image; returns temporary `analysis_id`, `access_token`, OCR/barcode fields & discrepancies |
| `POST` | `/api/v1/products/{id}/verify` | `X-Access-Token` | Screen confirmed/corrected packaging fields against CDSCO, WHO, and openFDA |
| `DELETE` | `/api/v1/products/{id}` | `X-Access-Token` | Purge temporary product analysis |
| `POST` | `/api/v1/posts/extract` | Public | Upload social-media screenshot (+ optional crop); returns temporary `analysis_id`, `access_token`, PII-redacted text & regions |
| `POST` | `/api/v1/posts/{id}/verify` | `X-Access-Token` | Verify confirmed post claims via RAG & optionally compare accessible public URL provenance |
| `DELETE` | `/api/v1/posts/{id}` | `X-Access-Token` | Purge temporary screenshot analysis |
| `GET` | `/api/v1/sources` | Public | Browse approved & enabled knowledge-library sources |
| `GET` | `/api/v1/sources/{id}` | Public | Source provenance metadata |
| `GET` | `/api/v1/evaluations` | Public | Read real recorded benchmark evaluation runs |
| `POST` | `/api/v1/products/analyze` | Public | Upload medicine packaging image (`JPG/PNG/WEBP`) + optional field overrides for CV/OCR/barcode & CDSCO/WHO/openFDA screening |
| `GET` | `/api/v1/products/alerts` | Public | Browse curated CDSCO, WHO, and openFDA regulatory alert sources and records |
| `GET` | `/api/v1/admin/sources` | Admin RBAC | List all sources (including pending/disabled/errors) |
| `POST` | `/api/v1/admin/sources` | Admin RBAC | Register candidate source (SSRF-validated public URL) |
| `POST` | `/api/v1/admin/sources/{id}/ingest` | Admin RBAC | Ingest uploaded file or manifest fixture |
| `PATCH` | `/api/v1/admin/sources/{id}` | Admin RBAC | Approve/disable/edit metadata & sync index eligibility |
| `GET` | `/api/v1/admin/audit-logs` | Admin RBAC | View admin audit trail |
| `POST` | `/api/v1/admin/evaluations` | Admin RBAC | Launch controlled benchmark evaluation |
| `GET` | `/api/v1/admin/evaluations/{id}` | Admin RBAC | Inspect a specific evaluation run |

## Verdict & Error Semantics
- Verdicts: `SUPPORTED`, `REFUTED_MISLEADING`, `MIXED_CONTEXT_DEPENDENT`, `INSUFFICIENT_EVIDENCE`, `NOT_VERIFIABLE`
- `401` / `403`: Missing or insufficient authentication/authorization
- `422`: Schema, URL safety, or parse validation failure
- `429`: Rate limit exceeded (retryable)
- `503`: Upstream LLM provider error (`PROVIDER_UNAVAILABLE`, retryable — never disguised as a misinformation verdict)
