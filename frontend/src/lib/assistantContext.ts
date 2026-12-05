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

/* -------------------------------------------------------------------------
 * Dataset tracking
 * ------------------------------------------------------------------------- */
const ACTIVE_DATASET_EVENT = "finsight:active-dataset";

function notifyActiveDataset() {
  window.dispatchEvent(new Event(ACTIVE_DATASET_EVENT));
}

/** Re-render subscribers (the sidebar) when the active dataset changes, in this tab or another. */
export function subscribeActiveDataset(listener: () => void): () => void {
  window.addEventListener(ACTIVE_DATASET_EVENT, listener);
  window.addEventListener("storage", listener);
  return () => {
    window.removeEventListener(ACTIVE_DATASET_EVENT, listener);
    window.removeEventListener("storage", listener);
  };
}

export function rememberDataset(id: string, displayName?: string) {
  try {
    const ls = window.localStorage;
    if (ls.getItem(K_DATASET_ID) === id && (!displayName || ls.getItem(K_DATASET_NAME) === displayName)) return;
    ls.setItem(K_DATASET_ID, id);
    if (displayName) ls.setItem(K_DATASET_NAME, displayName);
  } catch {
    // localStorage may be unavailable in private mode — silently ignore.
    return;
  }
  notifyActiveDataset();
}

/**
 * Drop every local reference to a dataset that was deleted (or no longer
 * exists on the server), so the sidebar, the assistant and the chat stop
 * pointing at it (audit Medium: "sidebar links break after delete").
 */
export function forgetDataset(id: string) {
  if (!id) return;
  try {
    const ls = window.localStorage;
    if (ls.getItem(K_DATASET_ID) === id) {
      ls.removeItem(K_DATASET_ID);
      ls.removeItem(K_DATASET_NAME);
    }
    const result = ls.getItem(K_ANALYSIS_RESULT);
    if (result && result.includes(`"${id}"`)) {
      ls.removeItem(K_ANALYSIS_RESULT);
      ls.removeItem(K_ANALYSIS_MODE);
    }
    const rawMap = ls.getItem(K_DOMAIN_BY_DATASET);
    if (rawMap) {
      const map = JSON.parse(rawMap) as Record<string, DomainPreference>;
      if (id in map) {
        delete map[id];
        ls.setItem(K_DOMAIN_BY_DATASET, JSON.stringify(map));
      }
    }
    const chatKeys: string[] = [];
    for (let i = 0; i < ls.length; i++) {
      const k = ls.key(i);
      if (k && k.startsWith("chat.session.") && k.split(".").includes(id)) chatKeys.push(k);
    }
    chatKeys.forEach((k) => ls.removeItem(k));
  } catch {
    /* storage unavailable or corrupt — nothing to forget */
  }
  notifyActiveDataset();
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
