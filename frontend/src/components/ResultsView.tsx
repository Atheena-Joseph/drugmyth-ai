import { useState } from "react";
import type { EvidenceItem, VerificationResult } from "../types/api";
import { VerdictBadge } from "./VerdictBadge";

interface ResultsViewProps {
  result: VerificationResult;
  onDeleteRun?: (runId: string) => Promise<void>;
}

const RELATION_STYLE: Record<string, string> = {
  SUPPORTING: "bg-emerald-50 text-emerald-800 border-emerald-200",
  REFUTING: "bg-rose-50 text-rose-800 border-rose-200",
  CONTEXT_ONLY: "bg-amber-50 text-amber-900 border-amber-200",
  INSUFFICIENT: "bg-slate-100 text-slate-700 border-slate-200",
};

function EvidencePassageCard({
  ev,
  refNum,
  domId,
}: {
  ev: EvidenceItem;
  refNum?: number;
  domId?: string;
}) {
  return (
    <div
      id={domId}
      className="rounded-md bg-white border border-slate-200 p-3 text-xs space-y-1.5 scroll-mt-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold text-navy-900">
          {refNum !== undefined && (
            <span className="mr-1.5 inline-block rounded bg-navy-900 px-1.5 py-0.5 text-[11px] text-white">
              [{refNum}]
            </span>
          )}
          {ev.organization} — {ev.title}
        </span>
        <span
          className={`rounded border px-2 py-0.5 font-medium ${
            RELATION_STYLE[ev.relation] ?? ""
          }`}
        >
          {ev.relation}
        </span>
      </div>
      <p className="text-slate-700 leading-relaxed" lang={ev.language}>
        “{ev.excerpt}”
      </p>
      <div className="flex flex-wrap items-center gap-3 text-slate-500">
        <span>Section: {ev.page_or_section}</span>
        {ev.date && <span>Date: {ev.date}</span>}
        <span>Lang: {ev.language}</span>
        {ev.translation_note && (
          <span className="text-teal-700 font-medium">{ev.translation_note}</span>
        )}
        <a
          href={ev.url}
          target="_blank"
          rel="noreferrer"
          className="text-teal-700 underline hover:text-teal-900"
        >
          View source
        </a>
      </div>
    </div>
  );
}

function ExplanationWithInlineRefs({
  text,
  claimId,
}: {
  text: string;
  claimId: string;
}) {
  const parts = text.split(/(\[\d+\])/g);
  return (
    <p className="text-sm text-slate-800 leading-relaxed">
      {parts.map((part, idx) => {
        const m = /^\[(\d+)\]$/.exec(part);
        if (!m) return <span key={idx}>{part}</span>;
        const num = m[1];
        return (
          <button
            key={idx}
            type="button"
            onClick={() => {
              const target = document.getElementById(`ref-${claimId}-${num}`);
              if (target && typeof target.scrollIntoView === "function") {
                target.scrollIntoView({ behavior: "smooth", block: "center" });
              }
            }}
            className="mx-0.5 inline-flex items-center rounded bg-teal-100 px-1.5 py-0.5 text-xs font-semibold text-teal-900 hover:bg-teal-200"
          >
            [{num}]
          </button>
        );
      })}
    </p>
  );
}

