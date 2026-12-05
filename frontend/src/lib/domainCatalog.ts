/**
 * Shared, cached list of business domains (audit Medium: "Loading domains…"
 * could spin forever).
 *
 * Every analysis page used to fetch the catalog itself and turn a failure
 * into an empty list, which the domain selector showed as a permanent
 * "Loading domains…". This store fetches once, remembers the result, and
 * exposes an explicit `error` state with a retry.
 */
import { useEffect, useSyncExternalStore } from "react";
import { api, ApiError } from "@/lib/api";
import type { BusinessDomainDescriptor } from "@/lib/types";

export type DomainCatalogStatus = "idle" | "loading" | "error" | "ready";

interface CatalogState {
  domains: BusinessDomainDescriptor[];
  status: DomainCatalogStatus;
  error: string | null;
}

const INITIAL: CatalogState = { domains: [], status: "idle", error: null };

let state: CatalogState = INITIAL;
let inflight: Promise<BusinessDomainDescriptor[]> | null = null;
const listeners = new Set<() => void>();

function update(next: Partial<CatalogState>) {
  state = { ...state, ...next };
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Load the catalog (once). Never rejects: on failure it resolves to `[]` and the store is in `error`. */
export function loadDomainCatalog(force = false): Promise<BusinessDomainDescriptor[]> {
  if (state.status === "ready" && !force) return Promise.resolve(state.domains);
  if (inflight) return inflight;
  update({ status: "loading", error: null });
  inflight = api
    .getDomains()
    .then((res) => {
      update({ domains: res.domains, status: "ready" });
      return res.domains;
    })
    .catch((err: unknown) => {
      update({
        status: "error",
        error: err instanceof ApiError ? err.message : "Couldn't load the list of business domains.",
      });
      return [] as BusinessDomainDescriptor[];
    })
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

export function useDomainCatalog() {
  const snap = useSyncExternalStore(subscribe, () => state);
  useEffect(() => {
    if (state.status === "idle") void loadDomainCatalog();
  }, []);
  return { ...snap, retry: () => void loadDomainCatalog(true) };
}

export function resetDomainCatalogForTests() {
  state = INITIAL;
  inflight = null;
  listeners.forEach((l) => l());
}
