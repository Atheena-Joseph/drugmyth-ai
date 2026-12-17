import { ChangeEvent, FormEvent, useRef, useState } from "react";
import { analyzeProductImage } from "../api/client";
import type {
  ProductVerdict,
  ProductVerificationResponse,
} from "../types/api";

const PRODUCT_VERDICT_BADGE: Record<
  ProductVerdict,
  { label: string; classes: string; symbol: string }
> = {
  REGULATORY_ALERT_MATCH: {
    label: "Regulatory Alert Match",
    classes: "bg-rose-50 text-rose-900 border-rose-300",
    symbol: "!",
  },
  POSSIBLE_MATCH: {
    label: "Possible Match (Confirm Required)",
    classes: "bg-amber-50 text-amber-950 border-amber-300",
    symbol: "~",
  },
  PACKAGING_DISCREPANCY: {
    label: "Packaging Discrepancy",
    classes: "bg-amber-50 text-amber-950 border-amber-300",
    symbol: "!",
  },
  NO_MATCHING_ALERT: {
    label: "No Matching Alert Found",
    classes: "bg-emerald-50 text-emerald-900 border-emerald-300",
    symbol: "✓",
  },
  INSUFFICIENT_INFORMATION: {
    label: "Insufficient Information",
    classes: "bg-slate-100 text-slate-800 border-slate-300",
    symbol: "?",
  },
};