export function ResultsView({ result, onDeleteRun }: ResultsViewProps) {
  const [showTrace, setShowTrace] = useState(false);
  const [showGraph, setShowGraph] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [copied, setCopied] = useState(false);

  const evidenceMap = new Map<string, EvidenceItem>(
    result.evidence.map((e) => [e.chunk_id, e]),
  );

  const handleExportJson = () => {
    const sanitized = { ...result, access_token: undefined };
    const blob = new Blob([JSON.stringify(sanitized, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `drugmyth-report-${result.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleCopySummary = async () => {
    const summary = result.claims
      .map((c) => `[${c.verdict}] ${c.text} — ${c.explanation}`)
      .join("\n");
    try {
      await navigator.clipboard.writeText(summary);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard may be unavailable in headless tests
    }
  };

  const handleDelete = async () => {
    if (!onDeleteRun) return;
    setDeleting(true);
    try {
      await onDeleteRun(result.id);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <section
      aria-label="Verification results"
      className="space-y-6 bg-white rounded-xl border border-slate-200 shadow-sm p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <VerdictBadge verdict={result.overall_verdict} />
            <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 border border-slate-200">
              Mode: {result.mode}
            </span>
            <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 border border-slate-200">
              Language: {result.detected_language}
              {result.is_code_mixed ? " (code-mixed)" : ""}
            </span>
            <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 border border-slate-200">
              Rounds: {result.retrieval_rounds}
            </span>
          </div>
          <p className="text-xs text-slate-500">
            Run ID: <code className="text-slate-700">{result.id}</code> ·
            Corpus: <code className="text-slate-700">{result.corpus_version}</code>
            {result.llm_model && (
              <>
                {" "}· Model:{" "}
                <code className="text-slate-700">
                  {result.llm_provider}/{result.llm_model}
                </code>
              </>
            )}
            {result.token_usage && result.token_usage.total_tokens > 0 && (
              <> · Tokens: {result.token_usage.total_tokens}</>
            )}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleCopySummary}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            {copied ? "Copied!" : "Copy Summary"}
          </button>
          <button
            type="button"
            onClick={handleExportJson}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Export JSON
          </button>
          {onDeleteRun && (
            <button
              type="button"
              disabled={deleting}
              onClick={handleDelete}
              className="rounded-lg border border-rose-300 px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50 disabled:opacity-50"
            >
              {deleting ? "Deleting..." : "Delete Run"}
            </button>
          )}
        </div>
      </div>

      {result.safety_notice && (
        <div
          role="alert"
          className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
        >
          <strong className="font-semibold">Notice:</strong>{" "}
          {result.safety_notice}
        </div>
      )}

      <div className="space-y-4">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-600">
          Claim-Level Findings ({result.claims.length})
        </h3>
        {result.claims.map((claim) => {
          const refNumById = new Map<string, number>(
            claim.evidence_ids.map((id, i) => [id, i + 1]),
          );
          const supportingIds =
            claim.supporting_evidence_ids ??
            claim.evidence_ids.filter(
              (id) => evidenceMap.get(id)?.relation === "SUPPORTING",
            );
          const refutingIds =
            claim.contradictory_evidence_ids ??
            claim.evidence_ids.filter(
              (id) => evidenceMap.get(id)?.relation === "REFUTING",
            );
          const contextIds =
            claim.contextual_evidence_ids ??
            claim.evidence_ids.filter(
              (id) => evidenceMap.get(id)?.relation === "CONTEXT_ONLY",
            );

          return (
            <article
              key={claim.claim_id}
              className="rounded-lg border border-slate-200 bg-slate-50/60 p-4 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-500 uppercase">
                  Claim {claim.claim_id}
                </span>
                <VerdictBadge verdict={claim.verdict} />
              </div>

              <p className="text-base font-medium text-navy-900" lang={result.language}>
                {claim.text}
              </p>

              <div className="rounded-md bg-white border border-slate-200 p-3 space-y-1">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  What the evidence says
                </p>
                <ExplanationWithInlineRefs
                  text={claim.explanation}
                  claimId={claim.claim_id}
                />
              </div>

              {claim.clarification_question && (
                <div className="rounded-md bg-teal-50 border border-teal-200 p-3 text-sm text-teal-900">
                  <strong>Clarification requested:</strong>{" "}
                  {claim.clarification_question}
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-emerald-900">
                    Evidence supporting the claim ({supportingIds.length})
                  </p>
                  {supportingIds.length === 0 ? (
                    <p className="text-xs text-slate-500 italic">
                      No supporting passages found in checked corpus.
                    </p>
                  ) : (
                    supportingIds.map((eid) => {
                      const ev = evidenceMap.get(eid);
                      const num = refNumById.get(eid);
                      return ev ? (
                        <EvidencePassageCard
                          key={eid}
                          ev={ev}
                          refNum={num}
                          domId={num ? `ref-${claim.claim_id}-${num}` : undefined}
                        />
                      ) : null;
                    })
                  )}
                </div>

                <div className="space-y-2">
                  <p className="text-xs font-semibold text-rose-900">
                    Evidence opposing or qualifying the claim ({refutingIds.length})
                  </p>
                  {refutingIds.length === 0 ? (
                    <p className="text-xs text-slate-500 italic">
                      No opposing passages found in checked corpus.
                    </p>
                  ) : (
                    refutingIds.map((eid) => {
                      const ev = evidenceMap.get(eid);
                      const num = refNumById.get(eid);
                      return ev ? (
                        <EvidencePassageCard
                          key={eid}
                          ev={ev}
                          refNum={num}
                          domId={num ? `ref-${claim.claim_id}-${num}` : undefined}
                        />
                      ) : null;
                    })
                  )}
                </div>
              </div>

              {contextIds.length > 0 && (
                <div className="space-y-2 pt-1">
                  <p className="text-xs font-semibold text-amber-900">
                    Contextual Evidence ({contextIds.length})
                  </p>
                  <div className="grid grid-cols-1 gap-2">
                    {contextIds.map((eid) => {
                      const ev = evidenceMap.get(eid);
                      const num = refNumById.get(eid);
                      return ev ? (
                        <EvidencePassageCard
                          key={eid}
                          ev={ev}
                          refNum={num}
                          domId={num ? `ref-${claim.claim_id}-${num}` : undefined}
                        />
                      ) : null;
                    })}
                  </div>
                </div>
              )}

              {claim.limitations.length > 0 && (
                <div className="pt-1">
                  <p className="text-xs font-semibold text-slate-600 mb-1">
                    Limitations & Uncertainty
                  </p>
                  <ul className="list-disc list-inside text-xs text-slate-600 space-y-1">
                    {claim.limitations.map((lim, idx) => (
                      <li key={idx}>{lim}</li>
                    ))}
                  </ul>
                </div>
              )}
            </article>
          );
        })}
      </div>

      <div className="flex flex-wrap gap-3 pt-2 border-t border-slate-200">
        <button
          type="button"
          onClick={() => setShowTrace((v) => !v)}
          className="text-xs font-medium text-teal-700 underline hover:text-teal-900"
        >
          {showTrace ? "Hide" : "Show"} Public Verification Trace (
          {result.trace.length} steps)
        </button>
        <button
          type="button"
          onClick={() => setShowGraph((v) => !v)}
          className="text-xs font-medium text-teal-700 underline hover:text-teal-900"
        >
          {showGraph ? "Hide" : "Show"} Provenance Graph Edges (
          {result.graph_edges.length})
        </button>
      </div>

      {showTrace && (
        <div className="rounded-lg bg-slate-50 border border-slate-200 p-4 space-y-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Structured Public Execution Trace
          </h4>
          <ul className="space-y-1 text-xs text-slate-700">
            {result.trace.map((t, idx) => (
              <li key={idx} className="flex items-center justify-between gap-2">
                <span>
                  <code className="font-semibold">{t.step}</code> — {t.status} (
                  {t.reason_code})
                </span>
                <span className="text-slate-500">{t.duration_ms} ms</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {showGraph && (
        <div className="rounded-lg bg-slate-50 border border-slate-200 p-4 space-y-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Provenance Graph Edges
          </h4>
          {result.graph_edges.length === 0 ? (
            <p className="text-xs text-slate-500">
              No graph edges generated for this run.
            </p>
          ) : (
            <ul className="space-y-1 text-xs text-slate-700">
              {result.graph_edges.map((e, idx) => (
                <li key={idx}>
                  <code>{e.source_node_id}</code> →{" "}
                  <strong>{e.edge_type}</strong> →{" "}
                  <code>{e.target_node_id}</code> ({e.verification_status} ·{" "}
                  {e.extraction_method})
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
