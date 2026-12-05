"""Deep Real Estate / Builder / Construction Financial Intelligence Analyzer.

Implements:
  A. Revenue Analysis (property sales, booking vs realized, per project/unit/sqft, pending payments, growth, contribution)
  B. Cost Analysis (land, construction, material, labour, architect, approvals/legal, marketing/brokerage, admin, interest, maintenance, spike detection)
  C. Profitability Analysis (gross/net profit & margin, project-wise profitability, profit/unit, profit/sqft, ROI, break-even, project comparison)
  D. Cash Flow Analysis (collected cash vs booked vs recognized, pending receivables, contractor payments, supplier liabilities, loans/interest, liquidity risk)
  E. Project Performance Analysis (estimated vs actual cost, variance, conditional completion %, units sold/remaining, ASP, cost/sqft, status classification)
  F. Investment Decision Analysis (new project / land / expansion with NPV/IRR when time-series cash flows exist)
  G. 10-section Structured Analyst Report + MetricEvidence provenance
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

from app.analysis.domain_registry import BusinessDomain, get_domain
from app.analysis.domains.base import DomainAnalysisResult
from app.analysis.evidence_generator import (
    AnalystReport,
    AnalystReportSection,
    MetricEvidence,
    make_evidence,
)
from app.analysis.financial_calculator import (
    calc_gross_profit,
    calc_net_profit,
    calc_roi,
    safe_div,
    safe_float,
    safe_pct,
)
from app.analysis.investment_analyzer import evaluate_investment_decision
from app.analysis.metric_engine import DomainExtraction, extract_domain_metrics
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


_COST_COMPONENTS = (
    ("land_cost", "Land Acquisition Cost"),
    ("construction_cost", "Construction Cost"),
    ("material_cost", "Material Cost"),
    ("labour_cost", "Labour Cost"),
    ("architect_consultant_fees", "Architect & Consultant Fees"),
    ("approval_legal_cost", "Government Approval & Legal Costs"),
    ("marketing_brokerage_cost", "Marketing & Brokerage Expenses"),
    ("admin_expenses", "Administrative Expenses"),
    ("interest_expense", "Interest & Financing Costs"),
    ("maintenance_other_cost", "Maintenance & Other Project Expenses"),
)

_DIRECT_COST_COMPONENTS = ("land_cost", "construction_cost", "material_cost", "labour_cost")


class RealEstateAnalyzer:
    domain = BusinessDomain.REAL_ESTATE

    def analyze(
        self,
        *,
        profile: Optional[Dict[str, Any]] = None,
        df: Optional[pd.DataFrame] = None,
        subcategory: Optional[str] = None,
        mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
        investment_params: Optional[Dict[str, Any]] = None,
    ) -> DomainAnalysisResult:
        domain_def = get_domain(BusinessDomain.REAL_ESTATE)
        extraction = extract_domain_metrics(
            BusinessDomain.REAL_ESTATE,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
            entity_field_candidates=("project_name",),
        )
        v = extraction.values
        period = extraction.reporting_period
        src = extraction.source_columns
        evidence: List[MetricEvidence] = list(extraction.evidence)

        # ---- Resolve revenue & cost totals without double counting ----------
        revenue = safe_float(v.get("revenue"))
        if revenue is None:
            revenue = safe_float(v.get("property_sales_revenue")) or safe_float(v.get("realized_revenue")) or safe_float(v.get("booking_revenue"))

        # Direct cost calculation: prefer explicit construction+land; if construction_cost absent, use material+labour
        direct_cost_parts: List[float] = []
        direct_formula_parts: List[str] = []
        if "land_cost" in v:
            direct_cost_parts.append(v["land_cost"])
            direct_formula_parts.append("Land Cost")
        if "construction_cost" in v:
            direct_cost_parts.append(v["construction_cost"])
            direct_formula_parts.append("Construction Cost")
        else:
            if "material_cost" in v:
                direct_cost_parts.append(v["material_cost"])
                direct_formula_parts.append("Material Cost")
            if "labour_cost" in v:
                direct_cost_parts.append(v["labour_cost"])
                direct_formula_parts.append("Labour Cost")

        if direct_cost_parts:
            direct_costs: Optional[float] = sum(direct_cost_parts)
            direct_formula = " + ".join(direct_formula_parts)
        elif "cogs" in v:
            direct_costs = v["cogs"]
            direct_formula = "Reported Direct Costs / COGS"
        else:
            direct_costs = None
            direct_formula = "Unavailable"

        # Total expenses: prefer reported total_expenses / actual_expenditure, else sum distinct cost buckets
        overhead_keys = (
            "architect_consultant_fees",
            "approval_legal_cost",
            "marketing_brokerage_cost",
            "admin_expenses",
            "interest_expense",
            "maintenance_other_cost",
            "operating_expenses",
        )
        overhead_sum = sum(v[k] for k in overhead_keys if k in v)
        has_overhead = any(k in v for k in overhead_keys)

        if "actual_expenditure" in v:
            total_expenses: Optional[float] = v["actual_expenditure"]
        elif "total_expenses" in v:
            total_expenses = v["total_expenses"]
        elif direct_costs is not None:
            total_expenses = direct_costs + (overhead_sum if has_overhead else 0.0)
        elif has_overhead:
            total_expenses = overhead_sum
        else:
            total_expenses = None

        # ---- A. Revenue Analysis ------------------------------------------
        booking_rev = safe_float(v.get("booking_revenue"))
        realized_rev = safe_float(v.get("realized_revenue"))
        prop_sales_rev = safe_float(v.get("property_sales_revenue")) or revenue
        collected_cash = safe_float(v.get("collected_cash"))
        pending_payments = safe_float(v.get("pending_customer_payments"))
        if pending_payments is None and (booking_rev or revenue) is not None and collected_cash is not None:
            pending_payments = max(0.0, float(booking_rev or revenue or 0.0) - collected_cash)

        total_units = safe_float(v.get("total_units"))
        units_sold = safe_float(v.get("units_sold"))
        units_remaining = safe_float(v.get("units_remaining"))
        if units_remaining is None and total_units is not None and units_sold is not None:
            units_remaining = max(0.0, total_units - units_sold)

        total_sqft = safe_float(v.get("total_sqft"))
        sold_sqft = safe_float(v.get("sold_sqft"))
        area_denom = sold_sqft or total_sqft

        project_count = len(extraction.entity_rows)
        rev_per_project = safe_div(revenue, project_count) if project_count > 0 else None
        rev_per_unit = safe_div(revenue, units_sold or total_units)
        rev_per_sqft = safe_div(revenue, area_denom)
        rev_growth_pct = _compute_revenue_growth(df, extraction.mapping.field_to_column)
        realization_pct = safe_pct(realized_rev or collected_cash, booking_rev or revenue)
        collection_rate_pct = safe_pct(collected_cash, booking_rev or revenue)

        project_contributions = []
        if revenue and revenue > 0 and extraction.entity_rows:
            for row in extraction.entity_rows:
                p_rev = safe_float(row.get("revenue")) or safe_float(row.get("property_sales_revenue")) or safe_float(row.get("booking_revenue"))
                if p_rev is not None:
                    project_contributions.append(
                        {
                            "project_name": row["entity_name"],
                            "revenue": round(p_rev, 2),
                            "contribution_pct": round(p_rev / revenue * 100.0, 2),
                        }
                    )
            project_contributions.sort(key=lambda x: x["revenue"], reverse=True)

        revenue_analysis = {
            "total_project_revenue": revenue,
            "property_sales_revenue": prop_sales_rev,
            "booking_revenue": booking_rev,
            "realized_revenue": realized_rev,
            "booking_vs_realized_gap": (
                round(booking_rev - realized_rev, 2)
                if booking_rev is not None and realized_rev is not None
                else None
            ),
            "pending_customer_payments": pending_payments,
            "revenue_per_project": rev_per_project,
            "revenue_per_unit": rev_per_unit,
            "revenue_per_sqft": rev_per_sqft,
            "revenue_growth_pct": rev_growth_pct,
            "revenue_realization_pct": realization_pct,
            "collection_rate_pct": collection_rate_pct,
            "project_contributions": project_contributions,
        }

        # ---- B. Cost Analysis & Abnormal Expenditure Detection -------------
        cost_breakdown: List[Dict[str, Any]] = []
        for fid, label in _COST_COMPONENTS:
            val = safe_float(v.get(fid))
            if val is not None:
                cost_breakdown.append(
                    {
                        "cost_id": fid,
                        "label": label,
                        "amount": round(val, 2),
                        "pct_of_revenue": round(val / revenue * 100.0, 2) if revenue and revenue > 0 else None,
                        "pct_of_total_cost": round(val / total_expenses * 100.0, 2) if total_expenses and total_expenses > 0 else None,
                    }
                )
        cost_breakdown.sort(key=lambda c: c["amount"], reverse=True)
        largest_cost = cost_breakdown[0] if cost_breakdown else None

        abnormal_expenditures = _detect_abnormal_expenditures(
            df=df,
            extraction=extraction,
            field_to_col=extraction.mapping.field_to_column,
        )

        cost_per_sqft = safe_div(total_expenses, total_sqft or sold_sqft)
        estimated_cost_total = safe_float(v.get("estimated_cost"))
        actual_exp_total = safe_float(v.get("actual_expenditure")) or total_expenses
        budget_variance_amt = (
            actual_exp_total - estimated_cost_total
            if estimated_cost_total is not None and actual_exp_total is not None
            else None
        )
        budget_variance_pct = (
            safe_pct(budget_variance_amt, estimated_cost_total)
            if budget_variance_amt is not None and estimated_cost_total and estimated_cost_total > 0
            else None
        )

        cost_analysis = {
            "direct_costs": direct_costs,
            "direct_cost_formula": direct_formula,
            "total_expenses": total_expenses,
            "estimated_total_cost": estimated_cost_total,
            "actual_expenditure": actual_exp_total,
            "budget_variance_amount": budget_variance_amt,
            "budget_variance_pct": budget_variance_pct,
            "cost_per_sqft": cost_per_sqft,
            "cost_breakdown": cost_breakdown,
            "largest_cost_driver": largest_cost,
            "abnormal_expenditure_alerts": abnormal_expenditures,
        }

        # ---- E. Project Performance Analysis (feeds C & D too) -------------
        project_perf = _analyze_projects(extraction)

        # ---- C. Profitability Analysis -------------------------------------
        avg_sp = safe_div(revenue, units_sold) if units_sold and units_sold > 0 else None
        vc_per_unit = safe_div(direct_costs, total_units or units_sold) if (total_units or units_sold) else None
        fixed_est = overhead_sum if has_overhead else None

        profitability = analyze_profitability(
            revenue=revenue,
            direct_costs=direct_costs,
            total_expenses=total_expenses,
            reported_gross_profit=v.get("gross_profit"),
            reported_net_profit=v.get("net_profit"),
            investment_base=v.get("equity") or total_expenses,
            fixed_costs=fixed_est,
            avg_selling_price=avg_sp,
            variable_cost_per_unit=vc_per_unit,
            entity_rows=project_perf,
            reporting_period=period,
            source_columns=src,
        )

        profit_per_unit = safe_div(profitability.net_profit, units_sold or total_units)
        profit_per_sqft = safe_div(profitability.net_profit, area_denom)

        # ---- D. Cash Flow Analysis -----------------------------------------
        contractor_pay = safe_float(v.get("contractor_payments"))
        supplier_liab = safe_float(v.get("supplier_liabilities")) or safe_float(v.get("payables"))
        loan_repay = safe_float(v.get("loan_repayments"))
        interest_paid = safe_float(v.get("interest_expense"))
        cash_on_hand = safe_float(v.get("cash"))
        ocf = safe_float(v.get("operating_cash_flow"))
        ocf_status = MetricStatus.REPORTED
        if ocf is None and collected_cash is not None:
            outflows = sum(
                x for x in (contractor_pay, v.get("admin_expenses"), v.get("marketing_brokerage_cost"), interest_paid)
                if x is not None
            )
            if contractor_pay is not None or total_expenses is not None:
                est_out = outflows if contractor_pay is not None else float(total_expenses or 0.0)
                ocf = collected_cash - est_out
                ocf_status = MetricStatus.ESTIMATED

        wc = safe_float(v.get("working_capital"))
        if wc is None and v.get("current_assets") is not None and v.get("current_liabilities") is not None:
            wc = v["current_assets"] - v["current_liabilities"]

        # Distinction between booked, collected, recognized revenue
        cash_flow_analysis = {
            "revenue_recognition_distinction": {
                "booked_revenue": booking_rev,
                "collected_cash": collected_cash,
                "recognized_revenue": realized_rev or revenue,
                "uncollected_bookings": (
                    round(booking_rev - collected_cash, 2)
                    if booking_rev is not None and collected_cash is not None
                    else pending_payments
                ),
            },
            "cash_on_hand": cash_on_hand,
            "cash_inflows_from_sales": collected_cash,
            "customer_outstanding_payments": pending_payments,
            "payments_to_contractors": contractor_pay,
            "supplier_liabilities": supplier_liab,
            "loan_repayments": loan_repay,
            "interest_payments": interest_paid,
            "operating_cash_flow": ocf,
            "operating_cash_flow_status": ocf_status.value,
            "working_capital": wc,
            "project_cash_requirements": [
                {
                    "project_name": p["entity_name"],
                    "cash_collected": p.get("collected_cash"),
                    "actual_expenditure": p.get("actual_expenditure"),
                    "net_cash_surplus_or_deficit": p.get("net_cash_position"),
                }
                for p in project_perf
                if p.get("net_cash_position") is not None
            ],
        }

        # ---- Derived metrics map & Industry KPI Evidence -------------------
        derived: Dict[str, Optional[float]] = {
            "gross_profit": profitability.gross_profit,
            "gross_margin_pct": profitability.gross_margin_pct,
            "net_profit": profitability.net_profit,
            "net_margin_pct": profitability.net_margin_pct,
            "roi_pct": profitability.roi_pct,
            "profit_per_unit": profit_per_unit,
            "profit_per_sqft": profit_per_sqft,
            "revenue_per_unit": rev_per_unit,
            "revenue_per_sqft": rev_per_sqft,
            "cost_per_sqft": cost_per_sqft,
            "budget_variance_pct": budget_variance_pct,
            "collection_rate_pct": collection_rate_pct,
            "units_remaining": units_remaining,
            "working_capital": wc,
            "total_expenses": total_expenses,
            "investment_base": v.get("equity") or total_expenses,
        }

        industry_kpis = [
            make_evidence(
                metric_id="revenue_per_unit",
                metric_name="Revenue per Unit",
                value=rev_per_unit,
                unit="currency",
                formula="Total Revenue / Units Sold (or Total Units)",
                reporting_period=period,
                status=MetricStatus.CALCULATED,
            ),
            make_evidence(
                metric_id="revenue_per_sqft",
                metric_name="Revenue per Sq Ft",
                value=rev_per_sqft,
                unit="currency",
                formula="Total Revenue / Sold or Total Sq Ft",
                reporting_period=period,
                status=MetricStatus.CALCULATED,
            ),
            make_evidence(
                metric_id="cost_per_sqft",
                metric_name="Cost per Sq Ft",
                value=cost_per_sqft,
                unit="currency",
                formula="Total Expenditure / Total Sq Ft",
                reporting_period=period,
                status=MetricStatus.CALCULATED,
            ),
            make_evidence(
                metric_id="profit_per_unit",
                metric_name="Profit per Unit",
                value=profit_per_unit,
                unit="currency",
                formula="Net Profit / Units Sold (or Total Units)",
                reporting_period=period,
                status=MetricStatus.CALCULATED,
            ),
            make_evidence(
                metric_id="profit_per_sqft",
                metric_name="Profit per Sq Ft",
                value=profit_per_sqft,
                unit="currency",
                formula="Net Profit / Sold or Total Sq Ft",
                reporting_period=period,
                status=MetricStatus.CALCULATED,
            ),
            make_evidence(
                metric_id="collection_rate_pct",
                metric_name="Cash Collection Rate",
                value=collection_rate_pct,
                unit="percent",
                formula="(Collected Cash / Booking or Sales Revenue) * 100",
                reporting_period=period,
                status=MetricStatus.CALCULATED,
            ),
            make_evidence(
                metric_id="budget_variance_pct",
                metric_name="Portfolio Budget Variance",
                value=budget_variance_pct,
                unit="percent",
                formula="((Actual Expenditure - Estimated Cost) / Estimated Cost) * 100",
                reporting_period=period,
                status=MetricStatus.CALCULATED,
            ),
            make_evidence(
                metric_id="operating_cash_flow",
                metric_name="Operating Cash Flow",
                value=ocf,
                unit="currency",
                formula="Reported CFO or (Collected Cash - Cash Outflows)",
                reporting_period=period,
                status=ocf_status,
            ),
        ]
        evidence.extend(profitability.evidence)
        evidence.extend(industry_kpis)

        # ---- Risk, Investment, Scenarios, Recommendations ------------------
        risk_assessment = assess_risks(
            BusinessDomain.REAL_ESTATE,
            values=v,
            derived=derived,
            entity_rows=project_perf,
        )

        inv_params = investment_params or {}
        investment_eval = evaluate_investment_decision(
            BusinessDomain.REAL_ESTATE,
            values=v,
            derived=derived,
            risk_titles=[r.title for r in risk_assessment.risks],
            proposed_investment=inv_params.get("proposed_investment"),
            proposed_land_cost=inv_params.get("proposed_land_cost"),
            proposed_construction_cost=inv_params.get("proposed_construction_cost"),
            expected_selling_revenue=inv_params.get("expected_selling_revenue"),
            discount_rate_pct=inv_params.get("discount_rate_pct"),
            cash_flow_schedule=inv_params.get("cash_flow_schedule"),
        )

        scenarios = default_scenarios_for_domain(
            BusinessDomain.REAL_ESTATE,
            values=v,
            derived=derived,
        )

        recs = generate_domain_recommendations(
            BusinessDomain.REAL_ESTATE,
            values=v,
            derived=derived,
            profitability=profitability,
            risks=risk_assessment,
            investment=investment_eval,
        )

        strengths, weaknesses, opportunities = _build_swot(
            profitability=profitability,
            revenue_analysis=revenue_analysis,
            cost_analysis=cost_analysis,
            cash_flow_analysis=cash_flow_analysis,
            project_perf=project_perf,
        )

        health_score = _score_real_estate_health(
            profitability=profitability,
            collection_rate_pct=collection_rate_pct,
            budget_variance_pct=budget_variance_pct,
            values=v,
        )

        report = _build_10_section_report(
            domain_display=domain_def.display_name,
            subcategory=subcategory,
            revenue_analysis=revenue_analysis,
            cost_analysis=cost_analysis,
            profitability=profitability,
            cash_flow_analysis=cash_flow_analysis,
            project_perf=project_perf,
            risk_assessment=risk_assessment,
            investment_eval=investment_eval,
            recommendations=recs,
            opportunities=opportunities,
            health=health_score,
        )

        labeled = _to_labeled_metrics(v, derived, profitability, src)

        return DomainAnalysisResult(
            domain=BusinessDomain.REAL_ESTATE,
            domain_display_name=domain_def.display_name,
            subcategory=subcategory,
            extraction=extraction,
            revenue_analysis=revenue_analysis,
            cost_analysis=cost_analysis,
            profitability=profitability,
            cash_flow_analysis=cash_flow_analysis,
            project_performance=project_perf,
            industry_kpis=industry_kpis,
            risk_assessment=risk_assessment,
            investment_evaluation=investment_eval,
            scenarios=scenarios,
            recommendations=recs,
            opportunities=opportunities,
            strengths=strengths,
            weaknesses=weaknesses,
            analyst_report=report,
            evidence=evidence,
            labeled_metrics=labeled,
            health_score=health_score,
            warnings=extraction.validation_warnings,
        )


def _compute_revenue_growth(
    df: Optional[pd.DataFrame], field_to_col: Dict[str, str]
) -> Optional[float]:
    date_col = field_to_col.get("period_date")
    rev_col = field_to_col.get("revenue") or field_to_col.get("property_sales_revenue")
    if df is None or not date_col or not rev_col or date_col not in df.columns or rev_col not in df.columns:
        return None
    tmp = df[[date_col, rev_col]].copy()
    tmp["_dt"] = safe_to_datetime(tmp[date_col], date_col, tmp)
    tmp["_v"] = pd.to_numeric(tmp[rev_col], errors="coerce")
    tmp = tmp.dropna(subset=["_dt", "_v"]).sort_values("_dt")
    if len(tmp) < 2:
        return None
    grouped = tmp.groupby("_dt", sort=True)["_v"].sum()
    if len(grouped) < 2:
        return None
    first, last = float(grouped.iloc[0]), float(grouped.iloc[-1])
    if first == 0:
        return None
    return (last - first) / abs(first) * 100.0


def _detect_abnormal_expenditures(
    *,
    df: Optional[pd.DataFrame],
    extraction: DomainExtraction,
    field_to_col: Dict[str, str],
) -> List[Dict[str, Any]]:
    alerts: List[Dict[str, Any]] = []

    # 1. Project budget overrun alerts
    for row in extraction.entity_rows:
        est = safe_float(row.get("estimated_cost"))
        act = safe_float(row.get("actual_expenditure"))
        if est and act is not None and est > 0:
            var_pct = (act - est) / est * 100.0
            if var_pct > 10.0:
                alerts.append(
                    {
                        "entity": row["entity_name"],
                        "type": "budget_overrun",
                        "severity": "high" if var_pct > 20.0 else "medium",
                        "message": f"{row['entity_name']} actual expenditure ({act:,.2f}) is {var_pct:.1f}% above estimated cost ({est:,.2f}).",
                    }
                )

    # 2. Statistical spike detection across rows (IQR rule) for construction/total costs
    if df is not None and len(df) >= 4:
        for cost_field in ("construction_cost", "actual_expenditure", "total_expenses", "material_cost"):
            col = field_to_col.get(cost_field)
            if not col or col not in df.columns:
                continue
            s = pd.to_numeric(df[col], errors="coerce").dropna()
            if len(s) < 4:
                continue
            q1, q3 = float(s.quantile(0.25)), float(s.quantile(0.75))
            iqr = q3 - q1
            if iqr <= 0:
                continue
            upper = q3 + 1.5 * iqr
            outliers = df[pd.to_numeric(df[col], errors="coerce") > upper]
            if not outliers.empty:
                entity_col = extraction.entity_column
                labels = (
                    outliers[entity_col].astype(str).tolist()[:3]
                    if entity_col and entity_col in outliers.columns
                    else [f"Row {idx}" for idx in outliers.index[:3]]
                )
                alerts.append(
                    {
                        "entity": ", ".join(labels),
                        "type": "expenditure_spike",
                        "severity": "medium",
                        "message": f"Abnormally high '{col}' detected on {', '.join(labels)} (> upper IQR threshold {upper:,.2f}).",
                    }
                )
    return alerts


def _analyze_projects(extraction: DomainExtraction) -> List[Dict[str, Any]]:
    """Build per-project performance breakdown. Never fabricates completion %."""
    projects: List[Dict[str, Any]] = []
    for row in extraction.entity_rows:
        p_rev = (
            safe_float(row.get("revenue"))
            or safe_float(row.get("property_sales_revenue"))
            or safe_float(row.get("realized_revenue"))
            or safe_float(row.get("booking_revenue"))
        )

        # Direct cost for project
        d_parts = []
        if row.get("land_cost") is not None:
            d_parts.append(float(row["land_cost"]))
        if row.get("construction_cost") is not None:
            d_parts.append(float(row["construction_cost"]))
        else:
            if row.get("material_cost") is not None:
                d_parts.append(float(row["material_cost"]))
            if row.get("labour_cost") is not None:
                d_parts.append(float(row["labour_cost"]))
        p_direct = sum(d_parts) if d_parts else safe_float(row.get("cogs"))

        overhead = sum(
            float(row[k])
            for k in (
                "architect_consultant_fees",
                "approval_legal_cost",
                "marketing_brokerage_cost",
                "admin_expenses",
                "interest_expense",
                "maintenance_other_cost",
                "operating_expenses",
            )
            if row.get(k) is not None
        )
        p_actual = (
            safe_float(row.get("actual_expenditure"))
            or safe_float(row.get("total_expenses"))
            or ((p_direct or 0.0) + overhead if (p_direct is not None or overhead > 0) else None)
        )
        p_est = safe_float(row.get("estimated_cost"))
        var_amt = (p_actual - p_est) if (p_actual is not None and p_est is not None) else None
        var_pct = safe_pct(var_amt, p_est) if (var_amt is not None and p_est and p_est > 0) else None

        p_gp = safe_float(row.get("gross_profit"))
        if p_gp is None:
            p_gp = calc_gross_profit(p_rev, p_direct)
        p_np = safe_float(row.get("net_profit"))
        if p_np is None:
            p_np = calc_net_profit(p_rev, p_actual)
        p_margin = safe_pct(p_np, p_rev)
        p_roi = calc_roi(p_np, p_actual or p_est)

        t_units = safe_float(row.get("total_units"))
        u_sold = safe_float(row.get("units_sold"))
        u_rem = safe_float(row.get("units_remaining"))
        if u_rem is None and t_units is not None and u_sold is not None:
            u_rem = max(0.0, t_units - u_sold)

        asp = safe_div(p_rev, u_sold) if u_sold and u_sold > 0 else None
        t_sqft = safe_float(row.get("total_sqft"))
        cost_sqft = safe_div(p_actual, t_sqft) if t_sqft and t_sqft > 0 else None

        collected = safe_float(row.get("collected_cash"))
        booking = safe_float(row.get("booking_revenue")) or p_rev
        realized = safe_float(row.get("realized_revenue"))
        realization_pct = safe_pct(realized or collected, booking)
        net_cash_pos = (collected - p_actual) if (collected is not None and p_actual is not None) else None

        # IMPORTANT: Only include completion_pct if explicitly present in dataset!
        comp_pct = safe_float(row.get("completion_pct"))

        # Classify project status
        flags: List[str] = []
        if p_np is not None and p_np < 0:
            flags.append("operating_at_loss")
        elif p_margin is not None and p_margin < 8.0:
            flags.append("at_risk_of_becoming_unprofitable")
        if var_pct is not None and var_pct > 10.0:
            flags.append("experiencing_cost_overruns")
        if p_roi is not None and p_roi < 10.0:
            flags.append("insufficient_returns")
        if net_cash_pos is not None and net_cash_pos < 0:
            flags.append("cash_flow_pressure")
        if not flags and (p_margin is None or p_margin >= 12.0):
            flags.append("performing_well")

        projects.append(
            {
                "entity_name": row["entity_name"],
                "revenue": p_rev,
                "booking_revenue": safe_float(row.get("booking_revenue")),
                "realized_revenue": realized,
                "collected_cash": collected,
                "estimated_cost": p_est,
                "actual_expenditure": p_actual,
                "budget_variance_amount": var_amt,
                "budget_variance_pct": var_pct,
                "completion_pct": comp_pct,  # None unless explicitly reported
                "construction_progress_available": comp_pct is not None,
                "total_units": t_units,
                "units_sold": u_sold,
                "units_remaining": u_rem,
                "average_selling_price": asp,
                "total_sqft": t_sqft,
                "cost_per_sqft": cost_sqft,
                "revenue_realization_pct": realization_pct,
                "gross_profit": p_gp,
                "net_profit": p_np,
                "net_margin_pct": p_margin,
                "roi_pct": p_roi,
                "net_cash_position": net_cash_pos,
                "status_flags": flags,
            }
        )
    return projects


def _build_swot(
    *,
    profitability,
    revenue_analysis: Dict[str, Any],
    cost_analysis: Dict[str, Any],
    cash_flow_analysis: Dict[str, Any],
    project_perf: List[Dict[str, Any]],
) -> tuple[List[str], List[str], List[str]]:
    strengths: List[str] = []
    weaknesses: List[str] = []
    opportunities: List[str] = []

    if profitability.net_margin_pct is not None:
        if profitability.net_margin_pct >= 15.0:
            strengths.append(f"Strong net profitability ({profitability.net_margin_pct:.1f}% margin)")
        elif profitability.net_margin_pct < 0:
            weaknesses.append(f"Aggregate net loss ({profitability.net_margin_pct:.1f}% margin)")
        elif profitability.net_margin_pct < 8.0:
            weaknesses.append(f"Thin net margin ({profitability.net_margin_pct:.1f}%)")

    coll_rate = revenue_analysis.get("collection_rate_pct")
    if coll_rate is not None:
        if coll_rate >= 75.0:
            strengths.append(f"Healthy cash collection rate ({coll_rate:.1f}% of sales)")
        elif coll_rate < 60.0:
            weaknesses.append(f"Slow buyer cash collection ({coll_rate:.1f}% collected)")
            opportunities.append("Accelerate milestone collections to unlock trapped working capital")

    if profitability.most_profitable_entity:
        strengths.append(f"Top-performing project: {profitability.most_profitable_entity}")
    if profitability.loss_making_entities:
        weaknesses.append(f"Loss-making project(s): {', '.join(profitability.loss_making_entities[:3])}")
    if profitability.high_overrun_entities:
        weaknesses.append(f"Cost overrun project(s): {', '.join(profitability.high_overrun_entities[:3])}")

    pending = revenue_analysis.get("pending_customer_payments")
    if pending and pending > 0:
        opportunities.append(f"Recover {pending:,.2f} in pending customer payments to strengthen liquidity without new debt")

    if any("performing_well" in p["status_flags"] for p in project_perf) and profitability.net_margin_pct and profitability.net_margin_pct > 10:
        opportunities.append("Replicate cost and pricing structure of top-performing projects across upcoming phases")

    return strengths, weaknesses, opportunities


def _score_real_estate_health(
    *,
    profitability,
    collection_rate_pct: Optional[float],
    budget_variance_pct: Optional[float],
    values: Dict[str, float],
) -> HealthScore:
    dims: Dict[str, float] = {}
    if profitability.net_margin_pct is not None:
        nm = profitability.net_margin_pct
        dims["profitability"] = max(0.0, min(100.0, (nm / 22.0) * 100.0)) if nm > 0 else 0.0
    if collection_rate_pct is not None:
        dims["liquidity_cashflow"] = max(0.0, min(100.0, collection_rate_pct))
    if budget_variance_pct is not None:
        # 0% overrun -> 100, >=25% overrun -> 0
        dims["cost_control"] = max(0.0, min(100.0, 100.0 - max(0.0, budget_variance_pct) * 4.0))
    debt = safe_float(values.get("debt"))
    equity = safe_float(values.get("equity"))
    if debt is not None and equity and equity > 0:
        de = debt / equity
        dims["leverage"] = max(0.0, min(100.0, (2.5 - de) / 2.0 * 100.0))
    total_u = safe_float(values.get("total_units"))
    sold_u = safe_float(values.get("units_sold"))
    if total_u and sold_u is not None and total_u > 0:
        dims["sales_velocity"] = max(0.0, min(100.0, (sold_u / total_u) * 100.0))

    if not dims:
        return HealthScore(overall_score=0.0, grade="F", dimensions={}, notes=["Insufficient metrics to score Real Estate health."])

    weights = get_domain(BusinessDomain.REAL_ESTATE).health_weights
    weighted = [(dims[k], weights.get(k, 0.2)) for k in dims]
    overall = sum(s * w for s, w in weighted) / sum(w for _, w in weighted)
    grade = "A" if overall >= 90 else ("B" if overall >= 80 else ("C" if overall >= 70 else ("D" if overall >= 60 else "F")))
    notes = []
    if budget_variance_pct is not None and budget_variance_pct > 10:
        notes.append(f"Cost overrun of {budget_variance_pct:.1f}% weighs on cost control score.")
    if collection_rate_pct is not None and collection_rate_pct < 60:
        notes.append(f"Low cash collection rate ({collection_rate_pct:.1f}%) constrains liquidity.")
    return HealthScore(overall_score=round(overall, 2), grade=grade, dimensions=dims, notes=notes)


def _build_10_section_report(
    *,
    domain_display: str,
    subcategory: Optional[str],
    revenue_analysis: Dict[str, Any],
    cost_analysis: Dict[str, Any],
    profitability,
    cash_flow_analysis: Dict[str, Any],
    project_perf: List[Dict[str, Any]],
    risk_assessment,
    investment_eval,
    recommendations,
    opportunities: List[str],
    health: HealthScore,
) -> AnalystReport:
    sub_label = f" ({subcategory.replace('_', ' ').title()})" if subcategory else ""
    rev = revenue_analysis.get("total_project_revenue")
    np_val = profitability.net_profit
    nm = profitability.net_margin_pct

    sections = [
        AnalystReportSection(
            number=1,
            key="business_overview",
            title="Business Overview",
            summary=(
                f"Real Estate portfolio{sub_label} across {len(project_perf) or 1} project(s). "
                + (f"Total recognized/project revenue is {rev:,.2f}, " if rev is not None else "")
                + (f"generating net profit of {np_val:,.2f} ({nm:.2f}% net margin). " if np_val is not None and nm is not None else "")
                + f"Health score: {health.overall_score:.1f}/100 (grade {health.grade})."
            ),
            bullets=[
                f"Most profitable project: {profitability.most_profitable_entity}" if profitability.most_profitable_entity else "Project-level comparison available when project_name column is supplied.",
                f"Overall risk posture: {risk_assessment.overall_risk_level}",
            ],
        ),
        AnalystReportSection(
            number=2,
            key="revenue_analysis",
            title="Revenue Analysis",
            summary="Evaluates property sales, bookings vs realized revenue, unit/sq-ft pricing, and pending collections.",
            bullets=[
                f"Total Project Revenue: {rev:,.2f}" if rev is not None else "Total Project Revenue: Unavailable",
                f"Booking vs Realized Revenue: {revenue_analysis.get('booking_revenue'):,.2f} booked vs {revenue_analysis.get('realized_revenue'):,.2f} realized"
                if revenue_analysis.get("booking_revenue") is not None and revenue_analysis.get("realized_revenue") is not None
                else "Booking vs Realized split: partially available",
                f"Revenue per Unit: {revenue_analysis['revenue_per_unit']:,.2f}" if revenue_analysis.get("revenue_per_unit") is not None else "Revenue per Unit: Unavailable",
                f"Revenue per Sq Ft: {revenue_analysis['revenue_per_sqft']:,.2f}" if revenue_analysis.get("revenue_per_sqft") is not None else "Revenue per Sq Ft: Unavailable",
            ],
        ),
        AnalystReportSection(
            number=3,
            key="profitability_analysis",
            title="Profitability Analysis",
            summary="Measures gross margin, net margin, ROI, break-even sales, and project-level dispersion.",
            bullets=[
                f"Gross Profit: {profitability.gross_profit:,.2f} ({profitability.gross_margin_pct:.2f}% margin)"
                if profitability.gross_profit is not None and profitability.gross_margin_pct is not None
                else "Gross Profit: Unavailable",
                f"Net Profit: {profitability.net_profit:,.2f} ({profitability.net_margin_pct:.2f}% margin)"
                if profitability.net_profit is not None and profitability.net_margin_pct is not None
                else "Net Profit: Unavailable",
                f"Portfolio ROI: {profitability.roi_pct:.2f}%" if profitability.roi_pct is not None else "Portfolio ROI: Unavailable",
                f"Break-even Sales Revenue: {profitability.break_even_sales_revenue:,.2f}"
                if profitability.break_even_sales_revenue is not None
                else "Break-even Sales Revenue: Insufficient fixed/variable cost separation",
            ],
        ),
        AnalystReportSection(
            number=4,
            key="cost_analysis",
            title="Cost Analysis",
            summary="Breaks down land, construction, material, labour, consultancy, approvals, marketing, admin, and financing expenses.",
            bullets=[
                f"Total Expenditure: {cost_analysis['total_expenses']:,.2f}" if cost_analysis.get("total_expenses") is not None else "Total Expenditure: Unavailable",
                f"Largest Cost Driver: {cost_analysis['largest_cost_driver']['label']} ({cost_analysis['largest_cost_driver']['amount']:,.2f})"
                if cost_analysis.get("largest_cost_driver")
                else "Largest Cost Driver: Unavailable",
                f"Portfolio Budget Variance: {cost_analysis['budget_variance_pct']:+.2f}%"
                if cost_analysis.get("budget_variance_pct") is not None
                else "Budget Variance: Estimated cost column not provided",
            ] + [a["message"] for a in cost_analysis.get("abnormal_expenditure_alerts", [])[:3]],
        ),
        AnalystReportSection(
            number=5,
            key="financial_health",
            title="Financial Health & Cash Flow",
            summary="Evaluates cash collection vs booked revenue, contractor/supplier obligations, debt service, and working capital.",
            bullets=[
                f"Collected Cash: {cash_flow_analysis['cash_inflows_from_sales']:,.2f}"
                if cash_flow_analysis.get("cash_inflows_from_sales") is not None
                else "Collected Cash: Unavailable",
                f"Pending Customer Payments: {cash_flow_analysis['customer_outstanding_payments']:,.2f}"
                if cash_flow_analysis.get("customer_outstanding_payments") is not None
                else "Pending Customer Payments: Unavailable",
                f"Operating Cash Flow ({cash_flow_analysis.get('operating_cash_flow_status', '').upper()}): {cash_flow_analysis['operating_cash_flow']:,.2f}"
                if cash_flow_analysis.get("operating_cash_flow") is not None
                else "Operating Cash Flow: Unavailable",
            ],
        ),
        AnalystReportSection(
            number=6,
            key="industry_specific_analysis",
            title="Real Estate Project Performance",
            summary="Evaluates each construction project independently on cost control, sales absorption, and returns.",
            bullets=[
                (
                    f"{p['entity_name']}: Revenue={p['revenue']:,.0f}, Net Profit={p['net_profit']:,.0f}, "
                    f"Status={', '.join(p['status_flags'])}"
                    if p.get("revenue") is not None and p.get("net_profit") is not None
                    else f"{p['entity_name']}: Status={', '.join(p['status_flags'])}"
                )
                for p in project_perf[:6]
            ] or ["No project_name column mapped; portfolio analyzed in aggregate."],
        ),
        AnalystReportSection(
            number=7,
            key="risk_identification",
            title="Risk Identification",
            summary=f"Overall risk classification: {risk_assessment.overall_risk_level}.",
            bullets=[f"[{r.severity.value.upper()}] {r.title}: {r.description}" for r in risk_assessment.risks[:6]]
            or ["No material financial risks flagged from available metrics."],
        ),
        AnalystReportSection(
            number=8,
            key="opportunity_identification",
            title="Opportunity Identification",
            summary="Actionable levers to unlock cash, expand margins, and optimize inventory.",
            bullets=opportunities or ["Capture additional project-level unit and cash-flow detail to surface optimization levers."],
        ),
        AnalystReportSection(
            number=9,
            key="investment_and_expansion_analysis",
            title="Investment & Expansion Analysis",
            summary=f"Recommendation: {investment_eval.decision}. {investment_eval.financial_justification}",
            bullets=[
                f"Confidence: {investment_eval.confidence.upper()}",
                *(
                    [f"Missing data for higher precision: {', '.join(investment_eval.missing_information[:4])}"]
                    if investment_eval.missing_information
                    else []
                ),
            ],
        ),
        AnalystReportSection(
            number=10,
            key="actionable_recommendations",
            title="Actionable Recommendations",
            summary="Prioritized management actions grounded in verified project financials.",
            bullets=[f"[{r.priority.value.upper()}] {r.title}: {r.action} ({r.financial_reasoning})" for r in recommendations],
        ),
    ]
    return AnalystReport(
        domain=BusinessDomain.REAL_ESTATE.value,
        domain_display_name=domain_display,
        subcategory=subcategory,
        sections=sections,
    )


def _to_labeled_metrics(
    values: Dict[str, float],
    derived: Dict[str, Optional[float]],
    profitability,
    src: Dict[str, List[str]],
) -> List[LabeledMetric]:
    out: List[LabeledMetric] = []
    mapping_pairs = [
        (MetricId.REVENUE, "revenue", "Total Revenue", MetricUnit.CURRENCY, MetricDirection.HIGHER_BETTER, MetricStatus.REPORTED),
        (MetricId.GROSS_PROFIT, "gross_profit", "Gross Profit", MetricUnit.CURRENCY, MetricDirection.HIGHER_BETTER, MetricStatus.CALCULATED),
        (MetricId.NET_PROFIT, "net_profit", "Net Profit", MetricUnit.CURRENCY, MetricDirection.HIGHER_BETTER, MetricStatus.CALCULATED),
        (MetricId.CASH, "cash", "Cash", MetricUnit.CURRENCY, MetricDirection.HIGHER_BETTER, MetricStatus.REPORTED),
        (MetricId.DEBT, "debt", "Debt", MetricUnit.CURRENCY, MetricDirection.LOWER_BETTER, MetricStatus.REPORTED),
        (MetricId.EQUITY, "equity", "Equity", MetricUnit.CURRENCY, MetricDirection.HIGHER_BETTER, MetricStatus.REPORTED),
    ]
    for mid, key, name, unit, direction, status in mapping_pairs:
        val = safe_float(values.get(key))
        if val is None:
            val = safe_float(derived.get(key))
        if val is not None:
            out.append(
                LabeledMetric(
                    metric_id=mid,
                    display_name=name,
                    value=val,
                    unit=unit,
                    status=status,
                    direction=direction,
                    source_columns=src.get(key, []),
                )
            )
    return out
