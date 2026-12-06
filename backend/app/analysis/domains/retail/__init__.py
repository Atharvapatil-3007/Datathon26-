"""Retail Business domain analyzer."""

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


class RetailAnalyzer:
    domain = BusinessDomain.RETAIL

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
            BusinessDomain.RETAIL,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
            entity_field_candidates=("store_name", "product_name"),
        )
        v = extraction.values
        period = extraction.reporting_period
        revenue = safe_float(v.get("revenue"))
        cogs = safe_float(v.get("cogs"))
        opex = safe_float(v.get("operating_expenses"))
        total_exp = safe_float(v.get("total_expenses"))
        if total_exp is None and cogs is not None:
            total_exp = cogs + (opex or 0.0) + (safe_float(v.get("marketing_spend")) or 0.0)

        sales_growth = compute_revenue_growth(df, extraction.mapping.field_to_column)
        inv = safe_float(v.get("inventory"))
        inv_turnover = annual_ratio(df, extraction.mapping.field_to_column, "cogs", "inventory")
        if inv_turnover is None:
            inv_turnover = safe_div(cogs, inv) if (cogs is not None and inv and inv > 0) else None
        stock_age = safe_float(v.get("stock_age_days"))
        if stock_age is None and inv_turnover and inv_turnover > 0:
            stock_age = 365.0 / inv_turnover
        tx = safe_float(v.get("transactions"))
        atv = safe_div(revenue, tx) if (revenue is not None and tx and tx > 0) else None
        mkt = safe_float(v.get("marketing_spend"))
        new_cust = safe_float(v.get("new_customers"))
        cac = safe_div(mkt, new_cust) if (mkt is not None and new_cust and new_cust > 0) else None

        kpis = [
            make_evidence(metric_id="sales_growth_pct", metric_name="Sales Growth", value=sales_growth, unit="percent",
                          formula="((Latest Sales - Earliest Sales) / |Earliest Sales|) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="inventory_turnover", metric_name="Inventory Turnover", value=inv_turnover, unit="ratio",
                          formula="COGS (last 12 months) / Average Inventory", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="stock_age_days", metric_name="Stock Ageing / Days Inventory", value=stock_age, unit="days",
                          formula="Reported Stock Age or 365 / Inventory Turnover", reporting_period=period,
                          status=MetricStatus.REPORTED if "stock_age_days" in v else MetricStatus.CALCULATED),
            make_evidence(metric_id="average_transaction_value", metric_name="Average Transaction Value", value=atv, unit="currency",
                          formula="Revenue / Transactions", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="customer_acquisition_cost", metric_name="Customer Acquisition Cost (CAC)", value=cac, unit="currency",
                          formula="Marketing Spend / New Customers", reporting_period=period, status=MetricStatus.CALCULATED),
        ]

        return finalize_domain_result(
            domain=BusinessDomain.RETAIL,
            subcategory=subcategory,
            extraction=extraction,
            revenue=revenue,
            direct_costs=cogs,
            total_expenses=total_exp,
            industry_kpis=kpis,
            extra_derived={"inventory_turnover": inv_turnover, "cac": cac},
            revenue_analysis={"total_sales": revenue, "revenue_growth_pct": sales_growth, "average_transaction_value": atv},
            cost_analysis={"cogs": cogs, "operating_expenses": opex, "marketing_spend": mkt, "total_expenses": total_exp},
            cash_flow_analysis={"cash": v.get("cash"), "operating_cash_flow": v.get("operating_cash_flow"), "inventory": inv},
            investment_params=investment_params,
        )
