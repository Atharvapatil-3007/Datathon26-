"""Tests for the shared comparative forecasting engine."""

from __future__ import annotations

import pandas as pd

from app.analysis.forecasting_engine import build_metric_forecast


def test_forecast_requires_three_observations() -> None:
    df = pd.DataFrame({
        "date": ["2024-01-01", "2024-04-01"],
        "revenue": [100.0, 110.0],
    })

    result = build_metric_forecast(df, "date", "revenue")

    assert result["status"] == "unavailable"
    assert result["periods"] == []


def test_forecast_produces_three_scenarios_and_five_periods() -> None:
    df = pd.DataFrame({
        "date": ["2024-01-01", "2024-04-01", "2024-07-01", "2024-10-01"],
        "revenue": [100.0, 110.0, 121.0, 133.1],
    })

    result = build_metric_forecast(df, "date", "revenue")

    assert result["status"] == "estimated"
    assert len(result["periods"]) == 5
    assert set(result["scenarios"]) == {"pessimistic", "base", "optimistic"}
    assert all(len(values) == 5 for values in result["scenarios"].values())
