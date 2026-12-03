"""Domain-aware financial, operational, and liquidity risk analyzer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.analysis.domain_registry import BusinessDomain
from app.analysis.financial_calculator import safe_div, safe_float, safe_pct
from app.analysis.types import Priority, RiskItem


@dataclass
class RiskAssessment:
    overall_risk_level: str  # "LOW" | "MODERATE" | "HIGH" | "CRITICAL"
    risks: List[RiskItem] = field(default_factory=list)
    liquidity_risk_score: Optional[float] = None
    leverage_risk_score: Optional[float] = None
    cost_risk_score: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall_risk_level": self.overall_risk_level,
            "risks": [r.to_dict() for r in self.risks],
            "liquidity_risk_score": self.liquidity_risk_score,
            "leverage_risk_score": self.leverage_risk_score,
            "cost_risk_score": self.cost_risk_score,
        }


def assess_risks(
    domain: BusinessDomain,
    *,
    values: Dict[str, float],
    derived: Dict[str, Optional[float]],
    entity_rows: Optional[List[Dict[str, Any]]] = None,
) -> RiskAssessment:
    risks: List[RiskItem] = []

    net_margin = safe_float(derived.get("net_margin_pct"))
    gross_margin = safe_float(derived.get("gross_margin_pct"))
    debt = safe_float(values.get("debt"))
    equity = safe_float(values.get("equity"))
    cash = safe_float(values.get("cash"))
    collected_cash = safe_float(values.get("collected_cash"))
    revenue = safe_float(values.get("revenue"))
    interest = safe_float(values.get("interest_expense"))
    ocf = safe_float(values.get("operating_cash_flow"))
    current_assets = safe_float(values.get("current_assets"))
    current_liab = safe_float(values.get("current_liabilities"))

    # 1. Loss-making / thin profitability risk
    if net_margin is not None:
        if net_margin < 0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH,
                    title="Negative aggregate net profitability",
                    description=f"Net profit margin is {net_margin:.2f}%, indicating aggregate losses that erode cash and equity.",
                    supporting_metrics=["net_margin", "net_profit"],
                )
            )
        elif net_margin < 6.0:
            risks.append(
                RiskItem(
                    severity=Priority.MEDIUM,
                    title="Thin net profit margin",
                    description=f"Net profit margin of {net_margin:.2f}% provides limited cushion against cost increases or revenue slowdowns.",
                    supporting_metrics=["net_margin"],
                )
            )

    # 2. Leverage & interest burden
    if debt is not None and equity is not None and equity > 0:
        de = debt / equity
        if de > 2.0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH,
                    title="Elevated financial leverage",
                    description=f"Debt-to-equity ratio is {de:.2f}x (above 2.0x), increasing refinancing and interest-rate exposure.",
                    supporting_metrics=["debt", "equity"],
                )
            )
    if interest is not None and revenue and revenue > 0:
        int_pct = interest / revenue * 100.0
        if int_pct > 8.0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH if int_pct > 12.0 else Priority.MEDIUM,
                    title="Heavy financing / interest burden",
                    description=f"Interest & financing costs consume {int_pct:.2f}% of revenue, compressing bottom-line returns.",
                    supporting_metrics=["interest_expense", "revenue"],
                )
            )

    # 3. Liquidity & working capital stress
    if current_assets is not None and current_liab is not None and current_liab > 0:
        cr = current_assets / current_liab
        if cr < 1.0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH,
                    title="Short-term liquidity shortfall",
                    description=f"Current ratio is {cr:.2f}x (< 1.0x); short-term obligations exceed current assets.",
                    supporting_metrics=["current_assets", "current_liabilities"],
                )
            )
    if ocf is not None and ocf < 0:
        risks.append(
            RiskItem(
                severity=Priority.HIGH,
                title="Negative operating cash flow",
                description=f"Operating cash flow is negative ({ocf:,.2f}), signalling ongoing cash burn.",
                supporting_metrics=["operating_cash_flow"],
            )
        )

    # 4. Real Estate specific risks
    if domain == BusinessDomain.REAL_ESTATE:
        pending = safe_float(values.get("pending_customer_payments"))
        booking = safe_float(values.get("booking_revenue")) or revenue
        if pending is not None and booking and booking > 0:
            pending_pct = pending / booking * 100.0
            if pending_pct > 35.0:
                risks.append(
                    RiskItem(
                        severity=Priority.HIGH if pending_pct > 50 else Priority.MEDIUM,
                        title="High uncollected customer receivables",
                        description=f"Pending customer payments represent {pending_pct:.1f}% of sales/booking value ({pending:,.2f}), creating collection and liquidity risk.",
                        supporting_metrics=["pending_customer_payments", "booking_revenue"],
                    )
                )

        if collected_cash is not None and booking and booking > 0:
            coll_rate = collected_cash / booking * 100.0
            if coll_rate < 55.0:
                risks.append(
                    RiskItem(
                        severity=Priority.HIGH,
                        title="Slow cash collection realization",
                        description=f"Only {coll_rate:.1f}% of booked/sales value has been collected in cash, straining project funding.",
                        supporting_metrics=["collected_cash", "booking_revenue"],
                    )
                )

        total_units = safe_float(values.get("total_units"))
        units_sold = safe_float(values.get("units_sold"))
        if total_units and units_sold is not None and total_units > 0:
            unsold_pct = (total_units - units_sold) / total_units * 100.0
            if unsold_pct > 45.0:
                risks.append(
                    RiskItem(
                        severity=Priority.MEDIUM,
                        title="Elevated unsold inventory exposure",
                        description=f"{unsold_pct:.1f}% of total inventory ({total_units - units_sold:,.0f} of {total_units:,.0f} units) remains unsold.",
                        supporting_metrics=["units_sold", "total_units"],
                    )
                )

        overrun_pct = safe_float(derived.get("budget_variance_pct"))
        if overrun_pct is not None and overrun_pct > 5.0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH if overrun_pct > 15.0 else Priority.MEDIUM,
                    title="Construction budget cost overrun",
                    description=f"Actual expenditure exceeds estimated cost by {overrun_pct:.1f}%, directly eroding project margins.",
                    supporting_metrics=["actual_expenditure", "estimated_cost"],
                )
            )

        # Project-level risks
        for row in entity_rows or []:
            pname = row.get("entity_name", "Unknown project")
            p_np = safe_float(row.get("net_profit"))
            p_var = safe_float(row.get("budget_variance_pct"))
            if p_np is not None and p_np < 0:
                risks.append(
                    RiskItem(
                        severity=Priority.HIGH,
                        title=f"Loss-making project: {pname}",
                        description=f"Project '{pname}' is operating at a net loss ({p_np:,.2f}).",
                        supporting_metrics=["net_profit"],
                    )
                )
            elif p_var is not None and p_var > 15.0:
                risks.append(
                    RiskItem(
                        severity=Priority.HIGH,
                        title=f"Severe cost overrun on {pname}",
                        description=f"Project '{pname}' exceeded its estimated budget by {p_var:.1f}%.",
                        supporting_metrics=["budget_variance_pct"],
                    )
                )

    # 5. Domain-specific checks for other industries
    if domain == BusinessDomain.IT_SERVICES:
        churn = safe_float(derived.get("churn_rate_pct"))
        if churn is not None and churn > 8.0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH,
                    title="Elevated customer churn",
                    description=f"Churn rate of {churn:.1f}% threatens recurring revenue compounding.",
                    supporting_metrics=["churn_rate_pct"],
                )
            )
        conc = safe_float(derived.get("top_customer_concentration_pct"))
        if conc is not None and conc > 35.0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH if conc > 50 else Priority.MEDIUM,
                    title="High client concentration risk",
                    description=f"Top client accounts for {conc:.1f}% of revenue.",
                    supporting_metrics=["revenue"],
                )
            )

    if domain == BusinessDomain.MANUFACTURING:
        scrap_pct = safe_float(derived.get("scrap_rate_pct"))
        if scrap_pct is not None and scrap_pct > 5.0:
            risks.append(
                RiskItem(
                    severity=Priority.MEDIUM,
                    title="Elevated scrap & wastage cost",
                    description=f"Scrap and wastage represent {scrap_pct:.2f}% of production cost/revenue.",
                    supporting_metrics=["scrap_cost"],
                )
            )

    high_count = sum(1 for r in risks if r.severity == Priority.HIGH)
    med_count = sum(1 for r in risks if r.severity == Priority.MEDIUM)
    if high_count >= 3:
        level = "CRITICAL"
    elif high_count >= 1:
        level = "HIGH"
    elif med_count >= 1:
        level = "MODERATE"
    else:
        level = "LOW"

    return RiskAssessment(
        overall_risk_level=level,
        risks=risks,
    )
