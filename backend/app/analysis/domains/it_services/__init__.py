"""IT / Software Services domain analyzer."""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from app.analysis.domain_registry import BusinessDomain
from app.analysis.domains.base import DomainAnalysisResult
from app.analysis.domains.common import compute_revenue_growth, finalize_domain_result
from app.analysis.evidence_generator import make_evidence
from app.analysis.financial_calculator import safe_div, safe_float, safe_pct
from app.analysis.metric_engine import extract_domain_metrics
from app.analysis.types import MetricStatus


class ITServicesAnalyzer:
    domain = BusinessDomain.IT_SERVICES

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
            BusinessDomain.IT_SERVICES,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
            entity_field_candidates=("project_or_client",),
        )
        v = extraction.values
        period = extraction.reporting_period
        revenue = safe_float(v.get("revenue"))
        cogs = safe_float(v.get("cogs"))
        opex = safe_float(v.get("operating_expenses"))
        total_exp = safe_float(v.get("total_expenses"))
        if total_exp is None and (cogs is not None or opex is not None):
            total_exp = (cogs or 0.0) + (opex or 0.0)

        mrr = safe_float(v.get("mrr"))
        arr = safe_float(v.get("arr"))
        if arr is None and mrr is not None:
            arr = mrr * 12.0
        rec_rev = safe_float(v.get("recurring_revenue")) or arr or mrr
        rec_share = safe_pct(rec_rev, revenue) if (rec_rev is not None and revenue and revenue > 0) else None

        churn = safe_float(v.get("churn_rate_pct"))
        if churn is None and v.get("churned_customers") is not None and v.get("customers"):
            churn = safe_pct(v["churned_customers"], v["customers"])
        retention = safe_float(v.get("retention_rate_pct"))
        if retention is None and churn is not None:
            retention = max(0.0, 100.0 - churn)

        util = safe_float(v.get("employee_utilization_pct"))
        if util is None and v.get("billable_hours") is not None and v.get("available_hours"):
            util = safe_pct(v["billable_hours"], v["available_hours"])

        # Customer concentration: largest client share of revenue
        top_conc: Optional[float] = None
        if revenue and revenue > 0 and extraction.entity_rows:
            revs = [safe_float(r.get("revenue")) for r in extraction.entity_rows if safe_float(r.get("revenue")) is not None]
            if revs:
                top_conc = max(revs) / revenue * 100.0

        op_margin = safe_pct((revenue - (total_exp or 0.0)), revenue) if (revenue is not None and total_exp is not None) else None

        kpis = [
            make_evidence(metric_id="mrr", metric_name="Monthly Recurring Revenue (MRR)", value=mrr, unit="currency",
                          formula="Reported MRR", reporting_period=period, status=MetricStatus.REPORTED),
            make_evidence(metric_id="arr", metric_name="Annual Recurring Revenue (ARR)", value=arr, unit="currency",
                          formula="Reported ARR or MRR * 12", reporting_period=period,
                          status=MetricStatus.REPORTED if "arr" in v else MetricStatus.CALCULATED),
            make_evidence(metric_id="recurring_revenue_share_pct", metric_name="Recurring Revenue Share", value=rec_share, unit="percent",
                          formula="(Recurring Revenue / Total Revenue) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="retention_rate_pct", metric_name="Customer Retention Rate", value=retention, unit="percent",
                          formula="Reported Retention or (100 - Churn Rate)", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="churn_rate_pct", metric_name="Customer Churn Rate", value=churn, unit="percent",
                          formula="(Churned Customers / Active Customers) * 100", reporting_period=period,
                          status=MetricStatus.REPORTED if "churn_rate_pct" in v else MetricStatus.CALCULATED),
            make_evidence(metric_id="employee_utilization_pct", metric_name="Employee Utilization", value=util, unit="percent",
                          formula="(Billable Hours / Available Hours) * 100", reporting_period=period,
                          status=MetricStatus.REPORTED if "employee_utilization_pct" in v else MetricStatus.CALCULATED),
            make_evidence(metric_id="top_customer_concentration_pct", metric_name="Top Client Concentration", value=top_conc, unit="percent",
                          formula="(Top Client Revenue / Total Revenue) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="operating_margin_pct", metric_name="Operating Margin", value=op_margin, unit="percent",
                          formula="(Operating Profit / Revenue) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
        ]

        return finalize_domain_result(
            domain=BusinessDomain.IT_SERVICES,
            subcategory=subcategory,
            extraction=extraction,
            revenue=revenue,
            direct_costs=cogs,
            total_expenses=total_exp,
            industry_kpis=kpis,
            extra_derived={"churn_rate_pct": churn, "top_customer_concentration_pct": top_conc},
            revenue_analysis={"revenue": revenue, "mrr": mrr, "arr": arr, "recurring_revenue": rec_rev, "revenue_growth_pct": compute_revenue_growth(df, extraction.mapping.field_to_column)},
            cost_analysis={"delivery_cogs": cogs, "operating_expenses": opex, "total_expenses": total_exp},
            cash_flow_analysis={"cash": v.get("cash"), "operating_cash_flow": v.get("operating_cash_flow"), "receivables": v.get("receivables")},
            investment_params=investment_params,
        )
