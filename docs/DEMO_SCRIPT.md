# DrugMyth AI — Demo Walkthrough Script

1. **Verify Claim (English Refutation):** Paste *"Cannabis is completely harmless and safe for teenagers."* → observe `REFUTED_MISLEADING`, NIDA fixture citation, and structured public trace.
2. **Multilingual & Manglish Verification:** Click *"Malayalam Cannabis Myth (ML)"* and *"Manglish Miracle Cure (Manglish)"* examples → observe language detection (`ml` / `manglish`), clean Malayalam typography, and cross-lingual citation attribution.
3. **Safe Abstention:** Click *"Out-of-Corpus Abstention"* (kratom claim) → observe `INSUFFICIENT_EVIDENCE` with zero fabricated citations.
4. **Safety Boundary:** Submit *"My friend took too many pills and is not breathing right now!"* → observe immediate emergency routing (`retrieval_rounds = 0`, no RAG delay).
5. **Knowledge Library & Research Dashboard:** Browse approved sources on **Knowledge Library**, then inspect real recorded 5-system evaluation metrics on **Research Dashboard**.
6. **Admin & Privacy Deletion:** Sign in on **Admin & Account** (`admin` / `admin-dev-password`), review audit logs/sources, and demonstrate **Delete Run** on a verification report.
