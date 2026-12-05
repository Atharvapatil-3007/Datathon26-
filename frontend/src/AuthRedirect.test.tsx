/** Signed-out visitors land on the landing page, not the login form. */
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

let currentPath = "";
let currentState: unknown = null;
function PathProbe() {
  const loc = useLocation();
  currentPath = loc.pathname;
  currentState = loc.state;
  return null;
}

beforeEach(() => {
  vi.resetModules();
  window.localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      // Auth is configured and nobody is signed in.
      if (url === "/api/v1/auth/config") return json({ enabled: true, supabase_url: "https://ref.supabase.co", anon_key: "anon" });
      return json({});
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

async function renderAt(path: string) {
  const { default: App } = await import("./App");
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <PathProbe />
    </MemoryRouter>,
  );
}

test("opening the app at / while signed out shows the landing page", async () => {
  await renderAt("/");
  expect(await screen.findByRole("link", { name: "Sign in" })).toBeInTheDocument();
  expect(currentPath).toBe("/");
});

test("a protected page while signed out redirects to the landing page, and Sign in returns there", async () => {
  await renderAt("/datasets/abc/analysis");
  const signIn = await screen.findByRole("link", { name: "Sign in" });
  expect(currentPath).toBe("/");

  fireEvent.click(signIn);
  expect(currentPath).toBe("/login");
  expect(currentState).toEqual({ from: "/datasets/abc/analysis" });
  // The login form knows where to go after signing in.
  expect(await screen.findByRole("heading", { name: /Sign in to/ })).toBeInTheDocument();
});
