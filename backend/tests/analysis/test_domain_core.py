"""Unit tests for domain registry, domain detector, column mapper, and financial calculator."""

from __future__ import annotations

import pandas as pd
import pytest

from app.analysis.column_mapper import map_columns_for_domain
from app.analysis.domain_detector import detect_business_domain
from app.analysis.domain_registry import BusinessDomain, get_domain, list_domains, normalize_domain_id
from app.analysis.financial_calculator import (
    calc_break_even_revenue,
    calc_break_even_units,
    calc_irr,
    calc_npv,
    calc_roi,
    safe_div,
    validate_dataset_records,
)


def test_domain_registry_has_all_eight_domains() -> None:
    domains = list_domains()
    ids = {d["domain_id"] for d in domains}
    assert ids == {
        "real_estate",
        "retail",
        "manufacturing",
        "it_services",
        "healthcare",
        "hospitality",
        "trading",
        "general_business",
    }
    re_dom = get_domain(BusinessDomain.REAL_ESTATE)
    sub_ids = {s.id for s in re_dom.subcategories}
    assert {
        "residential_builder",
        "commercial_builder",
        "real_estate_developer",
        "construction_contractor",
        "property_investment_company",
    }.issubset(sub_ids)
    assert normalize_domain_id("Real Estate / Builder / Construction") == BusinessDomain.REAL_ESTATE


def test_domain_detector_identifies_real_estate_and_retail() -> None:
    re_det = detect_business_domain(
        ["Project_Name", "Total_Sales", "Land_Cost", "Building_Cost", "Units_Sold", "Total_Units"]
    )
    assert re_det.suggested_domain == BusinessDomain.REAL_ESTATE
    assert re_det.confidence >= 0.7

    ret_det = detect_business_domain(
        ["store_name", "sku", "revenue", "cogs", "inventory", "stock_age_days", "transactions"]
    )
    assert ret_det.suggested_domain == BusinessDomain.RETAIL


def test_intelligent_column_mapping_and_overrides() -> None:
    df = pd.DataFrame(
        {
            "Project_Name": ["Skyline Towers", "Green Valley"],
            "Total_Sales": [1200000.0, 800000.0],
            "Land_Cost": [300000.0, 200000.0],
            "Building_Cost": [500000.0, 450000.0],
            "Labour_Expense": [100000.0, 90000.0],
            "Units_Sold": [20, 10],
            "Total_Units": [25, 20],
            "Amount_Received": [900000.0, 500000.0],
        }
    )
    mapped = map_columns_for_domain(BusinessDomain.REAL_ESTATE, df=df)
    assert mapped.field_to_column["project_name"] == "Project_Name"
    assert mapped.field_to_column["revenue"] == "Total_Sales"
    assert mapped.field_to_column["land_cost"] == "Land_Cost"
    assert mapped.field_to_column["construction_cost"] == "Building_Cost"
    assert mapped.field_to_column["labour_cost"] == "Labour_Expense"
    assert mapped.field_to_column["units_sold"] == "Units_Sold"
    assert mapped.field_to_column["total_units"] == "Total_Units"
    assert mapped.field_to_column["collected_cash"] == "Amount_Received"

    # Explicit user override
    overridden = map_columns_for_domain(
        BusinessDomain.REAL_ESTATE,
        df=df,
        overrides={"Total_Sales": "booking_revenue"},
    )
    assert overridden.field_to_column["booking_revenue"] == "Total_Sales"


def test_financial_calculator_formulas_and_edge_cases() -> None:
    assert safe_div(100.0, 0.0) is None
    assert safe_div(None, 10.0) is None
    assert pytest.approx(calc_roi(250.0, 1000.0), rel=1e-4) == 25.0
    assert calc_roi(250.0, 0.0) is None

    assert pytest.approx(calc_break_even_units(100_000.0, 5000.0, 3000.0), rel=1e-4) == 50.0
    assert calc_break_even_units(100_000.0, 3000.0, 5000.0) is None  # negative contribution
    assert pytest.approx(calc_break_even_revenue(100_000.0, 0.4), rel=1e-4) == 250_000.0

    # NPV & IRR on standard cash flows: [-1000, 400, 400, 400, 400] at 10%
    npv_val = calc_npv(10.0, [-1000.0, 400.0, 400.0, 400.0, 400.0])
    assert npv_val is not None and pytest.approx(npv_val, abs=0.5) == 267.95
    irr_val = calc_irr([-1000.0, 400.0, 400.0, 400.0, 400.0])
    assert irr_val is not None and pytest.approx(irr_val, abs=0.2) == 21.86

    # All-positive flows have no IRR
    assert calc_irr([100.0, 200.0, 300.0]) is None

    # Validation detects inconsistencies
    bad_df = pd.DataFrame(
        {
            "units_sold": [30, 10],
            "total_units": [20, 15],
            "revenue": [100.0, -50.0],
        }
    )
    warns = validate_dataset_records(
        bad_df,
        {"units_sold": "units_sold", "total_units": "total_units", "revenue": "revenue"},
    )
    assert any("units_sold" in w for w in warns)
    assert any("negative value" in w for w in warns)
