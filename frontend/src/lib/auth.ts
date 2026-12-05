/**
 * Supabase Auth for the browser — a small client for the GoTrue REST API
 * (the same endpoints @supabase/supabase-js uses), with no extra dependency.
 *
 * - The backend serves the public settings at /api/v1/auth/config (project
 *   URL + anon key; both are public by design), so no frontend .env is needed.
 * - The session (access + refresh token) is kept in localStorage and the
 *   access token is refreshed shortly before it expires.
 * - When the backend reports auth as disabled (no Supabase config), the app
 *   runs in single-user local mode, as before.
 */
import { useSyncExternalStore } from "react";

export interface AuthUser {
  id: string;
  email: string | null;
}

export interface AuthSession {
  access_token: string;
  refresh_token: string;
  /** Unix seconds. */
  expires_at: number;
  user: AuthUser;
}

interface AuthConfig {
  enabled: boolean;
  supabase_url: string | null;
  anon_key: string | null;
}

export type AuthStatus = "loading" | "signedIn" | "signedOut" | "disabled" | "unavailable";

export interface AuthState {
  status: AuthStatus;
  user: AuthUser | null;
  /** Why auth could not start (backend unreachable…). */
  error: string | null;
  /** Arrived from a password-reset link: ask for a new password. */
  recovery?: boolean;
}

const SESSION_KEY = "finsight.auth.session";
const LAST_USER_KEY = "finsight.auth.last_user";
/** Refresh when the token has less than this many seconds left. */
const REFRESH_MARGIN_S = 60;

let config: AuthConfig | null = null;
let session: AuthSession | null = readStoredSession();
let state: AuthState = { status: "loading", user: null, error: null };
let refreshing: Promise<AuthSession | null> | null = null;
let initPromise: Promise<void> | null = null;
const listeners = new Set<() => void>();

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------
function setState(next: Partial<AuthState>) {
  state = { ...state, ...next };
  listeners.forEach((fn) => fn());
}

function subscribe(fn: () => void) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function getAuthState(): AuthState {
  return state;
}

export function useAuth(): AuthState {
  return useSyncExternalStore(subscribe, getAuthState, getAuthState);
}

function readStoredSession(): AuthSession | null {
  try {
    const raw = window.localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthSession;
    return parsed?.access_token && parsed?.refresh_token ? parsed : null;
  } catch {
    return null;
  }
}

function storeSession(next: AuthSession | null) {
  session = next;
  try {
    if (next) window.localStorage.setItem(SESSION_KEY, JSON.stringify(next));
    else window.localStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage unavailable */
  }
  if (config?.enabled) {
    setState({ status: next ? "signedIn" : "signedOut", user: next?.user ?? null, error: null });
  }
}

/** Remove everything the app cached for the previous user. */
export function clearUserData() {
  for (const store of [window.localStorage, window.sessionStorage]) {
    try {
      const keys: string[] = [];
      for (let i = 0; i < store.length; i++) {
        const k = store.key(i);
        if (k && k !== SESSION_KEY && (k.startsWith("finsight.") || k.startsWith("chat."))) keys.push(k);
      }
      keys.forEach((k) => store.removeItem(k));
    } catch {
      /* ignore */
    }
  }
}

function adoptSession(next: AuthSession) {
  // A different account signing in on this browser must not see the last
  // user's cached analyses, chats or selections.
  const last = window.localStorage.getItem(LAST_USER_KEY);
  if (last && last !== next.user.id) clearUserData();
  window.localStorage.setItem(LAST_USER_KEY, next.user.id);
  storeSession(next);
}

// ---------------------------------------------------------------------------
// Start-up
// ---------------------------------------------------------------------------
export function initAuth(): Promise<void> {
  if (!initPromise) {
    initPromise = (async () => {
      try {
        const res = await fetch("/api/v1/auth/config", { headers: { Accept: "application/json" } });
        if (!res.ok) throw new Error(`status ${res.status}`);
        config = (await res.json()) as AuthConfig;
      } catch {
        initPromise = null; // allow a retry
        setState({
          status: "unavailable",
          error: "Can't reach the backend to start sign-in. Make sure it is running on port 8000, then retry.",
        });
        return;
      }
      if (!config.enabled) {
        setState({ status: "disabled", user: null, error: null });
        return;
      }
      if (await consumeRedirect()) return;
      if (!session) {
        setState({ status: "signedOut", user: null, error: null });
        return;
      }
      if (expiresSoon(session)) {
        await refreshSession();
        return;
      }
      setState({ status: "signedIn", user: session.user, error: null });
    })();
  }
  return initPromise;
}

/** Retry start-up after the backend was unreachable. */
export function retryAuth(): Promise<void> {
  initPromise = null;
  setState({ status: "loading", error: null });
  return initAuth();
}

/**
 * Email confirmation / magic links come back as
 * `#access_token=…&refresh_token=…&expires_in=…`. Turn that into a session.
 */
