export type Verdict =
  | "SUPPORTED"
  | "REFUTED_MISLEADING"
  | "MIXED_CONTEXT_DEPENDENT"
  | "INSUFFICIENT_EVIDENCE"
  | "NOT_VERIFIABLE";

export type LanguageCode = "auto" | "en" | "ml" | "manglish";

export interface HealthStatus {
  status: "ok" | "degraded";
  app: string;
  version: string;
  environment: string;
  mode: "mock" | "live";
  llm_provider: string;
  save_history_default: boolean;
  max_retrieval_rounds: number;
  enable_provenance_graph: boolean;
}
