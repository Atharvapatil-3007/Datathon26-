"""Deterministic financial calculation & validation utilities.

All formulas protect against division by zero, NaN/Inf, negative denominators,
and missing values. Never fabricates inputs.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd


def safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


def safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    num = safe_float(numerator)
    den = safe_float(denominator)
    if num is None or den is None or den == 0.0:
        return None
    return num / den


def safe_pct(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    ratio = safe_div(numerator, denominator)
    return None if ratio is None else ratio * 100.0


def calc_gross_profit(revenue: Optional[float], direct_costs: Optional[float]) -> Optional[float]:
    r = safe_float(revenue)
    c = safe_float(direct_costs)
    if r is None or c is None:
        return None
    return r - c


def calc_net_profit(revenue: Optional[float], total_expenses: Optional[float]) -> Optional[float]:
    r = safe_float(revenue)
    e = safe_float(total_expenses)
    if r is None or e is None:
        return None
    return r - e


def calc_roi(net_profit: Optional[float], investment: Optional[float]) -> Optional[float]:
    """Return ROI as a percentage: (Net Profit / Investment) * 100."""
    inv = safe_float(investment)
    if inv is None or inv <= 0:
        return None
    return safe_pct(net_profit, inv)


def calc_break_even_units(
    fixed_costs: Optional[float],
    selling_price_per_unit: Optional[float],
    variable_cost_per_unit: Optional[float],
) -> Optional[float]:
    fc = safe_float(fixed_costs)
    sp = safe_float(selling_price_per_unit)
    vc = safe_float(variable_cost_per_unit)
    if fc is None or sp is None or vc is None:
        return None
    contribution = sp - vc
    if contribution <= 0 or fc < 0:
        return None
    return fc / contribution


def calc_break_even_revenue(
    fixed_costs: Optional[float],
    contribution_margin_ratio: Optional[float],
) -> Optional[float]:
    """Break-even sales revenue = Fixed Costs / Contribution Margin Ratio (0..1)."""
    fc = safe_float(fixed_costs)
    cmr = safe_float(contribution_margin_ratio)
    if fc is None or cmr is None or cmr <= 0 or fc < 0:
        return None
    return fc / cmr


def calc_npv(discount_rate_pct: float, cash_flows: Sequence[float]) -> Optional[float]:
    """Compute Net Present Value for periodic cash flows starting at t=0."""
    if not cash_flows or len(cash_flows) < 2:
        return None
    r = safe_float(discount_rate_pct)
    if r is None or r <= -100.0:
        return None
    rate = r / 100.0
    total = 0.0
    for t, cf in enumerate(cash_flows):
        val = safe_float(cf)
        if val is None:
            return None
        total += val / ((1.0 + rate) ** t)
    return total


def calc_irr(cash_flows: Sequence[float]) -> Optional[float]:
    """Compute Internal Rate of Return (%) via bounded bisection.

    Returns None if cash flows do not change sign (no real IRR exists).
    """
    cleaned = [safe_float(x) for x in cash_flows]
    if len(cleaned) < 2 or any(x is None for x in cleaned):
        return None
    flows: List[float] = [x for x in cleaned if x is not None]
    if not (any(x < 0 for x in flows) and any(x > 0 for x in flows)):
        return None

    def _npv(rate: float) -> float:
        return sum(cf / ((1.0 + rate) ** t) for t, cf in enumerate(flows))

    low, high = -0.95, 5.0  # -95% to +500%
    npv_low = _npv(low)
    npv_high = _npv(high)
    if npv_low * npv_high > 0:
        # Try expanding upper bound once
        high = 20.0
        npv_high = _npv(high)
        if npv_low * npv_high > 0:
            return None

    for _ in range(100):
        mid = (low + high) / 2.0
        npv_mid = _npv(mid)
        if abs(npv_mid) < 1e-6 or (high - low) < 1e-7:
            return mid * 100.0
        if npv_low * npv_mid <= 0:
            high = mid
            npv_high = npv_mid
        else:
            low = mid
            npv_low = npv_mid
    return ((low + high) / 2.0) * 100.0


def validate_dataset_records(
    df: Optional[pd.DataFrame],
    field_to_col: Dict[str, str],
) -> List[str]:
    """Check for missing, negative, or logically inconsistent financial records."""
    if df is None or df.empty:
        return []
    warnings: List[str] = []

    non_negative_fields = (
        "revenue", "land_cost", "construction_cost", "material_cost",
        "labour_cost", "total_units", "units_sold", "total_sqft", "sold_sqft",
        "cash", "debt", "inventory", "patients", "rooms_sold", "rooms_available",
    )
    for fid in non_negative_fields:
        col = field_to_col.get(fid)
        if col and col in df.columns:
            series = pd.to_numeric(df[col], errors="coerce")
            neg_count = int((series < 0).sum())
            if neg_count > 0:
                warnings.append(
                    f"Field '{fid}' (column '{col}') has {neg_count} negative value(s)."
                )
            null_count = int(series.isna().sum())
            if null_count > 0:
                warnings.append(
                    f"Field '{fid}' (column '{col}') has {null_count} missing or non-numeric value(s)."
                )

    # Logical consistency checks
    def _num(fid: str) -> Optional[pd.Series]:
        col = field_to_col.get(fid)
        if col and col in df.columns:
            return pd.to_numeric(df[col], errors="coerce")
        return None

    total_units = _num("total_units")
    units_sold = _num("units_sold")
    if total_units is not None and units_sold is not None:
        bad = int(((units_sold > total_units) & total_units.notna() & units_sold.notna()).sum())
        if bad > 0:
            warnings.append(
                f"Data inconsistency: 'units_sold' exceeds 'total_units' in {bad} row(s)."
            )

    total_sqft = _num("total_sqft")
    sold_sqft = _num("sold_sqft")
    if total_sqft is not None and sold_sqft is not None:
        bad = int(((sold_sqft > total_sqft) & total_sqft.notna() & sold_sqft.notna()).sum())
        if bad > 0:
            warnings.append(
                f"Data inconsistency: 'sold_sqft' exceeds 'total_sqft' in {bad} row(s)."
            )

    booking = _num("booking_revenue")
    collected = _num("collected_cash")
    if booking is not None and collected is not None:
        bad = int(((collected > booking * 1.05) & booking.notna() & collected.notna()).sum())
        if bad > 0:
            warnings.append(
                f"Notice: 'collected_cash' exceeds 'booking_revenue' in {bad} row(s) — verify advances/taxes."
            )

    return warnings
