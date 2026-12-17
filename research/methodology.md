# Research Methodology

## Research Question
Does bounded adaptive evidence retrieval with multi-agent verification and provenance-graph source grouping improve claim-level factuality, cross-lingual robustness, and safe abstention compared with standard single-pass RAG under comparable compute budgets?

## Experimental Controls
- **Split Isolation:** Related paraphrases, translations, and source-derived claims share a `claim_family` and are strictly confined to either `dev` or `test`.
- **Budget Parity:** All RAG systems share the same corpus hash, embedding backend, LLM provider/model, and `MAX_RETRIEVAL_ROUNDS=3` / `MAX_RETRIEVED_CHUNKS=18` ceilings.
- **Ablations:** Comparing (1) No-RAG LLM, (2) Single-pass Semantic, (3) Hybrid Single-pass, (4) Adaptive Multi-Agent (`ENABLE_PROVENANCE_GRAPH=false`), and (5) Graph-Enhanced Adaptive (`ENABLE_PROVENANCE_GRAPH=true`).

## Threats to Validity
1. Current `synthetic-pilot-v1` benchmark is a synthetic pilot corpus pending qualified public-health practitioner adjudication and expansion to 150–300 independently authored claims.
2. Offline `mock` mode evaluates deterministic pipeline logic and retrieval/abstention behavior rather than live generative NLI reasoning; live Groq/Gemini evaluations must be run separately with recorded model IDs.
