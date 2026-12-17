# Known Limitations & Incomplete / Future Extensions

1. **Corpus & Clinical Validation:** Current default corpus consists of 6 synthetic educational fixtures modeled on WHO, NIDA, UNODC, MoSJE India, and Kerala Vimukthi public-health guidance. The system is **not** clinically validated and must not be used for medical decisions.
2. **Embedding Backend:** Default `hashed_multilingual` backend runs on any CPU with zero model downloads for reproducible offline testing; switching `EMBEDDING_BACKEND=sentence_transformers` requires installing `sentence-transformers` and downloading the HuggingFace model.
3. **Mock Mode vs Live LLM Evaluation:** Offline `mock` mode evaluates deterministic rule-and-evidence grounding rather than generative NLI reasoning. Real Groq/Gemini runs require configuring `LLM_PROVIDER`, `LLM_API_KEY`, and `LLM_MODEL` in `.env`.
4. **Benchmark Scale:** `datasets/benchmark/pilot_claims.json` provides a 30-claim split-isolated synthetic pilot (22 test / 8 dev) ready to be expanded to 150–300 dual-annotated, clinician-reviewed claims.
5. **Deferred Section 4.2 Extensions:** OCR screenshot ingestion, approved read-only URL scraping, and cross-encoder reranking remain deferred until human-reviewed corpus expansion.
6. **Docker Compose:** Not included/tested on this host because Docker is not installed locally.
