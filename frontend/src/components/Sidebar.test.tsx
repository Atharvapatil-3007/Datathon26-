/** The sidebar lists each destination once. */
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import Shell from "./Shell";
import { rememberDataset } from "@/lib/assistantContext";

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ status: "ok" }), { status: 200, headers: { "Content-Type": "application/json" } })));
});
afterEach(() => vi.unstubAllGlobals());

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Shell>
        <div />
      </Shell>
    </MemoryRouter>,
  );
}

const navLinks = () =>
  within(screen.getByRole("navigation", { name: "Main" }))
    .getAllByRole("link")
    .map((a) => a.textContent?.trim());

test("without a dataset only the workspace links show", () => {
  renderAt("/datasets");
  expect(navLinks()).toEqual(["Datasets", "Upload data"]);
});

test("with an active dataset: Overview, Analysis and AI Assistant, no per-mode duplicates", () => {
  rememberDataset("ds-1", "it_services.csv");
  renderAt("/datasets/ds-1/analysis/merger");
  expect(navLinks()).toEqual(["Datasets", "Upload data", "Overview", "Analysis", "AI Assistant"]);
  expect(screen.getByText("it_services.csv")).toBeInTheDocument();
  // "Analysis" stays highlighted on every analysis mode page.
  expect(screen.getByRole("link", { name: "Analysis" })).toHaveAttribute("aria-current", "page");
});

test("the dataset card never shows another dataset's name", () => {
  rememberDataset("ds-1", "it_services.csv");
  renderAt("/datasets/ds-2");
  expect(screen.queryByText("it_services.csv")).not.toBeInTheDocument();
  expect(screen.getByText("Selected dataset")).toBeInTheDocument();
});
