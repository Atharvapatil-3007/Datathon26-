"""Transparent, shared forecasting helpers for comparative analysis modes.

Forecasts are intentionally simple: at least three chronologically ordered
observations are required, and all outputs are labelled as estimates.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd
from app.analysis.periods import safe_to_datetime


SCENARIO_ADJUSTMENTS = {
    "pessimistic": -0.25,
    "base": 0.0,
    "optimistic": 0.25,
}


def build_metric_forecast(
    df: pd.DataFrame,
    date_column: Optional[str],
    column: str,
    *,
    horizon_years: int = 5,
) -> Dict[str, object]:
    """Project a positive financial flow with a simple annualized CAGR."""
    unavailable = {
        "status": "unavailable",
        "metric": column,
        "horizon_years": horizon_years,
        "periods": [],
        "assumptions": ["Insufficient or unsuitable historical data for a reliable projection."],
        "method": "annualized_cagr",
        "backtest": None,
    }

    if df is None or df.empty or not date_column or date_column not in df.columns:
        return unavailable
    if column not in df.columns:
        return unavailable

    working = df[[date_column, column]].copy()
    working[date_column] = safe_to_datetime(working[date_column], date_column, working)
    working[column] = pd.to_numeric(working[column], errors="coerce")
    working = working.dropna(subset=[date_column, column]).sort_values(date_column)
    if len(working) < 3:
        return unavailable

    # Aggregate repeated periods instead of treating duplicate rows as dates.
    working = working.groupby(date_column, as_index=False)[column].mean()
    if len(working) < 3:
        return unavailable

    first = float(working[column].iloc[0])
    last = float(working[column].iloc[-1])
    if first <= 0 or last < 0:
        return unavailable

    elapsed_days = (working[date_column].iloc[-1] - working[date_column].iloc[0]).days
    if elapsed_days <= 0:
        return unavailable

    ratio = last / first
    base_growth = ratio ** (365.0 / elapsed_days) - 1.0
    base_growth = max(-0.5, min(base_growth, 2.0))

    scenarios: Dict[str, List[float]] = {}
    periods: List[str] = []
    last_year = int(working[date_column].iloc[-1].year)

    for name, adjustment in SCENARIO_ADJUSTMENTS.items():
        growth = base_growth * (1.0 + adjustment)
        growth = max(-0.5, growth)
        values: List[float] = []
        value = last
        for year in range(1, horizon_years + 1):
            value = max(0.0, value * (1.0 + growth))
            values.append(round(value, 2))
        scenarios[name] = values

    periods = [str(last_year + year) for year in range(1, horizon_years + 1)]

    backtest = None
    if len(working) >= 5:
        backtest = _backtest_last_observation(working, date_column, column)

    return {
        "status": "estimated",
        "metric": column,
        "horizon_years": horizon_years,
        "periods": periods,
        "annualized_historical_growth_pct": round(base_growth * 100.0, 2),
        "scenarios": scenarios,
        "assumptions": [
            "Projection assumes historical growth continues without a structural break.",
            "Pessimistic and optimistic scenarios apply +/-25% to the estimated historical growth rate.",
            "This is a planning estimate, not a model accuracy claim.",
        ],
        "method": "annualized_cagr",
        "backtest": backtest,
        "source_observations": int(len(working)),
    }


def build_entity_forecasts(
    df: pd.DataFrame,
    date_column: Optional[str],
    *,
    horizon_years: int = 5,
) -> Dict[str, Dict[str, object]]:
    """Build forecasts for the flow metrics commonly available across domains."""
    if df is None or df.empty:
        return {}

    forecasts: Dict[str, Dict[str, object]] = {}
    for candidate in (
        "revenue",
        "net_profit",
        "net profit",
        "operating_profit",
        "operating profit",
        "ebitda",
        "operating_expenses",
        "operating expenses",
        "free_cash_flow",
        "free cash flow",
    ):
        if candidate in df.columns:
            forecasts[candidate] = build_metric_forecast(
                df,
                date_column,
                candidate,
                horizon_years=horizon_years,
            )
    return forecasts


def _backtest_last_observation(
    working: pd.DataFrame,
    date_column: str,
    column: str,
) -> Optional[Dict[str, object]]:
    """One-step holdout check using only earlier observations."""
    train = working.iloc[:-1]
    actual = float(working[column].iloc[-1])
    if len(train) < 3:
        return None

    first = float(train[column].iloc[0])
    elapsed_days = (train[date_column].iloc[-1] - train[date_column].iloc[0]).days
    if first <= 0 or elapsed_days <= 0:
        return None

    train_last = float(train[column].iloc[-1])
    if first <= 0:
        return None
    growth = max(-0.5, min((train_last / first) ** (365.0 / elapsed_days) - 1.0, 2.0))
    predicted = train_last * (1.0 + growth)
    if actual == 0:
        error_pct = None
    else:
        error_pct = round((predicted - actual) / abs(actual) * 100.0, 2)

    return {
        "method": "one-step holdout CAGR",
        "actual": round(actual, 2),
        "predicted": round(predicted, 2),
        "error_pct": error_pct,
    }
