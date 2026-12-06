"""Put flows and balances on the same yearly basis for return / turnover ratios.

ROA, ROE and turnover ratios divide a *flow* (profit, sales, COGS) by a
*balance* (assets, equity, inventory). The dataset total of a flow covers the
whole history — two years of monthly rows is two years of profit — while the
balance is one month-end figure. Dividing one by the other overstates the
ratio by the number of years in the file.

The standard fix, used here:

* flow    = last 12 months (or the total scaled to 12 months when the data
            covers less than a year);
* balance = average of the period-end balances over the same window.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Hashable, Mapping, Optional

import pandas as pd

from app.analysis.periods import safe_to_datetime
from app.analysis.types import MetricId

FLOW_IDS = (
    MetricId.REVENUE,
    MetricId.COGS,
    MetricId.NET_PROFIT,
    MetricId.NET_INTEREST_INCOME,
)
BALANCE_IDS = (
    MetricId.ASSETS,
    MetricId.EQUITY,
    MetricId.INVENTORY,
    MetricId.RECEIVABLES,
)
_DAYS_PER_MONTH = 30.4375


@dataclass
class AnnualBasis:
    flows: Dict[Any, float] = field(default_factory=dict)
    balances: Dict[Any, float] = field(default_factory=dict)
    method: str = "trailing_12_months"  # | "annualised"
    months_covered: float = 0.0
    window_start: Optional[str] = None
    window_end: Optional[str] = None

    @property
    def flow_label(self) -> str:
        if self.method == "trailing_12_months":
            return "last 12 months"
        return f"annualised from {self.months_covered:.0f} months"


def annual_values(
    df: Optional[pd.DataFrame],
    date_column: Optional[str],
    flows: Mapping[Hashable, str],
    balances: Mapping[Hashable, str],
) -> Optional[AnnualBasis]:
    """Yearly flows and average balances for any ``{key: column}`` mapping.

    Returns ``None`` when the data has fewer than two usable dates.
    """
    if df is None or df.empty or not date_column or date_column not in df.columns:
        return None
    dates = safe_to_datetime(df[date_column], date_column, df)
    if dates.isna().all():
        return None

    unique = pd.Series(dates.dropna().unique()).sort_values().reset_index(drop=True)
    if len(unique) < 2:
        return None
    gap_months = float(unique.diff().dropna().dt.days.median()) / _DAYS_PER_MONTH
    if gap_months <= 0:
        return None
    first, last = unique.iloc[0], unique.iloc[-1]
    months_covered = (last - first).days / _DAYS_PER_MONTH + gap_months

    out = AnnualBasis(months_covered=months_covered)
    if months_covered >= 11.5:
        in_window = dates > (last - pd.DateOffset(months=12))
        out.method = "trailing_12_months"
        scale = 1.0
    else:
        in_window = dates.notna()
        out.method = "annualised"
        scale = 12.0 / months_covered
    window_dates = dates[in_window]
    out.window_start = window_dates.min().strftime("%Y-%m-%d")
    out.window_end = window_dates.max().strftime("%Y-%m-%d")

    for target, mapping in ((out.flows, flows), (out.balances, balances)):
        for key, col in mapping.items():
            if not col or col not in df.columns:
                continue
            values = pd.to_numeric(df.loc[in_window, col], errors="coerce")
            per_date = values.groupby(dates[in_window]).sum(min_count=1).dropna()
            if per_date.empty:
                continue
            target[key] = float(per_date.sum()) * scale if target is out.flows else float(per_date.mean())
    return out


def annual_basis(
    df: Optional[pd.DataFrame],
    date_column: Optional[str],
    columns: Mapping[MetricId, str],
) -> Optional[AnnualBasis]:
    """Yearly basis for the canonical metrics (see module docstring)."""
    return annual_values(
        df,
        date_column,
        {mid: columns[mid] for mid in FLOW_IDS if mid in columns},
        {mid: columns[mid] for mid in BALANCE_IDS if mid in columns},
    )
