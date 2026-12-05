/** Audit Low: app pages are code-split and loaded on demand. */
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/v1/auth/config") return json({ enabled: false, supabase_url: null, anon_key: null });
      if (url.startsWith("/api/v1/datasets")) return json([]);
      if (url === "/health") return json({ status: "ok" });
      return json({});
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

test("a lazily loaded route renders inside the shell (local mode)", async () => {
  const { default: App } = await import("./App");
  render(
    <MemoryRouter initialEntries={["/datasets"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByRole("heading", { name: "Datasets" }, { timeout: 5000 })).toBeInTheDocument();
});

test("App.tsx loads every app page with lazy import()", async () => {
  const fs = await import("node:fs");
  const path = await import("node:path");
  const src = fs.readFileSync(path.resolve(process.cwd(), "src/App.tsx"), "utf8");
  for (const page of ["Upload", "Datasets", "Dashboard", "AnalysisPicker", "SelfAnalysis", "MergerAnalysis", "BenchmarkAnalysis", "Assistant"]) {
    expect(src).toMatch(new RegExp(`const ${page}Page = lazy\\(\\(\\) => import\\("./pages/${page}Page"\\)\\)`));
    expect(src).not.toMatch(new RegExp(`^import ${page}Page from`, "m"));
  }
});
