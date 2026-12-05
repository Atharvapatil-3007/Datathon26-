import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, api: { ...actual.api, aiStatus: vi.fn(), aiExplain: vi.fn() } };
});

import { api } from "@/lib/api";
import { AnalystBriefing } from "./AnalystBriefing";
import type { AIExplanation, AnalysisResult } from "@/lib/types";

const RESULT = {
  mode: "self_analysis",
  primary_entity: { entity_id: "ds-briefing", display_name: "it_services.csv", metrics: [], period_start: null, period_end: null, notes: [] },
  secondary_entity: null,
  market_entity: null,
  metadata: { version: "1", generated_at: "2026-12-05T00:00:00Z" },
} as unknown as AnalysisResult;

const EXPLANATION: AIExplanation = {
  mode: "self_analysis",
  understanding: {
    business_summary: "Sixteen Indian IT services firms selling projects and subscriptions.",
    revenue_model: "Project and subscription revenue; salaries are the main cost.",
    industry: "IT services",
    what_a_row_is: "One company in one month.",
    entities: "16 companies",
    time_coverage: "Apr 2022 – Mar 2025, monthly",
    key_fields: [{ field: "mrr", meaning: "Monthly recurring revenue", why_it_matters: "Predictable income" }],
    how_to_read_totals: "Totals add up all 16 companies.",
    data_caveats: [],
  },
  report: {
    headline: "Revenue is large but half the firms lose money",
    verdict: "weak",
    verdict_reason: "8 of 16 companies are loss-making.",
    executive_summary: "Overall the group is barely break-even.",
    key_numbers: [{ label: "Net margin", value: "-0.25%", meaning: "Break-even" }],
    story: [{ title: "Losses are concentrated", explanation: "Fortuna drives most losses." }],
    working_well: [{ point: "Low leverage", evidence: "D/E 0.28x" }],
    needs_attention: [{ point: "Liquidity", evidence: "Current ratio 0.17x", why_it_matters: "Bills may go unpaid", severity: "high" }],
    actions: [{ action: "Fix Fortuna's cost base", why: "Largest loss", expected_impact: "Margin", priority: "high", timeframe: "now" }],
    questions_to_ask: ["Why did revenue fall in 2024?"],
    limitations: ["Balance-sheet totals are summed across months."],
  },
  meta: {
    provider: "groq",
    models: ["openai/gpt-oss-120b"],
    generated_at: "2026-12-05T00:00:00Z",
    duration_ms: 4200,
    cached: false,
    grounding: { numbers_checked: 9, unverified: [], grounded: true },
  },
};

describe("AnalystBriefing", () => {
  beforeEach(() => {
    (api.aiStatus as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
      enabled: true,
      provider: "groq",
      models: ["openai/gpt-oss-120b"],
      chat_enabled: true,
      setup_hint: null,
    });
    (api.aiExplain as unknown as ReturnType<typeof vi.fn>).mockResolvedValue(EXPLANATION);
  });

  test("renders the analyst's verdict, understanding, actions and grounding", async () => {
    render(<AnalystBriefing result={RESULT} />);
    expect(await screen.findByText("Revenue is large but half the firms lose money")).toBeInTheDocument();
    expect(screen.getByText("Overall: Weak")).toBeInTheDocument();
    expect(screen.getByText("One company in one month.")).toBeInTheDocument();
    expect(screen.getByText("Fix Fortuna's cost base")).toBeInTheDocument();
    expect(screen.getByText(/All 9 figures in this briefing were traced back to your data/)).toBeInTheDocument();
    expect(api.aiExplain).toHaveBeenCalledWith(RESULT, false);
  });
});
