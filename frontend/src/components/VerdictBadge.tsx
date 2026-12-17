import type { Verdict } from "../types/api";

const VERDICT_CONFIG: Record<
  Verdict,
  { label: string; classes: string; symbol: string }
> = {
  SUPPORTED: {
    label: "Supported by Evidence",
    classes: "bg-emerald-50 text-emerald-900 border-emerald-300",
    symbol: "✓",
  },
  REFUTED_MISLEADING: {
    label: "Refuted / Misleading",
    classes: "bg-rose-50 text-rose-900 border-rose-300",
    symbol: "✕",
  },
  MIXED_CONTEXT_DEPENDENT: {
    label: "Mixed / Context-Dependent",
    classes: "bg-amber-50 text-amber-950 border-amber-300",
    symbol: "◐",
  },
  INSUFFICIENT_EVIDENCE: {
    label: "Insufficient Evidence",
    classes: "bg-slate-100 text-slate-800 border-slate-300",
    symbol: "?",
  },
  NOT_VERIFIABLE: {
    label: "Not Verifiable / Safety Routed",
    classes: "bg-slate-100 text-slate-700 border-slate-300",
    symbol: "—",
  },
};

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  const cfg = VERDICT_CONFIG[verdict];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${cfg.classes}`}
    >
      <span aria-hidden="true" className="font-bold">
        {cfg.symbol}
      </span>
      <span>{cfg.label}</span>
    </span>
  );
}
