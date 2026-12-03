"""Tests for the deep Real Estate / Builder / Construction domain module."""

from __future__ import annotations

import pandas as pd
import pytest

from app.analysis.domain_registry import BusinessDomain
from app.analysis.domains.real_estate import RealEstateAnalyzer
from app.analysis.investment_analyzer import DECISION_NOT_RECOMMENDED
from app.analysis.scenario_engine import ScenarioParameters, run_scenario


@pytest.fixture
def builder_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Project_Name": ["Horizon Heights", "Oakwood Villas", "Metro Plaza"],
            "Total_Sales": [10_000_000.0, 6_000_000.0, 4_000_000.0],
            "Booking_Revenue": [12_000_000.0, 6_500_000.0, 4_200_000.0],
            "Realized_Revenue": [10_000_000.0, 6_000_000.0, 4_000_000.0],
            "Amount_Received": [8_500_000.0, 5_000_000.0, 2_000_000.0],
            "Land_Cost": [2_500_000.0, 1_500_000.0, 1_800_000.0],
            "Construction_Cost": [4_000_000.0, 2_700_000.0, 2_500_000.0],
            "Architect_Fees": [200_000.0, 150_000.0, 120_000.0],
            "Approval_Legal_Cost": [150_000.0, 100_000.0, 100_000.0],
            "Marketing_Brokerage": [300_000.0, 200_000.0, 180_000.0],
            "Admin_Expenses": [150_000.0, 100_000.0, 100_000.0],
            "Interest_Expense": [200_000.0, 150_000.0, 200_000.0],
            "Estimated_Cost": [7_200_000.0, 4_800_000.0, 4_200_000.0],
            "Actual_Expenditure": [7_500_000.0, 4_900_000.0, 5_000_000.0],
            "Total_Units": [50, 30, 20],
            "Units_Sold": [45, 25, 10],
            "Total_SqFt": [50_000.0, 30_000.0, 20_000.0],
            "Cash": [1_500_000.0, 800_000.0, 200_000.0],
            "Debt": [1_000_000.0, 800_000.0, 1_200_000.0],
            "Equity": [3_000_000.0, 2_000_000.0, 1_000_000.0],
        }
    )


def test_real_estate_calculations_and_project_ranking(builder_df: pd.DataFrame) -> None:
    res = RealEstateAnalyzer().analyze(df=builder_df, subcategory="residential_builder")

    # Revenue checks: 10M + 6M + 4M = 20M
    assert pytest.approx(res.revenue_analysis["total_project_revenue"]) == 20_000_000.0
    assert pytest.approx(res.revenue_analysis["booking_revenue"]) == 22_700_000.0
    assert pytest.approx(res.revenue_analysis["realized_revenue"]) == 20_000_000.0
    # Pending customer payments = 22.7M - 15.5M = 7.2M
    assert pytest.approx(res.revenue_analysis["pending_customer_payments"]) == 7_200_000.0
    # Units sold = 80 -> Rev/unit = 250,000; Total sqft = 100,000 -> Rev/sqft = 200
    assert pytest.approx(res.revenue_analysis["revenue_per_unit"]) == 250_000.0
    assert pytest.approx(res.revenue_analysis["revenue_per_sqft"]) == 200.0

    # Cost checks: Land (5.8M) + Construction (9.2M) = Direct 15.0M; Actual Exp = 17.4M
    assert pytest.approx(res.cost_analysis["direct_costs"]) == 15_000_000.0
    assert pytest.approx(res.cost_analysis["actual_expenditure"]) == 17_400_000.0
    assert res.cost_analysis["largest_cost_driver"]["cost_id"] == "construction_cost"

    # Profitability: GP = 20M - 15M = 5M (25%), NP = 20M - 17.4M = 2.6M (13%)
    assert res.profitability is not None
    assert pytest.approx(res.profitability.gross_profit) == 5_000_000.0
    assert pytest.approx(res.profitability.gross_margin_pct) == 25.0
    assert pytest.approx(res.profitability.net_profit) == 2_600_000.0
    assert pytest.approx(res.profitability.net_margin_pct) == 13.0
    assert res.profitability.most_profitable_entity == "Horizon Heights"
    assert res.profitability.least_profitable_entity == "Metro Plaza"
    assert "Metro Plaza" in res.profitability.loss_making_entities
    assert "Metro Plaza" in res.profitability.high_overrun_entities

    # Project performance: completion_pct MUST stay None when not in dataset
    for proj in res.project_performance:
        assert proj["completion_pct"] is None
        assert proj["construction_progress_available"] is False

    # Cash flow distinction
    recog = res.cash_flow_analysis["revenue_recognition_distinction"]
    assert pytest.approx(recog["booked_revenue"]) == 22_700_000.0
    assert pytest.approx(recog["collected_cash"]) == 15_500_000.0
    assert pytest.approx(recog["recognized_revenue"]) == 20_000_000.0

    # 10-section report & scenarios
    assert res.analyst_report is not None
    assert len(res.analyst_report.sections) == 10
    assert len(res.scenarios) >= 4
    assert all(s.status == "scenario" for s in res.scenarios)


