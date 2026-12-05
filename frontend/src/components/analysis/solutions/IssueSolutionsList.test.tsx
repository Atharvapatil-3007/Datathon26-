import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, api: { ...actual.api, analysisSolutions: vi.fn() } };
});

import { api } from "@/lib/api";
import { IssueSolutionsList } from "./IssueSolutionsList";
import type { AnalysisResult, SolutionIssue, SolutionOption, SolutionPlans } from "@/lib/types";

const RESULT = {
  mode: "self_analysis",
  weaknesses: ["Thin net margin (4.5%)", "Thin net margin at 4.5%"],
  risks: [],
} as unknown as AnalysisResult;

function option(id: string, title: string, after: number): SolutionOption {
  const projection = {
    revenue: 1000, net_profit: 50, net_margin: after, profit_delta: 20, one_off_cash: 0, first_year_cash: 20,
    upfront_cost: 0, operating_cash_flow: null, free_cash_flow: null, current_ratio: null, debt_to_equity: null, interest_coverage: null,
  };
  return {
    id, title, summary: `${title} summary`, steps: ["Step one", "Step two"], assumptions: ["Prices +4%"], downside: "Some customers may leave.",
    effort: "low", cost: "low", risk: "medium", timeframe_months: 2, kpi_after: after, gap_closed_pct: 50, projected: projection,
    scores: { impact: 60, speed: 90, ease: 85, safety: 60, overall: 70 }, payback_month: 0,
    timeline: Array.from({ length: 13 }, (_, m) => ({ month: m, cumulative_gain: m * 2, net_margin: after })),
  };
}

const ISSUE: SolutionIssue = {
  id: "weakness-0", source: "weakness", title: "Thin net margin (4.5%)", description: "", severity: "medium",
  category: "profitability", category_label: "Profitability", duplicate_of: null,
  kpi: { id: "net_margin", label: "Net margin", unit: "percent", direction: "higher", current: 4.5, healthy: 10, healthy_text: "Healthy is 8–15%." },
  explanation: { what: "Your net margin is 4.5%.", why_it_matters: "No cushion.", causes: ["Prices lag costs"], if_ignored: "Losses follow." },
  options: [option("cut", "Cut overheads", 5.4), option("reprice", "Raise prices selectively", 7.7), option("direct", "Lower direct costs", 8.2)],
  recommended: "reprice",
  recommendation: { why: "Best balance of impact and speed.", first_steps: ["Find low-margin clients"], watch: ["Net margin each month"], pair_with: "direct" },
  combined: null,
};

const PLANS: SolutionPlans = {
  basis: "per year", months: 36, baseline: ISSUE.options[0].projected, notes: [], disclaimer: "Scenario estimates.",
  issues: [ISSUE, { ...ISSUE, id: "weakness-1", title: "Thin net margin at 4.5%", duplicate_of: "weakness-0" }],
};

describe("IssueSolutionsList", () => {
  beforeEach(() => {
    (api.analysisSolutions as unknown as ReturnType<typeof vi.fn>).mockResolvedValue(PLANS);
  });

  test("lists weaknesses with a recommendation and opens the solutions dialog", async () => {
    render(<IssueSolutionsList result={RESULT} source="weakness" empty="none" />);

    const openButton = await screen.findByRole("button", { name: /See 3 solutions/ });
    expect(screen.getByText("Thin net margin (4.5%)")).toBeInTheDocument();
    expect(screen.queryByText("Thin net margin at 4.5%")).not.toBeInTheDocument(); // duplicate merged
    expect(screen.getByText(/1 duplicate entry was merged/)).toBeInTheDocument();

    fireEvent.click(openButton);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Your net margin is 4.5%.")).toBeInTheDocument();
    expect(within(dialog).getAllByText("Raise prices selectively").length).toBeGreaterThan(0);

    fireEvent.click(within(dialog).getByRole("tab", { name: /Compare solutions/ }));
    expect(within(dialog).getByText("Lower direct costs")).toBeInTheDocument();
    expect(within(dialog).getByText("★ Recommended")).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("tab", { name: /Action plan/ }));
    expect(within(dialog).getByText("Best balance of impact and speed.")).toBeInTheDocument();
    expect(within(dialog).getByText("Find low-margin clients")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
