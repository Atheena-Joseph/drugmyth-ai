import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";

const HEALTH_PAYLOAD = {
  status: "ok",
  app: "DrugMyth AI",
  version: "0.2.0",
  environment: "development",
  mode: "mock",
  llm_provider: "mock",
  save_history_default: false,
  max_retrieval_rounds: 3,
  enable_provenance_graph: true,
};

const CLAIM_RESULT_PAYLOAD = {
  id: "run_test123",
  status: "completed",
  language: "en",
  detected_language: "en",
  is_code_mixed: false,
  language_alternatives: ["en"],
  overall_verdict: "REFUTED_MISLEADING",
  claims: [
    {
      claim_id: "c1",
      text: "Cannabis is harmless for teens.",
      verdict: "REFUTED_MISLEADING",
      explanation:
        "Retrieved public-health evidence contradicts this claim. NIDA: Regular cannabis use during adolescence impairs attention and memory.",
      evidence_ids: ["chk_1"],
      supporting_evidence_ids: [],
      contradictory_evidence_ids: ["chk_1"],
      contextual_evidence_ids: [],
      limitations: ["Offline mock mode"],
      confidence: null,
      clarification_question: null,
    },
  ],
  evidence: [
    {
      chunk_id: "chk_1",
      document_id: "doc_1",
      source_id: "src_1",
      title: "NIDA Fixture",
      organization: "NIDA",
      url: "https://nida.nih.gov/research-topics/cannabis",
      language: "en",
      page_or_section: "Section 1",
      date: "2024-06-01",
      excerpt: "Cannabis use during adolescence is not harmless.",
      source_group_id: "grp_nida",
      relevance_score: 0.03,
      relation: "REFUTING",
      translation_note: null,
    },
  ],
  trace: [
    {
      step: "claim_extraction",
      status: "completed",
      reason_code: "claims_1",
      duration_ms: 2,
    },
  ],
  retrieval_rounds: 1,
  corpus_version: "corpus-test",
  mode: "mock",
  safety_notice: null,
  save_history: false,
  access_token: "tok_123",
  graph_edges: [],
  disclaimer: "Research tool.",
};

describe("DrugMyth AI Frontend", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders medical disclaimer, navigation, and health status", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_PAYLOAD), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(<App />);

    expect(
      screen.getByText(/Research and educational tool; not medical advice/i),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/API: OK/i)).toBeInTheDocument();
      expect(screen.getByText(/Mode: mock/i)).toBeInTheDocument();
    });
  });

  it("submits claim, separates supporting/contradictory evidence, and Clear resets everything and focuses input", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 }),
    );
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(CLAIM_RESULT_PAYLOAD), { status: 200 }),
    );

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/API: OK/i)).toBeInTheDocument();
    });
    const input = screen.getByLabelText(/Claim or post text/i) as HTMLTextAreaElement;
    fireEvent.change(input, {
      target: { value: "Cannabis is harmless for teens." },
    });
    const buttons = screen.getAllByRole("button", { name: /Verify Claim/i });
    fireEvent.click(buttons[buttons.length - 1]);

    await waitFor(() => {
      expect(screen.getByText(/NIDA Fixture/i)).toBeInTheDocument();
      expect(
        screen.getByText(/Contradictory \/ Refuting Evidence \(1\)/i),
      ).toBeInTheDocument();
    });

    // Click Clear button: clears input, clears result cards, returns focus to textarea
    fireEvent.click(screen.getByRole("button", { name: /^Clear$/i }));
    expect(input.value).toBe("");
    expect(screen.queryByText(/NIDA Fixture/i)).not.toBeInTheDocument();
    expect(document.activeElement).toBe(input);
  });

  it("screens medicine product and Clear Image resets product without affecting Claim Verification", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 }),
    );
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(CLAIM_RESULT_PAYLOAD), { status: 200 }),
    );
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: "prod_1",
          verdict: "REGULATORY_ALERT_MATCH",
          summary: "Matched CDSCO alert CDSCO-NSQ-2025-041.",
          extracted: {
            product_name: "Paracetamol Tablets IP 500mg",
            manufacturer: "Apex Remedies Pvt Ltd",
            batch_number: "APX2409B",
            manufacturing_date: "01/2025",
            expiry_date: "12/2027",
            barcode_or_qr: null,
            barcode_format: null,
            raw_ocr_text: "Paracetamol Tablets IP 500mg\nBatch No: APX2409B",
            image_width: 900,
            image_height: 360,
            sharpness_score: 120.5,
          },
          discrepancies: [],
          matched_alerts: [
            {
              alert_id: "CDSCO-NSQ-2025-041",
              source_agency: "CDSCO",
              match_strength: "exact_batch_and_product",
              product_name: "Paracetamol Tablets IP 500mg",
              manufacturer: "Apex Remedies Pvt Ltd",
              batch_number: "APX2409B",
              reason: "Dissolution failure",
              issued_date: "2025-11-18",
              url: "https://cdscoonline.gov.in/CDSCO/viewPublicNSQDrug",
              is_live_api: false,
            },
          ],
          sources_checked: [
            {
              agency: "CDSCO",
              name: "CDSCO",
              url: "https://cdscoonline.gov.in/CDSCO/viewPublicNSQDrug",
              status: "curated_registry_checked",
            },
          ],
          limitations: [],
          non_authenticity_notice:
            "An image cannot conclusively establish whether a medicine is genuine.",
          trace: [],
          mode: "mock",
        }),
        { status: 200 },
      ),
    );

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/API: OK/i)).toBeInTheDocument();
    });

    // Submit claim first
    const input = screen.getByLabelText(/Claim or post text/i);
    fireEvent.change(input, {
      target: { value: "Cannabis is harmless for teens." },
    });
    const verifyBtns = screen.getAllByRole("button", { name: /Verify Claim/i });
    fireEvent.click(verifyBtns[verifyBtns.length - 1]);
    await waitFor(() => {
      expect(screen.getByText(/NIDA Fixture/i)).toBeInTheDocument();
    });

    // Switch to Check Medicine / Product tab
    fireEvent.click(
      screen.getByRole("button", { name: /Check Medicine \/ Product/i }),
    );
    const batchInput = screen.getByPlaceholderText(/e.g. APX2409B/i);
    fireEvent.change(batchInput, { target: { value: "APX2409B" } });
    fireEvent.click(
      screen.getByRole("button", { name: /Screen Medicine Product/i }),
    );

    await waitFor(() => {
      expect(screen.getByText(/Regulatory Alert Match/i)).toBeInTheDocument();
    });

    // Click Clear Image -> clears product results, preserves Claim Verification state!
    fireEvent.click(screen.getByRole("button", { name: /Clear Image/i }));
    expect(
      screen.queryByText(/Regulatory Alert Match/i),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getAllByRole("button", { name: /Verify Claim/i })[0],
    );
    expect(screen.getByText(/NIDA Fixture/i)).toBeInTheDocument();
  });

  it("shows honest empty state on Research Dashboard when zero runs exist", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 }),
    );
    fetchMock.mockResolvedValueOnce(new Response("[]", { status: 200 }));

    render(<App />);
    fireEvent.click(
      screen.getByRole("button", { name: /Research Dashboard/i }),
    );

    await waitFor(() => {
      expect(
        screen.getByText(/No recorded evaluation runs yet/i),
      ).toBeInTheDocument();
    });
  });
});
