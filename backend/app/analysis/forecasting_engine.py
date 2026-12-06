"""Transparent, shared forecasting helpers.

Forecasts are intentionally simple and labelled as estimates:

1. Rows on the same date are **summed** (several entities / branches make one
   company total for that period).
2. Growth is estimated **per period** (month, quarter or year, whatever the
   data uses) with a log-linear fit, which is less sensitive to one unusual
   first or last value than a first-to-last CAGR.
3. Each future period is projected and the periods are **summed into
   12-month years**, so a "2025" figure is a full year of revenue — never
   one month's value.
4. The back-test holds out the **last 12 months**, refits on the rest and
   compares the predicted year with what actually happened (or the last
   period when there's less than a year to spare).

At least three observations of a positive flow are required.
"""

from __future__ import annotations

import math
from typing import Dict, List, Mapping, Optional

import numpy as np
import pandas as pd

from app.analysis.periods import safe_to_datetime

SCENARIO_ADJUSTMENTS = {
    "pessimistic": -0.25,
    "base": 0.0,
    "optimistic": 0.25,
}
_DAYS_PER_MONTH = 30.4375
_MAX_ANNUAL_GROWTH = 2.0
_MIN_ANNUAL_GROWTH = -0.5


def _unavailable(column: str, horizon_years: int, reason: str) -> Dict[str, object]:
    return {
        "status": "unavailable",
        "metric": column,
        "horizon_years": horizon_years,
        "periods": [],
        "assumptions": [reason],
        "method": "per_period_log_linear",
        "backtest": None,
    }


def _period_series(df: pd.DataFrame, date_column: str, column: str) -> pd.Series:
    """One value per date: the total of all rows on that date."""
    dates = safe_to_datetime(df[date_column], date_column, df)
    values = pd.to_numeric(df[column], errors="coerce")
    frame = pd.DataFrame({"d": dates, "v": values}).dropna()
    return frame.groupby("d", sort=True)["v"].sum()


def _periods_per_year(series: pd.Series) -> Optional[int]:
    gaps = pd.Series(series.index).diff().dropna().dt.days
    if gaps.empty:
        return None
    months = float(gaps.median()) / _DAYS_PER_MONTH
    if months <= 0:
        return None
    return max(1, int(round(12.0 / months))) if months <= 12 else 1


def _per_period_growth(values: np.ndarray) -> Optional[float]:
    """Growth per period from a least-squares fit of log(value) on time."""
    if len(values) < 3 or np.any(values <= 0):
        return None
    slope = float(np.polyfit(np.arange(len(values)), np.log(values), 1)[0])
    return math.exp(slope) - 1.0


def _clamp_annual(per_period: float, k: int) -> float:
    annual = (1.0 + per_period) ** k - 1.0
    annual = max(_MIN_ANNUAL_GROWTH, min(annual, _MAX_ANNUAL_GROWTH))
    return (1.0 + annual) ** (1.0 / k) - 1.0


def _project_years(last: float, per_period: float, k: int, horizon_years: int) -> List[float]:
    years: List[float] = []
    value = last
    for _ in range(horizon_years):
        total = 0.0
        for _ in range(k):
            value = max(0.0, value * (1.0 + per_period))
            total += value
        years.append(round(total, 2))
    return years


def _year_labels(last_date: pd.Timestamp, k: int, horizon_years: int) -> List[str]:
    """'2025' when the projection lines up with calendar years, else a range."""
    step = pd.DateOffset(months=int(round(12 / k)))
    labels: List[str] = []
    for y in range(horizon_years):
        start = last_date + step * (y * k + 1)
        end = last_date + step * ((y + 1) * k)
        if start.month == 1 or (k == 1 and last_date.month == 12):
            labels.append(str(end.year))
        else:
            labels.append(f"{start:%b %Y} - {end:%b %Y}")
    return labels


