import { useEffect, useState } from "react";
import { adminRunEvaluations, fetchEvaluations } from "../api/client";
import type { EvaluationRun } from "../types/api";

interface DashboardPageProps {
  authToken: string | null;
  userRole: string | null;
}

export function DashboardPage({ authToken, userRole }: DashboardPageProps) {
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [runningEval, setRunningEval] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRuns = () => {
    setLoading(true);
    fetchEvaluations()
      .then((data) => {
        setRuns(data);
        setError(null);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load evaluation runs");
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadRuns();
  }, []);

  const handleLaunchEval = async () => {
    if (!authToken) return;
    setRunningEval(true);
    setError(null);
    try {
      await adminRunEvaluations(authToken);
      loadRuns();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Evaluation failed");
    } finally {
      setRunningEval(false);
    }
  };

  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-navy-900">
            Research Evaluation Dashboard
          </h2>
          <p className="text-sm text-slate-600">
            Displays metrics solely from real executed evaluation runs (empty
            until an evaluation is run).
          </p>
        </div>
        {authToken && userRole === "admin" && (
          <button
            type="button"
            disabled={runningEval}
            onClick={handleLaunchEval}
            className="rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
          >
            {runningEval ? "Running 5-System Benchmark..." : "Run 5-System Evaluation"}
          </button>
        )}
      </div>

      {error && (
        <div role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-900">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Loading recorded evaluation runs...</p>
      ) : runs.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-6 text-center space-y-2">
          <p className="text-sm font-medium text-slate-800">
            No recorded evaluation runs yet.
          </p>
          <p className="text-xs text-slate-600">
            Sign in as admin on the Admin tab (or run{" "}
            <code>python -m scripts.run_eval</code>) to record real baseline vs
            proposed metrics.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <th className="py-2 px-3">System</th>
                <th className="py-2 px-3">Accuracy</th>
                <th className="py-2 px-3">Macro F1</th>
                <th className="py-2 px-3">Recall@K</th>
                <th className="py-2 px-3">Citation Valid</th>
                <th className="py-2 px-3">Safe Abstain</th>
                <th className="py-2 px-3">Avg Rounds</th>
                <th className="py-2 px-3">P50 (ms)</th>
                <th className="py-2 px-3">Run / Corpus</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className="border-b border-slate-100">
                  <td className="py-2 px-3 font-semibold text-navy-900">
                    {r.system_name}
                  </td>
                  <td className="py-2 px-3">{(r.metrics.accuracy * 100).toFixed(1)}%</td>
                  <td className="py-2 px-3">{(r.metrics.macro_f1 * 100).toFixed(1)}%</td>
                  <td className="py-2 px-3">
                    {(r.metrics.retrieval_recall_at_k * 100).toFixed(1)}%
                  </td>
                  <td className="py-2 px-3">
                    {(r.metrics.citation_validity * 100).toFixed(1)}%
                  </td>
                  <td className="py-2 px-3">
                    {(r.metrics.appropriate_abstention_rate * 100).toFixed(1)}%
                  </td>
                  <td className="py-2 px-3">{r.metrics.avg_retrieval_rounds}</td>
                  <td className="py-2 px-3">{r.metrics.latency_p50_ms}</td>
                  <td className="py-2 px-3 text-slate-500">
                    <code>{r.id}</code> ({r.corpus_hash})
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
