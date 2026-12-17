import { ChangeEvent, FormEvent, useRef, useState } from "react";
import {
  deletePostAnalysis,
  extractPostScreenshot,
  verifyPostScreenshot,
} from "../api/client";
import { ResultsView } from "../components/ResultsView";
import type {
  LanguageCode,
  PostExtractResponse,
  PostVerifyResponse,
  ProvenanceStatus,
} from "../types/api";

interface PostVerifyPageProps {
  authToken: string | null;
  selectedProvider: "mock" | "groq" | "gemini";
  selectedModel: string;
}

const PROVENANCE_BADGE: Record<
  ProvenanceStatus,
  { label: string; classes: string }
> = {
  MATCH_TO_ACCESSIBLE_SOURCE: {
    label: "Consistent With Accessible Source",
    classes: "bg-emerald-50 text-emerald-900 border-emerald-300",
  },
  DIFFERENCES_OBSERVED: {
    label: "Differences Observed vs Public Source",
    classes: "bg-amber-50 text-amber-950 border-amber-300",
  },
  NOT_VERIFIED: {
    label: "Not Verified (No Public Source Checked)",
    classes: "bg-slate-100 text-slate-800 border-slate-300",
  },
  SOURCE_UNAVAILABLE: {
    label: "Public Source Unavailable / Blocked",
    classes: "bg-slate-100 text-slate-800 border-slate-300",
  },
};

