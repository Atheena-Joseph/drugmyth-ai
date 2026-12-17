export function AboutPage() {
  return (
    <article className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5 text-sm text-slate-700 leading-relaxed">
      <h2 className="text-xl font-semibold text-navy-900">
        Methodology, Corpus Boundaries & Limitations
      </h2>

      <section className="space-y-2">
        <h3 className="font-semibold text-navy-900">
          Research Prototype — Not Medical Advice
        </h3>
        <p>
          DrugMyth AI is an academic public-health misinformation verification
          prototype. It is <strong>not</strong> a clinically validated service
          and must never be used for personal diagnosis, prescribing, or acute
          medical triage.
        </p>
      </section>

      <section className="space-y-2">
        <h3 className="font-semibold text-navy-900">
          Adaptive Agentic RAG & Provenance Graph
        </h3>
        <ul className="list-disc list-inside space-y-1">
          <li>
            <strong>Hybrid Retrieval:</strong> Combines ChromaDB semantic
            embeddings with BM25 lexical scoring via Reciprocal Rank Fusion
            (RRF) over approved public-health documents only.
          </li>
          <li>
            <strong>Bounded Adaptive Loop:</strong> Decomposes posts into atomic
            claims, checks passage support vs. refutation separately, detects
            conflicts, and issues targeted non-repeating follow-ups up to a
            strict round limit.
          </li>
          <li>
            <strong>Deterministic Citation Validator:</strong> Strips any
            ungrounded references and forces <code>INSUFFICIENT_EVIDENCE</code>{" "}
            whenever direct evidence is absent.
          </li>
          <li>
            <strong>Provenance Graph:</strong> Deduplicates repeated citations
            by underlying source group and records explicit verification tags
            (without asserting medical truth from graph structure alone).
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h3 className="font-semibold text-navy-900">Privacy & Safety</h3>
        <p>
          Verification runs are anonymous and ephemeral by default (raw claims
          are not stored unless an authenticated user explicitly opts in).
          Urgent medical emergencies and harmful procedural queries are routed
          safely without triggering fact-checking.
        </p>
      </section>
    </article>
  );
}
