/**
 * Centralized Business Domain selection persistence across all three FinSight modes
 * (Self Analysis, Merger & Partnership Analysis, Competitor Benchmarking).
 *
 * Ensures switching modes never silently drops the user's selected industry domain.
 */

import type { DatasetSummary } from "./types";

const GLOBAL_DOMAIN_KEY = "finsight.selected_domain";
const GLOBAL_SUB_KEY = "finsight.selected_subcategory";

function dsKey(datasetId: string): string {
  return `finsight.domain.${datasetId}`;
}

export interface StoredDomainSelection {
  domain: string;
  subcategory: string;
}

export function getStoredDomainSelection(datasetId?: string): StoredDomainSelection | null {
  try {
    if (typeof window === "undefined") return null;
    if (datasetId) {
      const raw = window.localStorage.getItem(dsKey(datasetId));
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<StoredDomainSelection>;
        if (parsed.domain) {
          return {
            domain: parsed.domain,
            subcategory: parsed.subcategory ?? "",
          };
        }
      }
    }
    const globalDom = window.localStorage.getItem(GLOBAL_DOMAIN_KEY);
    if (globalDom) {
      return {
        domain: globalDom,
        subcategory: window.localStorage.getItem(GLOBAL_SUB_KEY) ?? "",
      };
    }
    return null;
  } catch {
    return null;
  }
}

export function setStoredDomainSelection(
  datasetId: string | undefined,
  domain: string,
  subcategory: string = "",
): void {
  try {
    if (typeof window === "undefined") return;
    if (domain) {
      window.localStorage.setItem(GLOBAL_DOMAIN_KEY, domain);
      window.localStorage.setItem(GLOBAL_SUB_KEY, subcategory);
      if (datasetId) {
        window.localStorage.setItem(
          dsKey(datasetId),
          JSON.stringify({ domain, subcategory }),
        );
      }
    }
  } catch {
    // ignore storage errors
  }
}

export function resolveInitialDomain(
  dataset: DatasetSummary | null,
): StoredDomainSelection {
  const stored = getStoredDomainSelection(dataset?.id);
  const metaDom = (dataset?.metadata?.business_domain as string | undefined) || "";
  const metaSub = (dataset?.metadata?.business_subcategory as string | undefined) || "";
  if (stored?.domain) {
    return {
      domain: stored.domain,
      subcategory: stored.subcategory || metaSub,
    };
  }
  return {
    domain: metaDom || "",
    subcategory: metaSub || "",
  };
}
