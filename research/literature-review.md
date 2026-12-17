# Literature Review & Novelty Positioning (Working Baseline)

> **Status:** Preliminary synthesis guiding the research prototype. Novelty claims remain **unconfirmed** until large-scale human-adjudicated evaluation on held-out multilingual splits demonstrates statistically significant gains over strong baselines.

## 1. Automated Fact Verification & Claim Decomposition
- **FEVER / SciFact / PubHealth:** Frame claim verification as document retrieval + sentence/passage selection + 3-way NLI (`SUPPORTS`, `REFUTES`, `NOT ENOUGH INFO`).
- **FActScore / Atomic Claim Decomposition:** Complex social-media posts often mix supported statements with misleading extrapolations; decomposing into atomic verifiable propositions prevents single overall labels from hiding partial falsehoods.

## 2. Adaptive & Hybrid RAG
- **Hybrid Retrieval (BM25 + Dense + RRF):** Dense embeddings capture paraphrase and cross-lingual semantics, while BM25 preserves exact substance names, helpline numbers (`14446`), and dosage/chemical terms.
- **Adaptive / Corrective RAG (CRAG, Self-RAG):** Triggering bounded follow-up searches when initial evidence is ambiguous, conflicting, or incomplete reduces premature hallucination compared with single-pass top-k retrieval.

## 3. Multilingual & Code-Mixed (Manglish) Retrieval
- Translation-only pipelines frequently distort negation (`illa`, `alla`), modality, or domain slang in Romanized Malayalam (`kanjavu`, `ottamooli`, `vedanashamhari`).
- Preserving ambiguous normalization alternatives alongside cross-lingual query expansion and source-language attribution mitigates silent translation drift.

## 4. GraphRAG & Provenance Auditing
- Prior GraphRAG work often extracts unconstrained entity graphs directly into truth claims. In public-health verification, a graph must serve **provenance and duplicate-source grouping** (`DOCUMENT_DERIVED_FROM_DOCUMENT`, `DOCUMENT_SUPERSEDES_DOCUMENT`) rather than asserting unverified medical facts.

## 5. Closest Methods & Research Gap
DrugMyth AI tests whether combining (a) ambiguity-preserving Manglish normalization, (b) bounded adaptive verification loops, and (c) source-group-deduplicated provenance graphs measurably improves claim-level F1, citation validity, and safe abstention under equal compute budgets.
