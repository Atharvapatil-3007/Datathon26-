/**
 * TypeScript mirror of the backend response contracts.
 *
 * These types must stay in sync with:
 *   backend/app/ingestion/dataset.py
 *   backend/app/profiling/types.py
 *   backend/app/api/ingestion.py (IngestionResponse, DatasetSummary, ProfileResponse)
 *
 * Every field marked optional here is nullable in the backend either by
 * design (SectionStatus.UNAVAILABLE) or because it depends on the dataset
 * type (e.g. no `outliers` on a text column).
 */

// ---------------------------------------------------------------------------
// Enums (string unions match the Python enum `.value`)
// ---------------------------------------------------------------------------
export type ColumnClass =
  | "numerical"
  | "categorical"
  | "text"
  | "date"
  | "datetime"
  | "id"
  | "boolean"
  | "unknown";

export type InferredType =
  | "integer"
  | "float"
  | "boolean"
  | "datetime"
  | "date"
  | "string"
  | "categorical"
  | "identifier"
  | "text"
  | "unknown";

export type CardinalityClass = "low" | "medium" | "high" | "unique";

export type QualityGrade = "A" | "B" | "C" | "D" | "F";

export type SectionStatus = "ok" | "unavailable" | "skipped";

export type SourceType = "file" | "sql_database" | "zip_archive";

export type DatasetStatus =
  | "uploaded"
  | "detecting"
  | "processing"
  | "validated"
  | "failed";

// ---------------------------------------------------------------------------
// Profiling primitives
// ---------------------------------------------------------------------------
export interface HistogramDistribution {
  bins: number[];
  counts: number[];
  min?: number;
  max?: number;
  shape?: string;
}

export interface CategoricalDistribution {
  top_values: TopValue[];
  other_count: number;
  unique_count: number;
}

export interface TopValue {
  value: string | number | boolean | null;
  count: number;
  ratio: number;
}

export interface NumericalStatistics {
  count: number;
  mean?: number;
  median?: number;
  std?: number;
  min?: number;
  max?: number;
  q1?: number;
  q3?: number;
  iqr?: number;
  percentiles?: {
    p10?: number;
    p25?: number;
    p50?: number;
    p75?: number;
    p90?: number;
  };
  sum?: number;
}

export interface CategoricalStatistics {
  count: number;
  unique_count: number;
  mode?: string | number | boolean | null;
  mode_frequency?: number;
  mode_ratio?: number;
}

export interface TextStatistics {
  count: number;
  unique_count: number;
  avg_length?: number;
  min_length?: number;
  max_length?: number;
}

export interface DatetimeStatistics {
  count: number;
  unique_count?: number;
  min?: string;
  max?: string;
  range_days?: number;
}

export interface BooleanStatistics {
  count: number;
  true_count: number;
  false_count: number;
  true_ratio?: number;
}

export interface IdStatistics {
  count: number;
  unique_count: number;
  duplicate_count: number;
  uniqueness_ratio: number;
}

export interface OutlierInfo {
  method: string;
  count: number;
  ratio: number;
  lower_bound?: number | null;
  upper_bound?: number | null;
  q1?: number;
  q3?: number;
  iqr?: number;
  reason?: string;
}

// Per-column statistics is a union of type-specific dicts; the frontend
// safely reads whichever fields are present.
export type ColumnStatistics =
  | NumericalStatistics
  | CategoricalStatistics
  | TextStatistics
  | DatetimeStatistics
  | BooleanStatistics
  | IdStatistics
  | Record<string, unknown>;

export type ColumnDistribution =
  | HistogramDistribution
  | CategoricalDistribution
  | Record<string, unknown>;

// ---------------------------------------------------------------------------
// Column profile
// ---------------------------------------------------------------------------
export interface ColumnProfile {
  name: string;
  dtype: string;
  column_class: ColumnClass;
  inferred_type: InferredType;
  total: number;
  non_null: number;
  missing_count: number;
  missing_ratio: number;
  unique_count: number;
  unique_ratio: number;
  cardinality_class: CardinalityClass;
  sample_values: Array<string | number | boolean | null>;
  most_frequent_value: string | number | boolean | null;
  most_frequent_count: number;
  statistics: ColumnStatistics;
  distribution: ColumnDistribution;
  outliers: OutlierInfo | null;
  top_values: TopValue[];
  quality_score: number;
}

