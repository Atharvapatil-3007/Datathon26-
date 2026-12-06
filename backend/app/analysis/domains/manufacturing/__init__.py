"""Manufacturing domain analyzer."""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from app.analysis.domain_registry import BusinessDomain
from app.analysis.domains.base import DomainAnalysisResult
from app.analysis.domains.common import compute_revenue_growth, finalize_domain_result, annual_ratio
from app.analysis.evidence_generator import make_evidence
from app.analysis.financial_calculator import safe_div, safe_float, safe_pct
from app.analysis.metric_engine import extract_domain_metrics
from app.analysis.types import MetricStatus


class ManufacturingAnalyzer:
    domain = BusinessDomain.MANUFACTURING

    def analyze(
        self,
        *,
        profile: Optional[Dict[str, Any]] = None,
        df: Optional[pd.DataFrame] = None,
        subcategory: Optional[str] = None,
        mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
        investment_params: Optional[Dict[str, Any]] = None,
    ) -> DomainAnalysisResult:
        extraction = extract_domain_metrics(
            BusinessDomain.MANUFACTURING,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
            entity_field_candidates=("plant_name",),
        )
        v = extraction.values
        period = extraction.reporting_period
        revenue = safe_float(v.get("revenue"))

        raw_mat = safe_float(v.get("raw_material_cost"))
        labour = safe_float(v.get("labour_cost"))
        mfg_oh = safe_float(v.get("manufacturing_overhead"))
        parts = [x for x in (raw_mat, labour, mfg_oh) if x is not None]
        prod_cost = sum(parts) if parts else safe_float(v.get("cogs"))

        opex = safe_float(v.get("operating_expenses"))
        total_exp = safe_float(v.get("total_expenses"))
        if total_exp is None and prod_cost is not None:
            total_exp = prod_cost + (opex or 0.0)

        units = safe_float(v.get("units_produced"))
        cost_per_unit = safe_div(prod_cost, units) if (prod_cost is not None and units and units > 0) else None
        cap_util = safe_float(v.get("capacity_utilization_pct"))
        if cap_util is None and units is not None and v.get("capacity_units"):
            cap_util = safe_pct(units, v["capacity_units"])

        inv = safe_float(v.get("inventory"))
        inv_turnover = None
        if not parts:  # production cost is the COGS column itself
            inv_turnover = annual_ratio(df, extraction.mapping.field_to_column, "cogs", "inventory")
        if inv_turnover is None:
            inv_turnover = safe_div(prod_cost, inv) if (prod_cost is not None and inv and inv > 0) else None
        scrap_cost = safe_float(v.get("scrap_cost"))
        scrap_rate = safe_pct(scrap_cost, prod_cost or revenue)
        prod_eff = (100.0 - scrap_rate) if scrap_rate is not None else None
        if prod_eff is None and v.get("scrap_units") is not None and units and units > 0:
            prod_eff = max(0.0, (1.0 - v["scrap_units"] / units) * 100.0)

        # Contribution margin = (Revenue - Variable Production Costs) / Revenue * 100
        var_cost = (raw_mat or 0.0) + (labour or 0.0) if (raw_mat is not None or labour is not None) else prod_cost
        contrib_margin = safe_pct(revenue - var_cost, revenue) if (revenue is not None and var_cost is not None) else None

        kpis = [
            make_evidence(metric_id="production_cost", metric_name="Total Production Cost", value=prod_cost, unit="currency",
                          formula="Raw Material + Direct Labour + Manufacturing Overhead", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="cost_per_unit", metric_name="Cost per Unit", value=cost_per_unit, unit="currency",
                          formula="Production Cost / Units Produced", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="capacity_utilization_pct", metric_name="Capacity Utilization", value=cap_util, unit="percent",
                          formula="(Units Produced / Installed Capacity) * 100", reporting_period=period,
                          status=MetricStatus.REPORTED if "capacity_utilization_pct" in v else MetricStatus.CALCULATED),
            make_evidence(metric_id="production_efficiency_pct", metric_name="Production Efficiency (Yield)", value=prod_eff, unit="percent",
                          formula="100 - Scrap Rate (%)", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="scrap_rate_pct", metric_name="Scrap & Wastage Rate", value=scrap_rate, unit="percent",
                          formula="(Scrap Cost / Production Cost) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="contribution_margin_pct", metric_name="Contribution Margin", value=contrib_margin, unit="percent",
                          formula="((Revenue - Variable Cost) / Revenue) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="inventory_turnover", metric_name="Inventory Turnover", value=inv_turnover, unit="ratio",
                          formula="Production Cost / Inventory", reporting_period=period, status=MetricStatus.CALCULATED),
        ]

        return finalize_domain_result(
            domain=BusinessDomain.MANUFACTURING,
            subcategory=subcategory,
            extraction=extraction,
            revenue=revenue,
            direct_costs=prod_cost,
            total_expenses=total_exp,
            industry_kpis=kpis,
            extra_derived={"scrap_rate_pct": scrap_rate, "capacity_utilization_pct": cap_util},
            revenue_analysis={"revenue": revenue, "revenue_growth_pct": compute_revenue_growth(df, extraction.mapping.field_to_column), "units_produced": units},
            cost_analysis={"raw_material_cost": raw_mat, "labour_cost": labour, "manufacturing_overhead": mfg_oh, "production_cost": prod_cost, "scrap_cost": scrap_cost, "total_expenses": total_exp},
            cash_flow_analysis={"cash": v.get("cash"), "operating_cash_flow": v.get("operating_cash_flow"), "inventory": inv},
            investment_params=investment_params,
        )