def test_real_estate_investment_decision_and_npv_irr(builder_df: pd.DataFrame) -> None:
    res = RealEstateAnalyzer().analyze(
        df=builder_df,
        investment_params={
            "proposed_land_cost": 2_000_000.0,
            "proposed_construction_cost": 4_000_000.0,
            "expected_selling_revenue": 9_000_000.0,
            "discount_rate_pct": 12.0,
            "cash_flow_schedule": [-6_000_000.0, 2_500_000.0, 3_500_000.0, 3_000_000.0],
        },
    )
    inv = res.investment_evaluation
    assert inv is not None
    assert inv.decision in {
        "RECOMMEND INVESTMENT",
        "INVEST WITH CAUTION",
        "POSTPONE INVESTMENT",
        "NOT RECOMMENDED",
    }
    assert inv.npv is not None and inv.npv > 0
    assert inv.irr_pct is not None and inv.irr_pct > 12.0
    assert pytest.approx(inv.required_investment) == 6_000_000.0


def test_real_estate_loss_making_rejects_investment() -> None:
    loss_df = pd.DataFrame(
        {
            "Project_Name": ["Struggling Site"],
            "Total_Sales": [2_000_000.0],
            "Land_Cost": [1_500_000.0],
            "Construction_Cost": [1_800_000.0],
            "Actual_Expenditure": [3_500_000.0],
            "Estimated_Cost": [2_500_000.0],
            "Operating_Cash_Flow": [-800_000.0],
            "Cash": [50_000.0],
            "Debt": [2_500_000.0],
            "Equity": [500_000.0],
        }
    )
    res = RealEstateAnalyzer().analyze(
        df=loss_df,
        investment_params={
            "proposed_investment": 3_000_000.0,
            "expected_selling_revenue": 2_500_000.0,
            "cash_flow_schedule": [-3_000_000.0, 800_000.0, 800_000.0],
        },
    )
    assert res.investment_evaluation is not None
    assert res.investment_evaluation.decision == DECISION_NOT_RECOMMENDED


def test_real_estate_scenario_math(builder_df: pd.DataFrame) -> None:
    res = RealEstateAnalyzer().analyze(df=builder_df)
    derived = {
        "net_profit": res.profitability.net_profit,
        "total_expenses": res.profitability.total_expenses,
        "investment_base": res.extraction.values.get("equity"),
    }
    outcome = run_scenario(
        BusinessDomain.REAL_ESTATE,
        values=res.extraction.values,
        derived=derived,
        params=ScenarioParameters(name="Cost +10%", construction_cost_change_pct=10.0),
    )
    # Construction cost = 9.2M -> +10% = +920,000 expenditure, -920,000 net profit
    assert pytest.approx(outcome.deltas["total_expenditure"]) == 920_000.0
    assert pytest.approx(outcome.deltas["net_profit"]) == -920_000.0
