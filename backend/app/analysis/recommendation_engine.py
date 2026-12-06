"""Practical, domain-specific recommendation generator with financial reasoning."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.analysis.domain_registry import BusinessDomain
from app.analysis.financial_calculator import safe_float
from app.analysis.investment_analyzer import InvestmentEvaluation
from app.analysis.profitability_analyzer import ProfitabilitySummary
from app.analysis.risk_analyzer import RiskAssessment
from app.analysis.types import Insight, InsightKind, Priority


@dataclass
class ActionRecommendation:
    title: str
    action: str
    financial_reasoning: str
    priority: Priority
    related_metrics: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "action": self.action,
            "financial_reasoning": self.financial_reasoning,
            "priority": self.priority.value,
            "related_metrics": self.related_metrics,
        }

    def to_insight(self) -> Insight:
        return Insight(
            kind=InsightKind.RECOMMENDATION,
            text=f"{self.title}: {self.action} ({self.financial_reasoning})",
            related_metrics=self.related_metrics,
            priority=self.priority,
        )


def generate_domain_recommendations(
    domain: BusinessDomain,
    *,
    values: Dict[str, float],
    derived: Dict[str, Optional[float]],
    profitability: ProfitabilitySummary,
    risks: RiskAssessment,
    investment: Optional[InvestmentEvaluation] = None,
) -> List[ActionRecommendation]:
    recs: List[ActionRecommendation] = []

    net_margin = profitability.net_margin_pct
    if net_margin is not None and net_margin < 8.0:
        recs.append(
            ActionRecommendation(
                title="Margin recovery program",
                action="Audit top cost categories and re-evaluate pricing or discount policies on low-margin lines.",
                financial_reasoning=f"Net margin sits at {net_margin:.2f}%, leaving minimal buffer for unexpected expenditure.",
                priority=Priority.HIGH,
                related_metrics=["net_margin", "net_profit"],
            )
        )

    if domain == BusinessDomain.REAL_ESTATE:
        pending = safe_float(values.get("pending_customer_payments"))
        coll_rate = safe_float(derived.get("collection_rate_pct"))
        if pending and pending > 0 and (coll_rate is None or coll_rate < 75.0):
            recs.append(
                ActionRecommendation(
                    title="Accelerate milestone-linked buyer collections",
                    action="Enforce milestone demand notices and incentivize timely instalment settlement on booked units.",
                    financial_reasoning=f"Pending customer payments stand at {pending:,.2f}"
                    + (f" (cash collection rate: {coll_rate:.1f}%)." if coll_rate is not None else "."),
                    priority=Priority.HIGH,
                    related_metrics=["pending_customer_payments", "collected_cash"],
                )
            )

        if profitability.high_overrun_entities:
            recs.append(
                ActionRecommendation(
                    title="Contain construction cost overruns",
                    action=f"Freeze non-critical scope changes and renegotiate contractor/material rates on: {', '.join(profitability.high_overrun_entities[:3])}.",
                    financial_reasoning="Reported expenditure exceeds original budgets on these projects, directly eroding project ROI.",
                    priority=Priority.HIGH,
                    related_metrics=["actual_expenditure", "estimated_cost", "construction_cost"],
                )
            )

        if profitability.loss_making_entities:
            recs.append(
                ActionRecommendation(
                    title="Restructure underperforming / loss-making projects",
                    action=f"Ring-fence cash allocation and review pricing/cost-to-complete on: {', '.join(profitability.loss_making_entities[:3])}.",
                    financial_reasoning="Diverting capital from loss-making sites protects portfolio liquidity before launching new developments.",
                    priority=Priority.HIGH,
                    related_metrics=["net_profit"],
                )
            )

        unsold = safe_float(derived.get("units_remaining"))
        total_u = safe_float(values.get("total_units"))
        if unsold and total_u and (unsold / total_u) > 0.35:
            recs.append(
                ActionRecommendation(
                    title="Prioritize liquidation of unsold inventory",
                    action="Target channel-partner incentives or structured payment plans on completed/near-complete units before new land acquisition.",
                    financial_reasoning=f"{unsold:,.0f} of {total_u:,.0f} units ({unsold / total_u * 100:.1f}%) remain unsold, tying up working capital.",
                    priority=Priority.MEDIUM,
                    related_metrics=["units_remaining", "units_sold"],
                )
            )

    # A capital-allocation stance only helps when an investment was proposed,
    # or when the answer is "don't invest now" (that is worth knowing anyway).
    nothing_proposed = investment is not None and not investment.required_investment
    if investment and not (nothing_proposed and investment.decision == "INVEST WITH CAUTION"):
        recs.append(
            ActionRecommendation(
                title=f"Capital allocation stance: {investment.decision}",
                action=investment.conditions_to_change[0] if investment.conditions_to_change else "Proceed with disciplined milestone gating.",
                financial_reasoning=investment.financial_justification,
                priority=Priority.HIGH if "NOT" in investment.decision or "POSTPONE" in investment.decision else Priority.MEDIUM,
                related_metrics=list(investment.supporting_metrics.keys())[:4],
            )
        )

    if not recs:
        recs.append(
            ActionRecommendation(
                title="Maintain financial discipline and data tracking",
                action="Continue tracking project/segment cash inflows, direct costs, and balance-sheet leverage every reporting period.",
                financial_reasoning="Consistent period-level tracking strengthens forward NPV/IRR and liquidity forecasting.",
                priority=Priority.LOW,
                related_metrics=["revenue", "net_profit"],
            )
        )

    return recs
