"""Trading / Wholesale domain analyzer."""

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


class TradingAnalyzer:
    domain = BusinessDomain.TRADING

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
            BusinessDomain.TRADING,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
            entity_field_candidates=("supplier_name",),
        )
        v = extraction.values
        period = extraction.reporting_period
        revenue = safe_float(v.get("revenue"))
        purchase = safe_float(v.get("purchase_cost")) or safe_float(v.get("cogs"))
        opex = safe_float(v.get("operating_expenses"))
        total_exp = safe_float(v.get("total_expenses"))
        if total_exp is None and purchase is not None:
            total_exp = purchase + (opex or 0.0)

        trading_margin = safe_pct(revenue - purchase, revenue) if (revenue is not None and purchase is not None) else None
        realization = safe_float(v.get("sales_realization"))
        realization_pct = safe_pct(realization, revenue) if (realization is not None and revenue and revenue > 0) else None

        inv = safe_float(v.get("inventory"))
        f2c = extraction.mapping.field_to_column
        inv_turnover = annual_ratio(df, f2c, "purchase_cost" if f2c.get("purchase_cost") else "cogs", "inventory")
        if inv_turnover is None:
            inv_turnover = safe_div(purchase, inv) if (purchase is not None and inv and inv > 0) else None
        rec = safe_float(v.get("receivables"))
        pay = safe_float(v.get("payables"))
        debtor_days = (rec / revenue * 365.0) if (rec is not None and revenue and revenue > 0) else None
        creditor_days = (pay / purchase * 365.0) if (pay is not None and purchase and purchase > 0) else None
        wc = safe_float(v.get("working_capital"))
        if wc is None and v.get("current_assets") is not None and v.get("current_liabilities") is not None:
            wc = v["current_assets"] - v["current_liabilities"]

        kpis = [
            make_evidence(metric_id="gross_trading_margin_pct", metric_name="Gross Trading Margin", value=trading_margin, unit="percent",
                          formula="((Sales - Purchase Cost) / Sales) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="sales_realization_pct", metric_name="Sales Realization Rate", value=realization_pct, unit="percent",
                          formula="(Sales Realization / Total Sales) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="inventory_turnover", metric_name="Inventory Turnover", value=inv_turnover, unit="ratio",
                          formula="Purchase Cost / Inventory", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="debtor_days", metric_name="Debtor Days (DSO)", value=debtor_days, unit="days",
                          formula="(Receivables / Sales) * 365", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="creditor_days", metric_name="Creditor Days (DPO)", value=creditor_days, unit="days",
                          formula="(Payables / Purchase Cost) * 365", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="working_capital", metric_name="Working Capital", value=wc, unit="currency",
                          formula="Current Assets - Current Liabilities", reporting_period=period,
                          status=MetricStatus.REPORTED if "working_capital" in v else MetricStatus.CALCULATED),
        ]

        return finalize_domain_result(
            domain=BusinessDomain.TRADING,
            subcategory=subcategory,
            extraction=extraction,
            revenue=revenue,
            direct_costs=purchase,
            total_expenses=total_exp,
            industry_kpis=kpis,
            extra_derived={"debtor_days": debtor_days, "creditor_days": creditor_days, "working_capital": wc},
            revenue_analysis={"revenue": revenue, "sales_realization": realization, "realization_pct": realization_pct, "revenue_growth_pct": compute_revenue_growth(df, extraction.mapping.field_to_column)},
            cost_analysis={"purchase_cost": purchase, "operating_expenses": opex, "total_expenses": total_exp},
            cash_flow_analysis={"cash": v.get("cash"), "working_capital": wc, "receivables": rec, "payables": pay},
            investment_params=investment_params,
        )
