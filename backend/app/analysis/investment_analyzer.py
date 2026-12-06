"""Structured investment decision evaluation engine.

Never recommends an investment from revenue alone. Evaluates profitability,
liquidity, available cash, debt & interest burden, cost structure, break-even,
ROI, and (when time-series cash flows exist) NPV & IRR using explicit assumptions.

Decision tiers:
  * RECOMMEND INVESTMENT
  * INVEST WITH CAUTION
  * POSTPONE INVESTMENT
  * NOT RECOMMENDED
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from app.analysis.domain_registry import BusinessDomain
from app.analysis.financial_calculator import (
    calc_break_even_revenue,
    calc_irr,
    calc_npv,
    calc_roi,
    safe_div,
    safe_float,
    safe_pct,
)


DECISION_RECOMMEND = "RECOMMEND INVESTMENT"
DECISION_CAUTION = "INVEST WITH CAUTION"
DECISION_POSTPONE = "POSTPONE INVESTMENT"
DECISION_NOT_RECOMMENDED = "NOT RECOMMENDED"


@dataclass
class InvestmentEvaluation:
    decision: str
    financial_justification: str
    supporting_metrics: Dict[str, Any] = field(default_factory=dict)
    major_risks: List[str] = field(default_factory=list)
    required_investment: Optional[float] = None
    expected_returns: Dict[str, Any] = field(default_factory=dict)
    npv: Optional[float] = None
    irr_pct: Optional[float] = None
    npv_irr_assumptions: List[str] = field(default_factory=list)
    missing_information: List[str] = field(default_factory=list)
    conditions_to_change: List[str] = field(default_factory=list)
    capacity_assessment: Dict[str, Any] = field(default_factory=dict)
    confidence: str = "medium"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision,
            "financial_justification": self.financial_justification,
            "supporting_metrics": self.supporting_metrics,
            "major_risks": self.major_risks,
            "required_investment": safe_float(self.required_investment),
            "expected_returns": self.expected_returns,
            "npv": safe_float(self.npv),
            "irr_pct": safe_float(self.irr_pct),
            "npv_irr_assumptions": self.npv_irr_assumptions,
            "missing_information": self.missing_information,
            "conditions_to_change": self.conditions_to_change,
            "capacity_assessment": self.capacity_assessment,
            "confidence": self.confidence,
        }


def _missing_inputs_text(domain: BusinessDomain) -> str:
    """What to supply for a full NPV / IRR check, in the domain's own terms."""
    if domain == BusinessDomain.REAL_ESTATE:
        return "Supply the proposed project capex, land cost and a multi-period cash flow schedule for full NPV/IRR verification."
    return "Supply the proposed investment amount and a multi-period cash flow schedule for full NPV/IRR verification."