// ---------------------------------------------------------------------------
// Dataset-level sections
// ---------------------------------------------------------------------------
export interface DatasetOverview {
  rows: number;
  columns: number;
  size_bytes: number | null;
  numerical_columns: number;
  categorical_columns: number;
  text_columns: number;
  date_columns: number;
  datetime_columns: number;
  id_columns: number;
  boolean_columns: number;
  unknown_columns: number;
}

export interface MissingSummary {
  status: SectionStatus;
  reason: string | null;
  total_missing: number;
  total_cells: number;
  missing_ratio: number;
  columns_with_missing: number;
  per_column: Array<{
    column: string;
    missing_count: number;
    missing_ratio: number;
  }>;
}

export interface DuplicateSummary {
  status: SectionStatus;
  reason: string | null;
  duplicate_rows: number;
  duplicate_ratio: number;
  unique_rows: number;
  duplicate_ids: Array<{
    column: string;
    duplicate_value_count: number;
    duplicate_row_count: number;
    examples: Array<{ value: string | number | boolean | null; count: number }>;
  }>;
}

export interface CardinalityBreakdown {
  status: SectionStatus;
  reason: string | null;
  low: string[];
  medium: string[];
  high: string[];
  unique: string[];
}

export interface CorrelationPair {
  column_a: string;
  column_b: string;
  coefficient: number;
  strength: "very_strong" | "strong" | "moderate" | "weak" | "very_weak";
  direction: "positive" | "negative";
}

export interface CorrelationSummary {
  status: SectionStatus;
  reason: string | null;
  columns: string[];
  matrix: number[][];
  strong_positive: CorrelationPair[];
  strong_negative: CorrelationPair[];
  top_pairs: CorrelationPair[];
}

export interface QualityScore {
  overall_score: number;
  grade: QualityGrade;
  dimensions: {
    completeness?: number;
    uniqueness?: number;
    validity?: number;
    consistency?: number;
  };
  notes: string[];
}

// ---------------------------------------------------------------------------
// Top-level profiling result (payload of `profile` field)
// ---------------------------------------------------------------------------
export interface ProfilingResult {
  dataset_id: string;
  overview: DatasetOverview;
  column_profiles: ColumnProfile[];
  missing: MissingSummary;
  duplicates: DuplicateSummary;
  cardinality: CardinalityBreakdown;
  correlations: CorrelationSummary;
  quality: QualityScore;
  summary_text: string;
  warnings: string[];
  metadata: {
    profiling_time_ms: number;
    version: string;
    generated_at: string;
  };
}

// ---------------------------------------------------------------------------
// API responses (map directly to Pydantic models in the backend)
// ---------------------------------------------------------------------------
export interface IngestionResponse {
  success: boolean;
  dataset_id: string;
  filename: string;
  format: string;
  source_type: SourceType;
  rows: number;
  columns: number;
  column_names: string[];
  schema: {
    columns: Array<Record<string, unknown>>;
    column_names: string[];
  } | null;
  metadata: Record<string, unknown>;
  warnings: string[];
  errors: string[];
  status: DatasetStatus;
  storage_path: string | null;
  duration_ms: number;
  detection: {
    format: string;
    mime_type: string;
    size_bytes: number;
    loader: string;
    extension: string;
    reason: string;
  } | null;
  profile: ProfilingResult | null;
}

export interface DatasetSummary {
  id: string;
  filename: string;
  original_filename: string;
  source_type: string;
  file_format: string;
  mime_type: string;
  file_size: number;
  storage_path: string | null;
  row_count: number | null;
  column_count: number | null;
  status: DatasetStatus;
  schema: Record<string, unknown> | null;
  metadata: Record<string, unknown> | null;
  warnings: string[];
  errors: string[];
  created_at: string;
  updated_at: string;
  user_id?: string | null;
  profile?: ProfilingResult | null;
  profiled_at?: string | null;
}

export interface ProfileResponse {
  dataset_id: string;
  profile: ProfilingResult | null;
  profiled_at: string | null;
}

