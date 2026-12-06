"""Solution planner: classification, simulation, recommendation, API."""

from __future__ import annotations

from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient

from app.analysis.solution_planner import (
    Levers,
    build_baseline,
    build_solution_plans,
    classify,
    simulate,
    weakness_severity,
)


def _m(mid: str, value: float) -> Dict[str, Any]:
    return {"metric_id": mid, "value": value}


def _analysis() -> Dict[str, Any]:
    # 24 months of data -> flows are annualised by 12/24.
    return {
        "mode": "self_analysis",
        "primary_entity": {"entity_id": "ds-1", "period_start": "2023-01-01T00:00:00", "period_end": "2024-12-01T00:00:00", "metrics": []},
        "metrics": [
            _m("revenue", 2000.0), _m("net_profit", 60.0), _m("cogs", 1200.0), _m("operating_expenses", 600.0),
            _m("interest_expense", 40.0), _m("cash_flow_operations", -50.0), _m("free_cash_flow", -80.0), _m("capex", 30.0),
            _m("current_assets", 300.0), _m("current_liabilities", 500.0), _m("debt", 900.0), _m("equity", 600.0),
        ],
        "ratios": [],
        "weaknesses": ["Thin net margin (3.0%)", "Thin net margin at 3.0%", "Overall financial health weak (grade F)"],
        "risks": [
            {"severity": "medium", "title": "Thin net profit margin", "description": "Margin of 3.00% leaves little cushion.", "supporting_metrics": []},
            {"severity": "high", "title": "Short-term liquidity shortfall", "description": "Current ratio is 0.60x.", "supporting_metrics": []},
            {"severity": "high", "title": "Elevated financial leverage", "description": "Debt-to-equity ratio is 1.50x.", "supporting_metrics": []},
        ],
    }


def test_classify_and_severity() -> None:
    assert classify("Short-term liquidity shortfall") == "liquidity"
    assert classify("Negative operating cash flow") == "cash_burn"
    assert classify("High uncollected customer receivables") == "receivables"
    assert classify("Revenue trending down (-12.0%)") == "revenue_decline"
    assert classify("Elevated financial leverage") == "leverage"
    assert classify("Loss-making project(s): Alpha") == "loss_units"
    assert weakness_severity("Operating at a net loss (-0.3% margin)", "profitability") == "high"
    assert weakness_severity("Thin net margin (4.5%)", "profitability") == "medium"
    assert weakness_severity("Overall financial health weak (grade F)", "health") == "high"


def test_baseline_is_annualised() -> None:
    b = build_baseline(_analysis())
    assert b.months == 24
    assert b.basis == "per year"
    assert b.revenue == pytest.approx(1000.0)
    assert b.net_profit == pytest.approx(30.0)
    assert b.net_margin == pytest.approx(3.0)
    assert b.current_ratio == pytest.approx(0.6)


def test_simulation_moves_the_right_numbers() -> None:
    b = build_baseline(_analysis())
    price = simulate(b, Levers(price=0.04))
    assert price["revenue"] == pytest.approx(1040.0)
    assert price["profit_delta"] == pytest.approx(40.0)  # pure price rise drops straight to profit
    overheads = simulate(b, Levers(fixed_cost=-0.10))
    assert overheads["profit_delta"] == pytest.approx(30.0)  # 10% of 300 overheads
    liquidity = simulate(b, Levers(cl_reduce=0.25))
    assert liquidity["current_ratio"] == pytest.approx(150 / 187.5)
    leverage = simulate(b, Levers(debt_cut=0.30, equity_funded=True))
    assert leverage["debt_to_equity"] == pytest.approx(630 / 870)


def test_plans_cover_every_issue_sorted_with_recommendation() -> None:
    plans = build_solution_plans(_analysis())
    issues = plans["issues"]
    assert len(issues) == 6
    severities = [i["severity"] for i in issues]
    assert severities == sorted(severities, key=lambda s: {"high": 0, "medium": 1, "low": 2}[s])

    dup = next(i for i in issues if i["id"] == "weakness-1")
    assert dup["duplicate_of"] == "weakness-0"

    for issue in issues:
        # Three options, minus any that need data the analysis doesn't have
        # (no receivables here, so "collect receivables" is dropped).
        assert 2 <= len(issue["options"]) <= 3
        assert "collect" not in {o["id"] for o in issue["options"]}
        assert issue["recommended"] in {o["id"] for o in issue["options"]}
        assert issue["recommendation"]["why"]
        assert issue["explanation"]["what"]
        for o in issue["options"]:
            assert len(o["timeline"]) == 13
            assert 0 <= o["scores"]["overall"] <= 100

    liquidity = next(i for i in issues if i["category"] == "liquidity")
    assert liquidity["kpi"]["id"] == "current_ratio"
    assert all(o["kpi_after"] > liquidity["kpi"]["current"] for o in liquidity["options"])
    assert liquidity["combined"]["kpi_after"] >= max(o["kpi_after"] for o in liquidity["options"] if o["id"] in liquidity["combined"]["option_ids"])

    margin = next(i for i in issues if i["id"] == "weakness-0")
    assert margin["kpi"]["current"] == pytest.approx(3.0)
    assert all(o["kpi_after"] > 3.0 for o in margin["options"])


def test_solutions_endpoint() -> None:
    from app.main import app

    resp = TestClient(app).post("/api/v1/analysis/solutions", json={"analysis": _analysis()})
    assert resp.status_code == 200
    body = resp.json()
    assert body["basis"] == "per year"
    assert len(body["issues"]) == 6
    assert body["disclaimer"]
