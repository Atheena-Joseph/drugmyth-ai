import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";

describe("App Phase 0 smoke test", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders medical disclaimer and live health status", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "ok",
          app: "DrugMyth AI",
          version: "0.1.0",
          environment: "development",
          mode: "mock",
          llm_provider: "mock",
          save_history_default: false,
          max_retrieval_rounds: 3,
          enable_provenance_graph: true,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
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

  it("shows service unavailable state when API fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(
      new Error("Connection refused"),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Service unavailable/i)).toBeInTheDocument();
    });
  });
});
