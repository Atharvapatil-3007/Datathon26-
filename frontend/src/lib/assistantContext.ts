/**
 * Local-storage helpers used by the AI Assistant.
 *
 * The assistant is rule-based — it produces answers by reading from the
 * most recently completed analysis result. We stash the minimum context
 * needed here so the assistant works even after a full page reload.
 *
 * NOTHING sensitive is stored — just IDs, display names and structured
 * analysis output already visible to the user in the UI.
 */

import type { AnalysisMode, AnalysisResult } from "./types";

const K_DATASET_ID = "finsight.last_dataset_id";
const K_DATASET_NAME = "finsight.last_dataset_name";
const K_ANALYSIS_MODE = "finsight.last_analysis_mode";
const K_ANALYSIS_RESULT = "finsight.last_analysis_result";
const K_ACTIVE_DOMAIN = "finsight.active_business_domain";
const K_ACTIVE_SUBCATEGORY = "finsight.active_business_subcategory";
const K_DOMAIN_BY_DATASET = "finsight.domain_by_dataset";

export interface DomainPreference {
  domain: string;
  subcategory: string;
}

/* -------------------------------------------------------------------------
 * Centralized Business Domain preference tracking across all 3 analysis modes
 * ------------------------------------------------------------------------- */
export function rememberDomainPreference(
  domain: string,
  subcategory = "",
  datasetId?: string | null,
) {
  try {
    if (domain) {
      window.localStorage.setItem(K_ACTIVE_DOMAIN, domain);
      window.localStorage.setItem(K_ACTIVE_SUBCATEGORY, subcategory || "");
    } else {
      window.localStorage.removeItem(K_ACTIVE_DOMAIN);
      window.localStorage.removeItem(K_ACTIVE_SUBCATEGORY);
    }
    if (datasetId) {
      const raw = window.localStorage.getItem(K_DOMAIN_BY_DATASET);
      const map: Record<string, DomainPreference> = raw ? JSON.parse(raw) : {};
      if (domain) {
        map[datasetId] = { domain, subcategory: subcategory || "" };
      } else {
        delete map[datasetId];
      }
      window.localStorage.setItem(K_DOMAIN_BY_DATASET, JSON.stringify(map));
    }
  } catch {
    // localStorage may be unavailable — ignore.
  }
}

export function getRememberedDomain(datasetId?: string | null): DomainPreference | null {
  try {
    if (datasetId) {
      const raw = window.localStorage.getItem(K_DOMAIN_BY_DATASET);
      if (raw) {
        const map = JSON.parse(raw) as Record<string, DomainPreference>;
        if (map[datasetId]?.domain) return map[datasetId];
      }
    }
    const domain = window.localStorage.getItem(K_ACTIVE_DOMAIN);
    if (!domain) return null;
    const subcategory = window.localStorage.getItem(K_ACTIVE_SUBCATEGORY) || "";
    return { domain, subcategory };
  } catch {
    return null;
  }
}

export function clearCachedAnalysisResult() {
  try {
    window.localStorage.removeItem(K_ANALYSIS_RESULT);
  } catch {
    /* ignore */
  }
}

/* -------------------------------------------------------------------------
 * Dataset tracking
 * ------------------------------------------------------------------------- */
export function rememberDataset(id: string, displayName?: string) {
  try {
    window.localStorage.setItem(K_DATASET_ID, id);
    if (displayName) window.localStorage.setItem(K_DATASET_NAME, displayName);
  } catch {
    // localStorage may be unavailable in private mode — silently ignore.
  }
}

export function getLastDatasetId(): string | null {
  try {
    return window.localStorage.getItem(K_DATASET_ID);
  } catch {
    return null;
  }
}

export function getLastDatasetName(): string | null {
  try {
    return window.localStorage.getItem(K_DATASET_NAME);
  } catch {
    return null;
  }
}

/* -------------------------------------------------------------------------
 * Analysis result tracking (per-session, small enough to cache locally)
 * ------------------------------------------------------------------------- */
export function rememberAnalysis(mode: AnalysisMode, result: AnalysisResult) {
  try {
    window.localStorage.setItem(K_ANALYSIS_MODE, mode);
    window.localStorage.setItem(K_ANALYSIS_RESULT, JSON.stringify(result));
  } catch {
    // Silently ignore quota / disabled storage.
  }
}

export function getLastAnalysisMode(): AnalysisMode | null {
  try {
    const v = window.localStorage.getItem(K_ANALYSIS_MODE) as AnalysisMode | null;
    return v ?? null;
  } catch {
    return null;
  }
}

export function getLastAnalysisResult(): AnalysisResult | null {
  try {
    const raw = window.localStorage.getItem(K_ANALYSIS_RESULT);
    if (!raw) return null;
    return JSON.parse(raw) as AnalysisResult;
  } catch {
    return null;
  }
}

export function clearAssistantContext() {
  try {
    window.localStorage.removeItem(K_DATASET_ID);
    window.localStorage.removeItem(K_DATASET_NAME);
    window.localStorage.removeItem(K_ANALYSIS_MODE);
    window.localStorage.removeItem(K_ANALYSIS_RESULT);
  } catch {
    /* ignore */
  }
}
