"""What-if and sensitivity scenario simulation engine.

All scenario outputs are explicitly tagged SCENARIO so they are never
mistaken for reported historicals or guaranteed forecasts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.analysis.domain_registry import BusinessDomain
from app.analysis.financial_calculator import (
    calc_break_even_revenue,
    calc_roi,
    safe_div,
    safe_float,
    safe_pct,
)
from app.analysis.types import MetricStatus


@dataclass
class ScenarioParameters:
    name: str
    description: str = ""
    construction_cost_change_pct: float = 0.0   # e.g. +10.0 for +10%
    selling_price_change_pct: float = 0.0       # e.g. -10.0 for -10%
    sales_velocity_change_pct: float = 0.0      # e.g. -20.0 for -20% volume
    interest_rate_delta_pct: float = 0.0        # e.g. +2.0 percentage points on debt
    delay_months: int = 0                       # project delay months -> adds holding/admin/interest cost
    additional_land_cost: float = 0.0           # new land purchase cash outlay


@dataclass
class ScenarioOutcome:
    scenario_name: str
    description: str
    status: str = MetricStatus.SCENARIO.value
    disclaimer: str = "SCENARIO SIMULATION — Hypothetical sensitivity output, not a guarantee or forecast."
    baseline: Dict[str, Optional[float]] = field(default_factory=dict)
    projected: Dict[str, Optional[float]] = field(default_factory=dict)
    deltas: Dict[str, Optional[float]] = field(default_factory=dict)
    assumptions: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_name": self.scenario_name,
            "description": self.description,
            "status": self.status,
            "disclaimer": self.disclaimer,
            "baseline": self.baseline,
            "projected": self.projected,
            "deltas": self.deltas,
            "assumptions": self.assumptions,
        }


def run_scenario(
    domain: BusinessDomain,
    *,
    values: Dict[str, float],
    derived: Dict[str, Optional[float]],
    params: ScenarioParameters,
) -> ScenarioOutcome:
    base_rev = safe_float(values.get("revenue")) or 0.0
    base_constr = (
        safe_float(values.get("construction_cost"))
        or safe_float(values.get("cogs"))
        or 0.0
    )
    base_total_exp = (
        safe_float(derived.get("total_expenses"))
        or safe_float(values.get("total_expenses"))
        or base_constr
    )
    base_np = safe_float(derived.get("net_profit"))
    if base_np is None:
        base_np = base_rev - base_total_exp
    base_margin = safe_pct(base_np, base_rev) if base_rev > 0 else None

    base_debt = safe_float(values.get("debt")) or 0.0
    base_interest = safe_float(values.get("interest_expense")) or 0.0
    base_cash = safe_float(values.get("cash"))
    base_ocf = safe_float(values.get("operating_cash_flow"))
    base_inv = safe_float(derived.get("investment_base")) or base_total_exp
    base_roi = calc_roi(base_np, base_inv) if base_inv > 0 else None

    # One cost model for baseline and projection, so revenue - expenditure is
    # always the net profit:
    #   direct costs  (vary with volume), overheads (fixed), and
    #   other costs   = whatever sits between reported expenses and reported
    #                   net profit (interest, tax, ...), held constant.
    overheads = max(0.0, base_total_exp - base_constr)
    other_costs = base_rev - base_np - base_constr - overheads
    base_all_in = base_constr + overheads + other_costs  # == base_rev - base_np

    # Break-even baseline
    base_vc_ratio = safe_div(base_constr, base_rev) if base_rev > 0 else None
    base_fixed = max(0.0, overheads + other_costs)
    base_be = (
        calc_break_even_revenue(base_fixed, 1.0 - base_vc_ratio)
        if base_vc_ratio is not None and base_vc_ratio < 1.0
        else None
    )

    assumptions: List[str] = []
    if abs(other_costs) > 0.005 * max(base_rev, 1.0):
        assumptions.append(
            f"Costs outside reported expenses (interest, tax, other: {other_costs:,.2f}) are held constant."
        )

    # Apply revenue shocks (price * velocity)
    price_factor = 1.0 + params.selling_price_change_pct / 100.0
    vol_factor = 1.0 + params.sales_velocity_change_pct / 100.0
    proj_rev = max(0.0, base_rev * price_factor * vol_factor)

    # Direct costs follow volume (fewer units sold -> fewer units bought), except
    # in real estate, where "velocity" is how fast already-built units sell.
    cost_factor = 1.0 + params.construction_cost_change_pct / 100.0
    volume_scales_cost = domain != BusinessDomain.REAL_ESTATE
    proj_constr = base_constr * cost_factor * (vol_factor if volume_scales_cost else 1.0)
    if volume_scales_cost and params.sales_velocity_change_pct != 0 and base_constr > 0:
        assumptions.append("Direct costs move with sales volume; overheads stay fixed.")

    # Interest rate increase on existing debt
    extra_interest = 0.0
    if params.interest_rate_delta_pct != 0.0:
        if base_debt > 0:
            extra_interest = base_debt * (params.interest_rate_delta_pct / 100.0)
            assumptions.append(
                f"Interest rate change ({params.interest_rate_delta_pct:+.2f} pp) applied to reported debt ({base_debt:,.2f})."
            )
        elif base_interest > 0:
            # Assume baseline ~10% rate if only interest expense was reported
            extra_interest = base_interest * (params.interest_rate_delta_pct / 10.0)
            assumptions.append(
                "Debt balance not reported; interest impact estimated assuming a 10% baseline interest rate."
            )

    # Delay holding cost (~0.8% of annual/project overhead + interest per month of delay)
    delay_cost = 0.0
    if params.delay_months > 0:
        monthly_carry = (overheads + base_interest) / 12.0 if (overheads + base_interest) > 0 else base_total_exp * 0.005
        delay_cost = monthly_carry * params.delay_months
        assumptions.append(
            f"{params.delay_months}-month completion delay adds carrying/overhead cost of {delay_cost:,.2f}."
        )

    proj_all_in = proj_constr + overheads + other_costs + extra_interest + delay_cost
    proj_np = proj_rev - proj_all_in
    proj_margin = safe_pct(proj_np, proj_rev) if proj_rev > 0 else None

    proj_inv = base_inv + max(0.0, params.additional_land_cost) + max(0.0, proj_all_in - base_all_in)
    proj_roi = calc_roi(proj_np, proj_inv) if proj_inv > 0 else None

    proj_vc_ratio = safe_div(proj_constr, proj_rev) if proj_rev > 0 else None
    proj_fixed = max(0.0, overheads + other_costs + extra_interest + delay_cost)
    proj_be = (
        calc_break_even_revenue(proj_fixed, 1.0 - proj_vc_ratio)
        if proj_vc_ratio is not None and proj_vc_ratio < 1.0
        else None
    )

    # Cash impact
    cash_delta = (proj_np - base_np) - max(0.0, params.additional_land_cost)
    proj_cash = (base_cash + cash_delta) if base_cash is not None else None
    proj_ocf = (base_ocf + (proj_np - base_np)) if base_ocf is not None else None

    if params.additional_land_cost > 0:
        assumptions.append(
            f"Additional land acquisition cash outlay of {params.additional_land_cost:,.2f} included in capital base and cash impact."
        )
    if params.construction_cost_change_pct != 0:
        assumptions.append(f"Direct / construction cost adjusted by {params.construction_cost_change_pct:+.1f}%.")
    if params.selling_price_change_pct != 0:
        assumptions.append(f"Selling price adjusted by {params.selling_price_change_pct:+.1f}%.")
    if params.sales_velocity_change_pct != 0:
        assumptions.append(f"Sales velocity / volume adjusted by {params.sales_velocity_change_pct:+.1f}%.")

    baseline = {
        "expected_revenue": round(base_rev, 2),
        "total_expenditure": round(base_all_in, 2),
        "net_profit": round(base_np, 2),
        "profit_margin_pct": round(base_margin, 2) if base_margin is not None else None,
        "break_even_revenue": round(base_be, 2) if base_be is not None else None,
        "roi_pct": round(base_roi, 2) if base_roi is not None else None,
        "cash_flow_or_cash": round(base_ocf if base_ocf is not None else (base_cash or 0.0), 2)
        if (base_ocf is not None or base_cash is not None)
        else None,
    }
    projected = {
        "expected_revenue": round(proj_rev, 2),
        "total_expenditure": round(proj_all_in, 2),
        "net_profit": round(proj_np, 2),
        "profit_margin_pct": round(proj_margin, 2) if proj_margin is not None else None,
        "break_even_revenue": round(proj_be, 2) if proj_be is not None else None,
        "roi_pct": round(proj_roi, 2) if proj_roi is not None else None,
        "cash_flow_or_cash": round(
            proj_ocf if proj_ocf is not None else (proj_cash or 0.0), 2
        )
        if (proj_ocf is not None or proj_cash is not None)
        else None,
    }
    deltas = {
        k: (
            round(projected[k] - baseline[k], 2)
            if projected.get(k) is not None and baseline.get(k) is not None
            else None
        )
        for k in baseline
    }

    return ScenarioOutcome(
        scenario_name=params.name,
        description=params.description,
        baseline=baseline,
        projected=projected,
        deltas=deltas,
        assumptions=assumptions,
    )


def default_scenarios_for_domain(
    domain: BusinessDomain,
    *,
    values: Dict[str, float],
    derived: Dict[str, Optional[float]],
) -> List[ScenarioOutcome]:
    """Run standard stress-test & sensitivity scenarios relevant to the industry."""
    if domain == BusinessDomain.REAL_ESTATE:
        presets = [
            ScenarioParameters(
                name="Construction Cost +10%",
                description="Evaluates margin & break-even sensitivity if construction/material costs rise 10%.",
                construction_cost_change_pct=10.0,
            ),
            ScenarioParameters(
                name="Construction Cost +15%",
                description="Severe input cost inflation (+15%) stress test.",
                construction_cost_change_pct=15.0,
            ),
            ScenarioParameters(
                name="Selling Price -10%",
                description="Evaluates impact of a 10% property price discount or market softening.",
                selling_price_change_pct=-10.0,
            ),
            ScenarioParameters(
                name="Sales Velocity -20% & 6-Month Delay",
                description="Models slower bookings (-20% velocity) combined with a 6-month completion delay.",
                sales_velocity_change_pct=-20.0,
                delay_months=6,
            ),
            ScenarioParameters(
                name="Interest Rate +200 bps",
                description="Evaluates higher project financing cost (+2.0 percentage points).",
                interest_rate_delta_pct=2.0,
            ),
        ]
    else:
        presets = [
            ScenarioParameters(
                name="Direct Costs +10%",
                description="Evaluates margin sensitivity to a 10% direct cost increase.",
                construction_cost_change_pct=10.0,
            ),
            ScenarioParameters(
                name="Revenue / Demand -10%",
                description="Evaluates resilience to a 10% revenue contraction.",
                selling_price_change_pct=-10.0,
            ),
            ScenarioParameters(
                name="Interest Rate +200 bps",
                description="Evaluates debt service sensitivity to higher borrowing rates.",
                interest_rate_delta_pct=2.0,
            ),
        ]
    return [run_scenario(domain, values=values, derived=derived, params=p) for p in presets]
