export type Verdict =
  | "SUPPORTED"
  | "REFUTED_MISLEADING"
  | "MIXED_CONTEXT_DEPENDENT"
  | "INSUFFICIENT_EVIDENCE"
  | "NOT_VERIFIABLE";

export type LanguageCode = "auto" | "en" | "ml" | "manglish";

export type EvidenceRelation =
  | "SUPPORTING"
  | "REFUTING"
  | "CONTEXT_ONLY"
  | "INSUFFICIENT";

export interface HealthStatus {
  status: "ok" | "degraded";
  app: string;
  version: string;
  environment: string;
  mode: "mock" | "live";
  llm_provider: string;
  llm_model?: string;
  save_history_default: boolean;
  max_retrieval_rounds: number;
  enable_provenance_graph: boolean;
}

export interface ModelOptionInfo {
  provider: "mock" | "groq" | "gemini";
  model_id: string;
  label: string;
  configured: boolean;
  is_default: boolean;
}

export interface TokenUsageStats {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  llm_calls: number;
}

export interface EvidenceItem {
  chunk_id: string;
  document_id: string;
  source_id: string;
  title: string;
  organization: string;
  url: string;
  language: string;
  page_or_section: string;
  date: string | null;
  excerpt: string;
  source_group_id: string;
  relevance_score: number;
  relation: EvidenceRelation;
  translation_note: string | null;
}

export interface ClaimResult {
  claim_id: string;
  text: string;
  verdict: Verdict;
  explanation: string;
  evidence_ids: string[];
  supporting_evidence_ids: string[];
  contradictory_evidence_ids: string[];
  contextual_evidence_ids: string[];
  limitations: string[];
  confidence: number | null;
  clarification_question: string | null;
}

export interface TraceStep {
  step: string;
  status: string;
  reason_code: string;
  duration_ms: number;
}

export interface GraphEdgeSummary {
  source_node_id: string;
  target_node_id: string;
  edge_type: string;
  extraction_method: string;
  verification_status: "verified" | "tentative";
  source_span: string;
}

export interface VerificationResult {
  id: string;
  status: "completed" | "queued" | "processing" | "failed";
  language: string;
  detected_language: string;
  is_code_mixed: boolean;
  language_alternatives: string[];
  overall_verdict: Verdict;
  claims: ClaimResult[];
  evidence: EvidenceItem[];
  trace: TraceStep[];
  retrieval_rounds: number;
  corpus_version: string;
  mode: "mock" | "live";
  llm_provider?: string;
  llm_model?: string;
  token_usage?: TokenUsageStats;
  safety_notice: string | null;
  save_history: boolean;
  access_token: string | null;
  graph_edges: GraphEdgeSummary[];
  disclaimer: string;
}

export interface SourceSummary {
  id: string;
  canonical_url: string;
  title: string;
  organization: string;
  language: string;
  jurisdiction: string;
  topic: string;
  source_group_id: string;
  issued_at: string | null;
  reviewed_at: string | null;
  license: string;
  approval_status: string;
  enabled: boolean;
  current_version: number | null;
  chunk_count: number;
  ingest_status: string;
  last_error: string | null;
}

