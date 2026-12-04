"""Centralized Business Domain Intelligence Service.

Single shared engine used across ALL THREE FinSight analysis modes:
  1. Self Analysis
  2. Merger & Partnership Analysis
  3. Competitor & Market Benchmarking

Responsibilities:
  - Centralized domain resolution, validation, and mismatch detection
  - Unified domain analyzer execution across single or multiple datasets
  - Industry-specific KPI comparison matrices (never fabricating missing values)
  - Domain-aware Merger & Partnership evaluation (synergies, risks, 5-tier recommendation, 9-section report)
  - Domain-aware Competitor Benchmarking (KPI gaps, competitive advantages, gap-linked action plan, 9-section report)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from app.analysis.domain_detector import detect_business_domain
from app.analysis.domain_registry import (
    BusinessDomain,
    get_domain,
    normalize_domain_id,
)
from app.analysis.domains.base import DomainAnalysisResult
from app.analysis.domains.factory import get_domain_analyzer
from app.analysis.evidence_generator import (
    AnalystReport,
    AnalystReportSection,
    format_metric_display,
)
from app.analysis.financial_calculator import safe_div, safe_float, safe_pct
from app.analysis.types import (
    MetricStatus,
    Priority,
    RiskItem,
    SynergyItem,
)


# ---------------------------------------------------------------------------
# Merger Recommendation Tiers (Section 3E)
# ---------------------------------------------------------------------------
MERGER_STRONG = "STRONG MERGER POTENTIAL"
MERGER_CAUTION = "MERGER WITH CAUTION"
MERGER_PARTNERSHIP = "PARTNERSHIP PREFERRED"
MERGER_NOT_RECOMMENDED = "NOT RECOMMENDED"
MERGER_INSUFFICIENT_DATA = "INSUFFICIENT DATA"
MERGER_INSUFFICIENT = MERGER_INSUFFICIENT_DATA


def _profile_col_names(profile: Optional[Dict[str, Any]]) -> List[str]:
    return [
        c.get("name")
        for c in (profile or {}).get("column_profiles") or []
        if isinstance(c, dict) and c.get("name")
    ]


def resolve_domain_for_datasets(
    business_domain: Optional[str],
    business_subcategory: Optional[str],
    *dataset_bundles: Tuple[Dict[str, Any], Optional[pd.DataFrame]],
) -> Tuple[BusinessDomain, Optional[str], List[str]]:
    """Resolve one consistent BusinessDomain & subcategory across 1..N datasets.

    Priority:
      1. Explicit user-selected ``business_domain``
      2. Saved ``metadata.business_domain`` on primary (or subsequent) dataset
      3. Auto-detection from column names & filename via ``detect_business_domain``
    Also checks for domain mismatch and incompatible reporting periods.
    """
    explicit = normalize_domain_id(business_domain)
    meta_dom: Optional[BusinessDomain] = None
    meta_sub: Optional[str] = None
    all_cols: List[str] = []
    first_fname: Optional[str] = None

    for idx, (row, _df) in enumerate(dataset_bundles):
        if not row:
            continue
        meta = row.get("metadata") or {}
        if idx == 0:
            first_fname = row.get("original_filename")
        if meta_dom is None:
            meta_dom = normalize_domain_id(meta.get("business_domain"))
        if meta_sub is None and meta.get("business_subcategory"):
            meta_sub = meta.get("business_subcategory")
        all_cols.extend(_profile_col_names(row.get("profile")))

    if explicit is not None:
        resolved = explicit
    elif meta_dom is not None:
        resolved = meta_dom
    else:
        resolved = detect_business_domain(all_cols, filename=first_fname).suggested_domain

    resolved_sub = business_subcategory or meta_sub

    warnings: List[str] = []
    if resolved != BusinessDomain.GENERAL_BUSINESS:
        for idx, (row, _df) in enumerate(dataset_bundles):
            if not row:
                continue
            cols = _profile_col_names(row.get("profile"))
            if not cols:
                continue
            det = detect_business_domain(cols, filename=row.get("original_filename"))
            if (
                det.suggested_domain != resolved
                and det.suggested_domain != BusinessDomain.GENERAL_BUSINESS
                and det.confidence >= 0.72
            ):
                label = "Primary dataset" if idx == 0 else f"Dataset #{idx + 1}"
                warnings.append(
                    f"Domain mismatch notice: {label} ('{row.get('original_filename', '')}') "
                    f"strongly matches '{get_domain(det.suggested_domain).display_name}' "
                    f"({det.reason}) while '{get_domain(resolved).display_name}' is selected. "
                    "Verify the selected business domain if expected industry KPIs are missing."
                )

    return resolved, resolved_sub, warnings


def merge_domain_labeled_metrics(
    extraction: Any,
    domain_res: DomainAnalysisResult,
) -> List[Any]:
    """Backfill missing base metrics in ``extraction`` from ``domain_res.labeled_metrics``.

    Never overwrites existing reported metrics in ``extraction.value_map``, and only
    adds REPORTED/ESTIMATED metrics (or full backfill when generic extractor found none)
    to ``result.metrics`` so provenance invariants remain intact.
    """
    had_generic = bool(extraction.metrics)
    merged = list(extraction.metrics)
    present_ids = {m.metric_id for m in merged if m.value is not None}
    for lm in domain_res.labeled_metrics:
        if lm.value is None:
            continue
        if lm.metric_id not in extraction.value_map:
            extraction.value_map[lm.metric_id] = lm.value
        if lm.metric_id not in present_ids and (
            not had_generic or lm.status in (MetricStatus.REPORTED, MetricStatus.ESTIMATED)
        ):
            merged.append(lm)
            present_ids.add(lm.metric_id)
    return merged


def run_domain_profile(
    domain: BusinessDomain | str,
    *,
    row: Dict[str, Any],
    df: Optional[pd.DataFrame],
    subcategory: Optional[str] = None,
    mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
    investment_params: Optional[Dict[str, Any]] = None,
) -> DomainAnalysisResult:
    """Run the centralized domain analyzer for one dataset bundle."""
    meta = row.get("metadata") or {}
    overrides = mapping_overrides if mapping_overrides is not None else meta.get("column_mapping")
    sub = subcategory or meta.get("business_subcategory")
    analyzer = get_domain_analyzer(domain)
    return analyzer.analyze(
        profile=row.get("profile") or {},
        df=df,
        subcategory=sub,
        mapping_overrides=overrides,
        investment_params=investment_params,
    )


# ---------------------------------------------------------------------------
# Declarative Domain KPI Comparison Specifications (Shared across Merger & Benchmark)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DomainKpiSpec:
    key: str
    display_name: str
    unit: str  # "currency" | "percent" | "ratio" | "count" | "days" | "area"
    direction: str  # "higher_better" | "lower_better" | "neutral"
    category: str  # "financial" | "domain_kpi" | "cost" | "cash_flow"
    additive: bool = False
    importance: str = "medium"  # "high" | "medium" | "low"


_COMMON_TAIL_SPECS: Tuple[DomainKpiSpec, ...] = (
    DomainKpiSpec("gross_margin_pct", "Gross Profit Margin", "percent", "higher_better", "financial", False, "medium"),
    DomainKpiSpec("net_profit", "Net Profit", "currency", "higher_better", "financial", True, "high"),
    DomainKpiSpec("net_margin_pct", "Net Profit Margin", "percent", "higher_better", "financial", False, "high"),
    DomainKpiSpec("roi_pct", "Return on Investment (ROI)", "percent", "higher_better", "financial", False, "high"),
    DomainKpiSpec("operating_cash_flow", "Operating Cash Flow", "currency", "higher_better", "cash_flow", True, "high"),
    DomainKpiSpec("cash", "Cash & Equivalents", "currency", "higher_better", "cash_flow", True, "medium"),
    DomainKpiSpec("debt", "Total Debt", "currency", "lower_better", "financial", True, "high"),
    DomainKpiSpec("equity", "Equity / Capital", "currency", "higher_better", "financial", True, "low"),
)

_DOMAIN_KPI_SPECS: Dict[BusinessDomain, Tuple[DomainKpiSpec, ...]] = {
    BusinessDomain.REAL_ESTATE: (
        DomainKpiSpec("revenue", "Total Property Sales / Revenue", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("booking_revenue", "Booking Revenue", "currency", "higher_better", "domain_kpi", True, "medium"),
        DomainKpiSpec("realized_revenue", "Realized Revenue", "currency", "higher_better", "domain_kpi", True, "medium"),
        DomainKpiSpec("collected_cash", "Collected Cash", "currency", "higher_better", "cash_flow", True, "high"),
        DomainKpiSpec("pending_customer_payments", "Pending Customer Payments", "currency", "lower_better", "cash_flow", True, "medium"),
        DomainKpiSpec("land_cost", "Land Acquisition Cost", "currency", "neutral", "cost", True, "medium"),
        DomainKpiSpec("construction_cost", "Construction Cost", "currency", "lower_better", "cost", True, "high"),
        DomainKpiSpec("total_expenses", "Total Project Expenditure", "currency", "lower_better", "cost", True, "medium"),
        DomainKpiSpec("revenue_per_project", "Revenue per Project", "currency", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("profit_per_project", "Profit per Project", "currency", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("revenue_per_unit", "Revenue per Unit", "currency", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("profit_per_unit", "Profit per Unit", "currency", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("revenue_per_sqft", "Revenue per Sq Ft", "currency", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("cost_per_sqft", "Construction Cost per Sq Ft", "currency", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("profit_per_sqft", "Profit per Sq Ft", "currency", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("collection_rate_pct", "Cash Collection Rate", "percent", "higher_better", "cash_flow", False, "high"),
        DomainKpiSpec("budget_variance_pct", "Budget Variance / Overrun", "percent", "lower_better", "cost", False, "high"),
        DomainKpiSpec("total_units", "Total Units", "count", "neutral", "domain_kpi", True, "low"),
        DomainKpiSpec("units_sold", "Units Sold", "count", "higher_better", "domain_kpi", True, "medium"),
        DomainKpiSpec("units_remaining", "Unsold Inventory (Units)", "count", "lower_better", "domain_kpi", True, "high"),
        DomainKpiSpec("total_sqft", "Total Area (Sq Ft)", "area", "neutral", "domain_kpi", True, "low"),
        *_COMMON_TAIL_SPECS,
    ),
    BusinessDomain.RETAIL: (
        DomainKpiSpec("revenue", "Total Retail Sales", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("cogs", "COGS / Merchandise Cost", "currency", "lower_better", "cost", True, "medium"),
        DomainKpiSpec("inventory", "Inventory Value", "currency", "neutral", "domain_kpi", True, "low"),
        DomainKpiSpec("sales_growth_pct", "Sales Growth", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("inventory_turnover", "Inventory Turnover", "ratio", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("stock_age_days", "Stock Ageing (Days)", "days", "lower_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("average_transaction_value", "Average Transaction Value", "currency", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("customer_acquisition_cost", "Customer Acquisition Cost (CAC)", "currency", "lower_better", "domain_kpi", False, "medium"),
        *_COMMON_TAIL_SPECS,
    ),
    BusinessDomain.MANUFACTURING: (
        DomainKpiSpec("revenue", "Production Sales Revenue", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("raw_material_cost", "Raw Material Cost", "currency", "lower_better", "cost", True, "medium"),
        DomainKpiSpec("labour_cost", "Direct Labour Cost", "currency", "lower_better", "cost", True, "medium"),
        DomainKpiSpec("production_cost", "Total Production Cost", "currency", "lower_better", "cost", True, "high"),
        DomainKpiSpec("units_produced", "Units Produced", "count", "higher_better", "domain_kpi", True, "medium"),
        DomainKpiSpec("cost_per_unit", "Cost per Unit", "currency", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("capacity_utilization_pct", "Capacity Utilization", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("production_efficiency_pct", "Production Efficiency (Yield)", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("scrap_rate_pct", "Scrap & Wastage Rate", "percent", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("contribution_margin_pct", "Contribution Margin", "percent", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("inventory_turnover", "Inventory Turnover", "ratio", "higher_better", "domain_kpi", False, "medium"),
        *_COMMON_TAIL_SPECS,
    ),
    BusinessDomain.IT_SERVICES: (
        DomainKpiSpec("revenue", "Total Revenue", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("mrr", "Monthly Recurring Revenue (MRR)", "currency", "higher_better", "domain_kpi", True, "high"),
        DomainKpiSpec("arr", "Annual Recurring Revenue (ARR)", "currency", "higher_better", "domain_kpi", True, "high"),
        DomainKpiSpec("recurring_revenue_share_pct", "Recurring Revenue Share", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("retention_rate_pct", "Customer Retention Rate", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("churn_rate_pct", "Customer Churn Rate", "percent", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("employee_utilization_pct", "Employee Utilization", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("top_customer_concentration_pct", "Top Client Concentration", "percent", "lower_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("operating_margin_pct", "Operating Margin", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("customers", "Active Customers", "count", "higher_better", "domain_kpi", True, "medium"),
        DomainKpiSpec("employees", "Headcount / Engineers", "count", "neutral", "domain_kpi", True, "low"),
        *_COMMON_TAIL_SPECS,
    ),
    BusinessDomain.HEALTHCARE: (
        DomainKpiSpec("revenue", "Clinical & Patient Revenue", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("patients", "Patient Visits / Admissions", "count", "higher_better", "domain_kpi", True, "medium"),
        DomainKpiSpec("revenue_per_patient", "Revenue per Patient", "currency", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("avg_treatment_cost", "Average Treatment Cost", "currency", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("staff_cost_pct", "Staff Cost % of Revenue", "percent", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("bed_occupancy_pct", "Bed Occupancy Rate", "percent", "higher_better", "domain_kpi", False, "high"),
        *_COMMON_TAIL_SPECS,
    ),
    BusinessDomain.HOSPITALITY: (
        DomainKpiSpec("revenue", "Total Hospitality Revenue", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("room_revenue", "Room Revenue", "currency", "higher_better", "domain_kpi", True, "medium"),
        DomainKpiSpec("occupancy_rate_pct", "Occupancy Rate", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("adr", "Average Daily Rate (ADR)", "currency", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("revpar", "Revenue per Available Room (RevPAR)", "currency", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("revenue_per_guest", "Revenue per Guest", "currency", "higher_better", "domain_kpi", False, "medium"),
        *_COMMON_TAIL_SPECS,
    ),
    BusinessDomain.TRADING: (
        DomainKpiSpec("revenue", "Total Trading Sales", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("purchase_cost", "Purchase & Procurement Cost", "currency", "lower_better", "cost", True, "medium"),
        DomainKpiSpec("gross_trading_margin_pct", "Gross Trading Margin", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("sales_realization_pct", "Sales Realization Rate", "percent", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("inventory_turnover", "Inventory Turnover", "ratio", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("debtor_days", "Debtor Days (DSO)", "days", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("creditor_days", "Creditor Days (DPO)", "days", "neutral", "domain_kpi", False, "low"),
        DomainKpiSpec("working_capital", "Working Capital", "currency", "higher_better", "cash_flow", True, "medium"),
        *_COMMON_TAIL_SPECS,
    ),
    BusinessDomain.GENERAL_BUSINESS: (
        DomainKpiSpec("revenue", "Revenue", "currency", "higher_better", "financial", True, "high"),
        DomainKpiSpec("cogs", "Direct Costs / COGS", "currency", "lower_better", "cost", True, "medium"),
        DomainKpiSpec("operating_expenses", "Operating Expenses", "currency", "lower_better", "cost", True, "medium"),
        DomainKpiSpec("current_ratio", "Current Ratio", "ratio", "higher_better", "domain_kpi", False, "high"),
        DomainKpiSpec("debt_to_equity", "Debt-to-Equity", "ratio", "lower_better", "domain_kpi", False, "high"),
        DomainKpiSpec("roa", "Return on Assets (ROA)", "percent", "higher_better", "domain_kpi", False, "medium"),
        DomainKpiSpec("roe", "Return on Equity (ROE)", "percent", "higher_better", "domain_kpi", False, "high"),
        *_COMMON_TAIL_SPECS,
    ),
}


def _extract_metric_map(res: DomainAnalysisResult) -> Tuple[Dict[str, Optional[float]], Dict[str, str]]:
    """Build a unified {metric_key: value} and {metric_key: status} map from DomainAnalysisResult."""
    vals: Dict[str, Optional[float]] = {}
    statuses: Dict[str, str] = {}

    for k, v in res.extraction.values.items():
        fv = safe_float(v)
        if fv is not None:
            vals[k] = fv
            statuses[k] = MetricStatus.REPORTED.value

    if res.profitability:
        p = res.profitability
        for k, v in (
            ("revenue", p.revenue),
            ("direct_costs", p.direct_costs),
            ("total_expenses", p.total_expenses),
            ("gross_profit", p.gross_profit),
            ("gross_margin_pct", p.gross_margin_pct),
            ("net_profit", p.net_profit),
            ("net_margin_pct", p.net_margin_pct),
            ("roi_pct", p.roi_pct),
            ("break_even_sales_revenue", p.break_even_sales_revenue),
        ):
            fv = safe_float(v)
            if fv is not None:
                vals.setdefault(k, fv)
                statuses.setdefault(k, MetricStatus.CALCULATED.value)

    for kpi in res.industry_kpis:
        fv = safe_float(kpi.value)
        if fv is not None:
            vals[kpi.metric_id] = fv
            statuses[kpi.metric_id] = kpi.status.value

    for bucket in (res.revenue_analysis, res.cost_analysis, res.cash_flow_analysis):
        for k, v in (bucket or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                fv = safe_float(v)
                if fv is not None:
                    vals.setdefault(k, fv)
                    statuses.setdefault(k, MetricStatus.CALCULATED.value)

    if res.domain == BusinessDomain.REAL_ESTATE:
        proj_count = len(res.project_performance)
        rev = vals.get("revenue")
        np_val = vals.get("net_profit")
        if proj_count > 0:
            if rev is not None and "revenue_per_project" not in vals:
                vals["revenue_per_project"] = safe_div(rev, proj_count)
                statuses["revenue_per_project"] = MetricStatus.CALCULATED.value
            if np_val is not None:
                vals["profit_per_project"] = safe_div(np_val, proj_count)
                statuses["profit_per_project"] = MetricStatus.CALCULATED.value
        tu = vals.get("total_units")
        us = vals.get("units_sold")
        if "units_remaining" not in vals and tu is not None and us is not None:
            vals["units_remaining"] = max(0.0, tu - us)
            statuses["units_remaining"] = MetricStatus.CALCULATED.value

    return vals, statuses


def _compute_combined_domain_map(
    domain: BusinessDomain,
    a_vals: Dict[str, Optional[float]],
    b_vals: Dict[str, Optional[float]],
    a_res: DomainAnalysisResult,
    b_res: DomainAnalysisResult,
) -> Dict[str, Optional[float]]:
    """Compute truthful SCENARIO values for additive bases + recalculated domain KPIs."""
    specs = _DOMAIN_KPI_SPECS.get(domain, _DOMAIN_KPI_SPECS[BusinessDomain.GENERAL_BUSINESS])
    comb: Dict[str, Optional[float]] = {}
    for sp in specs:
        if sp.additive:
            va = a_vals.get(sp.key)
            vb = b_vals.get(sp.key)
            if va is not None and vb is not None:
                comb[sp.key] = va + vb

    rev = comb.get("revenue")
    gp = comb.get("gross_profit")
    if gp is None and rev is not None:
        dc_a = a_vals.get("direct_costs") or a_vals.get("cogs") or a_vals.get("construction_cost")
        dc_b = b_vals.get("direct_costs") or b_vals.get("cogs") or b_vals.get("construction_cost")
        if dc_a is not None or dc_b is not None:
            gp = rev - ((dc_a or 0.0) + (dc_b or 0.0))
            comb["gross_profit"] = gp
    comb["gross_margin_pct"] = safe_pct(gp, rev)

    np_val = comb.get("net_profit")
    tot_exp = comb.get("total_expenses")
    if np_val is None and rev is not None and tot_exp is not None:
        np_val = rev - tot_exp
        comb["net_profit"] = np_val
    comb["net_margin_pct"] = safe_pct(np_val, rev)

    inv_base = comb.get("equity") or tot_exp
    comb["roi_pct"] = safe_pct(np_val, inv_base) if (inv_base and inv_base > 0) else None

    if domain == BusinessDomain.REAL_ESTATE:
        proj_cnt = len(a_res.project_performance) + len(b_res.project_performance)
        if proj_cnt > 0:
            comb["revenue_per_project"] = safe_div(rev, proj_cnt)
            comb["profit_per_project"] = safe_div(np_val, proj_cnt)
        units_denom = comb.get("units_sold") or comb.get("total_units")
        comb["revenue_per_unit"] = safe_div(rev, units_denom)
        comb["profit_per_unit"] = safe_div(np_val, units_denom)
        sqft = comb.get("total_sqft")
        comb["revenue_per_sqft"] = safe_div(rev, sqft)
        comb["cost_per_sqft"] = safe_div(tot_exp or comb.get("construction_cost"), sqft)
        comb["profit_per_sqft"] = safe_div(np_val, sqft)
        booking = comb.get("booking_revenue") or rev
        comb["collection_rate_pct"] = safe_pct(comb.get("collected_cash"), booking)
        est_a = a_vals.get("estimated_cost")
        est_b = b_vals.get("estimated_cost")
        act_a = a_vals.get("actual_expenditure") or a_vals.get("total_expenses")
        act_b = b_vals.get("actual_expenditure") or b_vals.get("total_expenses")
        if est_a is not None and est_b is not None and act_a is not None and act_b is not None:
            est_tot = est_a + est_b
            act_tot = act_a + act_b
            if est_tot > 0:
                comb["budget_variance_pct"] = (act_tot - est_tot) / est_tot * 100.0
        if comb.get("units_remaining") is None and comb.get("total_units") is not None and comb.get("units_sold") is not None:
            comb["units_remaining"] = max(0.0, comb["total_units"] - comb["units_sold"])

    elif domain == BusinessDomain.RETAIL:
        comb["inventory_turnover"] = safe_div(comb.get("cogs"), comb.get("inventory"))
        if comb.get("inventory_turnover") and comb["inventory_turnover"] > 0:
            comb["stock_age_days"] = 365.0 / comb["inventory_turnover"]

    elif domain == BusinessDomain.MANUFACTURING:
        comb["cost_per_unit"] = safe_div(comb.get("production_cost"), comb.get("units_produced"))

    elif domain == BusinessDomain.IT_SERVICES:
        rec = comb.get("arr") or comb.get("mrr")
        comb["recurring_revenue_share_pct"] = safe_pct(rec, rev)

    elif domain == BusinessDomain.HEALTHCARE:
        comb["revenue_per_patient"] = safe_div(rev, comb.get("patients"))

    elif domain == BusinessDomain.TRADING:
        pur = comb.get("purchase_cost")
        if rev is not None and pur is not None:
            comb["gross_trading_margin_pct"] = safe_pct(rev - pur, rev)
        comb["inventory_turnover"] = safe_div(pur, comb.get("inventory"))

    elif domain == BusinessDomain.GENERAL_BUSINESS:
        comb["debt_to_equity"] = safe_div(comb.get("debt"), comb.get("equity"))
        comb["roe"] = safe_pct(np_val, comb.get("equity"))

    return {k: safe_float(v) for k, v in comb.items() if safe_float(v) is not None}


def _classify_direction_status(
    primary: Optional[float],
    benchmark: Optional[float],
    direction: str,
) -> str:
    if primary is None or benchmark is None:
        return "na"
    if primary == benchmark:
        return "level"
    if direction == "higher_better":
        return "ahead" if primary > benchmark else "behind"
    if direction == "lower_better":
        return "ahead" if primary < benchmark else "behind"
    return "level"


def _entity_profile_summary(
    name: str,
    res: DomainAnalysisResult,
    vals: Dict[str, Optional[float]],
) -> Dict[str, Any]:
    prof = res.profitability
    return {
        "display_name": name,
        "domain": res.domain.value,
        "domain_display_name": res.domain_display_name,
        "subcategory": res.subcategory,
        "reporting_period": res.extraction.reporting_period,
        "row_count": res.extraction.row_count,
        "mapped_fields_count": len(res.extraction.mapping.field_to_column),
        "missing_required_fields": res.extraction.mapping.missing_required_fields,
        "health_score": res.health_score.overall_score if res.health_score else None,
        "health_grade": res.health_score.grade if res.health_score else None,
        "revenue": prof.revenue if prof else vals.get("revenue"),
        "net_profit": prof.net_profit if prof else vals.get("net_profit"),
        "gross_margin_pct": prof.gross_margin_pct if prof else vals.get("gross_margin_pct"),
        "net_margin_pct": prof.net_margin_pct if prof else vals.get("net_margin_pct"),
        "roi_pct": prof.roi_pct if prof else vals.get("roi_pct"),
        "operating_cash_flow": vals.get("operating_cash_flow"),
        "cash": vals.get("cash"),
        "debt": vals.get("debt"),
        "equity": vals.get("equity"),
        "entity_count": len(res.project_performance),
        "top_entity": prof.most_profitable_entity if prof else None,
        "loss_making_entities": prof.loss_making_entities if prof else [],
        "risk_level": res.risk_assessment.overall_risk_level if res.risk_assessment else "LOW",
        "key_kpis": [k.to_dict() for k in res.industry_kpis if k.value is not None],
    }


# ---------------------------------------------------------------------------
# MERGER & PARTNERSHIP DOMAIN INTELLIGENCE (Section 3 & Section 6)
# ---------------------------------------------------------------------------
def evaluate_domain_merger(
    *,
    domain: BusinessDomain,
    subcategory: Optional[str],
    primary_name: str,
    secondary_name: str,
    primary_res: DomainAnalysisResult,
    secondary_res: DomainAnalysisResult,
    deal_type: Optional[str] = None,
    mismatch_warnings: Optional[List[str]] = None,
) -> Dict[str, Any]:
    domain_def = get_domain(domain)
    a_vals, a_stat = _extract_metric_map(primary_res)
    b_vals, b_stat = _extract_metric_map(secondary_res)
    comb_vals = _compute_combined_domain_map(domain, a_vals, b_vals, primary_res, secondary_res)

    specs = _DOMAIN_KPI_SPECS.get(domain, _DOMAIN_KPI_SPECS[BusinessDomain.GENERAL_BUSINESS])
    kpi_comparisons: List[Dict[str, Any]] = []
    missing_metrics: List[str] = []

    for sp in specs:
        va = a_vals.get(sp.key)
        vb = b_vals.get(sp.key)
        vc = comb_vals.get(sp.key)
        if va is None and vb is None:
            missing_metrics.append(sp.display_name)
            continue
        leader = "na"
        winner = "na"
        if va is not None and vb is not None:
            if va == vb or sp.direction == "neutral":
                leader = "tie"
                winner = "tie"
            elif sp.direction == "lower_better":
                is_a = va < vb
                leader = primary_name if is_a else secondary_name
                winner = "primary" if is_a else "secondary"
            else:
                is_a = va > vb
                leader = primary_name if is_a else secondary_name
                winner = "primary" if is_a else "secondary"

        kpi_comparisons.append(
            {
                "metric_id": sp.key,
                "display_name": sp.display_name,
                "unit": sp.unit,
                "category": sp.category,
                "direction": sp.direction,
                "primary_value": va,
                "primary_display": format_metric_display(va, sp.unit),
                "primary_status": a_stat.get(sp.key, MetricStatus.UNAVAILABLE.value),
                "secondary_value": vb,
                "secondary_display": format_metric_display(vb, sp.unit),
                "secondary_status": b_stat.get(sp.key, MetricStatus.UNAVAILABLE.value),
                "combined_value": vc,
                "combined_display": format_metric_display(vc, sp.unit) if vc is not None else "Not directly additive",
                "combined_status": MetricStatus.SCENARIO.value if vc is not None else MetricStatus.UNAVAILABLE.value,
                "leader": leader,
                "winner": winner,
            }
        )

    # ---- Domain-Specific Synergies ----------------------------------------
    domain_synergies: List[SynergyItem] = []
    if domain == BusinessDomain.REAL_ESTATE:
        land_a, land_b = a_vals.get("land_cost"), b_vals.get("land_cost")
        if land_a is not None or land_b is not None:
            domain_synergies.append(
                SynergyItem(
                    kind="cost",
                    title="Land bank & development pipeline synergy",
                    description=(
                        f"{primary_name} land deployment ({format_metric_display(land_a, 'currency')}) and "
                        f"{secondary_name} ({format_metric_display(land_b, 'currency')}) create joint development "
                        "optionality — allowing capital-efficient JV phasing instead of fresh land purchases."
                    ),
                    magnitude_hint="material" if (land_a and land_b) else "small",
                    supporting_metrics=["land_cost"],
                )
            )
        con_a, con_b = a_vals.get("construction_cost"), b_vals.get("construction_cost")
        if con_a is not None and con_b is not None:
            domain_synergies.append(
                SynergyItem(
                    kind="cost",
                    title="Construction procurement & contractor scale",
                    description=(
                        f"Combined construction spend of {format_metric_display(con_a + con_b, 'currency')} "
                        "supports bulk material procurement (steel, cement, MEP) and unified contractor rate negotiation."
                    ),
                    magnitude_hint="material",
                    supporting_metrics=["construction_cost"],
                )
            )
        rem_a, rem_b = a_vals.get("units_remaining"), b_vals.get("units_remaining")
        coll_a, coll_b = a_vals.get("collection_rate_pct"), b_vals.get("collection_rate_pct")
        if (rem_a or rem_b) and (coll_a is not None or coll_b is not None):
            domain_synergies.append(
                SynergyItem(
                    kind="revenue",
                    title="Sales channel & inventory absorption complementarity",
                    description=(
                        "Combining broker networks and buyer pipelines can accelerate liquidation of "
                        f"combined unsold inventory ({format_metric_display((rem_a or 0) + (rem_b or 0), 'count')} units)."
                    ),
                    magnitude_hint="small",
                    supporting_metrics=["units_remaining", "collection_rate_pct"],
                )
            )
    elif domain == BusinessDomain.RETAIL:
        if a_vals.get("inventory") is not None and b_vals.get("inventory") is not None:
            domain_synergies.append(
                SynergyItem(
                    kind="cost",
                    title="Merchandise purchasing & supply-chain consolidation",
                    description="Combined inventory scale supports stronger vendor rebates and shared warehousing/logistics.",
                    magnitude_hint="material",
                    supporting_metrics=["inventory", "cogs"],
                )
            )
    elif domain == BusinessDomain.MANUFACTURING:
        u_a, u_b = a_vals.get("capacity_utilization_pct"), b_vals.get("capacity_utilization_pct")
        if u_a is not None and u_b is not None and abs(u_a - u_b) >= 10:
            domain_synergies.append(
                SynergyItem(
                    kind="cost",
                    title="Plant capacity balancing",
                    description=(
                        f"Utilization gap ({u_a:.1f}% vs {u_b:.1f}%) allows shifting production orders to spare "
                        "plant capacity without new capex."
                    ),
                    magnitude_hint="material",
                    supporting_metrics=["capacity_utilization_pct"],
                )
            )
    elif domain == BusinessDomain.IT_SERVICES:
        if (a_vals.get("arr") or a_vals.get("mrr")) and (b_vals.get("arr") or b_vals.get("mrr")):
            domain_synergies.append(
                SynergyItem(
                    kind="revenue",
                    title="Recurring SaaS / services cross-sell",
                    description="Combining recurring client books expands ARR cross-sell and reduces single-client concentration.",
                    magnitude_hint="material",
                    supporting_metrics=["arr", "mrr"],
                )
            )
    elif domain == BusinessDomain.HEALTHCARE:
        if a_vals.get("patients") is not None and b_vals.get("patients") is not None:
            domain_synergies.append(
                SynergyItem(
                    kind="revenue",
                    title="Specialty referral & bed utilization synergy",
                    description="Shared diagnostic/clinical specialties and referral pathways can lift occupancy and lower per-patient overhead.",
                    magnitude_hint="material",
                    supporting_metrics=["patients", "bed_occupancy_pct"],
                )
            )
    elif domain == BusinessDomain.HOSPITALITY:
        if a_vals.get("occupancy_rate_pct") is not None and b_vals.get("occupancy_rate_pct") is not None:
            domain_synergies.append(
                SynergyItem(
                    kind="revenue",
                    title="Cross-property loyalty & yield optimization",
                    description="Combined room inventory enables unified corporate contracting, loyalty cross-booking, and F&B procurement savings.",
                    magnitude_hint="material",
                    supporting_metrics=["occupancy_rate_pct", "revpar"],
                )
            )
    elif domain == BusinessDomain.TRADING:
        if a_vals.get("purchase_cost") is not None and b_vals.get("purchase_cost") is not None:
            domain_synergies.append(
                SynergyItem(
                    kind="cost",
                    title="Wholesale procurement & working capital pooling",
                    description="Pooling supplier volumes improves trade credit terms and lowers unit procurement cost.",
                    magnitude_hint="material",
                    supporting_metrics=["purchase_cost", "working_capital"],
                )
            )

    # ---- Domain-Specific Merger Risks -------------------------------------
    domain_risks: List[RiskItem] = []
    if domain == BusinessDomain.REAL_ESTATE:
        for label, vals, res in ((primary_name, a_vals, primary_res), (secondary_name, b_vals, secondary_res)):
            bvar = vals.get("budget_variance_pct")
            if bvar is not None and bvar > 10.0:
                domain_risks.append(
                    RiskItem(
                        severity=Priority.HIGH if bvar > 15.0 else Priority.MEDIUM,
                        title=f"Construction cost overrun exposure in {label}",
                        description=f"{label} shows {bvar:.1f}% budget overrun, risking post-merger margin drag.",
                        supporting_metrics=["budget_variance_pct"],
                    )
                )
            coll = vals.get("collection_rate_pct")
            if coll is not None and coll < 60.0:
                domain_risks.append(
                    RiskItem(
                        severity=Priority.HIGH,
                        title=f"Slow cash realization in {label}",
                        description=f"{label} has collected only {coll:.1f}% of booked/sales value, straining combined liquidity.",
                        supporting_metrics=["collection_rate_pct"],
                    )
                )
            if res.profitability and res.profitability.loss_making_entities:
                domain_risks.append(
                    RiskItem(
                        severity=Priority.HIGH,
                        title=f"Loss-making project(s) in {label}",
                        description=f"{label} carries loss-making projects ({', '.join(res.profitability.loss_making_entities[:3])}).",
                        supporting_metrics=["net_profit"],
                    )
                )
        tu_c, rem_c = comb_vals.get("total_units"), comb_vals.get("units_remaining")
        if tu_c and rem_c is not None and tu_c > 0 and (rem_c / tu_c) > 0.45:
            domain_risks.append(
                RiskItem(
                    severity=Priority.MEDIUM,
                    title="High combined unsold inventory",
                    description=f"{rem_c / tu_c * 100:.1f}% of combined units ({rem_c:,.0f} of {tu_c:,.0f}) remain unsold.",
                    supporting_metrics=["units_remaining", "total_units"],
                )
            )
    elif domain == BusinessDomain.IT_SERVICES:
        for label, vals in ((primary_name, a_vals), (secondary_name, b_vals)):
            ch = vals.get("churn_rate_pct")
            if ch is not None and ch > 8.0:
                domain_risks.append(
                    RiskItem(
                        severity=Priority.HIGH,
                        title=f"Elevated churn risk in {label}",
                        description=f"{label} has {ch:.1f}% customer churn, which could accelerate during post-merger integration.",
                        supporting_metrics=["churn_rate_pct"],
                    )
                )
    elif domain == BusinessDomain.MANUFACTURING:
        for label, vals in ((primary_name, a_vals), (secondary_name, b_vals)):
            sc = vals.get("scrap_rate_pct")
            if sc is not None and sc > 5.0:
                domain_risks.append(
                    RiskItem(
                        severity=Priority.MEDIUM,
                        title=f"High scrap/wastage rate in {label}",
                        description=f"{label} reports {sc:.2f}% scrap rate, requiring operational standardization post-deal.",
                        supporting_metrics=["scrap_rate_pct"],
                    )
                )
    elif domain == BusinessDomain.TRADING:
        for label, vals in ((primary_name, a_vals), (secondary_name, b_vals)):
            dso = vals.get("debtor_days")
            if dso is not None and dso > 90.0:
                domain_risks.append(
                    RiskItem(
                        severity=Priority.MEDIUM,
                        title=f"Stretched receivables cycle in {label}",
                        description=f"{label} averages {dso:.0f} debtor days, tying up combined working capital.",
                        supporting_metrics=["debtor_days"],
                    )
                )

    rec_tier, rec_reasoning, conditions, feasibility, supporting_ev, key_questions, confidence = _evaluate_merger_recommendation(
        domain=domain,
        domain_display=domain_def.display_name,
        primary_name=primary_name,
        secondary_name=secondary_name,
        a_vals=a_vals,
        b_vals=b_vals,
        comb_vals=comb_vals,
        primary_res=primary_res,
        secondary_res=secondary_res,
        domain_synergies=domain_synergies,
        domain_risks=domain_risks,
        deal_type=deal_type,
        missing_metrics=missing_metrics,
    )

    a_prof = _entity_profile_summary(primary_name, primary_res, a_vals)
    b_prof = _entity_profile_summary(secondary_name, secondary_res, b_vals)
    report = _build_merger_9_section_report(
        domain=domain,
        domain_display=domain_def.display_name,
        subcategory=subcategory,
        primary_name=primary_name,
        secondary_name=secondary_name,
        a_prof=a_prof,
        b_prof=b_prof,
        kpi_comparisons=kpi_comparisons,
        domain_synergies=domain_synergies,
        domain_risks=domain_risks,
        rec_tier=rec_tier,
        rec_reasoning=rec_reasoning,
        feasibility=feasibility,
        supporting_ev=supporting_ev,
    )

    warnings = list(dict.fromkeys(
        list(mismatch_warnings or [])
        + list(primary_res.warnings)
        + list(secondary_res.warnings)
    ))

    return {
        "analysis_mode": "merger_partnership_analysis",
        "domain": domain.value,
        "domain_display_name": domain_def.display_name,
        "subcategory": subcategory,
        "deal_type": deal_type or "merger",
        "mapping": primary_res.extraction.mapping.to_dict(),
        "secondary_mapping": secondary_res.extraction.mapping.to_dict(),
        "company_a_profile": a_prof,
        "company_b_profile": b_prof,
        "domain_kpi_comparisons": kpi_comparisons,
        "comparison_rows": kpi_comparisons,
        "synergies": [s.to_dict() for s in domain_synergies],
        "risks": [r.to_dict() for r in domain_risks],
        "merger_recommendation": {
            "recommendation": rec_tier,
            "rationale": rec_reasoning,
            "confidence": confidence,
            "conditions": conditions,
            "financial_feasibility": feasibility,
            "supporting_evidence": supporting_ev,
            "key_questions_answered": key_questions,
            "high_risk_count": sum(1 for r in domain_risks if r.severity == Priority.HIGH),
            "material_synergy_count": sum(1 for s in domain_synergies if s.magnitude_hint == "material"),
            "missing_data": missing_metrics[:10],
        },
        "key_questions_answered": key_questions,
        "analyst_report": report.to_dict(),
        "missing_metrics": missing_metrics,
        "warnings": warnings,
    }


def _evaluate_merger_recommendation(
    *,
    domain: BusinessDomain,
    domain_display: str,
    primary_name: str,
    secondary_name: str,
    a_vals: Dict[str, Optional[float]],
    b_vals: Dict[str, Optional[float]],
    comb_vals: Dict[str, Optional[float]],
    primary_res: DomainAnalysisResult,
    secondary_res: DomainAnalysisResult,
    domain_synergies: List[SynergyItem],
    domain_risks: List[RiskItem],
    deal_type: Optional[str],
    missing_metrics: List[str],
) -> Tuple[str, str, List[str], Dict[str, Any], List[str], List[Dict[str, str]], str]:
    nm_a = a_vals.get("net_margin_pct")
    nm_b = b_vals.get("net_margin_pct")
    np_a = a_vals.get("net_profit")
    np_b = b_vals.get("net_profit")
    rev_a = a_vals.get("revenue")
    rev_b = b_vals.get("revenue")
    debt_c = comb_vals.get("debt")
    eq_c = comb_vals.get("equity")
    de_c = safe_div(debt_c, eq_c) if (debt_c is not None and eq_c and eq_c > 0) else None
    ocf_a = a_vals.get("operating_cash_flow")
    ocf_b = b_vals.get("operating_cash_flow")
    comb_nm = comb_vals.get("net_margin_pct")
    comb_roi = comb_vals.get("roi_pct")

    shared_keys = set(k for k, v in a_vals.items() if v is not None) & set(
        k for k, v in b_vals.items() if v is not None
    )

    supporting_ev: List[str] = []
    if rev_a is not None and rev_b is not None:
        supporting_ev.append(
            f"Revenue: {primary_name} = {format_metric_display(rev_a, 'currency')}, "
            f"{secondary_name} = {format_metric_display(rev_b, 'currency')}"
        )
    if nm_a is not None or nm_b is not None:
        supporting_ev.append(
            f"Net Margin: {primary_name} = {format_metric_display(nm_a, 'percent')}, "
            f"{secondary_name} = {format_metric_display(nm_b, 'percent')}"
            + (f", Combined = {format_metric_display(comb_nm, 'percent')}" if comb_nm is not None else "")
        )
    if ocf_a is not None or ocf_b is not None:
        supporting_ev.append(
            f"Operating Cash Flow: {primary_name} = {format_metric_display(ocf_a, 'currency')}, "
            f"{secondary_name} = {format_metric_display(ocf_b, 'currency')}"
        )
    if de_c is not None:
        supporting_ev.append(f"Combined Debt-to-Equity: {de_c:.2f}x")
    if comb_roi is not None:
        supporting_ev.append(f"Combined Estimated ROI: {comb_roi:.2f}%")

    if len(shared_keys) < 2 or (nm_a is None and nm_b is None and np_a is None and np_b is None):
        reasoning = (
            f"Insufficient overlapping financial and {domain_display} profitability evidence "
            f"between {primary_name} and {secondary_name} to endorse a merger or partnership. "
            "Provide cost, net profit, cash-flow, and balance-sheet records for both entities."
        )
        feasibility = {
            "combined_net_margin_pct": comb_nm,
            "combined_debt_to_equity": de_c,
            "combined_roi_pct": comb_roi,
            "solvency_status": "insufficient_data",
        }
        return (
            MERGER_INSUFFICIENT_DATA,
            reasoning,
            ["Upload complete financial statements (cost, profit, debt, cash flow) for both companies."],
            feasibility,
            supporting_ev,
            [],
            "low",
        )

    blockers: List[str] = []
    cautions: List[str] = []
    positives: List[str] = []
    conditions: List[str] = []

    both_loss = (np_a is not None and np_a < 0) and (np_b is not None and np_b < 0)
    one_loss = ((np_a is not None and np_a < 0) or (np_b is not None and np_b < 0)) and not both_loss
    if both_loss:
        blockers.append("Both companies are operating at a net loss")
    elif one_loss:
        loser = primary_name if (np_a is not None and np_a < 0) else secondary_name
        cautions.append(f"{loser} is currently loss-making and introduces earnings drag")
        conditions.append(f"Ring-fence or restructure loss-making operations in {loser} prior to equity integration.")
    elif comb_nm is not None and comb_nm >= 12.0:
        positives.append(f"Combined net margin remains solid at {comb_nm:.2f}%")
    elif comb_nm is not None and comb_nm < 5.0:
        cautions.append(f"Thin combined net margin ({comb_nm:.2f}%) leaves low integration buffer")

    if de_c is not None:
        if de_c > 2.2:
            blockers.append(f"Combined Debt-to-Equity is elevated at {de_c:.2f}x (> 2.2x)")
            conditions.append("Reduce debt-to-equity below 2.0x or structure as a non-recourse project JV.")
        elif de_c > 1.5:
            cautions.append(f"Moderate-high combined leverage (D/E = {de_c:.2f}x)")
            conditions.append("Monitor combined interest coverage and debt covenants closely.")
        else:
            positives.append(f"Manageable combined leverage (D/E = {de_c:.2f}x)")

    if (ocf_a is not None and ocf_a < 0) and (ocf_b is not None and ocf_b < 0):
        blockers.append("Both entities exhibit negative operating cash flow")
    elif (ocf_a is not None and ocf_a < 0) or (ocf_b is not None and ocf_b < 0):
        cautions.append("One entity has negative operating cash flow, requiring liquidity support")
        conditions.append("Ensure committed credit lines or buyer collections cover near-term working capital deficits.")
    elif ocf_a is not None and ocf_b is not None and ocf_a > 0 and ocf_b > 0:
        positives.append("Both entities generate positive operating cash flow")

    high_domain_risks = [r for r in domain_risks if r.severity == Priority.HIGH]
    if len(high_domain_risks) >= 2:
        cautions.append(f"{len(high_domain_risks)} high-severity {domain_display} risks detected")

    if domain_synergies:
        positives.append(f"{len(domain_synergies)} {domain_display} synergy opportunity(ies) identified")

    if len(blockers) >= 2 or (both_loss and (comb_nm is None or comb_nm < 0)):
        tier = MERGER_NOT_RECOMMENDED
    elif (
        (one_loss or len(high_domain_risks) >= 1 or (de_c is not None and de_c > 1.5) or (deal_type == "partnership"))
        and len(domain_synergies) >= 1
        and not blockers
    ):
        tier = MERGER_PARTNERSHIP
    elif blockers or len(cautions) >= 2:
        tier = MERGER_CAUTION
    elif positives and not cautions:
        tier = MERGER_STRONG
    else:
        tier = MERGER_CAUTION

    reason_bits: List[str] = []
    if positives:
        reason_bits.append("Strengths: " + "; ".join(positives) + ".")
    if blockers:
        reason_bits.append("Blockers: " + "; ".join(blockers) + ".")
    if cautions:
        reason_bits.append("Cautions: " + "; ".join(cautions) + ".")
    if tier == MERGER_PARTNERSHIP:
        reason_bits.append(
            f"A structured partnership / project-level JV captures {domain_display} synergies while isolating balance-sheet and execution liabilities."
        )
    elif tier == MERGER_NOT_RECOMMENDED:
        reason_bits.append(
            "Combining weak margins, cash burn, or excessive debt would compound financial distress rather than create value."
        )

    feasibility = {
        "combined_net_margin_pct": comb_nm,
        "combined_debt_to_equity": de_c,
        "combined_roi_pct": comb_roi,
        "combined_operating_cash_flow": comb_vals.get("operating_cash_flow"),
        "solvency_status": "strained" if blockers else ("watch" if cautions else "healthy"),
    }

    prof_leader = (
        primary_name
        if (nm_a is not None and nm_b is not None and nm_a > nm_b)
        else (secondary_name if (nm_a is not None and nm_b is not None and nm_b > nm_a) else "Indeterminate")
    )
    risk_a = len([r for r in (primary_res.risk_assessment.risks if primary_res.risk_assessment else []) if r.severity == Priority.HIGH])
    risk_b = len([r for r in (secondary_res.risk_assessment.risks if secondary_res.risk_assessment else []) if r.severity == Priority.HIGH])
    higher_risk = primary_name if risk_a > risk_b else (secondary_name if risk_b > risk_a else "Comparable risk profile")

    if domain == BusinessDomain.REAL_ESTATE:
        key_questions = [
            {"question": "Is merging these two builders financially beneficial?", "answer": f"Assessment: {tier}. {' '.join(reason_bits)}"},
            {"question": "Which company has better project profitability?", "answer": f"{prof_leader} leads on net margin ({primary_name}: {format_metric_display(nm_a, 'percent')} vs {secondary_name}: {format_metric_display(nm_b, 'percent')})."},
            {
                "question": "Can combining resources reduce construction costs or leverage land bank?",
                "answer": (
                    f"Combined construction spend is {format_metric_display((a_vals.get('construction_cost') or 0) + (b_vals.get('construction_cost') or 0), 'currency')} "
                    f"and combined land deployment is {format_metric_display((a_vals.get('land_cost') or 0) + (b_vals.get('land_cost') or 0), 'currency')} — "
                    "creating bulk material purchasing leverage and joint-development optionality if execution overruns are controlled."
                ),
            },
            {"question": "Which company carries greater financial risk?", "answer": f"{higher_risk} (High-severity flags: {primary_name}={risk_a}, {secondary_name}={risk_b})."},
            {
                "question": "Would a partnership be better than a complete merger?",
                "answer": (
                    "Yes — a project-level JV / SPV is preferred to isolate legacy debt, cost overruns, and unsold inventory."
                    if tier == MERGER_PARTNERSHIP
                    else (
                        "A partnership/JV is safer than full balance-sheet consolidation given the flagged risks."
                        if tier in (MERGER_CAUTION, MERGER_NOT_RECOMMENDED)
                        else "Full merger is financially viable given balanced profitability and leverage."
                    )
                ),
            },
        ]
    else:
        key_questions = [
            {"question": f"Is combining these two {domain_display} businesses financially beneficial?", "answer": f"Assessment: {tier}. {' '.join(reason_bits)}"},
            {"question": "Which company has stronger profitability?", "answer": f"{prof_leader} leads ({primary_name}: {format_metric_display(nm_a, 'percent')} vs {secondary_name}: {format_metric_display(nm_b, 'percent')})."},
            {"question": "Which company carries greater financial risk?", "answer": f"{higher_risk} (High-severity flags: {primary_name}={risk_a}, {secondary_name}={risk_b})."},
        ]

    conf = "high" if len(shared_keys) >= 6 else ("medium" if len(shared_keys) >= 3 else "low")
    return tier, " ".join(reason_bits), conditions, feasibility, supporting_ev, key_questions, conf


def _build_merger_9_section_report(
    *,
    domain: BusinessDomain,
    domain_display: str,
    subcategory: Optional[str],
    primary_name: str,
    secondary_name: str,
    a_prof: Dict[str, Any],
    b_prof: Dict[str, Any],
    kpi_comparisons: List[Dict[str, Any]],
    domain_synergies: List[SynergyItem],
    domain_risks: List[RiskItem],
    rec_tier: str,
    rec_reasoning: str,
    feasibility: Dict[str, Any],
    supporting_ev: List[str],
) -> AnalystReport:
    sections = [
        AnalystReportSection(
            1, "company_a_overview", f"Company A Overview ({primary_name})",
            f"{primary_name} evaluated under {domain_display} rules (Health: {a_prof.get('health_score') or 'N/A'}/100, Risk: {a_prof.get('risk_level')}).",
            [
                f"Revenue: {format_metric_display(a_prof.get('revenue'), 'currency')}",
                f"Net Profit: {format_metric_display(a_prof.get('net_profit'), 'currency')} (Margin: {format_metric_display(a_prof.get('net_margin_pct'), 'percent')})",
                f"Operating Cash Flow: {format_metric_display(a_prof.get('operating_cash_flow'), 'currency')}",
            ],
        ),
        AnalystReportSection(
            2, "company_b_overview", f"Company B Overview ({secondary_name})",
            f"{secondary_name} evaluated under {domain_display} rules (Health: {b_prof.get('health_score') or 'N/A'}/100, Risk: {b_prof.get('risk_level')}).",
            [
                f"Revenue: {format_metric_display(b_prof.get('revenue'), 'currency')}",
                f"Net Profit: {format_metric_display(b_prof.get('net_profit'), 'currency')} (Margin: {format_metric_display(b_prof.get('net_margin_pct'), 'percent')})",
                f"Operating Cash Flow: {format_metric_display(b_prof.get('operating_cash_flow'), 'currency')}",
            ],
        ),
        AnalystReportSection(
            3, "financial_comparison", "Financial Comparison",
            f"Head-to-head comparison of scale, profitability, cash flow, and debt between {primary_name} and {secondary_name}.",
            [
                f"{r['display_name']}: {primary_name}={r['primary_display']} | {secondary_name}={r['secondary_display']} | Combined={r['combined_display']}"
                for r in kpi_comparisons if r["category"] in ("financial", "cash_flow", "cost")
            ][:6],
        ),
        AnalystReportSection(
            4, "domain_specific_comparison", f"{domain_display} KPI Comparison",
            f"Industry-specific KPIs tailored to {domain_display}.",
            [
                f"{r['display_name']}: {primary_name}={r['primary_display']} | {secondary_name}={r['secondary_display']} (Leader: {r['leader']})"
                for r in kpi_comparisons if r["category"] == "domain_kpi"
            ][:6] or ["Upload industry-specific columns to unlock additional KPI comparisons."],
        ),
        AnalystReportSection(
            5, "potential_synergies", "Potential Synergies",
            f"{len(domain_synergies)} industry-specific synergy area(s) identified from uploaded metrics.",
            [f"[{s.kind.upper()}] {s.title}: {s.description}" for s in domain_synergies] or ["No quantifiable domain synergies identified from current columns."],
        ),
        AnalystReportSection(
            6, "merger_risks", "Merger Risks",
            f"{len(domain_risks)} domain-specific risk signal(s) flagged.",
            [f"[{r.severity.value.upper()}] {r.title}: {r.description}" for r in domain_risks] or ["No major domain-specific risks flagged."],
        ),
        AnalystReportSection(
            7, "financial_feasibility", "Financial Feasibility",
            f"Solvency & integration posture: {str(feasibility.get('solvency_status', 'unknown')).upper()}.",
            [
                f"Combined Net Margin (SCENARIO): {format_metric_display(feasibility.get('combined_net_margin_pct'), 'percent')}",
                f"Combined Debt-to-Equity (SCENARIO): {format_metric_display(feasibility.get('combined_debt_to_equity'), 'ratio')}",
                f"Combined ROI (SCENARIO): {format_metric_display(feasibility.get('combined_roi_pct'), 'percent')}",
            ],
        ),
        AnalystReportSection(
            8, "merger_recommendation", "Merger or Partnership Recommendation",
            f"Decision: {rec_tier}. {rec_reasoning}",
            [f"Tier: {rec_tier}"],
        ),
        AnalystReportSection(
            9, "supporting_evidence", "Supporting Evidence",
            "All metrics carry REPORTED / CALCULATED / SCENARIO / UNAVAILABLE provenance; no figures are fabricated.",
            supporting_ev or ["Refer to Company A & Company B comparison tables for exact figures."],
        ),
    ]
    return AnalystReport(
        domain=domain.value,
        domain_display_name=domain_display,
        subcategory=subcategory,
        sections=sections,
    )


# ---------------------------------------------------------------------------
# COMPETITOR BENCHMARKING DOMAIN INTELLIGENCE (Section 4 & Section 6)
# ---------------------------------------------------------------------------
def evaluate_domain_benchmark(
    *,
    domain: BusinessDomain,
    subcategory: Optional[str],
    primary_name: str,
    competitor_name: str,
    primary_res: DomainAnalysisResult,
    competitor_res: DomainAnalysisResult,
    market_name: Optional[str] = None,
    market_res: Optional[DomainAnalysisResult] = None,
    extra_competitors: Optional[List[Tuple[str, DomainAnalysisResult]]] = None,
    mismatch_warnings: Optional[List[str]] = None,
) -> Dict[str, Any]:
    domain_def = get_domain(domain)
    a_vals, a_stat = _extract_metric_map(primary_res)
    b_vals, b_stat = _extract_metric_map(competitor_res)
    m_vals, _m_stat = _extract_metric_map(market_res) if market_res else ({}, {})
    extra_maps = [(cname, _extract_metric_map(cres)[0]) for cname, cres in (extra_competitors or [])]

    specs = _DOMAIN_KPI_SPECS.get(domain, _DOMAIN_KPI_SPECS[BusinessDomain.GENERAL_BUSINESS])
    comparisons: List[Dict[str, Any]] = []
    domain_gaps: List[Dict[str, Any]] = []
    ahead_areas: List[Dict[str, Any]] = []
    behind_areas: List[Dict[str, Any]] = []
    cost_inefficiencies: List[str] = []
    profitability_gaps: List[str] = []
    operational_weaknesses: List[str] = []
    missing_metrics: List[str] = []

    for sp in specs:
        va = a_vals.get(sp.key)
        vb = b_vals.get(sp.key)
        vm = m_vals.get(sp.key) if market_res else None
        if va is None and vb is None:
            missing_metrics.append(sp.display_name)
            continue

        abs_gap = (va - vb) if (va is not None and vb is not None) else None
        pct_gap = (abs_gap / abs(vb) * 100.0) if (abs_gap is not None and vb != 0) else None
        status = _classify_direction_status(va, vb, sp.direction)

        mag = abs(pct_gap or 0.0)
        if sp.importance == "high" and mag >= 10.0:
            prio = "high"
        elif sp.importance == "high" or mag >= 15.0:
            prio = "medium"
        else:
            prio = "low"

        extra_vals = {
            cname: format_metric_display(cmap.get(sp.key), sp.unit)
            for cname, cmap in extra_maps
            if cmap.get(sp.key) is not None
        }
        peer_values = {competitor_name: vb}
        for cname, cmap in extra_maps:
            peer_values[cname] = cmap.get(sp.key)
        numeric_peers = [v for v in peer_values.values() if v is not None]
        peer_avg = sum(numeric_peers) / len(numeric_peers) if numeric_peers else None

        row = {
            "metric_id": sp.key,
            "display_name": sp.display_name,
            "unit": sp.unit,
            "category": sp.category,
            "direction": sp.direction,
            "importance": sp.importance,
            "priority": prio,
            "primary_value": va,
            "primary_display": format_metric_display(va, sp.unit),
            "primary_status": a_stat.get(sp.key, MetricStatus.UNAVAILABLE.value),
            "competitor_value": vb,
            "competitor_display": format_metric_display(vb, sp.unit),
            "competitor_status": b_stat.get(sp.key, MetricStatus.UNAVAILABLE.value),
            "peer_average": round(peer_avg, 4) if peer_avg is not None else None,
            "peer_values": peer_values,
            "market_value": vm,
            "market_display": format_metric_display(vm, sp.unit) if vm is not None else None,
            "extra_competitors": extra_vals,
            "absolute_gap": round(abs_gap, 4) if abs_gap is not None else None,
            "percentage_gap": round(pct_gap, 2) if pct_gap is not None else None,
            "status": status,
        }
        comparisons.append(row)

        if status == "ahead":
            ahead_areas.append(row)
        elif status == "behind":
            behind_areas.append(row)
            near_term = (va + vb) / 2.0 if (va is not None and vb is not None) else None
            domain_gaps.append(
                {
                    "metric_id": sp.key,
                    "display_name": sp.display_name,
                    "unit": sp.unit,
                    "category": sp.category,
                    "direction": sp.direction,
                    "current_value": va,
                    "benchmark_value": vb,
                    "absolute_gap": round(abs_gap, 4) if abs_gap is not None else None,
                    "percentage_gap": round(pct_gap, 2) if pct_gap is not None else None,
                    "near_term_target": round(near_term, 4) if near_term is not None else None,
                    "long_term_target": vb,
                    "priority": prio,
                    "importance": sp.importance,
                }
            )
            gap_desc = (
                f"{sp.display_name}: {primary_name} at {row['primary_display']} vs "
                f"{competitor_name} at {row['competitor_display']}"
                + (f" ({pct_gap:+.1f}%)" if pct_gap is not None else "")
            )
            if sp.category == "cost":
                cost_inefficiencies.append(gap_desc)
            elif sp.key in (
                "gross_margin_pct", "net_margin_pct", "net_profit", "roi_pct",
                "profit_per_unit", "profit_per_sqft", "profit_per_project",
                "contribution_margin_pct", "gross_trading_margin_pct",
            ):
                profitability_gaps.append(gap_desc)
            else:
                operational_weaknesses.append(gap_desc)

    strong_areas = [
        f"Ahead of uploaded competitor '{competitor_name}' on {r['display_name']} ({r['primary_display']} vs {r['competitor_display']})"
        for r in ahead_areas
    ]
    improvement_areas = [
        f"Trailing {competitor_name} on {r['display_name']} ({r['primary_display']} vs {r['competitor_display']})"
        for r in behind_areas
    ]
    growth_opportunities: List[str] = []
    if behind_areas:
        growth_opportunities.append(
            f"Closing top {min(3, len(behind_areas))} {domain_def.display_name} KPI gaps relative to {competitor_name} offers immediate margin and efficiency upside."
        )
    if ahead_areas:
        growth_opportunities.append(
            f"Sustain strength in {ahead_areas[0]['display_name']} while addressing trailing cost and operational ratios."
        )

    comp_label_list = [competitor_name] + [cname for cname, _ in (extra_competitors or [])]
    disclaimer = (
        f"Benchmark scope: Comparisons reflect only the uploaded competitor dataset(s) ({', '.join(comp_label_list)})"
        + (f" and uploaded market dataset ('{market_name}')" if market_name else "")
        + " — not verified external market-wide benchmarks."
    )

    action_plan = _build_gap_linked_action_plan(
        domain=domain,
        domain_display=domain_def.display_name,
        behind_areas=behind_areas,
        primary_name=primary_name,
        competitor_name=competitor_name,
    )

    key_questions = _build_benchmark_key_questions(
        domain=domain,
        domain_display=domain_def.display_name,
        primary_name=primary_name,
        competitor_name=competitor_name,
        a_vals=a_vals,
        b_vals=b_vals,
        primary_res=primary_res,
        competitor_res=competitor_res,
        ahead_areas=ahead_areas,
        behind_areas=behind_areas,
        action_plan=action_plan,
    )

    a_prof = _entity_profile_summary(primary_name, primary_res, a_vals)
    b_prof = _entity_profile_summary(competitor_name, competitor_res, b_vals)
    extra_profiles = [
        _entity_profile_summary(cname, cres, _extract_metric_map(cres)[0])
        for cname, cres in (extra_competitors or [])
    ]
    report = _build_benchmark_9_section_report(
        domain=domain,
        domain_display=domain_def.display_name,
        subcategory=subcategory,
        primary_name=primary_name,
        competitor_name=competitor_name,
        a_prof=a_prof,
        b_prof=b_prof,
        comparisons=comparisons,
        ahead_areas=ahead_areas,
        behind_areas=behind_areas,
        strong_areas=strong_areas,
        improvement_areas=improvement_areas,
        action_plan=action_plan,
        disclaimer=disclaimer,
    )

    warnings = list(dict.fromkeys(
        list(mismatch_warnings or [])
        + list(primary_res.warnings)
        + list(competitor_res.warnings)
    ))

    return {
        "analysis_mode": "competitor_market_benchmark",
        "domain": domain.value,
        "domain_display_name": domain_def.display_name,
        "subcategory": subcategory,
        "scope_disclaimer": disclaimer,
        "mapping": primary_res.extraction.mapping.to_dict(),
        "competitor_mapping": competitor_res.extraction.mapping.to_dict(),
        "business_profile": a_prof,
        "competitor_profile": b_prof,
        "extra_competitor_profiles": extra_profiles,
        "competitor_profiles": [b_prof] + extra_profiles,
        "domain_comparisons": comparisons,
        "domain_gaps": domain_gaps,
        "performance_gaps": {
            "ahead_count": len(ahead_areas),
            "behind_count": len(behind_areas),
            "ahead_areas": ahead_areas,
            "behind_areas": behind_areas,
            "cost_inefficiencies": cost_inefficiencies,
            "profitability_gaps": profitability_gaps,
            "operational_weaknesses": operational_weaknesses,
            "missing_metrics": missing_metrics,
        },
        "competitive_advantages": strong_areas,
        "areas_requiring_improvement": improvement_areas,
        "competitive_advantage_details": {
            "strong_financial_areas": strong_areas,
            "potential_advantages": strong_areas[:4],
            "areas_requiring_improvement": improvement_areas,
            "growth_opportunities": growth_opportunities,
            "disclaimer": disclaimer,
        },
        "action_plan": action_plan,
        "key_questions_answered": key_questions,
        "analyst_report": report.to_dict(),
        "missing_metrics": missing_metrics,
        "warnings": warnings,
    }


def _build_gap_linked_action_plan(
    *,
    domain: BusinessDomain,
    domain_display: str,
    behind_areas: List[Dict[str, Any]],
    primary_name: str,
    competitor_name: str,
) -> Dict[str, List[Dict[str, str]]]:
    high: List[Dict[str, str]] = []
    medium: List[Dict[str, str]] = []
    long_term: List[Dict[str, str]] = []

    for row in behind_areas:
        mid = row["metric_id"]
        gap_detail = (
            f"{row['display_name']}: {primary_name} at {row['primary_display']} vs "
            f"{competitor_name} at {row['competitor_display']}"
            + (f" ({row['percentage_gap']:+.1f}%)" if row.get("percentage_gap") is not None else "")
        )
        if mid in ("cost_per_sqft", "construction_cost", "budget_variance_pct", "cost_per_unit", "cogs", "scrap_rate_pct"):
            action = f"Audit contractor, procurement, and direct input rates to close the {row['display_name']} gap against {competitor_name}."
        elif mid in ("collection_rate_pct", "debtor_days", "pending_customer_payments", "operating_cash_flow"):
            action = f"Tighten milestone collection schedules and receivable follow-ups to match {competitor_name}'s cash conversion."
        elif mid in ("units_remaining", "inventory_turnover", "stock_age_days"):
            action = "Target channel-partner campaigns or pricing tiers to accelerate inventory absorption and reduce holding cost."
        elif mid in ("net_margin_pct", "gross_margin_pct", "roi_pct", "profit_per_unit", "profit_per_sqft", "operating_margin_pct"):
            action = f"Re-price underperforming segments and trim overhead leakage to close the {row['display_name']} deficit."
        elif mid in ("churn_rate_pct", "retention_rate_pct", "employee_utilization_pct"):
            action = "Focus on account retention playbooks and billable capacity allocation to close utilization/retention gaps."
        else:
            action = f"Investigate operational drivers behind the {row['display_name']} gap vs {competitor_name} and set milestone targets."

        item = {
            "metric_id": mid,
            "title": f"Close {row['display_name']} gap",
            "action": action,
            "linked_gap_metric": row["display_name"],
            "linked_gap_detail": gap_detail,
            "priority": row["priority"],
        }
        if row["priority"] == "high":
            high.append(item)
        elif row["priority"] == "medium":
            medium.append(item)
        else:
            long_term.append(item)

    if not long_term and behind_areas:
        top = behind_areas[0]
        long_term.append(
            {
                "metric_id": top["metric_id"],
                "title": f"Institutionalize {domain_display} KPI benchmarking",
                "action": f"Track {top['display_name']} quarterly against peer benchmarks and embed target thresholds into new project/budget approvals.",
                "linked_gap_metric": top["display_name"],
                "linked_gap_detail": f"Driven by {top['display_name']} gap ({top['primary_display']} vs {top['competitor_display']})",
                "priority": "low",
            }
        )

    return {
        "high_priority": high[:5],
        "medium_priority": medium[:5],
        "long_term_strategic": long_term[:5],
    }


def _build_benchmark_key_questions(
    *,
    domain: BusinessDomain,
    domain_display: str,
    primary_name: str,
    competitor_name: str,
    a_vals: Dict[str, Optional[float]],
    b_vals: Dict[str, Optional[float]],
    primary_res: DomainAnalysisResult,
    competitor_res: DomainAnalysisResult,
    ahead_areas: List[Dict[str, Any]],
    behind_areas: List[Dict[str, Any]],
    action_plan: Dict[str, List[Dict[str, str]]],
) -> List[Dict[str, str]]:
    nm_a, nm_b = a_vals.get("net_margin_pct"), b_vals.get("net_margin_pct")
    prof_leader = (
        primary_name if (nm_a is not None and nm_b is not None and nm_a > nm_b)
        else (competitor_name if (nm_a is not None and nm_b is not None and nm_b > nm_a) else "Indeterminate")
    )
    hs_a = primary_res.health_score.overall_score if primary_res.health_score else None
    hs_b = competitor_res.health_score.overall_score if competitor_res.health_score else None
    health_leader = (
        primary_name if (hs_a is not None and hs_b is not None and hs_a > hs_b)
        else (competitor_name if (hs_a is not None and hs_b is not None and hs_b > hs_a) else "Indeterminate")
    )

    top_behind = ", ".join(r["display_name"] for r in behind_areas[:3]) or "None identified"
    top_actions = "; ".join(it["title"] for it in (action_plan["high_priority"] or action_plan["medium_priority"])[:3]) or "Maintain current performance"

    if domain == BusinessDomain.REAL_ESTATE:
        cs_a, cs_b = a_vals.get("cost_per_sqft"), b_vals.get("cost_per_sqft")
        cost_ans = (
            f"Yes — {primary_name}'s cost/sq ft ({format_metric_display(cs_a, 'currency')}) is higher than {competitor_name}'s ({format_metric_display(cs_b, 'currency')})."
            if (cs_a is not None and cs_b is not None and cs_a > cs_b)
            else (
                f"No — {primary_name}'s cost/sq ft ({format_metric_display(cs_a, 'currency')}) is at or below {competitor_name}'s ({format_metric_display(cs_b, 'currency')})."
                if (cs_a is not None and cs_b is not None)
                else "Cost per sq ft cannot be compared because square-footage or cost data is missing for one or both builders."
            )
        )
        return [
            {"question": "Which builder has better profitability?", "answer": f"{prof_leader} (Net Margin: {primary_name}={format_metric_display(nm_a, 'percent')} vs {competitor_name}={format_metric_display(nm_b, 'percent')})."},
            {"question": "Is my construction cost higher than the competitor's?", "answer": cost_ans},
            {"question": "Where am I losing financial advantage?", "answer": f"Trailing on: {top_behind}."},
            {"question": "Which company has better overall financial health?", "answer": f"{health_leader} (Health score: {primary_name}={hs_a or 'N/A'} vs {competitor_name}={hs_b or 'N/A'})."},
            {"question": "What should I improve to become more competitive?", "answer": top_actions},
        ]

    return [
        {"question": f"Which {domain_display} business has better profitability?", "answer": f"{prof_leader} ({primary_name}={format_metric_display(nm_a, 'percent')} vs {competitor_name}={format_metric_display(nm_b, 'percent')})."},
        {"question": "Where am I losing financial advantage?", "answer": f"Trailing on: {top_behind}."},
        {"question": "Where do I hold an advantage in the uploaded comparison?", "answer": ", ".join(r["display_name"] for r in ahead_areas[:3]) or "No ahead metrics identified."},
        {"question": "What should I improve first?", "answer": top_actions},
    ]


def _build_benchmark_9_section_report(
    *,
    domain: BusinessDomain,
    domain_display: str,
    subcategory: Optional[str],
    primary_name: str,
    competitor_name: str,
    a_prof: Dict[str, Any],
    b_prof: Dict[str, Any],
    comparisons: List[Dict[str, Any]],
    ahead_areas: List[Dict[str, Any]],
    behind_areas: List[Dict[str, Any]],
    strong_areas: List[str],
    improvement_areas: List[str],
    action_plan: Dict[str, List[Dict[str, str]]],
    disclaimer: str,
) -> AnalystReport:
    plan_bullets = (
        [f"[HIGH] {x['title']}: {x['action']} (Gap: {x['linked_gap_detail']})" for x in action_plan["high_priority"]]
        + [f"[MEDIUM] {x['title']}: {x['action']} (Gap: {x['linked_gap_detail']})" for x in action_plan["medium_priority"]]
        + [f"[LONG-TERM] {x['title']}: {x['action']}" for x in action_plan["long_term_strategic"]]
    )
    sections = [
        AnalystReportSection(
            1, "business_overview", f"Business Overview ({primary_name})",
            f"{primary_name} evaluated under {domain_display} benchmarking rules (Health: {a_prof.get('health_score') or 'N/A'}/100).",
            [
                f"Revenue: {format_metric_display(a_prof.get('revenue'), 'currency')}",
                f"Net Profit: {format_metric_display(a_prof.get('net_profit'), 'currency')} (Margin: {format_metric_display(a_prof.get('net_margin_pct'), 'percent')})",
            ],
        ),
        AnalystReportSection(
            2, "competitor_overview", f"Competitor Overview ({competitor_name})",
            f"Uploaded competitor '{competitor_name}' evaluated with the same {domain_display} formulas (Health: {b_prof.get('health_score') or 'N/A'}/100).",
            [
                f"Revenue: {format_metric_display(b_prof.get('revenue'), 'currency')}",
                f"Net Profit: {format_metric_display(b_prof.get('net_profit'), 'currency')} (Margin: {format_metric_display(b_prof.get('net_margin_pct'), 'percent')})",
            ],
        ),
        AnalystReportSection(
            3, "financial_comparison", "Financial Comparison",
            f"Core financial performance comparison between {primary_name} and {competitor_name}.",
            [
                f"{r['display_name']}: {primary_name}={r['primary_display']} vs {competitor_name}={r['competitor_display']} [{r['status'].upper()}]"
                for r in comparisons if r["category"] in ("financial", "cash_flow", "cost")
            ][:6],
        ),
        AnalystReportSection(
            4, "domain_kpi_comparison", f"{domain_display} KPI Comparison",
            f"Industry-specific KPI benchmarking for {domain_display}.",
            [
                f"{r['display_name']}: {primary_name}={r['primary_display']} vs {competitor_name}={r['competitor_display']} [{r['status'].upper()}]"
                for r in comparisons if r["category"] == "domain_kpi"
            ][:6] or ["Upload industry-specific columns to unlock additional KPI comparisons."],
        ),
        AnalystReportSection(
            5, "performance_gaps", "Performance Gaps",
            f"{len(ahead_areas)} ahead, {len(behind_areas)} behind relative to {competitor_name}.",
            [
                f"[BEHIND] {r['display_name']}: {r['primary_display']} vs {r['competitor_display']} ({r['percentage_gap']:+.1f}%)"
                if r.get("percentage_gap") is not None
                else f"[BEHIND] {r['display_name']}: {r['primary_display']} vs {r['competitor_display']}"
                for r in behind_areas[:6]
            ] or ["No trailing performance gaps identified."],
        ),
        AnalystReportSection(
            6, "competitive_advantages", "Competitive Advantages (Uploaded Scope Only)",
            disclaimer,
            strong_areas[:5] or ["No standout advantage metrics identified against the uploaded competitor."],
        ),
        AnalystReportSection(
            7, "areas_requiring_improvement", "Areas Requiring Improvement",
            "Priority operational and financial deficits surfaced by the comparison.",
            improvement_areas[:6] or ["No immediate trailing areas flagged."],
        ),
        AnalystReportSection(
            8, "strategic_action_plan", "Strategic Action Plan",
            "Gap-linked high-priority, medium-priority, and long-term improvements.",
            plan_bullets[:8] or ["Continue monitoring core domain KPIs."],
        ),
        AnalystReportSection(
            9, "supporting_evidence", "Supporting Evidence",
            disclaimer,
            [
                f"Comparable metrics evaluated: {len(comparisons)} ({len(ahead_areas)} ahead, {len(behind_areas)} behind).",
                disclaimer,
            ],
        ),
    ]
    return AnalystReport(
        domain=domain.value,
        domain_display_name=domain_display,
        subcategory=subcategory,
        sections=sections,
    )