def evaluate_investment_decision(
    domain: BusinessDomain,
    *,
    values: Dict[str, float],
    derived: Dict[str, Optional[float]],
    risk_titles: List[str],
    proposed_investment: Optional[float] = None,
    proposed_land_cost: Optional[float] = None,
    proposed_construction_cost: Optional[float] = None,
    expected_selling_revenue: Optional[float] = None,
    discount_rate_pct: Optional[float] = None,
    cash_flow_schedule: Optional[Sequence[float]] = None,
) -> InvestmentEvaluation:
    """Evaluate whether a new project / land purchase / expansion is justified."""
    revenue = safe_float(values.get("revenue"))
    net_profit = safe_float(derived.get("net_profit")) or safe_float(values.get("net_profit"))
    gross_margin = safe_float(derived.get("gross_margin_pct"))
    net_margin = safe_float(derived.get("net_margin_pct"))
    cash = safe_float(values.get("cash"))
    collected_cash = safe_float(values.get("collected_cash"))
    debt = safe_float(values.get("debt"))
    equity = safe_float(values.get("equity"))
    interest = safe_float(values.get("interest_expense"))
    ocf = safe_float(values.get("operating_cash_flow"))
    working_capital = safe_float(derived.get("working_capital")) or safe_float(values.get("working_capital"))
    portfolio_roi = safe_float(derived.get("roi_pct"))
    pending_payments = safe_float(values.get("pending_customer_payments"))

    # Proposed investment inputs (fall back to dataset columns if provided there)
    land_cost = safe_float(proposed_land_cost) or safe_float(values.get("land_cost"))
    constr_cost = safe_float(proposed_construction_cost) or safe_float(values.get("construction_cost"))
    req_inv = safe_float(proposed_investment) or safe_float(values.get("planned_investment"))
    if req_inv is None and proposed_land_cost is not None and proposed_construction_cost is not None:
        req_inv = float(proposed_land_cost) + float(proposed_construction_cost)

    exp_rev = safe_float(expected_selling_revenue) or safe_float(values.get("expected_revenue"))
    disc_rate = safe_float(discount_rate_pct) or safe_float(values.get("discount_rate"))

    missing: List[str] = []
    if req_inv is None:
        missing.append("Initial investment capital required for the proposed project/acquisition")
    if domain == BusinessDomain.REAL_ESTATE:
        if proposed_land_cost is None and "land_cost" not in values:
            missing.append("Land acquisition cost for the new site")
        if proposed_construction_cost is None and "construction_cost" not in values:
            missing.append("Estimated construction expenditure for the new project")
    if exp_rev is None:
        missing.append("Expected selling revenue for the proposed project")
    if cash is None and ocf is None:
        missing.append("Available cash balance and operating cash flow statement")
    if debt is None:
        missing.append("Current debt balance and repayment schedule")
    if equity is None:
        missing.append("Total shareholders'/owner's equity")

    # Estimate available internal liquidity capacity
    available_liquidity: Optional[float] = cash
    if available_liquidity is None and ocf is not None and ocf > 0:
        available_liquidity = ocf
    elif available_liquidity is not None and ocf is not None and ocf > 0:
        available_liquidity = available_liquidity + ocf

    # Expected returns if proposed project figures were supplied
    exp_gross_profit: Optional[float] = None
    exp_net_profit: Optional[float] = None
    exp_roi: Optional[float] = None
    exp_breakeven: Optional[float] = None

    if exp_rev is not None and req_inv is not None and req_inv > 0:
        exp_net_profit = exp_rev - req_inv
        exp_roi = calc_roi(exp_net_profit, req_inv)
        if proposed_construction_cost is not None and exp_rev > 0:
            exp_gross_profit = exp_rev - (proposed_construction_cost + (proposed_land_cost or 0.0))
        be_ratio = safe_div(exp_net_profit, exp_rev)
        if be_ratio is not None and be_ratio > 0:
            exp_breakeven = req_inv

    # NPV & IRR only when time-based cash flow schedule + discount rate exist
    npv_val: Optional[float] = None
    irr_val: Optional[float] = None
    npv_assumptions: List[str] = []
    if cash_flow_schedule and len(cash_flow_schedule) >= 2:
        effective_disc = disc_rate if disc_rate is not None else 12.0
        npv_val = calc_npv(effective_disc, cash_flow_schedule)
        irr_val = calc_irr(cash_flow_schedule)
        npv_assumptions.append(
            f"Discount rate (hurdle rate) used: {effective_disc:.2f}% "
            + ("(reported in dataset/input)." if disc_rate is not None else "(assumed standard 12.0% WACC).")
        )
        npv_assumptions.append(f"Evaluated over {len(cash_flow_schedule)} periodic cash flow intervals.")
    else:
        missing.append("Multi-period cash flow schedule (needed for reliable NPV & IRR calculation)")

    # Debt & leverage check
    de_ratio = safe_div(debt, equity) if (debt is not None and equity and equity > 0) else None
    interest_pct = safe_pct(interest, revenue) if (interest is not None and revenue and revenue > 0) else None
    budget_var = safe_float(derived.get("budget_variance_pct"))
    collection_rate = safe_float(derived.get("collection_rate_pct"))

    # Scoring / Decision matrix (never uses revenue alone!)
    score = 0
    blockers: List[str] = []
    cautions: List[str] = []
    positives: List[str] = []

    if net_margin is None and portfolio_roi is None:
        return InvestmentEvaluation(
            decision=DECISION_POSTPONE,
            financial_justification=(
                "A reliable investment decision cannot be made from the current dataset alone because "
                "core profitability (net profit / expenses) and liquidity metrics are missing."
            ),
            supporting_metrics={
                "revenue": revenue,
                "cash": cash,
                "debt": debt,
            },
            major_risks=risk_titles or ["Insufficient historical profitability and cash-flow visibility"],
            required_investment=req_inv,
            expected_returns={},
            missing_information=missing,
            conditions_to_change=[
                "Provide full cost, net profit, cash balance, and debt records.",
                _missing_inputs_text(domain),
            ],
            capacity_assessment={"available_liquidity": available_liquidity},
            confidence="low",
        )

    # Evaluate Profitability
    if net_margin is not None:
        if net_margin >= 15.0:
            score += 2
            positives.append(f"Strong net profit margin ({net_margin:.2f}%)")
        elif net_margin >= 8.0:
            score += 1
            positives.append(f"Healthy net profit margin ({net_margin:.2f}%)")
        elif net_margin >= 0:
            cautions.append(f"Thin net profit margin ({net_margin:.2f}%)")
        else:
            score -= 3
            blockers.append(f"Current operations are loss-making (net margin {net_margin:.2f}%)")

    # Evaluate Liquidity / Cash
    if ocf is not None:
        if ocf > 0:
            score += 1
            positives.append(f"Positive operating cash flow ({ocf:,.2f})")
        else:
            score -= 2
            blockers.append(f"Negative operating cash flow ({ocf:,.2f})")

    if cash is not None and req_inv is not None:
        if cash >= req_inv * 0.4:
            score += 1
            positives.append("Cash covers at least 40% of required investment equity buffer")
        elif cash < req_inv * 0.15:
            score -= 1
            cautions.append("Available cash covers less than 15% of required investment")
    elif cash is not None and cash <= 0:
        score -= 2
        blockers.append("No positive cash buffer available")

    # Evaluate Leverage & Interest
    if de_ratio is not None:
        if de_ratio <= 1.0:
            score += 1
            positives.append(f"Conservative leverage (D/E = {de_ratio:.2f}x)")
        elif de_ratio > 2.0:
            score -= 2
            blockers.append(f"High debt-to-equity ({de_ratio:.2f}x > 2.0x)")
        else:
            cautions.append(f"Moderate leverage (D/E = {de_ratio:.2f}x)")

    if interest_pct is not None and interest_pct > 10.0:
        score -= 1
        cautions.append(f"Interest consumes {interest_pct:.1f}% of revenue")

    # Evaluate Real-Estate Execution & Collections
    if budget_var is not None and budget_var > 12.0:
        score -= 2
        blockers.append(f"Existing projects show {budget_var:.1f}% cost overrun")
    if collection_rate is not None and collection_rate < 55.0:
        score -= 1
        cautions.append(f"Low cash collection rate ({collection_rate:.1f}% of booked sales)")

    # Proposed NPV/IRR check if available
    if npv_val is not None and npv_val < 0:
        score -= 3
        blockers.append(f"Proposed project NPV is negative ({npv_val:,.2f})")
    elif npv_val is not None and npv_val > 0:
        score += 1
        positives.append(f"Positive projected NPV ({npv_val:,.2f})")

    # Decide tier
    if blockers and score <= -2:
        decision = DECISION_NOT_RECOMMENDED
    elif blockers or len(cautions) >= 3 or score < 1:
        decision = DECISION_POSTPONE
    elif cautions or missing:
        decision = DECISION_CAUTION
    else:
        decision = DECISION_RECOMMEND

    justification_parts: List[str] = []
    if positives:
        justification_parts.append("Strengths: " + "; ".join(positives) + ".")
    if blockers:
        justification_parts.append("Critical blockers: " + "; ".join(blockers) + ".")
    if cautions:
        justification_parts.append("Cautions: " + "; ".join(cautions) + ".")
    if not justification_parts:
        justification_parts.append("Decision reflects balanced profitability, liquidity, and cost indicators.")

    conditions: List[str] = []
    if blockers:
        conditions.append("Resolve active profitability losses, negative operating cash flow, or cost overruns on current projects first.")
    if pending_payments and pending_payments > 0:
        conditions.append(f"Improve collection of pending customer payments ({pending_payments:,.2f}) to bolster internal liquidity.")
    if de_ratio is not None and de_ratio > 1.5:
        conditions.append("Reduce debt-to-equity below 1.5x or secure non-recourse equity partner funding.")
    if missing:
        conditions.append(_missing_inputs_text(domain))

    supporting = {
        "revenue": revenue,
        "net_profit": net_profit,
        "gross_margin_pct": gross_margin,
        "net_margin_pct": net_margin,
        "portfolio_roi_pct": portfolio_roi,
        "cash": cash,
        "operating_cash_flow": ocf,
        "working_capital": working_capital,
        "debt": debt,
        "debt_to_equity": de_ratio,
        "interest_pct_of_revenue": interest_pct,
        "budget_variance_pct": budget_var,
        "collection_rate_pct": collection_rate,
    }
    supporting = {k: safe_float(v) for k, v in supporting.items() if safe_float(v) is not None}

    expected_ret = {
        "expected_selling_revenue": exp_rev,
        "expected_gross_profit": exp_gross_profit,
        "expected_net_profit": exp_net_profit,
        "expected_roi_pct": exp_roi,
        "break_even_revenue": exp_breakeven,
    }
    expected_ret = {k: safe_float(v) for k, v in expected_ret.items() if safe_float(v) is not None}

    return InvestmentEvaluation(
        decision=decision,
        financial_justification=" ".join(justification_parts),
        supporting_metrics=supporting,
        major_risks=(blockers + cautions + risk_titles)[:6],
        required_investment=req_inv,
        expected_returns=expected_ret,
        npv=npv_val,
        irr_pct=irr_val,
        npv_irr_assumptions=npv_assumptions,
        missing_information=missing,
        conditions_to_change=conditions,
        capacity_assessment={
            "cash_on_hand": cash,
            "operating_cash_flow": ocf,
            "estimated_internal_capacity": available_liquidity,
            "debt_to_equity": de_ratio,
        },
        confidence="high" if len(missing) <= 1 else ("medium" if len(missing) <= 3 else "low"),
    )
