import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Login } from "../components/Forms.jsx";
import RunView from "../components/RunView.jsx";
import VerdictCard from "../components/VerdictCard.jsx";

const DIMENSIONS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"];

function card(overrides = {}) {
  return {
    title: "Study planner",
    reason: "",
    evidence: [{ evidence_id: "card_1#c0", url: "https://example.org", quote: "slow" }],
    verdict: {
      idea_id: "idea_1", version: 1, verdict: "GO", stability: "BORDERLINE", score: 70.5,
      confidence: 0.76, reasons: [], missing: [], flips: [],
      gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" },
      weights: Object.fromEntries(DIMENSIONS.map((d) => [d, 16])),
      scores: DIMENSIONS.map((d) => ({
        dimension: d, score: 3, reason: "because", evidence_ids: ["card_1#c0"],
      })),
      what_would_make_go: [
        { dimension: "competition", change: "Raise competition from 2 to 3", to_score: 3,
          new_score: 73.5, stable: true },
      ],
      sensitivity: { runs: 14, flipped: 1 },
      versions: { engine: "m11@v1", rubrics: "r1", profile_weights: "w1" },
      ...overrides,
    },
  };
}

function mockFetch(body, ok = true) {
  const fetch = vi.fn().mockResolvedValue({ ok, status: ok ? 200 : 401, json: async () => body });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("verdict card", () => {
  it("shows verdict, gates, scores and evidence links", () => {
    render(<VerdictCard card={card()} />);
    expect(screen.getByText("GO")).toBeTruthy();
    expect(screen.getByText("evidence: pass")).toBeTruthy();
    expect(screen.getAllByText("card_1#c0")[0].getAttribute("href")).toBe("https://example.org");
    expect(screen.getAllByText("Challenge")).toHaveLength(6);
  });

  it("says what was missing for insufficient evidence", () => {
    render(<VerdictCard card={card({
      verdict: "INSUFFICIENT_EVIDENCE", score: null, confidence: null,
      missing: ["platforms: found 1, need 2"], what_would_make_go: [],
    })} />);
    expect(screen.getByText("INSUFFICIENT EVIDENCE")).toBeTruthy();
    expect(screen.getByText("platforms: found 1, need 2")).toBeTruthy();
  });

  it("applies a what-if through the gateway and shows version 2", async () => {
    const fetch = mockFetch(card({ version: 2 }));
    render(<VerdictCard card={card()} />);
    fireEvent.click(screen.getByText("Apply"));
    await waitFor(() => screen.getByText("version 2"));
    expect(fetch.mock.calls[0][0]).toBe("/api/ideas/idea_1/whatif");
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ changes: { competition: 3 } });
  });
});

describe("run view", () => {
  it("states the cost and sends the approval", async () => {
    const fetch = mockFetch({});
    render(<RunView pollMs={60000} run={{
      run_id: "run_1", status: "waiting_approval", cards: [], spend_usd: 0.2,
      approval: { action: "deep_search", message: "Deep search?", estimated_cost_usd: 0.1 },
    }} />);
    expect(screen.getByText(/Estimated cost: \$0.1000/)).toBeTruthy();
    fireEvent.click(screen.getByText("Approve"));
    await waitFor(() =>
      expect(fetch.mock.calls.some(([url]) => url === "/api/runs/run_1/approve")).toBe(true));
  });
});

describe("login", () => {
  it("shows the gateway error", async () => {
    mockFetch({ detail: "wrong email or password" }, false);
    render(<Login onDone={() => {}} />);
    fireEvent.submit(screen.getByText("Log in", { selector: "button" }).closest("form"));
    await waitFor(() => screen.getByText("wrong email or password"));
  });
});
