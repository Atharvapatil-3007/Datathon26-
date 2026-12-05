/**
 * H3 / H4 / H5 from the audit: failures must be visible and retryable.
 */
import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getDataset: vi.fn(),
      getDomains: vi.fn(),
      listDatasets: vi.fn(),
      updateDatasetDomain: vi.fn(),
      runSelfAnalysis: vi.fn(),
      getAnalysisOptions: vi.fn(),
    },
  };
});

import { api, ApiError } from "@/lib/api";
import { YourCompanyCard } from "./YourCompanyCard";
import { useDomainSave } from "./useDomainSave";
import MergerAnalysisPage from "@/pages/MergerAnalysisPage";
import BenchmarkAnalysisPage from "@/pages/BenchmarkAnalysisPage";
import SelfAnalysisPage from "@/pages/SelfAnalysisPage";
import type { DatasetSummary } from "@/lib/types";

const m = <T,>(fn: T) => fn as unknown as ReturnType<typeof vi.fn>;

const DATASET = {
  id: "ds-1",
  original_filename: "company.csv",
  status: "validated",
  metadata: {},
} as unknown as DatasetSummary;

function renderAt(path: string, element: JSX.Element, route: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={route} element={element} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  m(api.getDomains).mockResolvedValue({ domains: [] });
  m(api.listDatasets).mockResolvedValue([]);
});

// ---------------------------------------------------------------- H3
describe("YourCompanyCard", () => {
  test("shows loading, failure with retry, not-ready and ready states", () => {
    const onRetry = vi.fn();
    const { rerender } = render(<YourCompanyCard dataset={null} loadError={null} />);
    expect(screen.getByTestId("your-company-status")).toHaveTextContent("LOADING");

    rerender(<YourCompanyCard dataset={null} loadError="Network request failed" onRetry={onRetry} />);
    expect(screen.getByTestId("your-company-status")).toHaveTextContent("UNAVAILABLE");
    expect(screen.getByText("Network request failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledTimes(1);

    rerender(<YourCompanyCard dataset={{ ...DATASET, status: "failed" }} loadError={null} onRetry={onRetry} />);
    expect(screen.getByTestId("your-company-status")).toHaveTextContent("FAILED");

    rerender(<YourCompanyCard dataset={{ ...DATASET, status: "processing" }} loadError={null} />);
    expect(screen.getByTestId("your-company-status")).toHaveTextContent("PROCESSING");

    rerender(<YourCompanyCard dataset={DATASET} loadError={null} />);
    expect(screen.getByTestId("your-company-status")).toHaveTextContent("READY");
  });

  test.each([
    ["merger", MergerAnalysisPage, "/datasets/:datasetId/analysis/merger"],
    ["benchmark", BenchmarkAnalysisPage, "/datasets/:datasetId/analysis/benchmark"],
  ])("%s page no longer shows READY when the dataset fails to load, and recovers on retry", async (_n, Page, route) => {
    m(api.getDataset)
      .mockRejectedValueOnce(new ApiError("Network request failed", 0, "NETWORK_ERROR"))
      .mockResolvedValueOnce(DATASET);
    renderAt(route.replace(":datasetId", "ds-1"), <Page />, route);

    await waitFor(() => expect(screen.getByTestId("your-company-status")).toHaveTextContent("UNAVAILABLE"));
    expect(screen.queryByText("READY")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getByTestId("your-company-status")).toHaveTextContent("READY"));
    expect(api.getDataset).toHaveBeenCalledTimes(2);
  });
});

// ---------------------------------------------------------------- H4
describe("useDomainSave", () => {
  test("reports a failed save and retries it", async () => {
    m(api.updateDatasetDomain)
      .mockRejectedValueOnce(new ApiError("Database unavailable", 503, "DATABASE_CONNECTION_ERROR"))
      .mockResolvedValueOnce({});
    const { result } = renderHook(() => useDomainSave());

    let ok: boolean | undefined;
    await act(async () => {
      ok = await result.current.save("ds-1", "retail", "grocery");
    });
    expect(ok).toBe(false);
    expect(result.current.error).toBe("Database unavailable");

    render(<>{result.current.notice}</>);
    expect(screen.getByText("Couldn't save the business domain")).toBeInTheDocument();

    await act(async () => {
      result.current.retry();
    });
    await waitFor(() => expect(result.current.error).toBeNull());
    expect(api.updateDatasetDomain).toHaveBeenCalledTimes(2);
    expect(m(api.updateDatasetDomain).mock.calls[1]).toEqual(["ds-1", "retail", "grocery"]);
  });
});

// ---------------------------------------------------------------- H5
describe("retry after errors", () => {
  test("self analysis offers Try again after a failure and re-runs", async () => {
    m(api.getDataset).mockResolvedValue(DATASET);
    m(api.runSelfAnalysis)
      .mockRejectedValueOnce(new ApiError("The dataset couldn't be processed (reference ab12cd34)", 500, "INGESTION_ERROR"))
      .mockRejectedValueOnce(new ApiError("still failing", 500, "INGESTION_ERROR"));
    const route = "/datasets/:datasetId/analysis/self";
    renderAt("/datasets/ds-1/analysis/self", <SelfAnalysisPage />, route);

    expect(await screen.findByText("Analysis failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("still failing")).toBeInTheDocument();
    expect(api.runSelfAnalysis).toHaveBeenCalledTimes(2);
  });

  test("self analysis that cannot load the dataset reloads it on retry", async () => {
    m(api.getDataset).mockRejectedValueOnce(new ApiError("Dataset not found", 404, "DATASET_NOT_FOUND"));
    m(api.getDataset).mockResolvedValueOnce(DATASET);
    m(api.runSelfAnalysis).mockRejectedValue(new ApiError("later failure", 500, "X"));
    const route = "/datasets/:datasetId/analysis/self";
    renderAt("/datasets/ds-1/analysis/self", <SelfAnalysisPage />, route);

    expect(await screen.findByText("Couldn't load this dataset")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(api.getDataset).toHaveBeenCalledTimes(2));
  });
});
