"""Balance-sheet sanity checks.

These catch the common ways a dataset (or its column mapping) produces a
balance sheet that cannot be right — usually a wrong column mapping, items
from different dates, or balances that were added up across periods. They
never change any number; they add a plain-language warning to the report.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from app.analysis.types import MetricId

#: Assets may differ from liabilities + equity by this share before we warn
#: (rounding, minority interest, items the dataset doesn't carry).
BALANCE_TOLERANCE = 0.05
_SLACK = 1.001  # 0.1% leeway for "part can't exceed the whole" checks


def _fmt(v: float) -> str:
    a = abs(v)
    for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{v / div:,.2f}{suffix}"
    return f"{v:,.2f}"


def balance_sheet_checks(vm: Dict[MetricId, float], label: Optional[str] = None) -> List[str]:
    """Return warnings for impossible / inconsistent balance-sheet values."""
    who = f"{label}: " if label else ""
    out: List[str] = []
    g = vm.get

    assets, liabilities, equity = g(MetricId.ASSETS), g(MetricId.LIABILITIES), g(MetricId.EQUITY)
    cur_assets, cur_liab, cash = g(MetricId.CURRENT_ASSETS), g(MetricId.CURRENT_LIABILITIES), g(MetricId.CASH)

    if assets is not None and liabilities is not None and equity is not None and assets > 0:
        rhs = liabilities + equity
        gap = abs(assets - rhs) / assets
        if gap > BALANCE_TOLERANCE:
            out.append(
                f"{who}The balance sheet doesn't balance: total assets are {_fmt(assets)} but liabilities "
                f"+ equity are {_fmt(rhs)} (off by {gap * 100:.0f}%). Check the column mapping and that all "
                "balance-sheet items are from the same date; ratios that use these figures may be wrong."
            )

    if assets is not None and cur_assets is not None and assets > 0 and cur_assets > assets * _SLACK:
        out.append(
            f"{who}Current assets ({_fmt(cur_assets)}) are larger than total assets ({_fmt(assets)}), "
            "which is impossible — one of the two columns is probably mapped to the wrong field."
        )
    if liabilities is not None and cur_liab is not None and liabilities > 0 and cur_liab > liabilities * _SLACK:
        out.append(
            f"{who}Current liabilities ({_fmt(cur_liab)}) are larger than total liabilities "
            f"({_fmt(liabilities)}), which is impossible — check the column mapping."
        )
    if cash is not None and cur_assets is not None and cur_assets > 0 and cash > cur_assets * _SLACK:
        out.append(
            f"{who}Cash ({_fmt(cash)}) is larger than current assets ({_fmt(cur_assets)}); cash is part of "
            "current assets, so one of these columns is likely mismapped."
        )

    for metric, name in ((MetricId.CASH, "Cash"), (MetricId.ASSETS, "Total assets"), (MetricId.LIABILITIES, "Total liabilities")):
        v = g(metric)
        if v is not None and v < 0:
            out.append(
                f"{who}{name} is negative ({_fmt(v)}). Balances can't be below zero — an overdraft belongs "
                "under liabilities. Check the sign convention of this column."
            )
    return out
