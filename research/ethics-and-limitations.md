# Ethics, Safety, and Known Limitations

## Intended Use & Non-Goals
- **Intended Use:** Substance-use awareness, public-health education, and academic research on misinformation verification.
- **Prohibited Uses:** Clinical diagnosis, personalized treatment or dosing advice, law-enforcement profiling, social-media surveillance, or drug sourcing/preparation guidance.

## Safety & Privacy Controls
- **Urgent/Harmful Routing:** Inputs indicating acute overdose/medical emergency or illicit sourcing/preparation are intercepted deterministically before RAG/LLM execution.
- **Privacy by Default:** Claims are processed ephemerally (`save_history=false`) with short-lived access tokens and zero raw claim logging unless explicitly opted in; deletion removes records cascade-wide.

## Known Limitations
1. Verdicts are strictly bounded by the currently ingested, approved corpus (`INSUFFICIENT_EVIDENCE` does not mean a claim is false).
2. Automated language normalization for informal Manglish dialects remains imperfect; users can override language selection manually.
3. No probability confidence percentage is displayed unless calibrated on a held-out clinical-reviewed validation split (`confidence: null`).
