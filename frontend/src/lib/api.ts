/**
 * Thin typed fetch client for the FastAPI backend.
 *
 * The Vite dev server proxies `/api` and `/health` to the backend, so we
 * always call relative paths — no CORS, no base URL juggling.
 */

import { forgetDataset } from "./assistantContext";
import type {
  AIExplanation,
  AIStatus,
  AnalysisOptionsResponse,
  AnalysisResult,
  ApiErrorPayload,
  BusinessDomainDescriptor,
  ChatQueryPayload,
  ChatResponse,
  ChatSessionResponse,
  ChatSuggestionsPayload,
  ChatSuggestionsResponse,
  ColumnMappingResult,
  DatasetSummary,
  HealthResponse,
  IngestionResponse,
  InvestmentEvaluation,
  ProfileResponse,
  ScenarioOutcome,
  SolutionPlans,
} from "./types";
import { getAccessToken, handleUnauthorized } from "./auth";

// ---------------------------------------------------------------------------
// ApiError — thrown for every non-2xx response
// ---------------------------------------------------------------------------
export class ApiError extends Error {
  code: string;
  status: number;
  details: unknown;

  constructor(
    message: string,
    status: number,
    code: string = "UNKNOWN",
    details: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

// ---------------------------------------------------------------------------
// Low-level fetch helper
// ---------------------------------------------------------------------------
const API_BASE_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

async function request<T>(
  path: string,
  init: RequestInit = {},
  signal?: AbortSignal,
): Promise<T> {
  let response: Response;
  try {
    const token = await getAccessToken();
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal,
      headers: {
        Accept: "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init.headers ?? {}),
      },
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(
      "Network request failed — is the backend running on port 8000?",
      0,
      "NETWORK_ERROR",
      err instanceof Error ? err.message : String(err),
    );
  }

  if (response.status === 204) {
    return undefined as unknown as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  const body: unknown = isJson ? await response.json().catch(() => null) : await response.text();

  if (!response.ok) {
    const payload = body as ApiErrorPayload | null;
    const err = payload?.error;
    // Session missing / expired / revoked: drop it so the app shows sign-in.
    if (response.status === 401) handleUnauthorized();
    throw new ApiError(
      err?.message ?? `Request failed with status ${response.status}`,
      response.status,
      err?.code ?? "HTTP_ERROR",
      err?.details ?? body,
    );
  }

  return body as T;
}

// ---------------------------------------------------------------------------
// Endpoint methods
// ---------------------------------------------------------------------------
export const api = {
  health(signal?: AbortSignal): Promise<HealthResponse> {
    return request<HealthResponse>("/health", { method: "GET" }, signal);
  },

  uploadDataset(
    file: File,
    options: {
      sheetName?: string;
      tableName?: string;
      delimiter?: string;
      encoding?: string;
      member?: string;
      businessDomain?: string;
      businessSubcategory?: string;
    } = {},
    signal?: AbortSignal,
  ): Promise<IngestionResponse> {
    const form = new FormData();
    form.append("file", file, file.name);
    if (options.sheetName) form.append("sheet_name", options.sheetName);
    if (options.tableName) form.append("table_name", options.tableName);
    if (options.delimiter) form.append("delimiter", options.delimiter);
    if (options.encoding) form.append("encoding", options.encoding);
    if (options.member) form.append("member", options.member);
    if (options.businessDomain) form.append("business_domain", options.businessDomain);
    if (options.businessSubcategory) form.append("business_subcategory", options.businessSubcategory);

    return request<IngestionResponse>(
      "/api/v1/ingestion/upload",
      { method: "POST", body: form },
      signal,
    );
  },

  listDatasets(
    limit = 50,
    offset = 0,
    signal?: AbortSignal,
  ): Promise<DatasetSummary[]> {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return request<DatasetSummary[]>(
      `/api/v1/datasets?${qs.toString()}`,
      { method: "GET" },
      signal,
    );
  },

  getDataset(datasetId: string, signal?: AbortSignal): Promise<DatasetSummary> {
    return request<DatasetSummary>(
      `/api/v1/datasets/${encodeURIComponent(datasetId)}`,
      { method: "GET" },
      signal,
    ).catch((err: unknown) => {
      // Deleted elsewhere (another tab / device): stop linking to it.
      if (err instanceof ApiError && err.status === 404) forgetDataset(datasetId);
      throw err;
    });
  },

  deleteDataset(datasetId: string, signal?: AbortSignal): Promise<void> {
    return request<void>(
      `/api/v1/datasets/${encodeURIComponent(datasetId)}`,
      { method: "DELETE" },
      signal,
    );
  },

  getProfile(datasetId: string, signal?: AbortSignal): Promise<ProfileResponse> {
    return request<ProfileResponse>(
      `/api/v1/datasets/${encodeURIComponent(datasetId)}/profile`,
      { method: "GET" },
      signal,
    );
  },

  reprofile(datasetId: string, signal?: AbortSignal): Promise<ProfileResponse> {
    return request<ProfileResponse>(
      `/api/v1/datasets/${encodeURIComponent(datasetId)}/reprofile`,
      { method: "POST" },
      signal,
    );
  },

  // -------------------------------------------------------------------------
  // Phase 3 - Financial Intelligence
  // -------------------------------------------------------------------------
  getAnalysisOptions(signal?: AbortSignal): Promise<AnalysisOptionsResponse> {
    return request<AnalysisOptionsResponse>(
      "/api/v1/analysis/options",
      { method: "GET" },
      signal,
    );
  },

  runSelfAnalysis(
    datasetId: string,
    displayName?: string,
    signal?: AbortSignal,
    options?: {
      business_domain?: string;
      business_subcategory?: string;
      mapping_overrides?: Record<string, string | null>;
      investment_params?: Record<string, unknown>;
    },
  ): Promise<AnalysisResult> {
    return request<AnalysisResult>(
      "/api/v1/analysis/self",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset_id: datasetId,
          display_name: displayName,
          ...(options ?? {}),
        }),
      },
      signal,
    );
  },

