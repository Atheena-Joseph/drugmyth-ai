import { useEffect, useState } from "react";
import { fetchHealth, fetchModels } from "./api/client";
import { AboutPage } from "./pages/AboutPage";
import { AdminPage } from "./pages/AdminPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LibraryPage } from "./pages/LibraryPage";
import { PostVerifyPage } from "./pages/PostVerifyPage";
import { ProductVerifyPage } from "./pages/ProductVerifyPage";
import { VerifyPage } from "./pages/VerifyPage";
import type { HealthStatus, ModelOptionInfo } from "./types/api";

type PageTab =
  | "verify"
  | "product"
  | "post"
  | "library"
  | "dashboard"
  | "admin"
  | "about";

const TABS: { id: PageTab; label: string }[] = [
  { id: "verify", label: "Verify Claim" },
  { id: "product", label: "Check Medicine / Product" },
  { id: "post", label: "Verify Social Media Post" },
  { id: "library", label: "Knowledge Library" },
  { id: "dashboard", label: "Research Dashboard" },
  { id: "admin", label: "Admin & Account" },
  { id: "about", label: "About & Methodology" },
];

const FALLBACK_MODELS: ModelOptionInfo[] = [
  {
    provider: "mock",
    model_id: "deterministic-mock-v1",
    label: "Offline Deterministic Demo (Mock)",
    configured: true,
    is_default: true,
  },
  {
    provider: "groq",
    model_id: "openai/gpt-oss-120b",
    label: "GPT-OSS 120B (GroqCloud)",
    configured: false,
    is_default: false,
  },
];

export function App() {
  const [activeTab, setActiveTab] = useState<PageTab>("verify");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [models, setModels] = useState<ModelOptionInfo[]>(FALLBACK_MODELS);
  const [selectedModelKey, setSelectedModelKey] = useState<string>(
    "mock::deterministic-mock-v1",
  );
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [userRole, setUserRole] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setHealthError(
          err instanceof Error ? err.message : "API unavailable",
        );
      });

    fetchModels(controller.signal)
      .then((list) => {
        if (list.length > 0) {
          setModels(list);
          const def = list.find((m) => m.is_default) ?? list[0];
          setSelectedModelKey(`${def.provider}::${def.model_id}`);
        }
      })
      .catch(() => undefined);

    return () => controller.abort();
  }, []);

  const [selectedProvider, selectedModel] = selectedModelKey.split("::") as [
    "mock" | "groq" | "gemini",
    string,
  ];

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
        <div className="max-w-6xl mx-auto px-4 py-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-xl font-semibold text-navy-900 tracking-tight">
                DrugMyth AI
              </h1>
              <p className="text-sm text-slate-600">
                Evidence-based drug misinformation, product & social post
                verification (English, മലയാളം, Manglish)
              </p>
            </div>

            <div aria-live="polite" className="flex flex-wrap items-center gap-2">
              <label className="inline-flex items-center gap-1.5 text-xs text-slate-700">
                <span className="font-medium">Model:</span>
                <select
                  aria-label="Reasoning model"
                  value={selectedModelKey}
                  onChange={(e) => setSelectedModelKey(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800"
                >
                  {models.map((m) => (
                    <option
                      key={`${m.provider}::${m.model_id}`}
                      value={`${m.provider}::${m.model_id}`}
                    >
                      {m.label}
                      {!m.configured ? " (API key not set)" : ""}
                    </option>
                  ))}
                </select>
              </label>

              {healthError && (
                <span className="inline-flex items-center rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-900 border border-amber-300">
                  Service unavailable
                </span>
              )}
              {health && (
                <>
                  <span className="inline-flex items-center rounded-full bg-teal-100 px-3 py-1 text-xs font-medium text-teal-700 border border-teal-200">
                    API: {health.status.toUpperCase()}
                  </span>
                  <span className="inline-flex items-center rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700 border border-slate-200">
                    Default: {health.mode} ({health.llm_model ?? health.llm_provider})
                  </span>
                </>
              )}
            </div>
          </div>

          <nav aria-label="Main navigation" className="flex flex-wrap gap-2">
            {TABS.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  aria-current={active ? "page" : undefined}
                  className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    active
                      ? "bg-navy-900 text-white"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 py-8">
        <div className={activeTab === "verify" ? "" : "hidden"}>
          <VerifyPage
            authToken={authToken}
            selectedProvider={selectedProvider}
            selectedModel={selectedModel}
          />
        </div>
        <div className={activeTab === "product" ? "" : "hidden"}>
          <ProductVerifyPage
            onSwitchToPostTab={() => setActiveTab("post")}
            selectedProvider={selectedProvider}
            selectedModel={selectedModel}
          />
        </div>
        <div className={activeTab === "post" ? "" : "hidden"}>
          <PostVerifyPage
            authToken={authToken}
            selectedProvider={selectedProvider}
            selectedModel={selectedModel}
          />
        </div>
        {activeTab === "library" && <LibraryPage />}
        {activeTab === "dashboard" && (
          <DashboardPage authToken={authToken} userRole={userRole} />
        )}
        {activeTab === "admin" && (
          <AdminPage
            authToken={authToken}
            userRole={userRole}
            onAuthChange={(tok, role) => {
              setAuthToken(tok);
              setUserRole(role);
            }}
          />
        )}
        {activeTab === "about" && <AboutPage />}
      </main>
    </div>
  );
}

export default App;