async function consumeRedirect(): Promise<boolean> {
  const hash = window.location.hash.startsWith("#") ? window.location.hash.slice(1) : "";
  if (!hash.includes("access_token=")) return false;
  const params = new URLSearchParams(hash);
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
  const isRecovery = params.get("type") === "recovery";
  const access = params.get("access_token");
  const refresh = params.get("refresh_token");
  if (!access || !refresh) return false;
  try {
    const user = await gotrue<{ id: string; email?: string }>("/user", { method: "GET", token: access });
    const expiresIn = Number(params.get("expires_in") || 3600);
    adoptSession({
      access_token: access,
      refresh_token: refresh,
      expires_at: Number(params.get("expires_at")) || Math.floor(Date.now() / 1000) + expiresIn,
      user: { id: user.id, email: user.email ?? null },
    });
    if (isRecovery) setState({ recovery: true });
    return true;
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// GoTrue REST
// ---------------------------------------------------------------------------
export class AuthError extends Error {}

async function gotrue<T>(
  path: string,
  opts: { method?: string; body?: unknown; token?: string } = {},
): Promise<T> {
  if (!config?.enabled || !config.supabase_url || !config.anon_key) {
    throw new AuthError("Sign-in is not configured on the server.");
  }
  let res: Response;
  try {
    res = await fetch(`${config.supabase_url}/auth/v1${path}`, {
      method: opts.method ?? "POST",
      headers: {
        apikey: config.anon_key,
        "Content-Type": "application/json",
        ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}),
      },
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
    });
  } catch {
    throw new AuthError("Can't reach Supabase. Check your internet connection and try again.");
  }
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) {
    const msg = (data.msg ?? data.error_description ?? data.message ?? data.error) as string | undefined;
    throw new AuthError(friendlyError(msg, res.status));
  }
  return data as T;
}

function friendlyError(msg: string | undefined, status: number): string {
  const m = (msg ?? "").toLowerCase();
  if (m.includes("invalid login credentials")) return "Wrong email or password.";
  if (m.includes("email not confirmed")) return "Confirm your email first — check your inbox for the link.";
  if (m.includes("already registered") || m.includes("already been registered")) return "An account with this email already exists. Sign in instead.";
  if (m.includes("password should be")) return msg ?? "Password is too weak.";
  if (status === 429) return "Too many attempts. Wait a minute and try again.";
  return msg || `Sign-in failed (${status}).`;
}

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  expires_at?: number;
  user: { id: string; email?: string };
}

function toSession(t: TokenResponse): AuthSession {
  return {
    access_token: t.access_token,
    refresh_token: t.refresh_token,
    expires_at: t.expires_at ?? Math.floor(Date.now() / 1000) + (t.expires_in || 3600),
    user: { id: t.user.id, email: t.user.email ?? null },
  };
}

function expiresSoon(s: AuthSession) {
  return s.expires_at - Date.now() / 1000 < REFRESH_MARGIN_S;
}

// ---------------------------------------------------------------------------
// Public actions
// ---------------------------------------------------------------------------
export async function signIn(email: string, password: string): Promise<void> {
  const t = await gotrue<TokenResponse>("/token?grant_type=password", { body: { email, password } });
  adoptSession(toSession(t));
}

/** Returns "signedIn" or "confirmEmail" (when the project requires email confirmation). */
export async function signUp(email: string, password: string): Promise<"signedIn" | "confirmEmail"> {
  const redirect = encodeURIComponent(`${window.location.origin}/login`);
  const data = await gotrue<Partial<TokenResponse> & { id?: string }>(`/signup?redirect_to=${redirect}`, {
    body: { email, password },
  });
  if (data.access_token && data.refresh_token && data.user) {
    adoptSession(toSession(data as TokenResponse));
    return "signedIn";
  }
  return "confirmEmail";
}

export async function sendPasswordReset(email: string): Promise<void> {
  const redirect = encodeURIComponent(`${window.location.origin}/login`);
  await gotrue(`/recover?redirect_to=${redirect}`, { body: { email } });
}

/** Set a new password for the signed-in user (after a reset link). */
export async function updatePassword(password: string): Promise<void> {
  const token = await getAccessToken();
  if (!token) throw new AuthError("Your reset link has expired. Request a new one.");
  await gotrue("/user", { method: "PUT", token, body: { password } });
  setState({ recovery: false });
}

export async function signOut(): Promise<void> {
  const token = session?.access_token;
  setState({ recovery: false });
  storeSession(null);
  clearUserData();
  try {
    window.localStorage.removeItem(LAST_USER_KEY);
  } catch {
    /* ignore */
  }
  if (token && config?.enabled) {
    // Revoke the refresh token server-side; local sign-out already happened.
    gotrue("/logout", { token }).catch(() => undefined);
  }
}

async function refreshSession(): Promise<AuthSession | null> {
  if (!session) return null;
  if (!refreshing) {
    const refreshToken = session.refresh_token;
    refreshing = gotrue<TokenResponse>("/token?grant_type=refresh_token", { body: { refresh_token: refreshToken } })
      .then((t) => {
        const next = toSession(t);
        storeSession(next);
        return next;
      })
      .catch((err) => {
        // Only a rejected refresh token ends the session; a network blip keeps it.
        if (err instanceof AuthError && !String(err.message).startsWith("Can't reach")) storeSession(null);
        else if (session) setState({ status: "signedIn", user: session.user });
        return null;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

/**
 * The access token to send to the API, refreshed if it is about to expire.
 * `null` when auth is disabled or nobody is signed in.
 */
export async function getAccessToken(): Promise<string | null> {
  if (!config?.enabled || !session) return null;
  if (expiresSoon(session)) {
    const next = await refreshSession();
    return next?.access_token ?? null;
  }
  return session.access_token;
}

/** Called by the API client when the backend rejects the token (401). */
export function handleUnauthorized() {
  if (config?.enabled) storeSession(null);
}

/** Signed in, or auth turned off (local single-user mode). */
export function canUseApp(s: AuthState = state): boolean {
  return s.status === "signedIn" || s.status === "disabled";
}