  getDomains(signal?: AbortSignal): Promise<{ domains: BusinessDomainDescriptor[] }> {
    return request<{ domains: BusinessDomainDescriptor[] }>(
      "/api/v1/analysis/domains",
      { method: "GET" },
      signal,
    );
  },

  detectDomain(
    payload: { dataset_id?: string; column_names?: string[]; filename?: string },
    signal?: AbortSignal,
  ): Promise<{
    suggested_domain: string;
    display_name: string;
    confidence: number;
    reason: string;
  }> {
    return request(
      "/api/v1/analysis/domains/detect",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      signal,
    );
  },

  updateDatasetDomain(
    datasetId: string,
    business_domain: string,
    business_subcategory?: string,
    signal?: AbortSignal,
  ): Promise<{ dataset_id: string; business_domain: string; business_subcategory?: string | null; mapping: ColumnMappingResult }> {
    return request(
      `/api/v1/datasets/${encodeURIComponent(datasetId)}/domain`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ business_domain, business_subcategory }),
      },
      signal,
    );
  },

  getDatasetMapping(
    datasetId: string,
    businessDomain?: string,
    signal?: AbortSignal,
  ): Promise<{ dataset_id: string; business_domain: string; available_fields: Array<{ field_id: string; display_name: string; data_type: string; required: boolean }>; mapping: ColumnMappingResult }> {
    const qs = businessDomain ? `?business_domain=${encodeURIComponent(businessDomain)}` : "";
    return request(
      `/api/v1/datasets/${encodeURIComponent(datasetId)}/mapping${qs}`,
      { method: "GET" },
      signal,
    );
  },

  updateDatasetMapping(
    datasetId: string,
    overrides: Record<string, string | null>,
    business_domain?: string,
    signal?: AbortSignal,
  ): Promise<{ dataset_id: string; business_domain: string; mapping: ColumnMappingResult }> {
    return request(
      `/api/v1/datasets/${encodeURIComponent(datasetId)}/mapping`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ overrides, business_domain }),
      },
      signal,
    );
  },

  runScenario(
    payload: {
      dataset_id: string;
      business_domain?: string;
      scenario_name?: string;
      construction_cost_change_pct?: number;
      selling_price_change_pct?: number;
      sales_velocity_change_pct?: number;
      interest_rate_delta_pct?: number;
      delay_months?: number;
      additional_land_cost?: number;
    },
    signal?: AbortSignal,
  ): Promise<ScenarioOutcome> {
    return request<ScenarioOutcome>(
      "/api/v1/analysis/scenario",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      signal,
    );
  },

  evaluateInvestment(
    payload: {
      dataset_id: string;
      business_domain?: string;
      proposed_investment?: number;
      proposed_land_cost?: number;
      proposed_construction_cost?: number;
      expected_selling_revenue?: number;
      discount_rate_pct?: number;
      cash_flow_schedule?: number[];
    },
    signal?: AbortSignal,
  ): Promise<InvestmentEvaluation> {
    return request<InvestmentEvaluation>(
      "/api/v1/analysis/investment",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      signal,
    );
  },

  runMergerAnalysis(
    payload: {
      primary_dataset_id: string;
      secondary_dataset_id: string;
      deal_type?: string;
      primary_display_name?: string;
      secondary_display_name?: string;
      business_domain?: string;
      business_subcategory?: string;
      primary_mapping_overrides?: Record<string, string | null>;
      secondary_mapping_overrides?: Record<string, string | null>;
    },
    signal?: AbortSignal,
  ): Promise<AnalysisResult> {
    return request<AnalysisResult>(
      "/api/v1/analysis/merger",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      signal,
    );
  },

  runBenchmarkAnalysis(
    payload: {
      primary_dataset_id: string;
      competitor_dataset_id: string;
      market_dataset_id?: string;
      primary_display_name?: string;
      competitor_display_name?: string;
      market_display_name?: string;
      business_domain?: string;
      business_subcategory?: string;
      primary_mapping_overrides?: Record<string, string | null>;
      competitor_mapping_overrides?: Record<string, string | null>;
      market_mapping_overrides?: Record<string, string | null>;
      additional_competitor_dataset_ids?: string[];
    },
    signal?: AbortSignal,
  ): Promise<AnalysisResult> {
    return request<AnalysisResult>(
      "/api/v1/analysis/benchmark",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      signal,
    );
  },

  // -------------------------------------------------------------------------
  // Chatbot - Dataset Intelligence Assistant
  // -------------------------------------------------------------------------
  chatQuery(payload: ChatQueryPayload, signal?: AbortSignal): Promise<ChatResponse> {
    return request<ChatResponse>(
      "/api/v1/chat/query",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      signal,
    );
  },

  chatSession(sessionId: string, signal?: AbortSignal): Promise<ChatSessionResponse> {
    return request<ChatSessionResponse>(
      `/api/v1/chat/sessions/${encodeURIComponent(sessionId)}`,
      { method: "GET" },
      signal,
    );
  },

  // -------------------------------------------------------------------------
  // AI analyst (Groq agents)
  // -------------------------------------------------------------------------
  aiStatus(signal?: AbortSignal): Promise<AIStatus> {
    return request<AIStatus>("/api/v1/ai/status", { method: "GET" }, signal);
  },

  analysisSolutions(analysis: AnalysisResult, signal?: AbortSignal): Promise<SolutionPlans> {
    return request<SolutionPlans>(
      "/api/v1/analysis/solutions",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ analysis }),
      },
      signal,
    );
  },

  aiExplain(analysis: AnalysisResult, refresh = false, signal?: AbortSignal): Promise<AIExplanation> {
    return request<AIExplanation>(
      "/api/v1/ai/explain",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ analysis, refresh }),
      },
      signal,
    );
  },

  chatClearSession(sessionId: string, signal?: AbortSignal): Promise<void> {
    return request<void>(
      `/api/v1/chat/sessions/${encodeURIComponent(sessionId)}`,
      { method: "DELETE" },
      signal,
    );
  },

  chatSuggestions(
    payload: ChatSuggestionsPayload,
    signal?: AbortSignal,
  ): Promise<ChatSuggestionsResponse> {
    return request<ChatSuggestionsResponse>(
      "/api/v1/chat/suggestions",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      signal,
    );
  },
};
