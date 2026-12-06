"""Domain-agnostic & project-aware profitability analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.analysis.evidence_generator import MetricEvidence, make_evidence
from app.analysis.financial_calculator import (
    calc_break_even_revenue,
    calc_break_even_units,
    calc_gross_profit,
    calc_net_profit,
    calc_roi,
    safe_div,
    safe_float,
    safe_pct,
)
from app.analysis.types import MetricStatus


@dataclass
class ProfitabilitySummary:
    revenue: Optional[float] = None
    direct_costs: Optional[float] = None
    total_expenses: Optional[float] = None
    gross_profit: Optional[float] = None
    gross_margin_pct: Optional[float] = None
    net_profit: Optional[float] = None
    net_margin_pct: Optional[float] = None
    roi_pct: Optional[float] = None
    break_even_sales_revenue: Optional[float] = None
    break_even_units: Optional[float] = None
    entity_profitability: List[Dict[str, Any]] = field(default_factory=list)
    most_profitable_entity: Optional[str] = None
    least_profitable_entity: Optional[str] = None
    loss_making_entities: List[str] = field(default_factory=list)
    low_margin_entities: List[str] = field(default_factory=list)
    high_overrun_entities: List[str] = field(default_factory=list)
    evidence: List[MetricEvidence] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "revenue": safe_float(self.revenue),
            "direct_costs": safe_float(self.direct_costs),
            "total_expenses": safe_float(self.total_expenses),
            "gross_profit": safe_float(self.gross_profit),
            "gross_margin_pct": safe_float(self.gross_margin_pct),
            "net_profit": safe_float(self.net_profit),
            "net_margin_pct": safe_float(self.net_margin_pct),
            "roi_pct": safe_float(self.roi_pct),
            "break_even_sales_revenue": safe_float(self.break_even_sales_revenue),
            "break_even_units": safe_float(self.break_even_units),
            "entity_profitability": self.entity_profitability,
            "most_profitable_entity": self.most_profitable_entity,
            "least_profitable_entity": self.least_profitable_entity,
            "loss_making_entities": self.loss_making_entities,
            "low_margin_entities": self.low_margin_entities,
            "high_overrun_entities": self.high_overrun_entities,
            "evidence": [e.to_dict() for e in self.evidence],
            "notes": self.notes,
        }


def analyze_profitability(
    *,
    revenue: Optional[float],
    direct_costs: Optional[float],
    total_expenses: Optional[float],
    reported_gross_profit: Optional[float] = None,
    reported_net_profit: Optional[float] = None,
    investment_base: Optional[float] = None,
    annual_roi_pct: Optional[float] = None,
    roi_not_meaningful: bool = False,
    fixed_costs: Optional[float] = None,
    avg_selling_price: Optional[float] = None,
    variable_cost_per_unit: Optional[float] = None,
    entity_rows: Optional[List[Dict[str, Any]]] = None,
    reporting_period: Optional[str] = None,
    source_columns: Optional[Dict[str, List[str]]] = None,
) -> ProfitabilitySummary:
    src = source_columns or {}
    notes: List[str] = []
    evidence: List[MetricEvidence] = []

    gp = safe_float(reported_gross_profit)
    gp_status = MetricStatus.REPORTED
    gp_formula = "Reported directly in dataset"
    if gp is None:
        gp = calc_gross_profit(revenue, direct_costs)
        gp_status = MetricStatus.CALCULATED
        gp_formula = "Revenue - Direct Costs"

    gm = safe_pct(gp, revenue)

    np_val = safe_float(reported_net_profit)
    np_status = MetricStatus.REPORTED
    np_formula = "Reported directly in dataset"
    if np_val is None:
        np_val = calc_net_profit(revenue, total_expenses)
        np_status = MetricStatus.CALCULATED
        np_formula = "Revenue - Total Expenses"

    nm = safe_pct(np_val, revenue)

    roi_base = safe_float(investment_base) or safe_float(total_expenses)
    roi_status = MetricStatus.CALCULATED if investment_base else MetricStatus.ESTIMATED
    roi_pct = calc_roi(np_val, roi_base)
    roi_formula = "(Net Profit / Total Invested Capital) * 100"
    if roi_not_meaningful:
        roi_pct = None  # e.g. negative equity: a loss would read as a positive return
    elif annual_roi_pct is not None:
        roi_pct = annual_roi_pct
        roi_formula = "(Net Profit, last 12 months / Average Equity) * 100"

    # Break-even sales volume (revenue & units if unit economics available)
    be_units = calc_break_even_units(fixed_costs, avg_selling_price, variable_cost_per_unit)
    be_rev: Optional[float] = None
    be_status = MetricStatus.UNAVAILABLE
    be_assumptions: List[str] = []
    if be_units is not None and avg_selling_price is not None:
        be_rev = be_units * avg_selling_price
        be_status = MetricStatus.CALCULATED
    elif revenue and direct_costs is not None and revenue > 0:
        vc_ratio = safe_div(direct_costs, revenue)
        if vc_ratio is not None and vc_ratio < 1.0:
            cm_ratio = 1.0 - vc_ratio
            fc = safe_float(fixed_costs)
            if fc is None and total_expenses is not None:
                fc = max(0.0, total_expenses - direct_costs)
                be_assumptions.append("Fixed costs approximated as (Total Expenses - Direct Costs).")
                be_status = MetricStatus.ESTIMATED
            else:
                be_status = MetricStatus.CALCULATED
            be_rev = calc_break_even_revenue(fc, cm_ratio)

    evidence.append(
        make_evidence(
            metric_id="gross_profit",
            metric_name="Gross Profit",
            value=gp,
            unit="currency",
            formula=gp_formula,
            source_columns=src.get("gross_profit") or (src.get("revenue", []) + src.get("direct_costs", [])),
            reporting_period=reporting_period,
            status=gp_status,
        )
    )
    evidence.append(
        make_evidence(
            metric_id="gross_margin",
            metric_name="Gross Profit Margin",
            value=gm,
            unit="percent",
            formula="(Gross Profit / Revenue) * 100",
            source_columns=src.get("revenue", []),
            reporting_period=reporting_period,
            status=MetricStatus.CALCULATED,
        )
    )
    evidence.append(
        make_evidence(
            metric_id="net_profit",
            metric_name="Net Profit",
            value=np_val,
            unit="currency",
            formula=np_formula,
            source_columns=src.get("net_profit") or (src.get("revenue", []) + src.get("total_expenses", [])),
            reporting_period=reporting_period,
            status=np_status,
        )
    )
    evidence.append(
        make_evidence(
            metric_id="net_margin",
            metric_name="Net Profit Margin",
            value=nm,
            unit="percent",
            formula="(Net Profit / Revenue) * 100",
            source_columns=src.get("revenue", []),
            reporting_period=reporting_period,
            status=MetricStatus.CALCULATED,
        )
    )
    evidence.append(
        make_evidence(
            metric_id="roi",
            metric_name="Return on Investment (ROI)",
            value=roi_pct,
            unit="percent",
            formula=roi_formula,
            reporting_period=reporting_period,
            status=roi_status,
            assumptions=[] if investment_base else ["Total expenditure used as capital base where explicit equity/investment was absent."],
        )
    )
    evidence.append(
        make_evidence(
            metric_id="break_even_sales",
            metric_name="Break-Even Sales Revenue",
            value=be_rev,
            unit="currency",
            formula="Fixed Costs / Contribution Margin Ratio",
            reporting_period=reporting_period,
            status=be_status,
            assumptions=be_assumptions,
            data_limitations=[] if be_rev is not None else ["Insufficient fixed vs variable cost breakdown or negative contribution margin."],
        )
    )

    entities = entity_rows or []
    ranked = [e for e in entities if safe_float(e.get("net_profit")) is not None]
    ranked.sort(key=lambda e: float(e["net_profit"]), reverse=True)

    most_prof = ranked[0]["entity_name"] if ranked else None
    least_prof = ranked[-1]["entity_name"] if ranked else None
    loss_makers = [e["entity_name"] for e in ranked if float(e["net_profit"]) < 0]
    low_margins = [
        e["entity_name"]
        for e in ranked
        if safe_float(e.get("net_margin_pct")) is not None and 0 <= float(e["net_margin_pct"]) < 10.0
    ]
    high_overruns = [
        e["entity_name"]
        for e in entities
        if safe_float(e.get("budget_variance_pct")) is not None and float(e["budget_variance_pct"]) > 10.0
    ]

    if nm is not None and nm < 0:
        notes.append(f"Business is operating at an aggregate net loss ({nm:.2f}% margin).")
    elif nm is not None and nm < 8.0:
        notes.append(f"Net profit margin ({nm:.2f}%) is thin, leaving limited buffer against cost escalation.")

    return ProfitabilitySummary(
        revenue=safe_float(revenue),
        direct_costs=safe_float(direct_costs),
        total_expenses=safe_float(total_expenses),
        gross_profit=gp,
        gross_margin_pct=gm,
        net_profit=np_val,
        net_margin_pct=nm,
        roi_pct=roi_pct,
        break_even_sales_revenue=be_rev,
        break_even_units=be_units,
        entity_profitability=entities,
        most_profitable_entity=most_prof,
        least_profitable_entity=least_prof,
        loss_making_entities=loss_makers,
        low_margin_entities=low_margins,
        high_overrun_entities=high_overruns,
        evidence=evidence,
        notes=notes,
    )
