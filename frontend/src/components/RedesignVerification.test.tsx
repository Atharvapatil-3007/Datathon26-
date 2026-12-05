import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getDataset: vi.fn(),
      getProfile: vi.fn(),
      reprofile: vi.fn(),
      chatSuggestions: vi.fn(),
      chatSession: vi.fn(),
      health: vi.fn(),
      aiStatus: vi.fn(),
    },
  };
});

import { api } from "@/lib/api";
import DashboardPage from "@/pages/DashboardPage";
import { SelfAnalysisView } from "@/components/analysis/SelfAnalysisView";
import { MergerAnalysisView } from "@/components/analysis/MergerAnalysisView";
import { BenchmarkAnalysisView } from "@/components/analysis/BenchmarkAnalysisView";
import type { AnalysisResult, DatasetSummary, ProfilingResult } from "@/lib/types";

const mockGetDataset = api.getDataset as unknown as ReturnType<typeof vi.fn>;
const mockChatSuggestions = api.chatSuggestions as unknown as ReturnType<typeof vi.fn>;

const SAMPLE_PROFILE: ProfilingResult = {
  dataset_id: "ds-1",
  overview: {
    rows: 120,
    columns: 3,
    size_bytes: 4096,
    numerical_columns: 2,
    categorical_columns: 1,
    text_columns: 0,
    date_columns: 0,
    datetime_columns: 0,
    id_columns: 0,
    boolean_columns: 0,
    unknown_columns: 0,
  },
  column_profiles: [
    {
      name: "revenue",
      dtype: "float64",
      column_class: "numerical",
      inferred_type: "float",
      total: 120,
      non_null: 118,
      missing_count: 2,
      missing_ratio: 2 / 120,
      unique_count: 110,
      unique_ratio: 110 / 120,
      cardinality_class: "high",
      sample_values: [1000, 1250, 980],
      most_frequent_value: 1000,
      most_frequent_count: 3,
      statistics: {
        count: 118,
        mean: 1120,
        median: 1100,
        std: 210,
        min: 700,
        max: 1900,
        q1: 950,
        q3: 1280,
        iqr: 330,
        percentiles: { p10: 800, p25: 950, p50: 1100, p75: 1280, p90: 1550 },
      },
      distribution: {
        bins: [700, 1000, 1300, 1600, 1900],
        counts: [20, 50, 35, 13],
        min: 700,
        max: 1900,
        shape: "symmetric",
      },
      outliers: {
        method: "iqr",
        count: 3,
        ratio: 3 / 118,
        lower_bound: 455,
        upper_bound: 1775,
        q1: 950,
        q3: 1280,
        iqr: 330,
      },
      top_values: [{ value: 1000, count: 3, ratio: 0.025 }],
      quality_score: 94.5,
    },
    {
      name: "margin",
      dtype: "float64",
      column_class: "numerical",
      inferred_type: "float",
      total: 120,
      non_null: 120,
      missing_count: 0,
      missing_ratio: 0,
      unique_count: 95,
      unique_ratio: 95 / 120,
      cardinality_class: "high",
      sample_values: [18.5, 21.2],
      most_frequent_value: 20,
      most_frequent_count: 4,
      statistics: { count: 120, mean: 19.4, median: 19.1, min: 10, max: 30 },
      distribution: { bins: [10, 20, 30], counts: [65, 55] },
      outliers: { method: "iqr", count: 0, ratio: 0, lower_bound: 5, upper_bound: 35, q1: 15, q3: 24, iqr: 9 },
      top_values: [],
      quality_score: 98,
    },
    {
      name: "region",
      dtype: "object",
      column_class: "categorical",
      inferred_type: "categorical",
      total: 120,
      non_null: 120,
      missing_count: 0,
      missing_ratio: 0,
      unique_count: 3,
      unique_ratio: 3 / 120,
      cardinality_class: "low",
      sample_values: ["EMEA", "NA", "APAC"],
      most_frequent_value: "NA",
      most_frequent_count: 60,
      statistics: { count: 120, unique_count: 3, mode: "NA", mode_frequency: 60, mode_ratio: 0.5 },
      distribution: {
        top_values: [
          { value: "NA", count: 60, ratio: 0.5 },
          { value: "EMEA", count: 40, ratio: 0.333 },
          { value: "APAC", count: 20, ratio: 0.167 },
        ],
        other_count: 0,
        unique_count: 3,
      },
      outliers: null,
      top_values: [{ value: "NA", count: 60, ratio: 0.5 }],
      quality_score: 99,
    },
  ],
  missing: {
    status: "ok",
    reason: null,
    total_missing: 2,
    total_cells: 360,
    missing_ratio: 2 / 360,
    columns_with_missing: 1,
    per_column: [{ column: "revenue", missing_count: 2, missing_ratio: 2 / 120 }],
  },
  duplicates: {
    status: "ok",
    reason: null,
    duplicate_rows: 1,
    duplicate_ratio: 1 / 120,
    unique_rows: 119,
    duplicate_ids: [],
  },
  cardinality: {
    status: "ok",
    reason: null,
    low: ["region"],
    medium: [],
    high: ["revenue", "margin"],
    unique: [],
  },
  correlations: {
    status: "ok",
    reason: null,
    columns: ["revenue", "margin"],
    matrix: [
      [1, 0.72],
      [0.72, 1],
    ],
    strong_positive: [
      {
        column_a: "revenue",
        column_b: "margin",
        coefficient: 0.72,
        strength: "strong",
        direction: "positive",
      },
    ],
    strong_negative: [],
    top_pairs: [
      {
        column_a: "revenue",
        column_b: "margin",
        coefficient: 0.72,
        strength: "strong",
        direction: "positive",
      },
    ],
  },
  quality: {
    overall_score: 96.4,
    grade: "A",
    dimensions: {
      completeness: 99.4,
      uniqueness: 99.2,
      validity: 95.0,
      consistency: 92.0,
    },
    notes: ["High overall completeness."],
  },
  summary_text: "Dataset contains 120 rows across 3 columns with grade A quality.",
  warnings: [],
  metadata: {
    profiling_time_ms: 42,
    version: "2.0",
    generated_at: new Date().toISOString(),
  },
};

