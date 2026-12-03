"""Tests for the remaining 7 industry domain modules (retail, manufacturing, IT, healthcare, hospitality, trading, general)."""

from __future__ import annotations

import pandas as pd
import pytest

from app.analysis.domain_registry import BusinessDomain
from app.analysis.domains.factory import get_domain_analyzer


def _kpi_map(res) -> dict:
    return {k.metric_id: k for k in res.industry_kpis}


def test_retail_domain_kpis() -> None:
    df = pd.DataFrame(
        {
            "store_name": ["Downtown", "Mall"],
            "revenue": [500_000.0, 300_000.0],
            "cogs": [300_000.0, 180_000.0],
            "operating_expenses": [80_000.0, 60_000.0],
            "inventory": [60_000.0, 40_000.0],
            "transactions": [10_000, 6_000],
            "marketing_spend": [20_000.0, 10_000.0],
            "new_customers": [1_000, 500],
        }
    )
    res = get_domain_analyzer(BusinessDomain.RETAIL).analyze(df=df)
    kpis = _kpi_map(res)
    assert pytest.approx(kpis["inventory_turnover"].value) == 4.8  # 480k / 100k
    assert pytest.approx(kpis["average_transaction_value"].value) == 50.0  # 800k / 16k
    assert pytest.approx(kpis["customer_acquisition_cost"].value) == 20.0  # 30k / 1500
    assert len(res.project_performance) == 2


def test_manufacturing_domain_kpis() -> None:
    df = pd.DataFrame(
        {
            "plant_name": ["Plant A"],
            "revenue": [1_000_000.0],
            "raw_material_cost": [400_000.0],
            "labour_cost": [150_000.0],
            "manufacturing_overhead": [50_000.0],
            "units_produced": [10_000],
            "installed_capacity": [12_500],
            "scrap_cost": [30_000.0],
            "inventory": [120_000.0],
        }
    )
    res = get_domain_analyzer(BusinessDomain.MANUFACTURING).analyze(df=df)
    kpis = _kpi_map(res)
    assert pytest.approx(kpis["production_cost"].value) == 600_000.0
    assert pytest.approx(kpis["cost_per_unit"].value) == 60.0
    assert pytest.approx(kpis["capacity_utilization_pct"].value) == 80.0
    assert pytest.approx(kpis["scrap_rate_pct"].value) == 5.0
    assert pytest.approx(kpis["contribution_margin_pct"].value) == 45.0


def test_it_services_domain_kpis() -> None:
    df = pd.DataFrame(
        {
            "client": ["Acme", "Beta"],
            "revenue": [700_000.0, 300_000.0],
            "mrr": [50_000.0, 20_000.0],
            "cogs": [200_000.0, 100_000.0],
            "operating_expenses": [250_000.0, 100_000.0],
            "active_customers": [100, 100],
            "churned_customers": [5, 5],
            "billable_hours": [1_600, 1_400],
            "available_hours": [2_000, 2_000],
        }
    )
    res = get_domain_analyzer(BusinessDomain.IT_SERVICES).analyze(df=df)
    kpis = _kpi_map(res)
    assert pytest.approx(kpis["mrr"].value) == 70_000.0
    assert pytest.approx(kpis["arr"].value) == 840_000.0
    assert pytest.approx(kpis["churn_rate_pct"].value) == 5.0
    assert pytest.approx(kpis["retention_rate_pct"].value) == 95.0
    assert pytest.approx(kpis["employee_utilization_pct"].value) == 75.0
    assert pytest.approx(kpis["top_customer_concentration_pct"].value) == 70.0


def test_healthcare_domain_kpis() -> None:
    df = pd.DataFrame(
        {
            "department": ["Cardiology", "Orthopedics"],
            "revenue": [600_000.0, 400_000.0],
            "patients": [1_200, 800],
            "staff_cost": [250_000.0, 150_000.0],
            "treatment_cost": [150_000.0, 100_000.0],
            "beds_occupied": [80, 40],
            "total_beds": [100, 50],
        }
    )
    res = get_domain_analyzer(BusinessDomain.HEALTHCARE).analyze(df=df)
    kpis = _kpi_map(res)
    assert pytest.approx(kpis["revenue_per_patient"].value) == 500.0
    assert pytest.approx(kpis["staff_cost_pct"].value) == 40.0
    assert pytest.approx(kpis["bed_occupancy_pct"].value) == 80.0


def test_hospitality_domain_kpis() -> None:
    df = pd.DataFrame(
        {
            "department": ["Rooms"],
            "revenue": [360_000.0],
            "room_revenue": [300_000.0],
            "rooms_sold": [1_500],
            "available_rooms": [2_000],
            "guests": [2_400],
            "cogs": [80_000.0],
            "operating_expenses": [120_000.0],
        }
    )
    res = get_domain_analyzer(BusinessDomain.HOSPITALITY).analyze(df=df)
    kpis = _kpi_map(res)
    assert pytest.approx(kpis["occupancy_rate_pct"].value) == 75.0
    assert pytest.approx(kpis["adr"].value) == 200.0
    assert pytest.approx(kpis["revpar"].value) == 150.0
    assert pytest.approx(kpis["revenue_per_guest"].value) == 150.0


def test_trading_domain_kpis() -> None:
    df = pd.DataFrame(
        {
            "supplier_name": ["Global Co"],
            "revenue": [1_000_000.0],
            "purchase_cost": [800_000.0],
            "sales_realization": [900_000.0],
            "inventory": [160_000.0],
            "receivables": [100_000.0],
            "payables": [80_000.0],
            "current_assets": [400_000.0],
            "current_liabilities": [200_000.0],
        }
    )
    res = get_domain_analyzer(BusinessDomain.TRADING).analyze(df=df)
    kpis = _kpi_map(res)
    assert pytest.approx(kpis["gross_trading_margin_pct"].value) == 20.0
    assert pytest.approx(kpis["sales_realization_pct"].value) == 90.0
    assert pytest.approx(kpis["inventory_turnover"].value) == 5.0
    assert pytest.approx(kpis["debtor_days"].value) == 36.5
    assert pytest.approx(kpis["creditor_days"].value) == 36.5
    assert pytest.approx(kpis["working_capital"].value) == 200_000.0


def test_missing_fields_are_never_fabricated() -> None:
    minimal_df = pd.DataFrame({"revenue": [500_000.0]})
    res = get_domain_analyzer(BusinessDomain.HOSPITALITY).analyze(df=minimal_df)
    kpis = _kpi_map(res)
    assert kpis["occupancy_rate_pct"].value is None
    assert kpis["occupancy_rate_pct"].status.value == "unavailable"
    assert kpis["adr"].value is None
    assert kpis["revpar"].value is None
