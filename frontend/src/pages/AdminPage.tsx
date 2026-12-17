import { FormEvent, useEffect, useState } from "react";
import {
  adminFetchAuditLogs,
  adminFetchSources,
  adminIngestSource,
  adminPatchSource,
  adminRegisterSource,
  fetchHistory,
  loginAccount,
} from "../api/client";
import type { AuditLogEntry, HistoryItem, SourceSummary } from "../types/api";

interface AdminPageProps {
  authToken: string | null;
  userRole: string | null;
  onAuthChange: (token: string | null, role: string | null) => void;
}

export function AdminPage({
  authToken,
  userRole,
  onAuthChange,
}: AdminPageProps) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [sources, setSources] = useState<SourceSummary[]>([]);
  const [audits, setAudits] = useState<AuditLogEntry[]>([]);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [newId, setNewId] = useState("");
  const [newUrl, setNewUrl] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newOrg, setNewOrg] = useState("");

  const refreshData = async (tok: string, role: string | null) => {
    try {
      const h = await fetchHistory(tok);
      setHistory(h);
      if (role === "admin") {
        const [srcs, logs] = await Promise.all([
          adminFetchSources(tok),
          adminFetchAuditLogs(tok),
        ]);
        setSources(srcs);
        setAudits(logs);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load account data");
    }
  };

  useEffect(() => {
    if (authToken) {
      refreshData(authToken, userRole);
    }
  }, [authToken, userRole]);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await loginAccount(username, password);
      onAuthChange(res.access_token, res.role);
      setPassword("");
      setStatusMsg(`Signed in with role: ${res.role}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  };

  const handleRegister = async (e: FormEvent) => {
    e.preventDefault();
    if (!authToken) return;
    setError(null);
    try {
      await adminRegisterSource(authToken, {
        id: newId,
        canonical_url: newUrl,
        title: newTitle,
        organization: newOrg,
        language: "en",
        jurisdiction: "global",
      });
      setNewId("");
      setNewUrl("");
      setNewTitle("");
      setNewOrg("");
      setStatusMsg("Candidate source registered as pending.");
      await refreshData(authToken, userRole);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Source registration failed");
    }
  };

  if (!authToken) {
    return (
      <section className="max-w-md mx-auto bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
        <h2 className="text-xl font-semibold text-navy-900">
          Account & Admin Sign-In
        </h2>
        <p className="text-xs text-slate-600">
          Sign in to manage knowledge sources, run evaluations, or enable opt-in
          verification history.
        </p>
        <form onSubmit={handleLogin} className="space-y-3">
          <div>
            <label htmlFor="login-user" className="block text-xs font-medium text-slate-700">
              Username
            </label>
            <input
              id="login-user"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="login-pass" className="block text-xs font-medium text-slate-700">
              Password
            </label>
            <input
              id="login-pass"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          {error && <p className="text-xs text-rose-700">{error}</p>}
          <button
            type="submit"
            className="w-full rounded-lg bg-navy-900 py-2 text-sm font-semibold text-white hover:bg-navy-800"
          >
            Sign In
          </button>
        </form>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-navy-900">
            Account & Knowledge Governance ({userRole})
          </h2>
          {statusMsg && <p className="text-xs text-teal-700 mt-1">{statusMsg}</p>}
          {error && <p className="text-xs text-rose-700 mt-1">{error}</p>}
        </div>
        <button
          type="button"
          onClick={() => onAuthChange(null, null)}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          Sign Out
        </button>
      </section>

      <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-3">
        <h3 className="text-sm font-semibold text-navy-900">
          Your Opt-In Verification History ({history.length})
        </h3>
        {history.length === 0 ? (
          <p className="text-xs text-slate-500">No saved history items.</p>
        ) : (
          <ul className="space-y-2 text-xs">
            {history.map((h) => (
              <li key={h.id} className="rounded border border-slate-200 p-2 flex justify-between">
                <span>
                  <strong>{h.overall_verdict}</strong>: {h.preview}
                </span>
                <span className="text-slate-500">{h.created_at}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {userRole === "admin" && (
        <>
          <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
            <h3 className="text-sm font-semibold text-navy-900">
              Register New Candidate Source
            </h3>
            <form onSubmit={handleRegister} className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
              <input
                placeholder="ID (e.g. src_who_new)"
                value={newId}
                onChange={(e) => setNewId(e.target.value)}
                required
                className="rounded-lg border border-slate-300 px-3 py-2"
              />
              <input
                placeholder="Canonical HTTPS URL"
                value={newUrl}
                onChange={(e) => setNewUrl(e.target.value)}
                required
                className="rounded-lg border border-slate-300 px-3 py-2"
              />
              <input
                placeholder="Title"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                required
                className="rounded-lg border border-slate-300 px-3 py-2"
              />
              <input
                placeholder="Organization"
                value={newOrg}
                onChange={(e) => setNewOrg(e.target.value)}
                required
                className="rounded-lg border border-slate-300 px-3 py-2"
              />
              <button
                type="submit"
                className="sm:col-span-2 rounded-lg bg-navy-900 py-2 text-xs font-semibold text-white"
              >
                Register Source
              </button>
            </form>
          </section>

          <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-3">
            <h3 className="text-sm font-semibold text-navy-900">
              Knowledge Base Sources ({sources.length})
            </h3>
            <div className="space-y-2">
              {sources.map((src) => (
                <div
                  key={src.id}
                  className="rounded-lg border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                >
                  <div>
                    <p className="font-semibold text-navy-900">{src.title}</p>
                    <p className="text-slate-600">
                      {src.id} · {src.approval_status} · enabled={String(src.enabled)} ·
                      chunks={src.chunk_count}
                    </p>
                    {src.last_error && (
                      <p className="text-rose-700">Error: {src.last_error}</p>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        await adminPatchSource(authToken, src.id, {
                          approval_status:
                            src.approval_status === "approved" ? "disabled" : "approved",
                          enabled: src.approval_status !== "approved",
                        });
                        await refreshData(authToken, userRole);
                      }}
                      className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50"
                    >
                      {src.approval_status === "approved" ? "Disable" : "Approve"}
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        const out = await adminIngestSource(authToken, src.id);
                        setStatusMsg(
                          `Ingested ${src.id}: ${out.status} (${out.chunk_count} chunks)`,
                        );
                        await refreshData(authToken, userRole);
                      }}
                      className="rounded border border-teal-300 text-teal-800 px-2.5 py-1 hover:bg-teal-50"
                    >
                      Re-ingest
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-2">
            <h3 className="text-sm font-semibold text-navy-900">
              Recent Audit Log ({audits.length})
            </h3>
            <ul className="space-y-1 text-xs text-slate-600">
              {audits.map((a) => (
                <li key={a.id}>
                  <code>{a.action}</code> on <code>{a.target_id}</code> ({a.created_at})
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
