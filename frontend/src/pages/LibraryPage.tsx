import { useEffect, useState } from "react";
import { fetchSources } from "../api/client";
import type { SourceSummary } from "../types/api";

export function LibraryPage() {
  const [sources, setSources] = useState<SourceSummary[]>([]);
  const [query, setQuery] = useState("");
  const [language, setLanguage] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    fetchSources({ language, q: query })
      .then((data) => {
        setSources(data);
        setError(null);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load sources");
      })
      .finally(() => setLoading(false));
  }, [language, query]);

  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-navy-900">
            Approved Knowledge Library
          </h2>
          <p className="text-sm text-slate-600">
            Manually reviewed public-health sources and synthetic educational
            fixtures indexed for verification.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by title, org, topic..."
            aria-label="Filter sources"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            aria-label="Filter by language"
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="all">All languages</option>
            <option value="en">English (en)</option>
            <option value="ml">Malayalam (ml)</option>
          </select>
        </div>
      </div>

      {loading && <p className="text-sm text-slate-500">Loading sources...</p>}
      {error && (
        <div role="alert" className="text-sm text-rose-800 bg-rose-50 p-3 rounded-lg">
          {error}
        </div>
      )}

      {!loading && !error && sources.length === 0 && (
        <p className="text-sm text-slate-500">No approved sources match your filter.</p>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {sources.map((src) => (
          <article
            key={src.id}
            className="rounded-lg border border-slate-200 p-4 space-y-2 bg-slate-50/50"
          >
            <div className="flex items-start justify-between gap-2">
              <h3 className="text-sm font-semibold text-navy-900" lang={src.language}>
                {src.title}
              </h3>
              <span className="shrink-0 rounded bg-teal-100 px-2 py-0.5 text-xs font-medium text-teal-800">
                {src.language}
              </span>
            </div>
            <p className="text-xs font-medium text-slate-700">{src.organization}</p>
            <div className="flex flex-wrap gap-3 text-xs text-slate-500">
              <span>Jurisdiction: {src.jurisdiction}</span>
              <span>Version: v{src.current_version ?? 0}</span>
              <span>Chunks: {src.chunk_count}</span>
              <span>Status: {src.ingest_status}</span>
            </div>
            <div className="flex items-center justify-between pt-1 text-xs">
              <span className="text-slate-500">License: {src.license}</span>
              <a
                href={src.canonical_url}
                target="_blank"
                rel="noreferrer"
                className="text-teal-700 underline"
              >
                Canonical URL
              </a>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
