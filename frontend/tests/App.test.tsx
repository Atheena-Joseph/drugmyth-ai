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

  it("submits a verification request and renders grounded verdict and trace", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 }),
    );
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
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
              explanation: "Contradicted by public-health evidence.",
              evidence_ids: ["chk_1"],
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
        }),
        { status: 200 },
      ),
    );

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/API: OK/i)).toBeInTheDocument();
    });
    const input = screen.getByLabelText(/Claim or post text/i);
    fireEvent.change(input, {
      target: { value: "Cannabis is harmless for teens." },
    });
    const buttons = screen.getAllByRole("button", { name: /Verify Claim/i });
    fireEvent.click(buttons[buttons.length - 1]);

    await waitFor(() => {
      expect(
        screen.getAllByText(/Refuted \/ Misleading/i).length,
      ).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/NIDA Fixture/i)).toBeInTheDocument();
    });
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
