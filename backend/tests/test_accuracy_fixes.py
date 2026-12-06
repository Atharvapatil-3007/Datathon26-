"""Regression tests for ACCURACY-AUDIT-2026-12-06.md.

Two datasets with hand-computed answers:
* ``it_services``  — healthy IT firm; whole-number columns that never change.
* ``distressed``   — retailer with losses, 5K cash, negative equity.
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------
def it_services() -> pd.DataFrame:
    m = np.arange(24)
    rev = 100000 * 1.02 ** m
    cogs = rev * 0.55
    opex = np.full(24, 30000)
    assets = 1_200_000 + 10_000 * m
    return pd.DataFrame({
        "date": pd.date_range("2023-01-31", periods=24, freq="ME").strftime("%Y-%m-%d"),
        "revenue": rev.round(2),
        "cost_of_revenue": cogs.round(2),
        "operating_expenses": opex,                      # int, constant
        "net_profit": (0.75 * (rev - cogs - opex)).round(2),
        "total_assets": assets,
        "total_liabilities": np.full(24, 500_000),       # int, constant
        "total_equity": assets - 500_000,
        "current_assets": 400_000 + 5_000 * m,
        "current_liabilities": np.full(24, 200_000),     # int, constant
        "cash": 150_000 + 3_000 * m,
        "active_customers": 200 + 5 * m,
        "employees": np.full(24, 50),                    # int, constant
    })


def distressed() -> pd.DataFrame:
    m = np.arange(24)
    rev = 500000 * 0.98 ** m
    cogs = rev * 0.72
    opex = 150000 + 1000 * m
    interest = 20000.0 + 500 * m
    ta = 3_000_000 - 15_000 * m
    tl = 2_500_000 + 20_000 * m
    return pd.DataFrame({
        "date": pd.date_range("2023-01-31", periods=24, freq="ME").strftime("%Y-%m-%d"),
        "revenue": rev.round(2),
        "cost_of_goods_sold": cogs.round(2),
        "operating_expenses": opex.astype(float),
        "interest_expense": interest,
        "net_profit": (rev - cogs - opex - interest).round(2),
        "cash": np.maximum(300000 - 15000 * m, 5000).astype(float),
        "inventory": (400000 + 6000 * m).astype(float),
        "current_assets": (600000 - 10000 * m).astype(float),
        "current_liabilities": (700000 + 8000 * m).astype(float),
        "total_assets": ta.astype(float),
        "total_liabilities": tl.astype(float),
        "total_equity": (ta - tl).astype(float),
        "store_count": 40 - (m // 6),
    })


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
@pytest.fixture
def client():
    from app.main import _build_app

    with TestClient(_build_app()) as c:
        yield c


def _upload(client: TestClient, name: str, df: pd.DataFrame) -> str:
    buf = io.BytesIO(df.to_csv(index=False).encode())
    r = client.post("/api/v1/ingestion/upload", files={"file": (name, buf, "text/csv")})
    assert r.status_code == 201, r.text
    return r.json()["dataset_id"]


def _self(client: TestClient, df: pd.DataFrame, name: str = "d.csv", **extra) -> dict:
    did = _upload(client, name, df)
    r = client.post("/api/v1/analysis/self", json={"dataset_id": did, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _ratio(result: dict, metric_id: str):
    for item in result["ratios"]:
        if item["metric_id"] == metric_id:
            return item["value"]
    return None


def _metric(result: dict, metric_id: str):
    for item in result["primary_entity"]["metrics"]:
        if item["metric_id"] == metric_id:
            return item["value"]
    return None


# ---------------------------------------------------------------------------
# A1 — whole-number amounts that repeat are not dropped as "categorical"
# ---------------------------------------------------------------------------
def test_a1_constant_integer_amounts_stay_numerical():
    from app.profiling.type_detector import detect_column_type
    from app.profiling.types import ColumnClass

    flat = pd.Series([30000] * 24, name="operating_expenses")
    assert detect_column_type("operating_expenses", flat).column_class == ColumnClass.NUMERICAL
    # A large amount with an unknown name is still an amount, not a code.
    assert detect_column_type("x", pd.Series([500_000, 600_000] * 12)).column_class == ColumnClass.NUMERICAL
    # Genuine small codes keep the dashboard-friendly categorical class.
    assert detect_column_type("rating", pd.Series([1, 2, 3, 4, 5] * 20)).column_class == ColumnClass.CATEGORICAL


def test_a1_liquidity_and_opex_survive_end_to_end(client):
    res = _self(client, it_services())
    assert _ratio(res, "current_ratio") == pytest.approx(515_000 / 200_000)
    assert _ratio(res, "operating_margin") == pytest.approx(21.33, abs=0.01)
    assert _metric(res, "liabilities") == 500_000
    assert "liquidity" in res["financial_health"]["dimensions"]


# ---------------------------------------------------------------------------
# Survival check — cash runway and negative equity come before margin advice
# ---------------------------------------------------------------------------
def test_survival_flags_runway_and_negative_equity_first(client):
    res = _self(client, distressed(), business_domain="retail")
    surv = res["survival"]
    # Last 3 months' losses average ~111K; 5K of cash lasts about a day.
    assert surv["monthly_burn"] == pytest.approx(111_169, rel=0.01)
    assert surv["runway_months"] < 0.1
    assert surv["negative_equity"] is True and surv["critical"] is True

    assert [r["title"] for r in res["risks"][:2]] == [
        "Cash runway of less than one month (1 day)",
        "Negative equity: liabilities exceed assets",
    ]
    recs = [r["text"] for r in res["recommendations"]]
    assert recs[0].startswith("Secure cash first")
    assert recs[1].startswith("Restore solvency")
    assert recs[2].startswith("Release cash from stock")


def test_survival_is_quiet_for_a_healthy_company(client):
    res = _self(client, it_services())
    assert res["survival"]["runway_months"] is None
    assert res["survival"]["critical"] is False
    assert not any("runway" in r["title"].lower() or "equity" in r["title"].lower() for r in res["risks"])


def test_solutions_put_survival_first_with_funding_options(client):
    res = _self(client, distressed(), business_domain="retail")
    plans = client.post("/api/v1/analysis/solutions", json={"analysis": res}).json()
    first = plans["issues"][0]
    assert first["category"] == "runway"
    assert {o["id"] for o in first["options"]} == {"bridge_loan", "equity_injection", "cash_freeze"}
    bridge = next(o for o in first["options"] if o["id"] == "bridge_loan")
    # 6 months of burn borrowed: runway rises to ~6 months (less the extra interest).
    assert bridge["projected"]["new_funding"] == pytest.approx(6 * res["survival"]["monthly_burn"], rel=1e-6)
    assert 5 < bridge["kpi_after"] < 6.1
    solvency = next(i for i in plans["issues"] if i["category"] == "solvency")
    # Equity a year out if nothing changes: -305K plus a year of losses.
    assert solvency["kpi"]["current"] < -305_000


def test_chat_first_action_is_survival_for_a_distressed_company(client):
    did = _upload(client, "retail.csv", distressed())
    client.post("/api/v1/analysis/self", json={"dataset_id": did, "business_domain": "retail"})
    ans = client.post("/api/v1/chat/query", json={
        "message": "What should I do first to fix my business?", "dataset_id": did,
        "analysis_mode": "self_analysis", "business_domain": "retail",
    }).json()
    assert ans["intent"] == "recommendation"
    assert ans["evidence"][0]["label"].startswith("Secure cash first")


# ---------------------------------------------------------------------------
# A3 — return / turnover ratios: last 12 months over average balances
# ---------------------------------------------------------------------------
def _it_truth():
    m = np.arange(12, 24)
    rev = 100000 * 1.02 ** m
    net = 0.75 * (0.45 * rev - 30000)
    assets = 1_200_000 + 10_000 * m
    return {"net": net.sum(), "rev": rev.sum(), "avg_assets": assets.mean(), "avg_equity": (assets - 500_000).mean()}


def test_a3_returns_use_last_12_months_and_average_balances(client):
    res = _self(client, it_services())
    t = _it_truth()
    assert _ratio(res, "roa") == pytest.approx(t["net"] / t["avg_assets"] * 100, rel=1e-6)   # ~22.1%, was 34.0%
    assert _ratio(res, "roe") == pytest.approx(t["net"] / t["avg_equity"] * 100, rel=1e-6)   # ~34.8%, was 52.3%
    assert _ratio(res, "asset_turnover") == pytest.approx(t["rev"] / t["avg_assets"], rel=1e-6)  # ~1.24x, was 2.13x
    note = next(r for r in res["ratios"] if r["metric_id"] == "roa")["notes"][0]
    assert "last 12 months" in note and "2024-01-31 to 2024-12-31" in note

    dom = res["domain_analysis"]
    kpis = {k["metric_id"]: k["value"] for k in dom["industry_kpis"]}
    assert kpis["roa"] == pytest.approx(_ratio(res, "roa"))
    assert kpis["roe"] == pytest.approx(_ratio(res, "roe"))
    assert dom["profitability"]["roi_pct"] == pytest.approx(_ratio(res, "roe"))


def test_a3_inventory_turnover_and_stock_age_are_yearly(client):
    res = _self(client, distressed(), business_domain="retail")
    m = np.arange(12, 24)
    cogs = (500000 * 0.98 ** m * 0.72).sum()
    avg_inv = (400000 + 6000 * m).mean()
    assert _ratio(res, "inventory_turnover") == pytest.approx(cogs / avg_inv, rel=1e-4)  # ~6.0x, was 12.85x
    kpis = {k["metric_id"]: k["value"] for k in res["domain_analysis"]["industry_kpis"]}
    assert kpis["inventory_turnover"] == pytest.approx(cogs / avg_inv, rel=1e-4)
    assert kpis["stock_age_days"] == pytest.approx(365 / (cogs / avg_inv), rel=1e-4)       # ~61 days, was 28


def test_a3_no_return_on_negative_equity(client):
    res = _self(client, distressed(), business_domain="retail")
    roe = next(r for r in res["ratios"] if r["metric_id"] == "roe")
    assert roe["value"] is None and roe["status"] == "unavailable"   # was +591.6%
    assert res["domain_analysis"]["profitability"]["roi_pct"] is None


def test_a3_short_history_is_annualised():
    from app.analysis.annualize import annual_values

    df = pd.DataFrame({"d": pd.date_range("2024-03-31", periods=2, freq="QE"), "rev": [100.0, 100.0], "a": [400.0, 600.0]})
    basis = annual_values(df, "d", {"rev": "rev"}, {"a": "a"})
    assert basis.method == "annualised"
    assert basis.flows["rev"] == pytest.approx(200 * 12 / basis.months_covered)
    assert basis.balances["a"] == 500.0


# ---------------------------------------------------------------------------
# A4 — forecasts are 12-month totals; the back-test uses the same step
# ---------------------------------------------------------------------------
def test_a4_forecast_years_are_full_year_totals():
    from app.analysis.forecasting_engine import build_metric_forecast

    fc = build_metric_forecast(it_services(), "date", "revenue", horizon_years=2)
    truth_2025 = sum(100000 * 1.02 ** k for k in range(24, 36))   # 2.157M (was 199,961 = one month)
    truth_2026 = sum(100000 * 1.02 ** k for k in range(36, 48))
    assert fc["periods"] == ["2025", "2026"]
    assert fc["scenarios"]["base"] == pytest.approx([truth_2025, truth_2026], rel=1e-6)
    assert fc["scenarios"]["pessimistic"][0] < fc["scenarios"]["base"][0] < fc["scenarios"]["optimistic"][0]
    assert fc["backtest"]["periods_held_out"] == 12
    assert abs(fc["backtest"]["error_pct"]) < 0.01                  # was 24% from mixing steps


def test_a4_forecast_sums_entities_and_labels_offset_years():
    from app.analysis.forecasting_engine import build_metric_forecast

    dates = pd.date_range("2023-07-31", periods=12, freq="ME").strftime("%Y-%m-%d").tolist()
    df = pd.DataFrame({"date": dates * 2, "revenue": [100.0] * 12 + [300.0] * 12})
    fc = build_metric_forecast(df, "date", "revenue", horizon_years=1)
    assert fc["last_12_months_actual"] == pytest.approx(12 * 400.0)   # two branches summed, not averaged
    assert fc["periods"] == ["Jul 2024 - Jun 2025"]


def test_a4_self_analysis_includes_the_forecast(client):
    res = _self(client, it_services())
    assert res["forecasting"]["primary"]["revenue"]["periods"][0] == "2025"


# ---------------------------------------------------------------------------
# C1–C3 — chat answers period, runway and forecast questions
# ---------------------------------------------------------------------------
def _ask(client, did, message, **extra):
    return client.post("/api/v1/chat/query", json={
        "message": message, "dataset_id": did, "analysis_mode": "self_analysis", **extra,
    }).json()


def test_chat_period_runway_and_forecast(client):
    did = _upload(client, "it.csv", it_services())
    peak = _ask(client, did, "Which month had the highest revenue?")
    assert peak["intent"] == "period_extreme"
    assert peak["evidence"][0]["period"] == "2024-12-31"
    low = _ask(client, did, "Which month had the lowest net profit?")
    assert low["evidence"][0]["period"] == "2023-01-31"

    runway = _ask(client, did, "How many months of cash runway do I have?")
    assert runway["intent"] == "cash_runway" and "not burning cash" in runway["answer"]

    fc = _ask(client, did, "Forecast my revenue for next year")
    assert fc["intent"] == "forecast" and fc["classification"] == "estimated"
    base_2025 = next(e for e in fc["evidence"] if e["period"] == "2025")
    assert base_2025["value"] == pytest.approx(sum(100000 * 1.02 ** k for k in range(24, 36)), rel=1e-6)

    did2 = _upload(client, "retail.csv", distressed())
    r2 = _ask(client, did2, "How many months of cash runway do I have?", business_domain="retail")
    assert r2["intent"] == "cash_runway"
    assert next(e for e in r2["evidence"] if e["label"] == "Runway (months)")["value"] < 0.1


# ---------------------------------------------------------------------------
# A5 — the what-if scenario uses one cost model for baseline and projection
# ---------------------------------------------------------------------------
def test_a5_scenario_profit_is_consistent(client):
    did = _upload(client, "retail.csv", distressed())
    out = client.post("/api/v1/analysis/scenario", json={
        "dataset_id": did, "business_domain": "retail",
        "selling_price_change_pct": 5, "sales_velocity_change_pct": -10,
    }).json()
    base, proj, delta = out["baseline"], out["projected"], out["deltas"]

    # Revenue - expenditure == net profit on both sides (it wasn't for the baseline).
    for side in (base, proj):
        assert side["expected_revenue"] - side["total_expenditure"] == pytest.approx(side["net_profit"], abs=0.05)

    df = distressed()
    rev, cogs = df["revenue"].sum(), df["cost_of_goods_sold"].sum()
    opex, interest = df["operating_expenses"].sum(), df["interest_expense"].sum()
    truth = rev * 1.05 * 0.9 - cogs * 0.9 - opex - interest         # COGS follows volume; interest kept
    assert proj["net_profit"] == pytest.approx(truth, rel=1e-4)       # was -1,714,764 (+89.7K "gain")
    assert delta["net_profit"] == pytest.approx(truth - df["net_profit"].sum(), rel=1e-3)   # ~+163K
    # Profit improved, so break-even revenue must fall, not rise.
    assert proj["break_even_revenue"] < base["break_even_revenue"]


# ---------------------------------------------------------------------------
# A2 — leverage from total liabilities; negative equity is called out
# ---------------------------------------------------------------------------
def test_a2_debt_to_equity_falls_back_to_total_liabilities(client):
    res = _self(client, it_services())
    de = next(r for r in res["ratios"] if r["metric_id"] == "debt_to_equity")
    assert de["value"] == pytest.approx(500_000 / 930_000)
    assert "total liabilities" in de["notes"][0]
    assert "leverage" in res["financial_health"]["dimensions"]
    kpis = {k["metric_id"]: k["value"] for k in res["domain_analysis"]["industry_kpis"]}
    assert kpis["debt_to_equity"] == pytest.approx(500_000 / 930_000)


def test_a2_negative_equity_explains_instead_of_a_ratio(client):
    res = _self(client, distressed(), business_domain="retail")
    de = next(r for r in res["ratios"] if r["metric_id"] == "debt_to_equity")
    assert de["value"] is None and "insolvent" in de["notes"][0]


# ---------------------------------------------------------------------------
# S1–S3 — honest, de-duplicated solution plans built on the data you have
# ---------------------------------------------------------------------------
def _plans(client):
    res = _self(client, distressed(), business_domain="retail")
    return client.post("/api/v1/analysis/solutions", json={"analysis": res}).json()


def test_s1_plans_say_when_they_are_not_enough(client):
    plans = _plans(client)
    profit = next(i for i in plans["issues"] if i["category"] == "profitability" and not i["duplicate_of"])
    assert profit["outlook"]["still_loss_making"] is True
    assert profit["combined"]["projected"]["net_profit"] < 0
    assert "won't fix the problem on their own" in profit["recommendation"]["why"]


def test_s2_one_plan_per_problem(client):
    plans = _plans(client)
    leaders = [i for i in plans["issues"] if not i["duplicate_of"]]
    groups = [(i["source"], i["kpi"]["id"], tuple(sorted(o["id"] for o in i["options"]))) for i in leaders]
    assert len(groups) == len(set(groups))            # no two plans on one tab offer the same fix
    for source in ("weakness", "risk"):
        margin_plans = [i for i in leaders if i["kpi"]["id"] == "net_margin" and i["source"] == source]
        assert len(margin_plans) <= 1                 # was 5 copies of the same three options


def test_s2_every_tab_with_issues_shows_at_least_one(client):
    """Weaknesses must not all be hidden as duplicates of risks (empty tab bug)."""
    plans = _plans(client)
    by_id = {i["id"]: i for i in plans["issues"]}
    for source in ("weakness", "risk"):
        mine = [i for i in plans["issues"] if i["source"] == source]
        if mine:
            assert any(not i["duplicate_of"] for i in mine)
        for i in mine:
            if i["duplicate_of"]:
                assert by_id[i["duplicate_of"]]["source"] == source


def test_s3_no_receivables_options_without_receivables_data(client):
    plans = _plans(client)
    for issue in plans["issues"]:
        assert "collect" not in {o["id"] for o in issue["options"]}


# ---------------------------------------------------------------------------
# A6–A8 and advice wording
# ---------------------------------------------------------------------------
def test_a6_no_percent_change_from_a_loss(client):
    res = _self(client, distressed(), business_domain="retail")
    assert not any("-288" in w for w in res["weaknesses"])
    assert any(w.startswith("Net loss widened from 30.0K to 116.5K") for w in res["weaknesses"])


def test_a7_partial_scores_are_capped_and_negative_equity_scores_zero():
    from app.analysis.health_scorer import cap_partial_grade
    from app.analysis.types import HealthScore

    capped = cap_partial_grade(HealthScore(overall_score=96.7, grade="A", dimensions={"profitability": 95, "growth": 100}))
    assert capped.grade == "B" and "Partial score: only 2 of 5" in capped.notes[-1]
    full = cap_partial_grade(HealthScore(overall_score=96.7, grade="A", dimensions=dict.fromkeys("abc", 95.0)))
    assert full.grade == "A"


def test_a7_negative_equity_counts_as_worst_leverage():
    from app.analysis.health_scorer import HealthInputs, score_health
    from app.analysis.ratio_engine import compute_ratios
    from app.analysis.types import MetricId

    vm = {MetricId.REVENUE: 100.0, MetricId.NET_PROFIT: -20.0, MetricId.LIABILITIES: 500.0, MetricId.EQUITY: -50.0}
    health = score_health(HealthInputs(value_map=vm, ratios=compute_ratios(vm), trends={}))
    assert health.dimensions["leverage"] == 0.0     # was "not scored"


def test_a8_clean_column_names_raise_no_ambiguity_warning(client):
    res = _self(client, it_services())
    assert not any("Ambiguous column mapping" in w for w in res["warnings"])
    assert res["domain_analysis"]["mapping"]["field_to_column"]["cogs"] == "cost_of_revenue"


def test_healthy_company_gets_no_generic_or_real_estate_advice(client):
    res = _self(client, it_services())
    texts = " ".join(r["text"] for r in res["recommendations"])
    assert "margin leaks" not in texts          # 16% net margin is healthy
    assert "land cost" not in texts and "INVEST WITH CAUTION" not in texts
    assert len(res["strengths"]) == len({s for s in res["strengths"]})
    assert not ({"Positive revenue growth (+57.7%)", "Revenue trending up (+57.7%)"} <= set(res["strengths"]))