export function ProductVerifyPage() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [productName, setProductName] = useState("");
  const [manufacturer, setManufacturer] = useState("");
  const [batchNumber, setBatchNumber] = useState("");
  const [mfgDate, setMfgDate] = useState("");
  const [expDate, setExpDate] = useState("");
  const [barcode, setBarcode] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ProductVerificationResponse | null>(null);
  const [showOcr, setShowOcr] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(file ? URL.createObjectURL(file) : null);
    setError(null);
  };

  const handleAnalyze = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedFile && !productName.trim() && !batchNumber.trim()) {
      setError(
        "Upload a medicine product image (JPG, PNG, WebP) or enter packaging identifiers.",
      );
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);

    try {
      const form = new FormData();
      if (selectedFile) form.append("file", selectedFile);
      if (productName.trim()) form.append("product_name", productName.trim());
      if (manufacturer.trim()) form.append("manufacturer", manufacturer.trim());
      if (batchNumber.trim()) form.append("batch_number", batchNumber.trim());
      if (mfgDate.trim()) form.append("manufacturing_date", mfgDate.trim());
      if (expDate.trim()) form.append("expiry_date", expDate.trim());
      if (barcode.trim()) form.append("barcode_or_qr", barcode.trim());

      const res = await analyzeProductImage(form, controller.signal);
      if (!controller.signal.aborted) {
        setResult(res);
        setProductName(res.extracted.product_name ?? "");
        setManufacturer(res.extracted.manufacturer ?? "");
        setBatchNumber(res.extracted.batch_number ?? "");
        setMfgDate(res.extracted.manufacturing_date ?? "");
        setExpDate(res.extracted.expiry_date ?? "");
        setBarcode(res.extracted.barcode_or_qr ?? "");
      }
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError(err instanceof Error ? err.message : "Product screening failed.");
    } finally {
      if (abortRef.current === controller) {
        setLoading(false);
      }
    }
  };

  const handleClearImage = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
    setProductName("");
    setManufacturer("");
    setBatchNumber("");
    setMfgDate("");
    setExpDate("");
    setBarcode("");
    setResult(null);
    setError(null);
    setLoading(false);
    setShowOcr(false);
    fileInputRef.current?.focus();
  };

  const badge = result ? PRODUCT_VERDICT_BADGE[result.verdict] : null;

  return (
    <div className="space-y-6">
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5">
        <div className="space-y-1">
          <h2 className="text-xl font-semibold text-navy-900">
            Check Medicine / Product Packaging
          </h2>
          <p className="text-sm text-slate-600">
            Upload a medicine label image (JPG, JPEG, PNG, or WebP) to run
            computer-vision quality inspection, Tesseract OCR, barcode/QR
            decoding, and regulatory alert screening across CDSCO, WHO, and
            openFDA records.
          </p>
        </div>

        <div
          role="note"
          className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950"
        >
          <strong>Screening Limitation:</strong> An image cannot conclusively
          establish whether a medicine is genuine. Some falsified medicines
          appear identical to genuine products and require laboratory testing.
        </div>

        <form onSubmit={handleAnalyze} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
            <div className="space-y-2">
              <label
                htmlFor="product-image-input"
                className="block text-sm font-medium text-slate-800"
              >
                Upload product image
              </label>
              <input
                ref={fileInputRef}
                id="product-image-input"
                type="file"
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                onChange={handleFileChange}
                className="block w-full text-xs text-slate-700 file:mr-3 file:rounded-lg file:border file:border-slate-300 file:bg-slate-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-navy-900 hover:file:bg-slate-100"
              />
              {previewUrl && (
                <div className="rounded-lg border border-slate-200 p-2 bg-slate-50">
                  <img
                    src={previewUrl}
                    alt="Uploaded medicine packaging preview"
                    className="max-h-48 w-auto mx-auto object-contain rounded"
                  />
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="sm:col-span-2">
                <label className="block font-medium text-slate-700 mb-1">
                  Product name (auto-extracted or confirm)
                </label>
                <input
                  value={productName}
                  onChange={(e) => setProductName(e.target.value)}
                  placeholder="e.g. Paracetamol Tablets IP 500mg"
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">
                  Batch number
                </label>
                <input
                  value={batchNumber}
                  onChange={(e) => setBatchNumber(e.target.value)}
                  placeholder="e.g. APX2409B"
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">
                  Manufacturer
                </label>
                <input
                  value={manufacturer}
                  onChange={(e) => setManufacturer(e.target.value)}
                  placeholder="e.g. Apex Remedies"
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">
                  Mfg date
                </label>
                <input
                  value={mfgDate}
                  onChange={(e) => setMfgDate(e.target.value)}
                  placeholder="MM/YYYY"
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">
                  Expiry date
                </label>
                <input
                  value={expDate}
                  onChange={(e) => setExpDate(e.target.value)}
                  placeholder="MM/YYYY"
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block font-medium text-slate-700 mb-1">
                  Barcode / QR code
                </label>
                <input
                  value={barcode}
                  onChange={(e) => setBarcode(e.target.value)}
                  placeholder="Auto-decoded if readable"
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
          </div>

          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={handleClearImage}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Clear Image
            </button>
            <button
              type="submit"
              disabled={loading}
              className="rounded-lg bg-navy-900 px-5 py-2 text-sm font-semibold text-white hover:bg-navy-800 disabled:opacity-50"
            >
              {loading ? "Analyzing packaging..." : "Screen Medicine Product"}
            </button>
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
      </section>

      {result && badge && (
        <section
          aria-label="Product screening results"
          className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${badge.classes}`}
              >
                <span aria-hidden="true" className="font-bold">
                  {badge.symbol}
                </span>
                <span>{badge.label}</span>
              </span>
              {result.extracted.image_width > 0 && (
                <span className="rounded-full bg-slate-100 border border-slate-200 px-2.5 py-0.5 text-xs text-slate-700">
                  {result.extracted.image_width}×{result.extracted.image_height}px
                  · Sharpness {result.extracted.sharpness_score}
                </span>
              )}
            </div>
            <span className="text-xs text-slate-500">
              Screening ID: <code>{result.id}</code>
            </span>
          </div>

          <p className="text-sm text-slate-800 leading-relaxed">
            {result.summary}
          </p>

          {result.discrepancies.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Packaging Discrepancies & Quality Flags
              </h3>
              {result.discrepancies.map((d, idx) => (
                <div
                  key={idx}
                  className={`rounded-lg border p-3 text-xs ${
                    d.severity === "critical"
                      ? "bg-rose-50 border-rose-300 text-rose-900"
                      : "bg-amber-50 border-amber-300 text-amber-950"
                  }`}
                >
                  <strong>{d.code}:</strong> {d.description}
                </div>
              ))}
            </div>
          )}

          {result.matched_alerts.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Matched Regulatory Alerts ({result.matched_alerts.length})
              </h3>
              {result.matched_alerts.map((m) => (
                <div
                  key={m.alert_id}
                  className="rounded-lg border border-rose-200 bg-rose-50/60 p-3 text-xs space-y-1"
                >
                  <div className="flex flex-wrap justify-between gap-2 font-semibold text-navy-900">
                    <span>
                      [{m.source_agency}] {m.alert_id} — {m.product_name}
                    </span>
                    <span>Batch: {m.batch_number}</span>
                  </div>
                  <p className="text-slate-700">{m.reason}</p>
                  <div className="flex flex-wrap gap-3 text-slate-500">
                    <span>Manufacturer: {m.manufacturer}</span>
                    <span>Issued: {m.issued_date}</span>
                    <a
                      href={m.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-teal-700 underline"
                    >
                      Official Source
                    </a>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Regulatory Databases Checked
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
              {result.sources_checked.map((s) => (
                <div
                  key={s.agency}
                  className="rounded border border-slate-200 bg-slate-50 p-2.5 space-y-1"
                >
                  <p className="font-semibold text-navy-900">{s.agency}</p>
                  <p className="text-slate-600">{s.status}</p>
                  <a
                    href={s.url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-teal-700 underline"
                  >
                    Reference portal
                  </a>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
            <strong>Important Notice:</strong> {result.non_authenticity_notice}
          </div>

          {result.extracted.raw_ocr_text && (
            <div>
              <button
                type="button"
                onClick={() => setShowOcr((v) => !v)}
                className="text-xs font-medium text-teal-700 underline"
              >
                {showOcr ? "Hide" : "Show"} Raw Extracted OCR Text
              </button>
              {showOcr && (
                <pre className="mt-2 rounded bg-slate-100 p-3 text-xs text-slate-800 whitespace-pre-wrap">
                  {result.extracted.raw_ocr_text}
                </pre>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