const SAMPLE_DATASET: DatasetSummary = {
  id: "ds-1",
  filename: "financials.csv",
  original_filename: "financials.csv",
  source_type: "file",
  file_format: "csv",
  mime_type: "text/csv",
  file_size: 4096,
  storage_path: null,
  row_count: 120,
  column_count: 3,
  status: "validated",
  schema: null,
  metadata: null,
  warnings: [],
  errors: [],
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
  profile: SAMPLE_PROFILE,
};

beforeEach(() => {
  mockGetDataset.mockReset();
  mockChatSuggestions.mockReset();
  mockGetDataset.mockResolvedValue(SAMPLE_DATASET);
  mockChatSuggestions.mockResolvedValue({ suggestions: ["What is total revenue?"] });
  (api.aiStatus as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
    enabled: false,
    provider: "groq",
    models: [],
    chat_enabled: false,
    setup_hint: "Add GROQ_API_KEY",
  });
});

describe("Graphite Enterprise Redesign Verification", () => {
  test("DashboardPage renders all 6 tabs and interactive column inspector", async () => {
    render(
      <MemoryRouter initialEntries={["/datasets/ds-1"]}>
        <Routes>
          <Route path="/datasets/:datasetId" element={<DashboardPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Profiler synthesis")).toBeInTheDocument();
    expect(screen.getByText("Dataset composition & scale")).toBeInTheDocument();

    // Switch through all 6 tabs
    await userEvent.click(screen.getByRole("tab", { name: /Data quality/i }));
    expect(await screen.findByText("Data quality score & dimensions")).toBeInTheDocument();
    expect(screen.getByText("Missing-value analysis")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: /Columns/i }));
    expect(await screen.findByText("Column inspector")).toBeInTheDocument();
    await userEvent.click(screen.getByText("region"));
    await waitFor(() => expect(screen.getByText("EMEA")).toBeInTheDocument());

    await userEvent.click(screen.getByRole("tab", { name: /Distributions/i }));
    expect(await screen.findByText("Interactive distributions")).toBeInTheDocument();
    expect(screen.getByText("Descriptive statistics")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: /Correlations/i }));
    expect(await screen.findByText("Correlation matrix & ranked pairs")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: /Outliers/i }));
    expect(await screen.findByText("Outlier counts, ratios & IQR bounds")).toBeInTheDocument();
  });

  test("Analysis views render real metrics and do not convert null values to 0", async () => {
    const baseResult: AnalysisResult = {
      mode: "merger_partnership_analysis",
      primary_entity: {
        entity_id: "a",
        display_name: "Alpha Corp",
        metrics: [
          {
            metric_id: "revenue",
            display_name: "Revenue",
            value: 5000000,
            unit: "currency",
            status: "reported",
            direction: "higher_better",
            source_columns: ["revenue"],
            confidence: 0.95,
            period_series: { "2023": 4200000, "2024": 5000000 },
            notes: [],
          },
        ],
        period_start: "2023",
        period_end: "2024",
        notes: [],
      },
      secondary_entity: {
        entity_id: "b",
        display_name: "Beta Inc",
        metrics: [
          {
            metric_id: "revenue",
            display_name: "Revenue",
            value: null,
            unit: "currency",
            status: "unavailable",
            direction: "higher_better",
            source_columns: [],
            confidence: 0,
            period_series: null,
            notes: [],
          },
        ],
        period_start: null,
        period_end: null,
        notes: [],
      },
      market_entity: null,
      financial_health: {
        overall_score: 84.2,
        grade: "B",
        dimensions: { profitability: 88, liquidity: 80, leverage: 82 },
        notes: ["Strong operating profitability."],
      },
      combined_scenario: {
        label: "Alpha + Beta Combined",
        metrics: [
          {
            metric_id: "revenue",
            display_name: "Revenue",
            value: 5000000,
            unit: "currency",
            status: "scenario",
            direction: "higher_better",
            source_columns: ["revenue"],
            confidence: 0.8,
            period_series: null,
            notes: [],
          },
        ],
        caveats: ["Beta revenue unavailable."],
      },
      metrics: [
        {
          metric_id: "revenue",
          display_name: "Revenue",
          value: 5000000,
          unit: "currency",
          status: "reported",
          direction: "higher_better",
          source_columns: ["revenue"],
          confidence: 0.95,
          period_series: { "2023": 4200000, "2024": 5000000 },
          notes: [],
        },
      ],
      ratios: [],
      comparisons: [
        {
          metric_id: "revenue",
          display_name: "Revenue",
          unit: "currency",
          direction: "higher_better",
          primary_value: 5000000,
          secondary_value: null,
          market_value: null,
          absolute_gap: null,
          percentage_gap: null,
          status: "na",
        },
      ],
      gaps: [],
      synergies: [],
      risks: [],
      strengths: ["Solid margin base"],
      weaknesses: [],
      opportunities: [],
      insights: [],
      recommendations: [],
      summary_text: "Analysis narrative.",
      warnings: [],
      confidence: { overall: 0.85, metric_coverage: 0.75, period_coverage: null, notes: [] },
      metadata: { version: "1.0", generated_at: new Date().toISOString() },
    };

    const { unmount } = render(<SelfAnalysisView result={{ ...baseResult, mode: "self_analysis" }} />);
    // The AI analyst briefing opens first; without a Groq key it explains how to enable it.
    expect(await screen.findByText("Turn on the AI analyst")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Overview/ }));
    expect(screen.getByText("Key financial KPIs")).toBeInTheDocument();
    unmount();

    const { unmount: unmountMerger } = render(<MergerAnalysisView result={baseResult} onReset={() => {}} />);
    await userEvent.click(screen.getByRole("tab", { name: /Overview/ }));
    expect(screen.getAllByText("Alpha + Beta Combined").length).toBeGreaterThan(0);
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
    unmountMerger();

    render(<BenchmarkAnalysisView result={{ ...baseResult, mode: "competitor_market_benchmark" }} onReset={() => {}} />);
    // The comparison table lives in its own report section.
    await userEvent.click(screen.getByRole("tab", { name: /Comparison/ }));
    expect(screen.getByText("Head-to-head metric table")).toBeInTheDocument();
  });
});