export interface EvaluationRun {
  id: string;
  system_name: string;
  dataset_version: string;
  split_id: string;
  corpus_hash: string;
  seed: number;
  model_id: string;
  metrics: {
    sample_size: number;
    accuracy: number;
    macro_f1: number;
    retrieval_recall_at_k: number;
    mrr: number;
    citation_validity: number;
    appropriate_abstention_rate: number;
    false_abstention_rate: number;
    unsupported_answer_rate: number;
    avg_retrieval_rounds: number;
    latency_p50_ms: number;
    latency_p95_ms: number;
    per_language?: Record<string, { count: number; accuracy: number; macro_f1: number }>;
    failure_categories?: Record<string, number>;
  };
  parameters: Record<string, unknown>;
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  actor_id: string;
  action: string;
  target_type: string;
  target_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface HistoryItem {
  id: string;
  language: string;
  overall_verdict: Verdict;
  corpus_version: string;
  mode: "mock" | "live";
  created_at: string;
  preview: string;
}

export type ProductVerdict =
  | "REGULATORY_ALERT_MATCH"
  | "POSSIBLE_MATCH"
  | "PACKAGING_DISCREPANCY"
  | "NO_MATCHING_ALERT"
  | "INSUFFICIENT_INFORMATION"
  | "SOURCE_UNAVAILABLE";

export interface ExtractedPackagingInfo {
  product_name: string | null;
  manufacturer: string | null;
  batch_number: string | null;
  manufacturing_date: string | null;
  expiry_date: string | null;
  strength_or_form: string | null;
  country_market: string | null;
  barcode_or_qr: string | null;
  barcode_format: string | null;
  raw_ocr_text: string;
  image_width: number;
  image_height: number;
  sharpness_score: number;
  ocr_confidence_note?: string;
  looks_like_social_screenshot?: boolean;
  corrected_fields?: string[];
}

export interface ProductExtractResponse {
  analysis_id: string;
  access_token: string;
  extracted: ExtractedPackagingInfo;
  secondary_extracted: ExtractedPackagingInfo | null;
  discrepancies: PackagingDiscrepancy[];
  looks_like_social_screenshot: boolean;
  trace: TraceStep[];
}

export type ProvenanceStatus =
  | "MATCH_TO_ACCESSIBLE_SOURCE"
  | "DIFFERENCES_OBSERVED"
  | "NOT_VERIFIED"
  | "SOURCE_UNAVAILABLE";

export interface PostRegion {
  region_id: string;
  region_type: "caption" | "overlay_text" | "chart_label" | "quoted_text" | "ui_chrome";
  text: string;
  ocr_confidence: number | null;
  bbox: number[];
}

export interface PostExtractResponse {
  analysis_id: string;
  access_token: string;
  redacted_text: string;
  regions: PostRegion[];
  detected_language: string;
  is_code_mixed: boolean;
  extraction_quality: "good" | "low_resolution_or_blurry" | "unreadable";
  pii_redacted_count: number;
  contains_chart_or_infographic: boolean;
  image_width: number;
  image_height: number;
  sharpness_score: number;
  trace: TraceStep[];
}

export interface PostProvenanceResult {
  status: ProvenanceStatus;
  explanation: string;
  source_url: string | null;
  retrieved_at: string | null;
  observed_differences: string[];
}

export interface PostVerifyResponse {
  id: string;
  content_verification: VerificationResult;
  claim_region_map: Record<string, string>;
  post_provenance: PostProvenanceResult;
  extraction_quality: string;
  redacted_preview_text: string;
  disclaimer: string;
}

export interface PackagingDiscrepancy {
  code: string;
  severity: "warning" | "critical";
  description: string;
}

export interface RegulatoryAlertMatch {
  alert_id: string;
  source_agency: "CDSCO" | "WHO" | "openFDA";
  alert_category?: string;
  jurisdiction?: string;
  match_strength: "exact_batch_and_product" | "partial_identifier";
  product_name: string;
  manufacturer: string;
  batch_number: string;
  reason: string;
  issued_date: string;
  url: string;
  is_live_api: boolean;
}

export interface RegulatorySourceChecked {
  agency: string;
  name: string;
  url: string;
  status: string;
}

export interface ProductVerificationResponse {
  id: string;
  verdict: ProductVerdict;
  summary: string;
  extracted: ExtractedPackagingInfo;
  discrepancies: PackagingDiscrepancy[];
  matched_alerts: RegulatoryAlertMatch[];
  sources_checked: RegulatorySourceChecked[];
  limitations: string[];
  non_authenticity_notice: string;
  trace: TraceStep[];
  mode: "mock" | "live";
  llm_provider?: string;
  llm_model?: string;
  token_usage?: TokenUsageStats;
  access_token?: string | null;
}
