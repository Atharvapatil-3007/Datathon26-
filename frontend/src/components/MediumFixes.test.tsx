/**
 * Audit "Medium" frontend + accessibility fixes.
 */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getDomains: vi.fn(),
      listDatasets: vi.fn(),
      chatSession: vi.fn(),
      chatSuggestions: vi.fn(),
      chatQuery: vi.fn(),
      chatClearSession: vi.fn(),
      health: vi.fn(),
    },
  };
});

import { api, ApiError } from "@/lib/api";
import { loadDomainCatalog, resetDomainCatalogForTests, useDomainCatalog } from "@/lib/domainCatalog";
import { forgetDataset, getLastDatasetId, rememberDataset, subscribeActiveDataset } from "@/lib/assistantContext";
import { onActivateKey } from "@/lib/a11y";
import { DomainSelectorCard } from "./analysis/DomainSelectorCard";
import { DatasetPicker } from "./DatasetPicker";
import { LinkButton } from "./ui/Button";
import { AskAI } from "./chat/AskAI";
import AssistantPage from "@/pages/AssistantPage";
import type { BusinessDomainDescriptor, DatasetSummary } from "@/lib/types";

const m = <T,>(fn: T) => fn as unknown as ReturnType<typeof vi.fn>;

const RETAIL = {
  domain_id: "retail",
  display_name: "Retail Business",
  description: "Shops",
  kpi_names: [],
  subcategories: [],
} as unknown as BusinessDomainDescriptor;

const row = (id: string, name: string) =>
  ({ id, original_filename: name, status: "validated", row_count: 1, column_count: 1, created_at: null }) as unknown as DatasetSummary;

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  resetDomainCatalogForTests();
  m(api.chatSuggestions).mockResolvedValue({ suggestions: [] });
  m(api.chatSession).mockRejectedValue(new ApiError("nope", 404, "NOT_FOUND"));
});

// ------------------------------------------------------------ "Loading domains…" forever
function CatalogHarness() {
  const { domains, status, retry } = useDomainCatalog();
  return (
    <DomainSelectorCard
      domains={domains}
      domainsStatus={status}
      onRetryDomains={retry}
      selectedDomain=""
      selectedSubcategory=""
      onDomainChange={() => {}}
    />
  );
}

describe("domain catalog", () => {
  test("a failed load shows an error with a retry instead of spinning forever", async () => {
    m(api.getDomains).mockRejectedValueOnce(new ApiError("Network request failed", 0, "NETWORK_ERROR"));
    render(<CatalogHarness />);
    expect(screen.getByRole("option", { name: "Loading domains…" })).toBeInTheDocument();

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load the list of business domains");
    expect(screen.getByRole("option", { name: "Domains unavailable" })).toBeInTheDocument();

    m(api.getDomains).mockResolvedValueOnce({ domains: [RETAIL] });
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("option", { name: "Retail Business" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  test("is fetched once and shared; loadDomainCatalog never rejects", async () => {
    m(api.getDomains).mockResolvedValue({ domains: [RETAIL] });
    const [a, b] = await Promise.all([loadDomainCatalog(), loadDomainCatalog()]);
    expect(a).toEqual([RETAIL]);
    expect(b).toBe(a);
    expect(api.getDomains).toHaveBeenCalledTimes(1);

    resetDomainCatalogForTests();
    m(api.getDomains).mockRejectedValueOnce(new Error("boom"));
    await expect(loadDomainCatalog()).resolves.toEqual([]);
  });
});

// ------------------------------------------------------------ benchmark slots
describe("DatasetPicker", () => {
  test("hides datasets already used in other slots", async () => {
    m(api.listDatasets).mockResolvedValue([row("me", "me.csv"), row("c1", "rival.csv"), row("mk", "market.csv"), row("c2", "other.csv")]);
    render(<DatasetPicker label="Pick" excludeId="me" excludeIds={["c1", null, undefined]} onSelect={() => {}} />);
    expect(await screen.findByText("market.csv")).toBeInTheDocument();
    expect(screen.getByText("other.csv")).toBeInTheDocument();
    expect(screen.queryByText("me.csv")).not.toBeInTheDocument();
    expect(screen.queryByText("rival.csv")).not.toBeInTheDocument();
  });
});

// ------------------------------------------------------------ sidebar after delete
describe("forgetDataset", () => {
  test("clears every local reference to a deleted dataset and notifies subscribers", () => {
    rememberDataset("ds-1", "acme.csv");
    window.localStorage.setItem("finsight.last_analysis_result", JSON.stringify({ primary_entity: { entity_id: "ds-1" } }));
    window.localStorage.setItem("finsight.last_analysis_mode", "self_analysis");
    window.localStorage.setItem("finsight.domain_by_dataset", JSON.stringify({ "ds-1": { domain: "retail" }, "ds-2": { domain: "x" } }));
    window.localStorage.setItem("chat.session.self_analysis.ds-1.-.-", "s1");
    window.localStorage.setItem("chat.session.self_analysis.ds-2.-.-", "s2");

    const listener = vi.fn();
    const unsubscribe = subscribeActiveDataset(listener);
    forgetDataset("ds-1");
    unsubscribe();

    expect(listener).toHaveBeenCalled();
    expect(getLastDatasetId()).toBeNull();
    expect(window.localStorage.getItem("finsight.last_analysis_result")).toBeNull();
    expect(JSON.parse(window.localStorage.getItem("finsight.domain_by_dataset")!)).toEqual({ "ds-2": { domain: "x" } });
    expect(window.localStorage.getItem("chat.session.self_analysis.ds-1.-.-")).toBeNull();
    expect(window.localStorage.getItem("chat.session.self_analysis.ds-2.-.-")).toBe("s2");
  });

  test("a 404 from getDataset forgets the dataset (deleted in another tab)", async () => {
    rememberDataset("gone", "gone.csv");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ success: false, error: { code: "DATASET_NOT_FOUND", message: "not found" } }), {
        status: 404,
        headers: { "content-type": "application/json" },
      }),
    );
    await expect(api.getDataset("gone")).rejects.toMatchObject({ status: 404 });
    expect(getLastDatasetId()).toBeNull();
    fetchMock.mockRestore();
  });
});

