"""Shared helper builders reused across industry domain analyzers."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from app.analysis.domain_registry import BusinessDomain, get_domain
from app.analysis.domains.base import DomainAnalysisResult
from app.analysis.evidence_generator import (
    AnalystReport,
    AnalystReportSection,
    MetricEvidence,
)
from app.analysis.financial_calculator import safe_div, safe_float, safe_pct
from app.analysis.investment_analyzer import evaluate_investment_decision
from app.analysis.metric_engine import DomainExtraction
from app.analysis.profitability_analyzer import analyze_profitability
from app.analysis.recommendation_engine import generate_domain_recommendations
from app.analysis.risk_analyzer import assess_risks
from app.analysis.scenario_engine import default_scenarios_for_domain
from app.analysis.periods import safe_to_datetime
from app.analysis.types import (
    HealthScore,
    LabeledMetric,
    MetricDirection,
    MetricId,
    MetricStatus,
    MetricUnit,
)


def compute_revenue_growth(
    df: Optional[pd.DataFrame], field_to_col: Dict[str, str]
) -> Optional[float]:
    date_col = field_to_col.get("period_date")
    rev_col = field_to_col.get("revenue")
    if df is None or not date_col or not rev_col or date_col not in df.columns or rev_col not in df.columns:
        return None
    tmp = df[[date_col, rev_col]].copy()
    tmp["_dt"] = safe_to_datetime(tmp[date_col], date_col, tmp)
    tmp["_v"] = pd.to_numeric(tmp[rev_col], errors="coerce")
    tmp = tmp.dropna(subset=["_dt", "_v"]).sort_values("_dt")
    if len(tmp) < 2:
        return None
    grouped = tmp.groupby("_dt", sort=True)["_v"].sum()
    if len(grouped) < 2 or grouped.iloc[0] == 0:
        return None
    return float((grouped.iloc[-1] - grouped.iloc[0]) / abs(grouped.iloc[0]) * 100.0)


def annual_ratio(
    df: Optional[pd.DataFrame],
    field_to_col: Dict[str, str],
    flow_field: str,
    balance_field: str,
) -> Optional[float]:
    """Last-12-months flow / average balance, or ``None`` without dates.

    Keeps turnover and return KPIs on a yearly basis (see ``app.analysis.annualize``).
    """
    from app.analysis.annualize import annual_values

    basis = annual_values(
        df,
        field_to_col.get("period_date"),
        {flow_field: field_to_col.get(flow_field)},
        {balance_field: field_to_col.get(balance_field)},
    )
    if basis is None or flow_field not in basis.flows or not basis.balances.get(balance_field):
        return None
    return basis.flows[flow_field] / basis.balances[balance_field]


def enrich_entity_profitability(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        rev = safe_float(item.get("revenue"))
        cogs = safe_float(item.get("cogs")) or safe_float(item.get("purchase_cost")) or safe_float(item.get("treatment_cost"))
        opex = safe_float(item.get("operating_expenses")) or safe_float(item.get("staff_cost")) or 0.0
        tot = safe_float(item.get("total_expenses"))
        if tot is None and cogs is not None:
            tot = cogs + opex
        gp = safe_float(item.get("gross_profit"))
        if gp is None and rev is not None and cogs is not None:
            gp = rev - cogs
        np_val = safe_float(item.get("net_profit"))
        if np_val is None and rev is not None and tot is not None:
            np_val = rev - tot
        item["gross_profit"] = gp
        item["net_profit"] = np_val
        item["gross_margin_pct"] = safe_pct(gp, rev)
        item["net_margin_pct"] = safe_pct(np_val, rev)
        out.append(item)
    return out


def finalize_domain_result(
    *,
    domain: BusinessDomain,
    subcategory: Optional[str],
    extraction: DomainExtraction,
    revenue: Optional[float],
    direct_costs: Optional[float],
    total_expenses: Optional[float],
    industry_kpis: List[MetricEvidence],
    extra_derived: Dict[str, Optional[float]],
    revenue_analysis: Dict[str, Any],
    cost_analysis: Dict[str, Any],
    cash_flow_analysis: Dict[str, Any],
    investment_params: Optional[Dict[str, Any]] = None,
    industry_highlights: Optional[List[str]] = None,
) -> DomainAnalysisResult:
    domain_def = get_domain(domain)
    v = extraction.values
    entity_rows = enrich_entity_profitability(extraction.entity_rows)

    # ROI on an equity base: last-12-months profit over average equity, and
    # nothing at all when equity is negative (a loss would read as a return).
    equity = safe_float(v.get("equity"))
    annual_roe = extraction.annual_return_on_equity
    profitability = analyze_profitability(
        annual_roi_pct=annual_roe * 100.0 if (annual_roe is not None and equity and equity > 0) else None,
        roi_not_meaningful=equity is not None and equity <= 0,
        revenue=revenue,
        direct_costs=direct_costs,
        total_expenses=total_expenses,
        reported_gross_profit=v.get("gross_profit"),
        reported_net_profit=v.get("net_profit"),
        investment_base=v.get("equity") or total_expenses,
        entity_rows=entity_rows,
        reporting_period=extraction.reporting_period,
        source_columns=extraction.source_columns,
    )

    derived: Dict[str, Optional[float]] = {
        "gross_profit": profitability.gross_profit,
        "gross_margin_pct": profitability.gross_margin_pct,
        "net_profit": profitability.net_profit,
        "net_margin_pct": profitability.net_margin_pct,
        "roi_pct": profitability.roi_pct,
        "total_expenses": total_expenses,
        "investment_base": v.get("equity") or total_expenses,
        **extra_derived,
    }

    risks = assess_risks(domain, values=v, derived=derived, entity_rows=entity_rows)

    inv_params = investment_params or {}
    investment_eval = evaluate_investment_decision(
        domain,
        values=v,
        derived=derived,
        risk_titles=[r.title for r in risks.risks],
        proposed_investment=inv_params.get("proposed_investment"),
        expected_selling_revenue=inv_params.get("expected_selling_revenue"),
        discount_rate_pct=inv_params.get("discount_rate_pct"),
        cash_flow_schedule=inv_params.get("cash_flow_schedule"),
    )

    scenarios = default_scenarios_for_domain(domain, values=v, derived=derived)
    recs = generate_domain_recommendations(
        domain,
        values=v,
        derived=derived,
        profitability=profitability,
        risks=risks,
        investment=investment_eval,
    )

    strengths: List[str] = []
    weaknesses: List[str] = []
    opportunities: List[str] = []

    if profitability.net_margin_pct is not None:
        if profitability.net_margin_pct >= 15:
            strengths.append(f"Healthy net margin at {profitability.net_margin_pct:.1f}%")
        elif profitability.net_margin_pct < 0:
            weaknesses.append(f"Operating at a net loss ({profitability.net_margin_pct:.1f}% margin)")
        elif profitability.net_margin_pct < 6:
            weaknesses.append(f"Thin net margin ({profitability.net_margin_pct:.1f}%)")
    if profitability.most_profitable_entity:
        strengths.append(f"Top-performing {domain_def.terminology.get('entity_singular', 'segment')}: {profitability.most_profitable_entity}")
    if profitability.loss_making_entities:
        weaknesses.append(f"Loss-making segment(s): {', '.join(profitability.loss_making_entities[:3])}")
    if revenue_analysis.get("revenue_growth_pct") is not None:
        g = float(revenue_analysis["revenue_growth_pct"])
        if g > 5:
            strengths.append(f"Positive revenue growth ({g:+.1f}%)")
            opportunities.append("Capitalize on top-line momentum while preserving unit margins")
        elif g < -5:
            weaknesses.append(f"Declining revenue ({g:+.1f}%)")

    # Simple domain health score
    dims: Dict[str, float] = {}
    if profitability.net_margin_pct is not None:
        dims["profitability"] = max(0.0, min(100.0, profitability.net_margin_pct / 20.0 * 100.0)) if profitability.net_margin_pct > 0 else 0.0
    if v.get("current_assets") is not None and v.get("current_liabilities") and v["current_liabilities"] > 0:
        cr = v["current_assets"] / v["current_liabilities"]
        dims["liquidity"] = max(0.0, min(100.0, (cr - 0.5) / 1.5 * 100.0))
    if v.get("debt") is not None and v.get("equity") and v["equity"] > 0:
        de = v["debt"] / v["equity"]
        dims["leverage"] = max(0.0, min(100.0, (2.5 - de) / 2.0 * 100.0))
    if revenue_analysis.get("revenue_growth_pct") is not None:
        dims["growth"] = max(0.0, min(100.0, (float(revenue_analysis["revenue_growth_pct"]) + 10.0) / 25.0 * 100.0))

    overall = sum(dims.values()) / len(dims) if dims else 0.0
    grade = "A" if overall >= 90 else ("B" if overall >= 80 else ("C" if overall >= 70 else ("D" if overall >= 60 else "F")))
    health = HealthScore(overall_score=round(overall, 2), grade=grade, dimensions=dims)

    kpi_bullets = [
        f"{k.metric_name}: {k.display_value} [{k.status.value.upper()}]"
        for k in industry_kpis
        if k.value is not None
    ]
    if industry_highlights:
        kpi_bullets = industry_highlights + kpi_bullets

    report = AnalystReport(
        domain=domain.value,
        domain_display_name=domain_def.display_name,
        subcategory=subcategory,
        sections=[
            AnalystReportSection(1, "business_overview", "Business Overview",
                                 f"{domain_def.display_name} financial health score: {health.overall_score:.1f}/100 (grade {health.grade}).",
                                 [f"Revenue: {revenue:,.2f}" if revenue is not None else "Revenue: Unavailable",
                                  f"Net Profit: {profitability.net_profit:,.2f}" if profitability.net_profit is not None else "Net Profit: Unavailable"]),
            AnalystReportSection(2, "revenue_analysis", "Revenue Analysis",
                                 f"Analyzes {domain_def.terminology.get('revenue_term', 'revenue')} and period growth.",
                                 [f"{k}: {val:,.2f}" if isinstance(val, (int, float)) else f"{k}: {val}"
                                  for k, val in revenue_analysis.items() if val is not None and not isinstance(val, list)][:5]),
            AnalystReportSection(3, "profitability_analysis", "Profitability Analysis",
                                 "Evaluates gross margin, net margin, ROI, and break-even.",
                                 [f"Gross Margin: {profitability.gross_margin_pct:.2f}%" if profitability.gross_margin_pct is not None else "Gross Margin: Unavailable",
                                  f"Net Margin: {profitability.net_margin_pct:.2f}%" if profitability.net_margin_pct is not None else "Net Margin: Unavailable",
                                  f"ROI: {profitability.roi_pct:.2f}%" if profitability.roi_pct is not None else "ROI: Unavailable"]),
            AnalystReportSection(4, "cost_analysis", "Cost Analysis",
                                 f"Evaluates {domain_def.terminology.get('direct_cost_term', 'cost structure')}.",
                                 [f"Direct Costs: {direct_costs:,.2f}" if direct_costs is not None else "Direct Costs: Unavailable",
                                  f"Total Expenses: {total_expenses:,.2f}" if total_expenses is not None else "Total Expenses: Unavailable"]),
            AnalystReportSection(5, "financial_health", "Financial Health",
                                 "Evaluates liquidity, cash flow, and leverage.",
                                 [f"{k}: {val:,.2f}" if isinstance(val, (int, float)) else f"{k}: {val}"
                                  for k, val in cash_flow_analysis.items() if val is not None and not isinstance(val, (list, dict))][:5]),
            AnalystReportSection(6, "industry_specific_analysis", f"{domain_def.display_name} KPIs",
                                 f"Industry-specific KPIs for {domain_def.display_name}.",
                                 kpi_bullets or ["Upload industry-specific columns to unlock additional KPIs."]),
            AnalystReportSection(7, "risk_identification", "Risk Identification",
                                 f"Risk level: {risks.overall_risk_level}.",
                                 [f"[{r.severity.value.upper()}] {r.title}: {r.description}" for r in risks.risks[:5]] or ["No material risks flagged."]),
            AnalystReportSection(8, "opportunity_identification", "Opportunity Identification",
                                 "Areas for margin and capital efficiency improvement.",
                                 opportunities or ["Track unit-level costs and customer metrics to uncover upside."]),
            AnalystReportSection(9, "investment_and_expansion_analysis", "Investment & Expansion Analysis",
                                 f"Decision: {investment_eval.decision}. {investment_eval.financial_justification}",
                                 [f"Confidence: {investment_eval.confidence.upper()}"]),
            AnalystReportSection(10, "actionable_recommendations", "Actionable Recommendations",
                                 "Practical next steps backed by financial metrics.",
                                 [f"[{r.priority.value.upper()}] {r.title}: {r.action}" for r in recs]),
        ],
    )

    labeled: List[LabeledMetric] = []
    metric_pairs: List[Tuple[MetricId, str, Optional[float], MetricUnit, MetricStatus, MetricDirection]] = [
        (MetricId.REVENUE, "Revenue", revenue, MetricUnit.CURRENCY, MetricStatus.REPORTED if "revenue" in v else MetricStatus.CALCULATED, MetricDirection.HIGHER_BETTER),
        (MetricId.COGS, "Direct Costs", direct_costs, MetricUnit.CURRENCY, MetricStatus.REPORTED if "cogs" in v else MetricStatus.CALCULATED, MetricDirection.LOWER_BETTER),
        (MetricId.EXPENSES_TOTAL, "Total Expenses", total_expenses, MetricUnit.CURRENCY, MetricStatus.REPORTED if "total_expenses" in v else MetricStatus.CALCULATED, MetricDirection.LOWER_BETTER),
        (MetricId.GROSS_PROFIT, "Gross Profit", profitability.gross_profit, MetricUnit.CURRENCY, MetricStatus.REPORTED if "gross_profit" in v else MetricStatus.CALCULATED, MetricDirection.HIGHER_BETTER),
        (MetricId.NET_PROFIT, "Net Profit", profitability.net_profit, MetricUnit.CURRENCY, MetricStatus.REPORTED if "net_profit" in v else MetricStatus.CALCULATED, MetricDirection.HIGHER_BETTER),
        (MetricId.CASH, "Cash", safe_float(v.get("cash")), MetricUnit.CURRENCY, MetricStatus.REPORTED, MetricDirection.HIGHER_BETTER),
        (MetricId.DEBT, "Total Debt", safe_float(v.get("debt")), MetricUnit.CURRENCY, MetricStatus.REPORTED, MetricDirection.LOWER_BETTER),
        (MetricId.EQUITY, "Equity", safe_float(v.get("equity")), MetricUnit.CURRENCY, MetricStatus.REPORTED, MetricDirection.HIGHER_BETTER),
        (MetricId.ASSETS, "Total Assets", safe_float(v.get("assets")), MetricUnit.CURRENCY, MetricStatus.REPORTED, MetricDirection.HIGHER_BETTER),
        (MetricId.LIABILITIES, "Total Liabilities", safe_float(v.get("liabilities")), MetricUnit.CURRENCY, MetricStatus.REPORTED, MetricDirection.LOWER_BETTER),
        (MetricId.CASH_FLOW_OPERATIONS, "Operating Cash Flow", safe_float(v.get("operating_cash_flow")), MetricUnit.CURRENCY, MetricStatus.REPORTED, MetricDirection.HIGHER_BETTER),
    ]
    for mid, dname, val, unit, st, drc in metric_pairs:
        if val is not None:
            labeled.append(
                LabeledMetric(
                    metric_id=mid,
                    display_name=dname,
                    value=val,
                    unit=unit,
                    status=st,
                    direction=drc,
                    source_columns=list(extraction.source_columns.get(mid.value, [])),
                )
            )

    all_evidence = list(extraction.evidence) + profitability.evidence + industry_kpis
    return DomainAnalysisResult(
        domain=domain,
        domain_display_name=domain_def.display_name,
        subcategory=subcategory,
        extraction=extraction,
        revenue_analysis=revenue_analysis,
        cost_analysis=cost_analysis,
        profitability=profitability,
        cash_flow_analysis=cash_flow_analysis,
        project_performance=entity_rows,
        industry_kpis=industry_kpis,
        risk_assessment=risks,
        investment_evaluation=investment_eval,
        scenarios=scenarios,
        recommendations=recs,
        opportunities=opportunities,
        strengths=strengths,
        weaknesses=weaknesses,
        analyst_report=report,
        evidence=all_evidence,
        labeled_metrics=labeled,
        health_score=health,
        warnings=extraction.validation_warnings,
    )