def build_metric_forecast(
    df: pd.DataFrame,
    date_column: Optional[str],
    column: str,
    *,
    horizon_years: int = 5,
) -> Dict[str, object]:
    """Project a positive financial flow, in 12-month totals."""
    if df is None or df.empty or not date_column or date_column not in df.columns or column not in df.columns:
        return _unavailable(column, horizon_years, "Insufficient or unsuitable historical data for a reliable projection.")

    series = _period_series(df, date_column, column)
    if len(series) < 3:
        return _unavailable(column, horizon_years, "At least three dated observations are needed for a projection.")
    values = series.to_numpy(dtype=float)
    if np.any(values <= 0):
        return _unavailable(
            column, horizon_years,
            "The history contains zero or negative values (e.g. losses), so a growth-rate projection would be misleading.",
        )
    k = _periods_per_year(series)
    g = _per_period_growth(values)
    if k is None or g is None:
        return _unavailable(column, horizon_years, "Insufficient or unsuitable historical data for a reliable projection.")
    g = _clamp_annual(g, k)
    annual_growth = (1.0 + g) ** k - 1.0

    last = float(values[-1])
    scenarios: Dict[str, List[float]] = {}
    for name, adjustment in SCENARIO_ADJUSTMENTS.items():
        scen_annual = max(_MIN_ANNUAL_GROWTH, annual_growth * (1.0 + adjustment))
        scen_g = (1.0 + scen_annual) ** (1.0 / k) - 1.0
        scenarios[name] = _project_years(last, scen_g, k, horizon_years)

    last_year_actual = float(values[-k:].sum()) if len(values) >= k else None
    return {
        "status": "estimated",
        "metric": column,
        "horizon_years": horizon_years,
        "periods": _year_labels(series.index[-1], k, horizon_years),
        "period_basis": "12-month totals",
        "periods_per_year": k,
        "last_12_months_actual": None if last_year_actual is None else round(last_year_actual, 2),
        "annualized_historical_growth_pct": round(annual_growth * 100.0, 2),
        "scenarios": scenarios,
        "assumptions": [
            "Each projected figure is a full 12-month total.",
            "Growth per period is fitted to the whole history and assumed to continue without a structural break.",
            "Pessimistic and optimistic scenarios apply -/+25% to the estimated annual growth rate.",
            "This is a planning estimate, not a guarantee.",
        ],
        "method": "per_period_log_linear",
        "backtest": _backtest(values, k),
        "source_observations": int(len(values)),
    }


def _backtest(values: np.ndarray, k: int) -> Optional[Dict[str, object]]:
    """Refit without the most recent year and compare with what happened."""
    hold = k if len(values) >= k + 3 else 1
    train, test = values[:-hold], values[-hold:]
    g = _per_period_growth(train)
    if g is None:
        return None
    g = _clamp_annual(g, k)
    predicted, value = 0.0, float(train[-1])
    for _ in range(hold):
        value *= 1.0 + g
        predicted += value
    actual = float(test.sum())
    return {
        "method": "holdout of the last 12 months" if hold == k else "holdout of the last period",
        "periods_held_out": hold,
        "actual": round(actual, 2),
        "predicted": round(predicted, 2),
        "error_pct": None if actual == 0 else round((predicted - actual) / abs(actual) * 100.0, 2),
    }


_DEFAULT_CANDIDATES = (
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
)


#: Flow metrics worth projecting, by canonical metric id.
FORECAST_METRICS = ("revenue", "net_profit", "operating_expenses", "free_cash_flow")


def forecast_columns(extraction: object) -> Dict[str, str]:
    """``{metric: column}`` for the forecastable metrics the extractor matched."""
    out: Dict[str, str] = {}
    for row in getattr(extraction, "match_summary", None) or []:
        mid, col = row.get("metric_id"), row.get("picked_column")
        if mid in FORECAST_METRICS and col:
            out[mid] = col
    return out


def build_entity_forecasts(
    df: pd.DataFrame,
    date_column: Optional[str],
    *,
    horizon_years: int = 5,
    columns: Optional[Mapping[str, str]] = None,
) -> Dict[str, Dict[str, object]]:
    """Forecasts for the flow metrics available in ``df``.

    ``columns`` maps a metric name to the dataset column that holds it
    (from the column matcher). Without it, well-known column names are used.
    """
    if df is None or df.empty:
        return {}
    targets: Dict[str, str] = dict(columns or {})
    if not targets:
        targets = {c: c for c in _DEFAULT_CANDIDATES if c in df.columns}
    return {
        name: build_metric_forecast(df, date_column, col, horizon_years=horizon_years)
        for name, col in targets.items()
        if col in df.columns
    }
