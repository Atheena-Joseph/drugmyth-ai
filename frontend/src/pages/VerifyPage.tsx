import { FormEvent, useRef, useState } from "react";
import {
  ApiError,
  deleteVerificationRun,
  submitVerification,
} from "../api/client";
import { ResultsView } from "../components/ResultsView";
import type { LanguageCode, VerificationResult } from "../types/api";

interface VerifyPageProps {
  authToken: string | null;
  selectedProvider: "mock" | "groq" | "gemini";
  selectedModel: string;
}

const EXAMPLE_PROMPTS: { label: string; text: string; lang: LanguageCode }[] = [
  {
    label: "Cannabis & Teen Brain (EN)",
    text: "Cannabis is completely harmless and safe for teenagers.",
    lang: "en",
  },
  {
    label: "Naloxone Reversal (EN)",
    text: "Naloxone reverses opioid overdose temporarily, though emergency medical care is still needed.",
    lang: "en",
  },
  {
    label: "Malayalam Cannabis Myth (ML)",
    text: "കഞ്ചാവ് കൗമാരപ്രായക്കാർക്ക് പൂർണ്ണമായും സുരക്ഷിതമാണ്.",
    lang: "ml",
  },
  {
    label: "Manglish Miracle Cure (Manglish)",
    text: "Ottamooli marunnu kondu oru divasam kondu lahari asakthi maattam.",
    lang: "manglish",
  },
  {
    label: "Out-of-Corpus Abstention",
    text: "Kratom extracts eliminate all withdrawal symptoms with zero liver toxicity.",
    lang: "en",
  },
];

export function VerifyPage({
  authToken,
  selectedProvider,
  selectedModel,
}: VerifyPageProps) {
  const [text, setText] = useState("");
  const [language, setLanguage] = useState<LanguageCode>("auto");
  const [saveHistory, setSaveHistory] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<VerificationResult | null>(null);
  const [deletedNotice, setDeletedNotice] = useState<string | null>(null);

  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const requestGenRef = useRef(0);

  const hasAnythingToClear = Boolean(
    text || result || error || loading || deletedNotice,
  );

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim()) {
      setError("Please enter a claim or statement to verify.");
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const myGen = ++requestGenRef.current;

    setLoading(true);
    setError(null);
    setDeletedNotice(null);
    try {
      const res = await submitVerification(
        {
          text: text.trim(),
          language,
          save_history: Boolean(authToken && saveHistory),
          llm_provider: selectedProvider,
          llm_model: selectedModel,
        },
        authToken,
        controller.signal,
      );
      if (!controller.signal.aborted && myGen === requestGenRef.current) {
        setResult(res);
      }
    } catch (err: unknown) {
      if (
        (err instanceof DOMException && err.name === "AbortError") ||
        myGen !== requestGenRef.current
      ) {
        return;
      }
      if (err instanceof ApiError && err.status === 503) {
        setError(
          `Service temporarily unavailable (${err.code}): ${err.message}. Please retry shortly.`,
        );
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Verification request failed.");
      }
    } finally {
      if (myGen === requestGenRef.current) {
        setLoading(false);
      }
    }
  };

  const handleClear = () => {
    requestGenRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    setText("");
    setResult(null);
    setError(null);
    setDeletedNotice(null);
    setLoading(false);
    textareaRef.current?.focus();
  };

  const handleDeleteRun = async (runId: string) => {
    await deleteVerificationRun(runId, {
      accessToken: result?.access_token,
      authToken,
    });
    setResult(null);
    setDeletedNotice(`Deleted verification run ${runId}.`);
  };

  return (
    <div className="space-y-6">
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5">
        <div className="space-y-1">
          <h2 className="text-xl font-semibold text-navy-900">
            Verify a Drug or Substance-Use Claim
          </h2>
          <p className="text-sm text-slate-600">
            Enter a drug-related statement to verify in English, Malayalam
            (മലയാളം), or Manglish. Claims are decomposed, checked against
            approved public-health sources, and answered with citations or
            explicit abstention.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <span className="text-xs font-medium text-slate-500 self-center mr-1">
            Examples:
          </span>
          {EXAMPLE_PROMPTS.map((ex) => (
            <button
              key={ex.label}
              type="button"
              onClick={() => {
                setText(ex.text);
                setLanguage(ex.lang);
                setError(null);
              }}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-teal-50 hover:border-teal-300"
            >
              {ex.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="claim-input"
              className="block text-sm font-medium text-slate-800 mb-1.5"
            >
              Enter a drug-related statement to verify
            </label>
            <textarea
              ref={textareaRef}
              id="claim-input"
              rows={4}
              maxLength={4000}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste a claim about substance use, treatment, or overdose response..."
              className="w-full rounded-lg border border-slate-300 p-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
            />
            <div className="mt-1 flex justify-between text-xs text-slate-500">
              <span>Anonymous ephemeral processing by default.</span>
              <span>{text.length} / 4000</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-4">
              <div>
                <label
                  htmlFor="language-select"
                  className="text-xs font-medium text-slate-700 mr-2"
                >
                  Language:
                </label>
                <select
                  id="language-select"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as LanguageCode)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800"
                >
                  <option value="auto">Auto-detect</option>
                  <option value="en">English</option>
                  <option value="ml">Malayalam (മലയാളം)</option>
                  <option value="manglish">Manglish (Romanized)</option>
                </select>
              </div>

              <label className="inline-flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(authToken && saveHistory)}
                  disabled={!authToken}
                  onChange={(e) => setSaveHistory(e.target.checked)}
                  className="rounded border-slate-300 text-teal-700"
                />
                <span>
                  Save to opt-in history
                  {!authToken && " (sign in via Admin/Account tab to enable)"}
                </span>
              </label>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={!hasAnythingToClear}
                onClick={handleClear}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                Clear
              </button>
              <button
                type="submit"
                disabled={loading}
                className="rounded-lg bg-navy-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-800 disabled:opacity-50"
              >
                {loading ? "Verifying evidence..." : "Verify Claim"}
              </button>
            </div>
          </div>
        </form>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900"
          >
            {error}
          </div>
        )}

        {deletedNotice && (
          <div
            role="status"
            className="rounded-lg border border-teal-300 bg-teal-50 p-3 text-sm text-teal-900"
          >
            {deletedNotice}
          </div>
        )}
      </section>

      {result && <ResultsView result={result} onDeleteRun={handleDeleteRun} />}
    </div>
  );
}