export function PostVerifyPage({
  authToken,
  selectedProvider,
  selectedModel,
}: PostVerifyPageProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [cropTopPct, setCropTopPct] = useState(0);
  const [cropBottomPct, setCropBottomPct] = useState(100);

  const [extracted, setExtracted] = useState<PostExtractResponse | null>(null);
  const [confirmedText, setConfirmedText] = useState("");
  const [userContext, setUserContext] = useState("");
  const [language, setLanguage] = useState<LanguageCode>("auto");
  const [publicPostUrl, setPublicPostUrl] = useState("");
  const [checkProvenance, setCheckProvenance] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PostVerifyResponse | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const requestGenRef = useRef(0);

  const hasAnythingToClear = Boolean(
    selectedFile ||
      extracted ||
      confirmedText ||
      userContext ||
      publicPostUrl ||
      result ||
      error ||
      loading,
  );

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(file ? URL.createObjectURL(file) : null);
    setExtracted(null);
    setResult(null);
    setError(null);
  };

  const handleExtract = async () => {
    if (!selectedFile) {
      setError("Upload a social media screenshot (JPG, PNG, or WebP) first.");
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const myGen = ++requestGenRef.current;

    setLoading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", selectedFile);
      if (cropTopPct > 0 || cropBottomPct < 100) {
        form.append("crop_x1", "0");
        form.append("crop_y1", String(cropTopPct / 100));
        form.append("crop_x2", "1");
        form.append("crop_y2", String(Math.max(cropTopPct + 5, cropBottomPct) / 100));
      }
      const res = await extractPostScreenshot(form, controller.signal);
      if (!controller.signal.aborted && myGen === requestGenRef.current) {
        setExtracted(res);
        setConfirmedText(res.redacted_text);
        if (
          res.detected_language === "en" ||
          res.detected_language === "ml" ||
          res.detected_language === "manglish"
        ) {
          setLanguage(res.detected_language);
        }
      }
    } catch (err: unknown) {
      if (
        (err instanceof DOMException && err.name === "AbortError") ||
        myGen !== requestGenRef.current
      ) {
        return;
      }
      setError(
        err instanceof Error ? err.message : "Screenshot extraction failed.",
      );
    } finally {
      if (myGen === requestGenRef.current) setLoading(false);
    }
  };

  const handleVerify = async (e: FormEvent) => {
    e.preventDefault();
    if (!extracted) {
      setError("Extract text from a screenshot before verifying claims.");
      return;
    }
    if (!confirmedText.trim()) {
      setError("Confirmed claim text cannot be empty.");
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const myGen = ++requestGenRef.current;

    setLoading(true);
    setError(null);
    try {
      const res = await verifyPostScreenshot(
        extracted.analysis_id,
        extracted.access_token,
        {
          confirmed_text: confirmedText.trim(),
          user_context: userContext.trim() || undefined,
          language,
          public_post_url: publicPostUrl.trim() || undefined,
          check_provenance: checkProvenance && Boolean(publicPostUrl.trim()),
          save_history: false,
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
      setError(
        err instanceof Error ? err.message : "Screenshot verification failed.",
      );
    } finally {
      if (myGen === requestGenRef.current) setLoading(false);
    }
  };

  const handleClearScreenshot = () => {
    requestGenRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    if (extracted) {
      void deletePostAnalysis(
        extracted.analysis_id,
        extracted.access_token,
      ).catch(() => undefined);
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
    setCropTopPct(0);
    setCropBottomPct(100);
    setExtracted(null);
    setConfirmedText("");
    setUserContext("");
    setPublicPostUrl("");
    setCheckProvenance(false);
    setResult(null);
    setError(null);
    setLoading(false);
    fileInputRef.current?.focus();
  };

  const handleExportRedactedJson = () => {
    if (!result) return;
    const sanitized = {
      ...result,
      content_verification: {
        ...result.content_verification,
        access_token: undefined,
      },
    };
    const blob = new Blob([JSON.stringify(sanitized, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `drugmyth-post-report-${result.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const provBadge = result
    ? PROVENANCE_BADGE[result.post_provenance.status]
    : null;

  return (
    <div className="space-y-6">
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5">
        <div className="space-y-1">
          <h2 className="text-xl font-semibold text-navy-900">
            Verify Social Media Post (PostVerify AI)
          </h2>
          <p className="text-sm text-slate-600">
            Upload a screenshot of a social media post or forward to extract and
            verify its factual drug claims against scientific evidence, separate
            from optional public-post provenance checks.
          </p>
        </div>

        <div
          role="note"
          className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700"
        >
          <strong>Privacy Recommendation:</strong> Crop or redact usernames,
          avatars, phone numbers, and private chat participants before uploading.
          Server OCR automatically redacts detected <code>@handles</code>,
          emails, and phone numbers.
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
          <div className="space-y-3">
            <label
              htmlFor="post-screenshot-input"
              className="block text-sm font-medium text-slate-800"
            >
              Upload post screenshot (JPG, PNG, WebP)
            </label>
            <input
              ref={fileInputRef}
              id="post-screenshot-input"
              type="file"
              accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
              onChange={handleFileChange}
              className="block w-full text-xs text-slate-700 file:mr-3 file:rounded-lg file:border file:border-slate-300 file:bg-slate-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-navy-900 hover:file:bg-slate-100"
            />

            {previewUrl && (
              <div className="space-y-2 rounded-lg border border-slate-200 p-2 bg-slate-50">
                <img
                  src={previewUrl}
                  alt="Social media screenshot preview"
                  className="max-h-56 w-auto mx-auto object-contain rounded"
                />
                <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 pt-1">
                  <label>
                    Crop top ({cropTopPct}%):
                    <input
                      type="range"
                      min={0}
                      max={60}
                      value={cropTopPct}
                      onChange={(e) => setCropTopPct(Number(e.target.value))}
                      className="w-full"
                    />
                  </label>
                  <label>
                    Crop bottom ({cropBottomPct}%):
                    <input
                      type="range"
                      min={40}
                      max={100}
                      value={cropBottomPct}
                      onChange={(e) => setCropBottomPct(Number(e.target.value))}
                      className="w-full"
                    />
                  </label>
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={loading || !selectedFile}
                onClick={handleExtract}
                className="rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
              >
                {loading ? "Extracting text..." : "Extract Text"}
              </button>
              <button
                type="button"
                disabled={!hasAnythingToClear}
                onClick={handleClearScreenshot}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                Clear Screenshot
              </button>
            </div>
          </div>

          <form onSubmit={handleVerify} className="space-y-3 text-sm">
            <div>
              <label
                htmlFor="post-confirmed-text"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Extracted redacted text (review & edit before verifying)
              </label>
              <textarea
                id="post-confirmed-text"
                rows={5}
                value={confirmedText}
                onChange={(e) => setConfirmedText(e.target.value)}
                placeholder="Click 'Extract Text' after uploading a screenshot..."
                className="w-full rounded-lg border border-slate-300 p-2.5 text-sm"
              />
              {extracted && (
                <p className="mt-1 text-xs text-slate-500">
                  Quality: <strong>{extracted.extraction_quality}</strong> ·
                  PII redacted: <strong>{extracted.pii_redacted_count}</strong> ·
                  Regions: <strong>{extracted.regions.length}</strong>
                  {extracted.contains_chart_or_infographic &&
                    " · Chart labels detected"}
                </p>
              )}
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Omitted caption or user-provided context (optional)
              </label>
              <input
                value={userContext}
                onChange={(e) => setUserContext(e.target.value)}
                placeholder="Optional surrounding caption context..."
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Language
                </label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as LanguageCode)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                >
                  <option value="auto">Auto-detect</option>
                  <option value="en">English</option>
                  <option value="ml">Malayalam (മലയാളം)</option>
                  <option value="manglish">Manglish (Romanized)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Public original post URL (optional)
                </label>
                <input
                  value={publicPostUrl}
                  onChange={(e) => setPublicPostUrl(e.target.value)}
                  placeholder="https://x.com/..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>

            <label className="inline-flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={checkProvenance}
                disabled={!publicPostUrl.trim()}
                onChange={(e) => setCheckProvenance(e.target.checked)}
              />
              <span>
                Compare screenshot text against this accessible public post URL
                (read-only provenance check)
              </span>
            </label>

            <div className="pt-1 flex justify-end">
              <button
                type="submit"
                disabled={loading || !extracted}
                className="rounded-lg bg-navy-900 px-5 py-2 text-sm font-semibold text-white hover:bg-navy-800 disabled:opacity-50"
              >
                {loading ? "Verifying post claims..." : "Verify Post Claims"}
              </button>
            </div>
          </form>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900"
          >
            {error}
          </div>
        )}
      </section>

      {result && provBadge && (
        <div className="space-y-4">
          <section
            aria-label="Post provenance assessment"
            className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-600">
                Post Provenance Assessment (Independent of Factuality)
              </h3>
              <div className="flex items-center gap-2">
                <span
                  className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${provBadge.classes}`}
                >
                  {provBadge.label}
                </span>
                <button
                  type="button"
                  onClick={handleExportRedactedJson}
                  className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Export Redacted Report
                </button>
              </div>
            </div>
            <p className="text-sm text-slate-700">
              {result.post_provenance.explanation}
            </p>
            {result.post_provenance.observed_differences.length > 0 && (
              <ul className="list-disc list-inside text-xs text-amber-900">
                {result.post_provenance.observed_differences.map((d, idx) => (
                  <li key={idx}>{d}</li>
                ))}
              </ul>
            )}
            <p className="text-xs text-slate-500">{result.disclaimer}</p>
          </section>

          <ResultsView result={result.content_verification} />
        </div>
      )}
    </div>
  );
}
