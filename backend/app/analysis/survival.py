"""Survival check: cash runway and balance-sheet solvency.

Runs before any margin or growth advice. A business with weeks of cash left,
or with liabilities above its assets, needs funding and cash actions first;
fine-tuning prices or overheads comes after.

* **Runway** = latest cash / recent monthly cash burn. The burn is the average
  loss (or negative operating cash flow when reported) over the last three
  periods, converted to a monthly figure from the spacing of the dates.
* **Solvency** = latest equity <= 0 (liabilities exceed assets).
* **Stock build-up**: inventory rising while revenue falls ties up cash that a
  struggling business needs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from app.analysis.trend_analyzer import TrendResult
from app.analysis.types import Insight, InsightKind, MetricId, Priority, RiskItem

#: Runway below this many months is a high-severity risk.
CRITICAL_RUNWAY_MONTHS = 6.0
#: Below this it is still worth flagging.
WATCH_RUNWAY_MONTHS = 12.0
_RECENT_PERIODS = 3


@dataclass
class SurvivalAssessment:
    cash: Optional[float] = None
    monthly_burn: Optional[float] = None       # > 0 means the business is burning cash
    burn_basis: Optional[str] = None           # which figure the burn came from
    runway_months: Optional[float] = None
    equity: Optional[float] = None
    negative_equity: bool = False
    inventory_change_pct: Optional[float] = None
    revenue_change_pct: Optional[float] = None
    risks: List[RiskItem] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    recommendations: List[Insight] = field(default_factory=list)

    @property
    def critical(self) -> bool:
        return any(r.severity == Priority.HIGH for r in self.risks)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cash": self.cash,
            "monthly_burn": None if self.monthly_burn is None else round(self.monthly_burn, 2),
            "burn_basis": self.burn_basis,
            "runway_months": None if self.runway_months is None else round(self.runway_months, 2),
            "equity": self.equity,
            "negative_equity": self.negative_equity,
            "inventory_change_pct": _round(self.inventory_change_pct),
            "revenue_change_pct": _round(self.revenue_change_pct),
            "critical": self.critical,
        }


def _round(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(v, 2)


def months_per_period(period_series: Dict[str, float]) -> Optional[float]:
    """Median spacing between consecutive dates, in months."""
    try:
        dates = pd.to_datetime(pd.Series(list(period_series.keys())), errors="coerce").dropna().sort_values()
    except Exception:  # noqa: BLE001
        return None
    if len(dates) < 2:
        return None
    gap_days = float(dates.diff().dropna().dt.days.median())
    if gap_days <= 0:
        return None
    return gap_days / 30.4375


def recent_monthly_flow(trend: Optional[TrendResult]) -> Optional[float]:
    """Average of the last few periods of a flow metric, per month."""
    if trend is None or not trend.period_series:
        return None
    months = months_per_period(trend.period_series)
    if not months:
        return None
    values = [v for _, v in sorted(trend.period_series.items())][-_RECENT_PERIODS:]
    if not values:
        return None
    return (sum(values) / len(values)) / months


def _fmt(v: float) -> str:
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e9:
        return f"{sign}{a / 1e9:.2f}B"
    if a >= 1e6:
        return f"{sign}{a / 1e6:.2f}M"
    if a >= 1e3:
        return f"{sign}{a / 1e3:.0f}K"
    return f"{sign}{a:,.0f}"


def _runway_text(months: float) -> str:
    if months < 1:
        days = max(1, round(months * 30.4))
        return f"less than one month ({days} day{'s' if days != 1 else ''})"
    return f"about {months:.1f} months"


def assess_survival(value_map: Dict[MetricId, Any], trends: Dict[MetricId, TrendResult]) -> SurvivalAssessment:
    out = SurvivalAssessment()

    def val(mid: MetricId) -> Optional[float]:
        v = value_map.get(mid)
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            return None

    out.cash = val(MetricId.CASH)
    out.equity = val(MetricId.EQUITY)

    # --- Burn: operating cash flow when reported, else net profit.
    ocf = recent_monthly_flow(trends.get(MetricId.CASH_FLOW_OPERATIONS))
    profit = recent_monthly_flow(trends.get(MetricId.NET_PROFIT))
    if ocf is not None:
        out.monthly_burn, out.burn_basis = -ocf, "operating cash flow"
    elif profit is not None:
        out.monthly_burn, out.burn_basis = -profit, "net profit"

    if out.cash is not None and out.monthly_burn is not None and out.monthly_burn > 0:
        out.runway_months = max(out.cash, 0.0) / out.monthly_burn

    # --- Stock building up while sales fall.
    inv, rev = trends.get(MetricId.INVENTORY), trends.get(MetricId.REVENUE)
    out.inventory_change_pct = inv.growth_rate if inv else None
    out.revenue_change_pct = rev.growth_rate if rev else None
    stock_build_up = (
        out.inventory_change_pct is not None
        and out.revenue_change_pct is not None
        and out.inventory_change_pct > 5
        and out.revenue_change_pct < -5
    )

    # --- Findings, most urgent first.
    if out.runway_months is not None and out.runway_months < WATCH_RUNWAY_MONTHS:
        critical = out.runway_months < CRITICAL_RUNWAY_MONTHS
        title = f"Cash runway of {_runway_text(out.runway_months)}"
        desc = (
            f"Cash of {_fmt(out.cash or 0)} covers {_runway_text(out.runway_months)} at the recent "
            f"{'operating cash outflow' if out.burn_basis == 'operating cash flow' else 'net loss'} "
            f"of about {_fmt(out.monthly_burn)} per month (average of the last {_RECENT_PERIODS} periods)."
        )
        out.risks.append(RiskItem(
            severity=Priority.HIGH if critical else Priority.MEDIUM, title=title, description=desc,
            supporting_metrics=[MetricId.CASH.value, MetricId.NET_PROFIT.value],
        ))
        out.weaknesses.append(f"Cash runway of {_runway_text(out.runway_months)} at the current burn")
        out.recommendations.append(Insight(
            kind=InsightKind.RECOMMENDATION,
            priority=Priority.HIGH,
            related_metrics=[MetricId.CASH.value, MetricId.NET_PROFIT.value],
            text=(
                f"Secure cash first: {desc} Arrange bridge financing or an owner / equity injection now, "
                "freeze non-essential spending, and run a weekly 13-week cash forecast. "
                "Margin improvements take months to show up in cash."
            ),
        ))

    if out.equity is not None and out.equity <= 0:
        out.negative_equity = True
        title = "Negative equity: liabilities exceed assets"
        desc = (
            f"Equity is {_fmt(out.equity)}: the business owes more than it owns, so it is "
            "balance-sheet insolvent. Lenders may call loans or refuse new credit."
        )
        out.risks.append(RiskItem(
            severity=Priority.HIGH, title=title, description=desc,
            supporting_metrics=[MetricId.EQUITY.value, MetricId.LIABILITIES.value, MetricId.ASSETS.value],
        ))
        out.weaknesses.append(f"Negative equity ({_fmt(out.equity)}): liabilities exceed assets")
        out.recommendations.append(Insight(
            kind=InsightKind.RECOMMENDATION,
            priority=Priority.HIGH,
            related_metrics=[MetricId.EQUITY.value, MetricId.LIABILITIES.value],
            text=(
                f"Restore solvency: {desc} Talk to lenders before covenants are breached, "
                "and plan a capital injection or a debt-for-equity conversion. "
                "Take professional restructuring advice."
            ),
        ))

    if stock_build_up and (out.critical or out.negative_equity):
        out.recommendations.append(Insight(
            kind=InsightKind.RECOMMENDATION,
            priority=Priority.HIGH,
            related_metrics=[MetricId.INVENTORY.value, MetricId.REVENUE.value],
            text=(
                f"Release cash from stock: inventory rose {out.inventory_change_pct:+.0f}% while revenue "
                f"fell {out.revenue_change_pct:+.0f}%. Clear slow-moving stock and cut reorders to match current sales."
            ),
        ))

    return out
