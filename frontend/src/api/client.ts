import type {
  AuditLogEntry,
  EvaluationRun,
  HealthStatus,
  HistoryItem,
  LanguageCode,
  ModelOptionInfo,
  PostExtractResponse,
  PostVerifyResponse,
  ProductExtractResponse,
  ProductVerificationResponse,
  SourceSummary,
  VerificationResult,
} from "../types/api";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  code: string;
  retryable: boolean;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    retryable = false,
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryable = retryable;
  }
}

async function parseError(resp: Response): Promise<ApiError> {
  try {
    const body = (await resp.json()) as {
      code?: string;
      message?: string;
      retryable?: boolean;
      detail?: { code?: string; message?: string } | string;
    };
    const detailObj = typeof body.detail === "object" ? body.detail : null;
    const msg =
      body.message ??
      detailObj?.message ??
      (typeof body.detail === "string" ? body.detail : null) ??
      `Request failed with status ${resp.status}`;
    const code = body.code ?? detailObj?.code ?? `HTTP_${resp.status}`;
    return new ApiError(msg, resp.status, code, Boolean(body.retryable));
  } catch {
    return new ApiError(
      `Request failed with status ${resp.status}`,
      resp.status,
      `HTTP_${resp.status}`,
      resp.status === 503 || resp.status === 429,
    );
  }
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthStatus> {
  const resp = await fetch(`${API_BASE_URL}/api/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as HealthStatus;
}

export async function fetchModels(signal?: AbortSignal): Promise<ModelOptionInfo[]> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/models`, {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!resp.ok) return [];
  return (await resp.json()) as ModelOptionInfo[];
}

export async function submitVerification(
  payload: {
    text: string;
    language: LanguageCode;
    save_history: boolean;
    llm_provider?: "mock" | "groq" | "gemini";
    llm_model?: string;
  },
  token?: string | null,
  signal?: AbortSignal,
): Promise<VerificationResult> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(`${API_BASE_URL}/api/v1/verify`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as VerificationResult;
}

export async function analyzeProductImage(
  formData: FormData,
  signal?: AbortSignal,
): Promise<ProductVerificationResponse> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/products/analyze`, {
    method: "POST",
    body: formData,
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as ProductVerificationResponse;
}

export async function extractProductImages(
  formData: FormData,
  signal?: AbortSignal,
): Promise<ProductExtractResponse> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/products/extract`, {
    method: "POST",
    body: formData,
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as ProductExtractResponse;
}

export async function verifyConfirmedProduct(
  analysisId: string,
  accessToken: string,
  payload: Record<string, string | null>,
  signal?: AbortSignal,
): Promise<ProductVerificationResponse> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/products/${analysisId}/verify`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      "X-Access-Token": accessToken,
    },
    body: JSON.stringify(payload),
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as ProductVerificationResponse;
}

export async function deleteProductAnalysis(
  analysisId: string,
  accessToken: string,
): Promise<void> {
  await fetch(`${API_BASE_URL}/api/v1/products/${analysisId}`, {
    method: "DELETE",
    headers: { "X-Access-Token": accessToken },
  });
}

export async function extractPostScreenshot(
  formData: FormData,
  signal?: AbortSignal,
): Promise<PostExtractResponse> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/posts/extract`, {
    method: "POST",
    body: formData,
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as PostExtractResponse;
}

export async function verifyPostScreenshot(
  analysisId: string,
  accessToken: string,
  payload: {
    confirmed_text: string;
    user_context?: string;
    language: LanguageCode;
    public_post_url?: string;
    check_provenance: boolean;
    save_history: boolean;
    llm_provider?: "mock" | "groq" | "gemini";
    llm_model?: string;
  },
  authToken?: string | null,
  signal?: AbortSignal,
): Promise<PostVerifyResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
    "X-Access-Token": accessToken,
  };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;
  const resp = await fetch(`${API_BASE_URL}/api/v1/posts/${analysisId}/verify`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as PostVerifyResponse;
}

export async function deletePostAnalysis(
  analysisId: string,
  accessToken: string,
): Promise<void> {
  await fetch(`${API_BASE_URL}/api/v1/posts/${analysisId}`, {
    method: "DELETE",
    headers: { "X-Access-Token": accessToken },
  });
}

export async function deleteVerificationRun(
  runId: string,
  options: { accessToken?: string | null; authToken?: string | null },
): Promise<void> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.accessToken) headers["X-Access-Token"] = options.accessToken;
  if (options.authToken) headers.Authorization = `Bearer ${options.authToken}`;
  const resp = await fetch(`${API_BASE_URL}/api/v1/verifications/${runId}`, {
    method: "DELETE",
    headers,
  });
  if (!resp.ok) throw await parseError(resp);
}

export async function fetchHistory(authToken: string): Promise<HistoryItem[]> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/history`, {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${authToken}`,
    },
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as HistoryItem[];
}

export async function fetchSources(filters?: {
  language?: string;
  q?: string;
}): Promise<SourceSummary[]> {
  const params = new URLSearchParams();
  if (filters?.language && filters.language !== "all") {
    params.set("language", filters.language);
  }
  if (filters?.q?.trim()) {
    params.set("q", filters.q.trim());
  }
  const qs = params.toString();
  const resp = await fetch(
    `${API_BASE_URL}/api/v1/sources${qs ? `?${qs}` : ""}`,
    { headers: { Accept: "application/json" } },
  );
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as SourceSummary[];
}

export async function fetchEvaluations(): Promise<EvaluationRun[]> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/evaluations`, {
    headers: { Accept: "application/json" },
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as EvaluationRun[];
}

export async function loginAccount(
  username: string,
  password: string,
): Promise<{ access_token: string; role: string }> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as { access_token: string; role: string };
}

export async function adminFetchSources(
  authToken: string,
): Promise<SourceSummary[]> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/admin/sources`, {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${authToken}`,
    },
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as SourceSummary[];
}

export async function adminRegisterSource(
  authToken: string,
  payload: {
    id: string;
    canonical_url: string;
    title: string;
    organization: string;
    language: string;
    jurisdiction: string;
  },
): Promise<SourceSummary> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/admin/sources`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      Authorization: `Bearer ${authToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as SourceSummary;
}

export async function adminPatchSource(
  authToken: string,
  sourceId: string,
  patch: { approval_status?: string; enabled?: boolean },
): Promise<SourceSummary> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/admin/sources/${sourceId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      Authorization: `Bearer ${authToken}`,
    },
    body: JSON.stringify(patch),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as SourceSummary;
}

export async function adminIngestSource(
  authToken: string,
  sourceId: string,
  file?: File | null,
): Promise<{ status: string; chunk_count: number; version: number }> {
  const form = new FormData();
  if (file) form.append("file", file);
  const resp = await fetch(
    `${API_BASE_URL}/api/v1/admin/sources/${sourceId}/ingest`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${authToken}`,
      },
      body: file ? form : undefined,
    },
  );
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as {
    status: string;
    chunk_count: number;
    version: number;
  };
}

export async function adminFetchAuditLogs(
  authToken: string,
): Promise<AuditLogEntry[]> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/admin/audit-logs`, {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${authToken}`,
    },
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as AuditLogEntry[];
}

export async function adminRunEvaluations(
  authToken: string,
): Promise<EvaluationRun[]> {
  const resp = await fetch(`${API_BASE_URL}/api/v1/admin/evaluations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      Authorization: `Bearer ${authToken}`,
    },
    body: JSON.stringify({ split_id: "test", seed: 42 }),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as EvaluationRun[];
}
