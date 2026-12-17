import { useEffect, useState } from "react";
import { fetchHealth } from "./api/health";
import type { HealthStatus } from "./types/api";

export function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((data) => {
        setHealth(data);
        setError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(
          err instanceof Error ? err.message : "Unable to reach verification API",
        );
      })
      .finally(() => {
        setLoading(false);
      });

    return () => controller.abort();
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-slate-900">
      <div
        role="note"
        className="bg-navy-900 text-slate-100 text-xs sm:text-sm py-2 px-4 text-center border-b border-navy-700"
      >
        Research and educational tool; not medical advice. For urgent medical
        situations, contact local emergency services or a qualified clinician.
      </div>

      <header className="bg-white border-b border-slate-200">
        <div className="max-w-5xl mx-auto px-4 py-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-navy-900 tracking-tight">
              DrugMyth AI
            </h1>
            <p className="text-sm text-slate-600">
              Evidence-based drug misinformation verification (English,
              മലയാളം, Manglish)
            </p>
          </div>

          <div aria-live="polite" className="flex items-center gap-2">
            {loading && (
              <span className="inline-flex items-center rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                Checking API status...
              </span>
            )}
            {!loading && error && (
              <span className="inline-flex items-center rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-900 border border-amber-300">
                Service unavailable
              </span>
            )}
            {!loading && health && (
              <>
                <span className="inline-flex items-center rounded-full bg-teal-100 px-3 py-1 text-xs font-medium text-teal-700 border border-teal-200">
                  API: {health.status.toUpperCase()}
                </span>
                <span className="inline-flex items-center rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700 border border-slate-200">
                  Mode: {health.mode} ({health.llm_provider})
                </span>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 py-8">
        <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
          <h2 className="text-lg font-semibold text-navy-900">
            Phase 0 Foundation Ready
          </h2>
          <p className="text-sm text-slate-700 leading-relaxed">
            The verification pipeline, curated public-health corpus ingestion, and
            multilingual agentic orchestrator will be connected in Phases 1–3.
          </p>

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"
            >
              Backend connection notice: {error}. Start the FastAPI server to
              verify live health status.
            </div>
          )}

          {health && (
            <dl className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2 text-sm">
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
                <dt className="text-xs uppercase tracking-wide text-slate-500">
                  Environment
                </dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {health.environment} (v{health.version})
                </dd>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
                <dt className="text-xs uppercase tracking-wide text-slate-500">
                  Max Retrieval Rounds
                </dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {health.max_retrieval_rounds}
                </dd>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
                <dt className="text-xs uppercase tracking-wide text-slate-500">
                  Default History Storage
                </dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {health.save_history_default ? "Opted in" : "Ephemeral (Off)"}
                </dd>
              </div>
            </dl>
          )}

          <div className="pt-2 border-t border-slate-100 text-sm text-slate-600">
            <span className="font-medium text-slate-800">
              Malayalam typography check:
            </span>{" "}
            <span lang="ml">
              ലഹരി വസ്തുക്കളെക്കുറിച്ചുള്ള തെറ്റായ വിവരങ്ങൾ തെളിവുകളുടെ അടിസ്ഥാനത്തിൽ പരിശോധിക്കുന്നു.
            </span>
          </div>
        </section>
      </main>
    </div>
  );
}

export default App;