// ---------------------------------------------------------------------------
// Error envelope
// ---------------------------------------------------------------------------
export interface ApiErrorPayload {
  success: false;
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------
export interface HealthResponse {
  status: string;
  supabase_configured: boolean;
  local_fallback: boolean;
}


// ===========================================================================
// Phase 3 - Financial Intelligence
// ===========================================================================
export type AnalysisMode =
  | "self_analysis"
  | "merger_partnership_analysis"
  | "competitor_market_benchmark";

export type MetricStatus =
  | "reported"
  | "calculated"
  | "estimated"
  | "scenario"
  | "unavailable";

export type MetricUnit = "currency" | "percent" | "ratio" | "count" | "days" | "unknown";

export type MetricDirection = "higher_better" | "lower_better" | "neutral";

export type AnalysisPriority = "high" | "medium" | "low";

export type InsightKind = "observation" | "analysis" | "recommendation";

export type ComparisonStatus = "ahead" | "behind" | "level" | "na";

export interface LabeledMetric {
  metric_id: string;
  display_name: string;
  value: number | null;
  unit: MetricUnit;
  status: MetricStatus;
  direction: MetricDirection;
  source_columns: string[];
  confidence: number;
  period_series: Record<string, number> | null;
  notes: string[];
}

export interface EntitySnapshot {
  entity_id: string;
  display_name: string;
  metrics: LabeledMetric[];
  period_start: string | null;
  period_end: string | null;
  unit_hint?: string | null;
  entity_type?: string | null;
  notes: string[];
}

export interface AnalysisHealthScore {
  overall_score: number;
  grade: string;
  dimensions: Record<string, number>;
  notes: string[];
}

export interface ComparisonRow {
  metric_id: string;
  display_name: string;
  unit: MetricUnit;
  direction: MetricDirection;
  primary_value: number | null;
  secondary_value: number | null;
  market_value: number | null;
  absolute_gap: number | null;
  percentage_gap: number | null;
  status: ComparisonStatus;
}

export interface GapItem {
  metric_id: string;
  display_name: string;
  unit: MetricUnit;
  current_value: number | null;
  benchmark_value: number | null;
  absolute_gap: number | null;
  percentage_gap: number | null;
  near_term_target: number | null;
  long_term_target: number | null;
  priority: AnalysisPriority;
  importance: string;
  required_improvement: string | null;
  direction: MetricDirection;
}

export interface CombinedScenario {
  label: string;
  metrics: LabeledMetric[];
  caveats: string[];
}

export interface SynergyItem {
  kind: string;
  title: string;
  description: string;
  magnitude_hint: string | null;
  supporting_metrics: string[];
}

export interface RiskItem {
  severity: AnalysisPriority;
  title: string;
  description: string;
  supporting_metrics: string[];
}

export interface AnalysisInsight {
  kind: InsightKind;
  text: string;
  related_metrics: string[];
  priority: AnalysisPriority;
}

export interface AnalysisConfidence {
  overall: number;
  metric_coverage: number;
  period_coverage: number | null;
  notes: string[];
}

export interface AnalysisResult {
  mode: AnalysisMode;
  primary_entity: EntitySnapshot | null;
  secondary_entity: EntitySnapshot | null;
  market_entity: EntitySnapshot | null;
  financial_health: AnalysisHealthScore | null;
  combined_scenario: CombinedScenario | null;
  metrics: LabeledMetric[];
  ratios: LabeledMetric[];
  comparisons: ComparisonRow[];
  gaps: GapItem[];
  synergies: SynergyItem[];
  risks: RiskItem[];
  strengths: string[];
  weaknesses: string[];
  opportunities: string[];
  insights: AnalysisInsight[];
  recommendations: AnalysisInsight[];
  summary_text: string;
  warnings: string[];
  confidence: AnalysisConfidence | null;
  domain_analysis?:
    | DomainAnalysisPayload
    | MergerDomainAnalysisPayload
    | BenchmarkDomainAnalysisPayload
    | null;
  metadata: {
    version: string;
    generated_at: string;
  };
}

export interface SubcategoryInfo {
  id: string;
  name: string;
  description: string;
}

export interface CanonicalFieldInfo {
  field_id: string;
  display_name: string;
  data_type: string;
  required: boolean;
  description: string;
}

export interface BusinessDomainDescriptor {
  domain_id: string;
  display_name: string;
  description: string;
  subcategories: SubcategoryInfo[];
  required_fields: CanonicalFieldInfo[];
  optional_fields: CanonicalFieldInfo[];
  terminology: Record<string, string>;
  kpi_names: string[];
}

export interface ColumnMappingItem {
  source_column: string;
  canonical_field: string | null;
  display_name: string | null;
  data_type: string;
  confidence: number;
  status: "mapped" | "ambiguous" | "unmapped" | "confirmed";
  candidates: Array<{
    canonical_field: string;
    display_name: string;
    confidence: number;
    reason: string;
  }>;
  sample_values: Array<string | number | boolean | null>;
  reason: string;
}

export interface ColumnMappingResult {
  domain: string;
  mappings: ColumnMappingItem[];
  field_to_column: Record<string, string>;
  ambiguous_columns: ColumnMappingItem[];
  unmapped_columns: string[];
  missing_required_fields: string[];
  missing_optional_fields: string[];
  needs_confirmation: boolean;
}

export interface MetricEvidenceItem {
  metric_id: string;
  metric_name: string;
  value: number | null;
  display_value: string;
  unit: string;
  formula: string;
  source_columns: string[];
  reporting_period: string | null;
  status: MetricStatus;
  status_label: string;
  assumptions: string[];
  data_limitations: string[];
}

export interface InvestmentEvaluation {
  decision: string;
  financial_justification: string;
  supporting_metrics: Record<string, number | null>;
  major_risks: string[];
  required_investment: number | null;
  expected_returns: Record<string, number | null>;
  npv: number | null;
  irr_pct: number | null;
  npv_irr_assumptions: string[];
  missing_information: string[];
  conditions_to_change: string[];
  capacity_assessment: Record<string, number | null>;
  confidence: string;
}

export interface ScenarioOutcome {
  scenario_name: string;
  description: string;
  status: "scenario";
  disclaimer: string;
  baseline: Record<string, number | null>;
  projected: Record<string, number | null>;
  deltas: Record<string, number | null>;
  assumptions: string[];
}

export interface AnalystReportSection {
  number: number;
  key: string;
  title: string;
  summary: string;
  bullets: string[];
  supporting_metrics: string[];
  status: string;
}

export interface DomainAnalysisPayload {
  domain: string;
  domain_display_name: string;
  subcategory: string | null;
  mapping: ColumnMappingResult;
  reporting_period: string | null;
  revenue_analysis: Record<string, unknown>;
  cost_analysis: Record<string, unknown>;
  profitability: Record<string, unknown> | null;
  cash_flow_analysis: Record<string, unknown>;
  project_performance: Array<Record<string, unknown>>;
  industry_kpis: MetricEvidenceItem[];
  risk_assessment: {
    overall_risk_level: string;
    risks: RiskItem[];
  } | null;
  investment_evaluation: InvestmentEvaluation | null;
  scenarios: ScenarioOutcome[];
  recommendations: Array<{
    title: string;
    action: string;
    financial_reasoning: string;
    priority: AnalysisPriority;
    related_metrics: string[];
  }>;
  opportunities: string[];
  strengths: string[];
  weaknesses: string[];
  analyst_report: {
    domain: string;
    domain_display_name: string;
    subcategory: string | null;
    sections: AnalystReportSection[];
  } | null;
  evidence: MetricEvidenceItem[];
  warnings: string[];
}

export interface DomainEntityProfile {
  display_name: string;
  domain?: string;
  domain_display_name?: string;
  subcategory?: string | null;
  reporting_period?: string | null;
  mapped_fields_count?: number;
  health_score: number | null;
  health_grade: string | null;
  revenue: number | null;
  net_profit: number | null;
  gross_margin_pct: number | null;
  net_margin_pct: number | null;
  roi_pct: number | null;
  operating_cash_flow: number | null;
  cash: number | null;
  debt: number | null;
  equity?: number | null;
  debt_to_equity?: number | null;
  entity_count?: number;
  project_count?: number;
  top_entity?: string | null;
  most_profitable_entity?: string | null;
  loss_making_entities?: string[];
  high_overrun_entities?: string[];
  risk_level: string | null;
  strengths?: string[];
  weaknesses?: string[];
  key_kpis?: MetricEvidenceItem[];
  industry_kpis?: MetricEvidenceItem[];
}

export interface MergerDomainComparisonRow {
  metric_id: string;
  display_name: string;
  category: "financial" | "cost" | "cash_flow" | "domain_kpi";
  unit: string;
  direction: MetricDirection | "neutral";
  primary_value: number | null;
  primary_display?: string;
  secondary_value: number | null;
  secondary_display?: string;
  combined_value: number | null;
  combined_display?: string;
  primary_status: string;
  secondary_status: string;
  combined_status: string;
  leader?: string;
  winner: "primary" | "secondary" | "tie" | "na";
}

export interface MergerRecommendationPayload {
  recommendation:
    | "STRONG MERGER POTENTIAL"
    | "MERGER WITH CAUTION"
    | "PARTNERSHIP PREFERRED"
    | "NOT RECOMMENDED"
    | "INSUFFICIENT DATA";
  confidence: string;
  rationale: string;
  supporting_evidence: string[];
  financial_feasibility?: {
    combined_net_margin_pct: number | null;
    combined_debt_to_equity: number | null;
    combined_roi_pct: number | null;
    combined_operating_cash_flow?: number | null;
    solvency_status: string;
  };
  key_questions_answered?: Array<{ question: string; answer: string }>;
  high_risk_count: number;
  material_synergy_count: number;
  missing_data: string[];
  conditions: string[];
}

export interface MergerDomainAnalysisPayload {
  analysis_mode: "merger_partnership_analysis";
  domain: string;
  domain_display_name: string;
  subcategory: string | null;
  deal_type: string;
  company_a_profile: DomainEntityProfile;
  company_b_profile: DomainEntityProfile;
  primary_profile?: DomainEntityProfile;
  secondary_profile?: DomainEntityProfile;
  mapping: ColumnMappingResult;
  secondary_mapping: ColumnMappingResult;
  domain_kpi_comparisons?: MergerDomainComparisonRow[];
  comparison_rows: MergerDomainComparisonRow[];
  synergies: SynergyItem[];
  risks: RiskItem[];
  merger_recommendation: MergerRecommendationPayload;
  key_questions_answered: Array<{ question: string; answer: string }>;
  analyst_report: {
    domain: string;
    domain_display_name: string;
    subcategory: string | null;
    sections: AnalystReportSection[];
  } | null;
  missing_metrics?: string[];
  warnings: string[];
}

export interface BenchmarkDomainComparisonRow {
  metric_id: string;
  display_name: string;
  category: "financial" | "cost" | "cash_flow" | "domain_kpi";
  unit: string;
  direction: MetricDirection | "neutral";
  importance?: string;
  priority?: AnalysisPriority;
  primary_value: number | null;
  primary_display?: string;
  primary_status?: string;
  competitor_value: number | null;
  competitor_display?: string;
  competitor_status?: string;
  peer_average: number | null;
  market_value: number | null;
  market_display?: string | null;
  extra_competitors?: Record<string, string>;
  peer_values: Record<string, number | null>;
  absolute_gap: number | null;
  percentage_gap: number | null;
  status: ComparisonStatus;
}

export interface ActionPlanItem {
  linked_gap_metric: string;
  metric_id: string;
  title?: string;
  linked_gap_detail?: string;
  current_value?: number | null;
  benchmark_value?: number | null;
  near_term_target?: number | null;
  percentage_gap?: number | null;
  priority: string;
  action: string;
}

export interface BenchmarkDomainAnalysisPayload {
  analysis_mode: "competitor_market_benchmark";
  domain: string;
  domain_display_name: string;
  subcategory: string | null;
  business_profile: DomainEntityProfile;
  competitor_profile: DomainEntityProfile;
  extra_competitor_profiles?: DomainEntityProfile[];
  primary_profile?: DomainEntityProfile;
  competitor_profiles: DomainEntityProfile[];
  market_profile?: DomainEntityProfile | null;
  mapping: ColumnMappingResult;
  competitor_mapping: ColumnMappingResult;
  domain_comparisons: BenchmarkDomainComparisonRow[];
  domain_gaps: Array<{
    metric_id: string;
    display_name: string;
    category: string;
    unit: string;
    direction: MetricDirection | "neutral";
    current_value: number | null;
    benchmark_value: number | null;
    absolute_gap: number | null;
    percentage_gap: number | null;
    near_term_target: number | null;
    long_term_target: number | null;
    priority: AnalysisPriority;
    importance: string;
  }>;
  performance_gaps?: {
    ahead_count: number;
    behind_count: number;
    ahead_areas: BenchmarkDomainComparisonRow[];
    behind_areas: BenchmarkDomainComparisonRow[];
    cost_inefficiencies: string[];
    profitability_gaps: string[];
    operational_weaknesses: string[];
    missing_metrics: string[];
  };
  competitive_advantages: string[];
  areas_requiring_improvement: string[];
  competitive_advantage_details?: {
    strong_financial_areas: string[];
    potential_advantages: string[];
    areas_requiring_improvement: string[];
    growth_opportunities: string[];
    disclaimer: string;
  };
  action_plan: {
    high_priority: ActionPlanItem[];
    medium_priority: ActionPlanItem[];
    long_term_strategic: ActionPlanItem[];
  };
  key_questions_answered: Array<{ question: string; answer: string }>;
  scope_disclaimer: string;
  analyst_report: {
    domain: string;
    domain_display_name: string;
    subcategory: string | null;
    sections: AnalystReportSection[];
  } | null;
  missing_metrics?: string[];
  warnings: string[];
}

export interface AnalysisOption {
  mode: AnalysisMode;
  title: string;
  description: string;
  requires: string[];
}

export interface AnalysisOptionsResponse {
  modes: AnalysisOption[];
}



// ===========================================================================
// Chatbot - Dataset Intelligence Assistant
// ===========================================================================
export type ChatRole = "user" | "assistant" | "system";

export type ChatIntent =
  | "dataset_overview"
  | "column_lookup"
  | "data_quality"
  | "period_range"
  | "metric_lookup"
  | "ratio_lookup"
  | "period_comparison"
  | "trend_analysis"
  | "financial_health"
  | "risk_analysis"
  | "strength_analysis"
  | "opportunity_analysis"
  | "weakness_analysis"
  | "recommendation"
  | "explanation"
  | "merger_overview"
  | "merger_metric"
  | "merger_synergy"
  | "merger_risk"
  | "merger_compatibility"
  | "competitor_comparison"
  | "market_benchmark"
  | "gap_analysis"
  | "roadmap"
  | "investment_decision"
  | "scenario_analysis"
  | "project_performance"
  | "cost_analysis"
  | "cash_flow_analysis"
  | "domain_report"
  | "forecast"
  | "cash_runway"
  | "period_extreme"
  | "greeting"
  | "help"
  | "unrelated"
  | "unsupported";

export type AnswerClassification =
  | "reported"
  | "calculated"
  | "estimated"
  | "scenario"
  | "unavailable"
  | "informational"
  | "refused";

export type ChatConfidence = "high" | "medium" | "low" | "none";

export type ChatEntityRef =
  | "primary"
  | "secondary"
  | "market"
  | "combined"
  | "unknown";

export interface ChatEvidence {
  label: string;
  value: number | null;
  display_value: string | null;
  unit: string | null;
  metric_id: string | null;
  period: string | null;
  entity: ChatEntityRef | null;
  entity_name: string | null;
  source: string | null;
  status: AnswerClassification;
}

export interface ChatCalculation {
  formula: string;
  result: number | null;
  inputs: Record<string, number | null>;
  explanation: string | null;
}

export interface ChatMessage {
  role: ChatRole;
  text: string;
  timestamp: string;
  intent: ChatIntent | null;
  classification: AnswerClassification | null;
  confidence: ChatConfidence | null;
  evidence: ChatEvidence[];
  calculations: ChatCalculation[];
}

export interface ChatContextInfo {
  dataset_id: string | null;
  dataset_name: string | null;
  analysis_mode: string | null;
  secondary_dataset_id: string | null;
  secondary_dataset_name: string | null;
  market_dataset_id: string | null;
  market_dataset_name: string | null;
  business_domain?: string | null;
}

export interface ChatResponse {
  session_id: string;
  message_id: string;
  answer: string;
  intent: ChatIntent;
  classification: AnswerClassification;
  confidence: ChatConfidence;
  evidence: ChatEvidence[];
  calculations: ChatCalculation[];
  context: ChatContextInfo | null;
  suggested_followups: string[];
  warnings: string[];
  used_context: boolean;
  generated_at: string;
  version: string;
}

export interface ChatQueryPayload {
  message: string;
  session_id?: string | null;
  dataset_id?: string | null;
  analysis_mode?: string | null;
  secondary_dataset_id?: string | null;
  market_dataset_id?: string | null;
  primary_display_name?: string | null;
  secondary_display_name?: string | null;
  market_display_name?: string | null;
  business_domain?: string | null;
}

export interface ChatSessionResponse {
  session_id: string;
  dataset_id: string | null;
  analysis_mode: string | null;
  secondary_dataset_id: string | null;
  market_dataset_id: string | null;
  messages: ChatMessage[];
}

export interface ChatSuggestionsResponse {
  suggestions: string[];
}

export interface ChatSuggestionsPayload {
  dataset_id: string;
  analysis_mode?: string | null;
  secondary_dataset_id?: string | null;
  market_dataset_id?: string | null;
  business_domain?: string | null;
  last_intent?: string | null;
  limit?: number;
}

// ---------------------------------------------------------------------------
// AI analyst (Groq agents)
// ---------------------------------------------------------------------------
export interface AIStatus {
  enabled: boolean;
  provider: string;
  models: string[];
  chat_enabled: boolean;
  setup_hint: string | null;
}

export interface AIKeyField {
  field: string;
  meaning: string;
  why_it_matters: string;
}

/** Output of the Data Understanding agent. */
export interface AIUnderstanding {
  business_summary: string;
  revenue_model: string;
  industry: string;
  what_a_row_is: string;
  entities: string;
  time_coverage: string;
  key_fields: AIKeyField[];
  how_to_read_totals: string;
  data_caveats: string[];
}

export type AIVerdict = "strong" | "stable" | "mixed" | "weak" | "critical";

/** Output of the Financial Analyst agent. */
export interface AIReport {
  headline: string;
  verdict: AIVerdict;
  verdict_reason: string;
  executive_summary: string;
  key_numbers: { label: string; value: string; meaning: string }[];
  story: { title: string; explanation: string }[];
  working_well: { point: string; evidence: string }[];
  needs_attention: { point: string; evidence: string; why_it_matters: string; severity: AnalysisPriority }[];
  actions: { action: string; why: string; expected_impact: string; priority: AnalysisPriority; timeframe: string }[];
  questions_to_ask: string[];
  limitations: string[];
}

export interface AIExplanation {
  mode: AnalysisMode;
  understanding: AIUnderstanding;
  report: AIReport;
  meta: {
    provider: string;
    models: string[];
    generated_at: string;
    duration_ms: number;
    cached: boolean;
    grounding: { numbers_checked: number; unverified: string[]; grounded: boolean };
  };
}

// ---------------------------------------------------------------------------
// Solutions for weaknesses & risks (POST /analysis/solutions)
// ---------------------------------------------------------------------------
export type SolutionLevel = "low" | "medium" | "high";

export interface SolutionProjection {
  revenue: number | null;
  net_profit: number | null;
  net_margin: number | null;
  profit_delta: number | null;
  one_off_cash: number | null;
  first_year_cash: number | null;
  upfront_cost: number | null;
  operating_cash_flow: number | null;
  free_cash_flow: number | null;
  current_ratio: number | null;
  debt_to_equity: number | null;
  interest_coverage: number | null;
}

export interface SolutionTimelinePoint {
  month: number;
  cumulative_gain: number;
  net_margin: number | null;
}

export interface SolutionOption {
  id: string;
  title: string;
  summary: string;
  steps: string[];
  assumptions: string[];
  downside: string;
  effort: SolutionLevel;
  cost: SolutionLevel;
  risk: SolutionLevel;
  timeframe_months: number;
  kpi_after: number | null;
  gap_closed_pct: number | null;
  projected: SolutionProjection;
  scores: { impact: number; speed: number; ease: number; safety: number; overall: number };
  payback_month: number | null;
  timeline: SolutionTimelinePoint[];
}

export interface SolutionKpi {
  id: string;
  label: string;
  unit: "percent" | "ratio" | "currency";
  direction: "higher" | "lower";
  current: number | null;
  healthy: number | null;
  healthy_text: string;
}

export interface SolutionIssue {
  id: string;
  source: "weakness" | "risk";
  title: string;
  description: string;
  severity: AnalysisPriority;
  category: string;
  category_label: string;
  duplicate_of: string | null;
  kpi: SolutionKpi;
  explanation: { what: string; why_it_matters: string; causes: string[]; if_ignored: string };
  options: SolutionOption[];
  recommended: string;
  recommendation: { why: string; first_steps: string[]; watch: string[]; pair_with: string | null };
  combined: {
    title: string;
    option_ids: string[];
    kpi_after: number | null;
    projected: SolutionProjection;
    payback_month: number | null;
    timeline: SolutionTimelinePoint[];
  } | null;
}

export interface SolutionPlans {
  basis: string;
  months: number | null;
  baseline: SolutionProjection;
  notes: string[];
  disclaimer: string;
  issues: SolutionIssue[];
}

