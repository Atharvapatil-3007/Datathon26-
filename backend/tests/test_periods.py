"""H6 / H7: period columns (year / month / quarter / YYYYMM) and customer counts."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from app.analysis.metric_engine import _resolve_period_column
from app.analysis.periods import (
    DERIVED_PERIOD_COLUMN,
    derive_period_column,
    parse_period,
    safe_to_datetime,
)
from app.analysis.semantic_matcher import match_columns
from app.analysis.types import MetricId
from app.main import app


def _months(n_years=2):
    years = [2023 + i // 12 for i in range(12 * n_years)]
    months = [i % 12 + 1 for i in range(12 * n_years)]
    return years, months


# --------------------------------------------------------------------------- parsing
def test_month_number_alone_is_never_1970():
    s = pd.Series(range(1, 13), name="month")
    assert parse_period(s) is None
    out = safe_to_datetime(s)
    assert out.isna().all()
    assert not (out.dt.year == 1970).any()


def test_year_month_quarter_and_codes_parse_to_real_periods():
    years, months = _months()
    df = pd.DataFrame({"year": years, "month": months})
    parsed = parse_period(df["month"], "month", df)
    assert parsed.iloc[0] == pd.Timestamp("2023-01-01")
    assert parsed.iloc[-1] == pd.Timestamp("2024-12-01")

    names = pd.DataFrame({"year": [2024] * 3, "month": ["Jan", "February", "mar"]})
    assert list(parse_period(names["month"], "month", names).dt.month) == [1, 2, 3]

    q = pd.DataFrame({"fiscal_year": [2024] * 4, "quarter": ["Q1", "Q2", "Q3", "Q4"]})
    assert list(parse_period(q["quarter"], "quarter", q).dt.month) == [1, 4, 7, 10]

    assert parse_period(pd.Series([2022, 2023, 2024], name="year")).dt.year.tolist() == [2022, 2023, 2024]
    assert parse_period(pd.Series([202301, 202302], name="period")).tolist() == [
        pd.Timestamp("2023-01-01"),
        pd.Timestamp("2023-02-01"),
    ]
    assert parse_period(pd.Series([20240131, 20240229], name="date")).dt.day.tolist() == [31, 29]
    assert parse_period(pd.Series(["2024-01-15", "2024-02-15"], name="date")).notna().all()
    # Ordinary numbers are not dates.
    assert parse_period(pd.Series([15.5, 99.0, 1234.0], name="amount")) is None


def test_derive_period_column_adds_a_real_date_axis_without_mutating_inputs():
    years, months = _months()
    df = pd.DataFrame({"year": years, "month": months, "revenue": range(24)})
    profile = {"column_profiles": [{"name": c, "column_class": "numerical"} for c in df.columns]}

    new_df, new_profile = derive_period_column(df, profile)
    assert DERIVED_PERIOD_COLUMN in new_df.columns and DERIVED_PERIOD_COLUMN not in df.columns
    entry = new_profile["column_profiles"][0]
    assert entry["name"] == DERIVED_PERIOD_COLUMN and entry["column_class"] == "date"
    assert entry["statistics"] == {"min": "2023-01-01", "max": "2024-12-01"}
    assert entry["derived_from"] == ["year", "month"]
    assert len(profile["column_profiles"]) == 3  # original untouched

    # Cached DataFrame (already has the column) + fresh profile -> entry re-added.
    _, again = derive_period_column(new_df, profile)
    assert again["column_profiles"][0]["name"] == DERIVED_PERIOD_COLUMN


def test_real_date_column_is_left_alone():
    df = pd.DataFrame({"date": ["2024-01-31", "2024-02-29"], "year": [2024, 2024], "month": [1, 2]})
    profile = {"column_profiles": [{"name": "date", "column_class": "date"}]}
    new_df, new_profile = derive_period_column(df, profile)
    assert new_df is df and new_profile is profile


def test_domain_engine_prefers_derived_period_over_bare_month():
    years, months = _months()
    df = pd.DataFrame({"year": years, "month": months})
    df, _ = derive_period_column(df, {"column_profiles": []})
    assert _resolve_period_column(df, "month") == DERIVED_PERIOD_COLUMN
    assert _resolve_period_column(df, "year") == DERIVED_PERIOD_COLUMN
    dated = pd.DataFrame({"txn_date": ["2024-01-01", "2024-02-01"]})
    assert _resolve_period_column(dated, "txn_date") == "txn_date"


# --------------------------------------------------------------------------- customers
def test_customer_flows_and_per_customer_ratios_are_not_misread():
    names = ["new customers", "customers churned", "lost customers", "revenue per customer", "customers", "net sales"]
    matched = {mid: [m.column for m in ms] for mid, ms in match_columns(names).items()}
    assert matched[MetricId.CUSTOMERS] == ["customers"]
    assert matched[MetricId.REVENUE] == ["net sales"]


# --------------------------------------------------------------------------- end to end
def test_monthly_dataset_with_year_and_month_columns_end_to_end(tmp_path: Path):
    years, months = _months()
    rows = ["year,month,revenue,customers"]
    rev = 100.0
    for y, m in zip(years, months):
        rows.append(f"{y},{m},{rev:.2f},{500 + m}")
        rev *= 1.02
    path = tmp_path / "monthly.csv"
    path.write_text("\n".join(rows), encoding="utf-8")

    client = TestClient(app)
    with open(path, "rb") as fh:
        ds = client.post("/api/v1/ingestion/upload", files={"file": ("monthly.csv", fh, "text/csv")}).json()["dataset_id"]
    result = client.post("/api/v1/analysis/self", json={"dataset_id": ds}).json()
    metrics = {m["metric_id"]: m for m in result["metrics"]}

    # H7: customers is the latest month (512), not the sum of 24 months (12,156).
    assert metrics["customers"]["value"] == 512
    # H6: a real monthly time axis -> trend over 2023-01 .. 2024-12.
    series = metrics["revenue"]["period_series"]
    assert list(series)[0] == "2023-01-01" and list(series)[-1] == "2024-12-01"
    assert "1970" not in str(result)
