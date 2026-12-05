import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

const SUPABASE = "https://ref.supabase.co";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function tokenFor(id: string, email: string) {
  return {
    access_token: `access-${id}`,
    refresh_token: `refresh-${id}`,
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    user: { id, email },
  };
}

describe("Supabase auth client", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.resetModules();
    window.localStorage.clear();
    window.sessionStorage.clear();
    fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/v1/auth/config") {
        return jsonResponse({ enabled: true, supabase_url: SUPABASE, anon_key: "anon-key" });
      }
      if (url === `${SUPABASE}/auth/v1/token?grant_type=password`) {
        const { email, password } = JSON.parse(String(init?.body));
        if (password !== "correct-horse") return jsonResponse({ error_description: "Invalid login credentials" }, 400);
        return jsonResponse(tokenFor(email === "a@x.com" ? "user-a" : "user-b", email));
      }
      if (url === `${SUPABASE}/auth/v1/logout`) return new Response(null, { status: 204 });
      if (url === "/api/v1/datasets?limit=50&offset=0" || url.startsWith("/api/v1/datasets")) {
        const auth = (init?.headers as Record<string, string>)?.Authorization;
        if (auth === "Bearer access-user-a") return jsonResponse([]);
        return jsonResponse({ success: false, error: { code: "INVALID_TOKEN", message: "bad" } }, 401);
      }
      throw new Error(`unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("starts signed out, signs in and sends the token to the API", async () => {
    const auth = await import("./auth");
    await auth.initAuth();
    expect(auth.getAuthState().status).toBe("signedOut");

    await expect(auth.signIn("a@x.com", "wrong")).rejects.toThrow("Wrong email or password.");
    await auth.signIn("a@x.com", "correct-horse");
    expect(auth.getAuthState()).toMatchObject({ status: "signedIn", user: { id: "user-a", email: "a@x.com" } });

    const { api } = await import("./api");
    await api.listDatasets();
    const call = fetchMock.mock.calls.find(([u]) => String(u).startsWith("/api/v1/datasets"));
    expect((call?.[1]?.headers as Record<string, string>).Authorization).toBe("Bearer access-user-a");
  });

  test("a 401 from the API signs the user out", async () => {
    const auth = await import("./auth");
    await auth.initAuth();
    await auth.signIn("b@x.com", "correct-horse"); // the mock API rejects user-b's token
    const { api } = await import("./api");
    await expect(api.listDatasets()).rejects.toMatchObject({ status: 401 });
    expect(auth.getAuthState().status).toBe("signedOut");
  });

  test("signing out or switching account clears the previous user's cached data", async () => {
    const auth = await import("./auth");
    await auth.initAuth();
    await auth.signIn("a@x.com", "correct-horse");
    window.localStorage.setItem("finsight.last_analysis_result", "{secret}");
    window.localStorage.setItem("chat.session.self.ds-1.-.-", "s-1");

    await auth.signOut();
    expect(window.localStorage.getItem("finsight.last_analysis_result")).toBeNull();
    expect(window.localStorage.getItem("chat.session.self.ds-1.-.-")).toBeNull();
    expect(auth.getAuthState().status).toBe("signedOut");

    await auth.signIn("a@x.com", "correct-horse");
    window.localStorage.setItem("finsight.last_dataset_id", "ds-a");
    // A different account on the same browser (without signing out first).
    await auth.signIn("b@x.com", "correct-horse");
    expect(window.localStorage.getItem("finsight.last_dataset_id")).toBeNull();
  });

  test("runs in local mode when the server has auth disabled", async () => {
    fetchMock.mockImplementation(async () => jsonResponse({ enabled: false, supabase_url: null, anon_key: null }));
    const auth = await import("./auth");
    await auth.initAuth();
    expect(auth.getAuthState().status).toBe("disabled");
    expect(auth.canUseApp()).toBe(true);
    expect(await auth.getAccessToken()).toBeNull();
  });
});