// ------------------------------------------------------------ one assistant
describe("AssistantPage", () => {
  test("uses the backend chat for the active dataset (same engine as Ask AI)", async () => {
    rememberDataset("ds-9", "acme.csv");
    m(api.chatSuggestions).mockResolvedValue({ suggestions: ["What is my revenue?"] });
    render(
      <MemoryRouter>
        <AssistantPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText("What is my revenue?")).toBeInTheDocument();
    expect(api.chatSuggestions).toHaveBeenCalledWith(expect.objectContaining({ dataset_id: "ds-9" }), expect.anything());
  });

  test("asks the user to pick a dataset when none is active", () => {
    render(
      <MemoryRouter>
        <AssistantPage />
      </MemoryRouter>,
    );
    expect(screen.getByText("No dataset selected")).toBeInTheDocument();
    expect(api.chatSuggestions).not.toHaveBeenCalled();
  });
});

// ------------------------------------------------------------ accessibility
describe("accessibility", () => {
  test("LinkButton is a single link, not a button nested in a link", () => {
    render(
      <MemoryRouter>
        <LinkButton to="/upload">Upload</LinkButton>
      </MemoryRouter>,
    );
    const link = screen.getByRole("link", { name: "Upload" });
    expect(link).toHaveAttribute("href", "/upload");
    expect(link.querySelector("button")).toBeNull();
  });

  test("onActivateKey runs the handler for Enter and Space only", () => {
    const handler = vi.fn();
    render(<div tabIndex={0} data-testid="row" onKeyDown={onActivateKey(handler)} />);
    const el = screen.getByTestId("row");
    fireEvent.keyDown(el, { key: "Enter" });
    fireEvent.keyDown(el, { key: " " });
    fireEvent.keyDown(el, { key: "a" });
    expect(handler).toHaveBeenCalledTimes(2);
  });

  test("Ask AI drawer traps focus while open and is inert while closed", async () => {
    render(<AskAI datasetId="ds-1" datasetName="acme.csv" analysisMode="self_analysis" />);
    const opener = screen.getByRole("button", { name: /Ask AI/ });
    opener.focus();
    fireEvent.click(opener);

    const drawer = screen.getByRole("dialog", { name: "Ask AI" });
    await waitFor(() => expect(drawer.contains(document.activeElement)).toBe(true));
    const layer = drawer.closest("[aria-hidden]")!;
    expect(layer).not.toHaveAttribute("inert");

    // Tab from the last focusable element wraps to the first, and back.
    const items = Array.from(drawer.querySelectorAll<HTMLElement>("button:not([disabled]), textarea:not([disabled])"));
    expect(items.length).toBeGreaterThan(1);
    items[items.length - 1].focus();
    fireEvent.keyDown(drawer, { key: "Tab" });
    expect(document.activeElement).toBe(items[0]);
    fireEvent.keyDown(drawer, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(items[items.length - 1]);

    act(() => {
      fireEvent.keyDown(window, { key: "Escape" });
    });
    expect(layer).toHaveAttribute("inert");
    expect(document.activeElement).toBe(opener);
  });
});
