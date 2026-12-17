# DrugMyth AI Evaluation Suite

## Systems Compared
1. `llm_no_rag` — LLM only without corpus retrieval
2. `single_pass_semantic` — Single-pass ChromaDB semantic retrieval
3. `hybrid_single_pass` — Single-pass BM25 + semantic + RRF
4. `adaptive_agent_rag` — Bounded multi-round adaptive agentic workflow (`ENABLE_PROVENANCE_GRAPH=false`)
5. `graph_enhanced_rag` — Full bounded adaptive multi-agent + provenance graph (`ENABLE_PROVENANCE_GRAPH=true`)

## Reproducibility
Every run persists `dataset_version`, `split_id`, `corpus_hash`, `seed`, `model_id`, and `parameters` to `evaluation_runs` so the Research Dashboard displays strictly real recorded metrics.
