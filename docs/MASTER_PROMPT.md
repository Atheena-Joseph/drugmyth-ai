# DrugMyth AI — Master Build Prompt (v2)

## 1. Mission

**Academic title:** A Multilingual, Knowledge Graph-Enhanced Multi-Agent Retrieval-Augmented Generation Framework for Drug-Related Misinformation Detection and Evidence Verification.

**What it does:** A user submits a claim about drugs, substance use, dependence, prevention, recovery or treatment, in English, Malayalam or Manglish (Romanized Malayalam). The system splits it into atomic claims, retrieves evidence from a curated, approved public-health corpus, independently checks whether that evidence actually supports or refutes each claim, surfaces conflicts and gaps, and returns a transparent, cited, claim-level result. It must be willing to say "insufficient evidence."

**Intended use:** substance-use awareness, public-health education and research. **Not** for clinical diagnosis, treatment, prescribing, law-enforcement profiling or surveillance of individuals.

**Central research question:**
> Does adaptive evidence retrieval with multi-agent verification improve claim-level factuality, cross-lingual robustness and safe abstention compared with standard single-pass RAG under comparable compute budgets?

**Role of each component:**
- **RAG** supplies evidence.
- **Agents** plan the investigation and choose the next action (follow up, clarify, abstain, answer).
- **Knowledge graph** links claims, entities, documents and evidence passages for retrieval and auditing. It is *not* a source of medical truth.

---

## 2. Operating Contract

1. **Plan first.** For every phase, produce an Implementation Plan artifact and Task List artifact before writing code. Wait for approval at every `GATE`.
2. **Work in small, runnable increments.** Each increment must start, pass its tests and be committed locally before the next begins.
3. **Verify, don't assume.** Run tests, linters, type checks and builds in the terminal; verify UI flows with the browser agent.
4. **Report honestly** at the end of every phase. Label every item as Done & verified / Done but untested / Deferred / Blocked.
5. **Maintain `docs/STATUS.md`.**
6. **Git rules:** Work on feature branches (`feature/<area>`). Never push to `main` or force-push without explicit authorization. Never commit secrets, `.env`, DBs, indexes, model downloads, logs, `.venv`, `node_modules`, or personal data.

---

## 3. Non-Negotiable Invariants

- **I-1:** A verdict is never stronger than its evidence (`INSUFFICIENT_EVIDENCE` when lacking).
- **I-2:** Citations come from stored metadata only, never LLM-generated text.
- **I-3:** No fake results; fixtures and mock mode clearly labelled.
- **I-4:** Service failure != misinformation (`503`/retryable).
- **I-5:** Untrusted input delimited; deterministic orchestrator controls allowlisted tools.
- **I-6:** No harmful how-to (purchase, preparation, dosing, concealment).
- **I-7:** Urgent/personal medical situations routed to emergency/qualified medical help, never fact-checked.
- **I-8:** No profiling of individuals or social-media monitoring.
- **I-9:** Privacy by default (anonymous, opt-in history, working deletion, server-only keys).
- **I-10:** Bounded autonomy (max rounds, chunk limits, global timeouts).
- **I-11:** Never expose hidden reasoning (structured public trace only).
- **I-12:** Research integrity (held-out splits, report negative results, no premature novelty claims).

---

## 4. Phases & Acceptance Criteria

- **Phase 0 — Foundation `GATE`:** Repo inspection, interfaces, backend & frontend scaffolds, `/api/health`, config loading, `.gitignore`, `.env.example`, setup docs, smoke tests, CI skeleton.
- **Phase 1 — Runnable RAG MVP `GATE`:** Manifest, fixture corpus, idempotent ingestion CLI, metadata store, hybrid retriever (BM25 + embeddings + RRF), mock/real `LLMProvider`, single-pass baseline, basic UI.
- **Phase 2 — Agentic Verification `GATE`:** Claim extraction, query planning, evidence assessment, contradiction check, bounded follow-up, deterministic citation validator, full Results UI.
- **Phase 3 — Multilingual & Provenance Graph `GATE`:** Malayalam/Manglish normalizer with alternatives, cross-lingual retrieval, provenance graph with verification tags & ablation toggle.
- **Phase 4 — Security & Admin `GATE`:** Admin RBAC, audit-logged source lifecycle, opt-in history & deletion, prompt-injection & SSRF/upload guards, rate limits.
- **Phase 5 — Research Evaluation `GATE`:** Literature review, 150–300 claim benchmark, 5-system evaluation harness, ablations, real-data dashboard, methodology & ethics docs.
- **Phase 6 — Demo & Hardening `GATE`:** Playwright E2E, accessibility, clean-clone verification, production build, demo script, optional Docker Compose.
