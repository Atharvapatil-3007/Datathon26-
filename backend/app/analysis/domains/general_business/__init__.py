"""General Business / Corporate domain analyzer."""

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


class GeneralBusinessAnalyzer:
    domain = BusinessDomain.GENERAL_BUSINESS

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
            BusinessDomain.GENERAL_BUSINESS,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
        )
        v = extraction.values
        period = extraction.reporting_period
        revenue = safe_float(v.get("revenue"))
        cogs = safe_float(v.get("cogs"))
        opex = safe_float(v.get("operating_expenses"))
        total_exp = safe_float(v.get("total_expenses"))
        if total_exp is None and (cogs is not None or opex is not None):
            total_exp = (cogs or 0.0) + (opex or 0.0)

        cr = safe_div(v.get("current_assets"), v.get("current_liabilities"))
        de_num = v.get("debt") if v.get("debt") is not None else v.get("liabilities")
        de = safe_div(de_num, v.get("equity")) if (safe_float(v.get("equity")) or 0) > 0 else None
        f2c = extraction.mapping.field_to_column
        # Returns use last-12-months profit over average balances.
        roa_yr = annual_ratio(df, f2c, "net_profit", "assets")
        roe_yr = annual_ratio(df, f2c, "net_profit", "equity")
        roa = roa_yr * 100.0 if roa_yr is not None else safe_pct(v.get("net_profit"), v.get("assets"))
        roe = roe_yr * 100.0 if roe_yr is not None else safe_pct(v.get("net_profit"), v.get("equity"))
        equity = safe_float(v.get("equity"))
        if equity is not None and equity <= 0:
            roe = None  # not meaningful on negative equity

        kpis = [
            make_evidence(metric_id="current_ratio", metric_name="Current Ratio", value=cr, unit="ratio",
                          formula="Current Assets / Current Liabilities", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="debt_to_equity", metric_name="Debt-to-Equity", value=de, unit="ratio",
                          formula="Debt (or Total Liabilities) / Equity", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="roa", metric_name="Return on Assets (ROA)", value=roa, unit="percent",
                          formula="(Net Profit, last 12 months / Average Total Assets) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="roe", metric_name="Return on Equity (ROE)", value=roe, unit="percent",
                          formula="(Net Profit, last 12 months / Average Equity) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
        ]

        return finalize_domain_result(
            domain=BusinessDomain.GENERAL_BUSINESS,
            subcategory=subcategory,
            extraction=extraction,
            revenue=revenue,
            direct_costs=cogs,
            total_expenses=total_exp,
            industry_kpis=kpis,
            extra_derived={"current_ratio": cr, "debt_to_equity": de},
            revenue_analysis={"revenue": revenue, "revenue_growth_pct": compute_revenue_growth(df, extraction.mapping.field_to_column)},
            cost_analysis={"cogs": cogs, "operating_expenses": opex, "total_expenses": total_exp},
            cash_flow_analysis={"cash": v.get("cash"), "operating_cash_flow": v.get("operating_cash_flow"), "debt": v.get("debt")},
            investment_params=investment_params,
        )
