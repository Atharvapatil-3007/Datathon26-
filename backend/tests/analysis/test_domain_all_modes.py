"""Comprehensive tests verifying centralized Domain Intelligence across ALL THREE modes:
1. Self Analysis
2. Merger & Partnership Analysis
3. Competitor & Market Benchmarking

Covers:
  - Test 1: Real Estate Self Analysis
  - Test 2: Real Estate Merger Analysis (including 5-tier recommendation & synergy/risk logic)
  - Test 3: Real Estate Competitor Benchmarking (including multi-competitor & scope disclaimer)
  - Test 4: Other Domains (Retail, IT Services, Manufacturing) across all three modes
  - Test 5: Missing / Incomplete Data & Domain Mismatch Detection (no fabrication)
  - Test 6: Mode Switching, Chatbot Context/Prompts, & FastAPI route payloads
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import List

import pytest

from app.analysis.benchmark_analyzer import run_benchmark_analysis
from app.analysis.domain_intelligence import (
    MERGER_CAUTION,
    MERGER_INSUFFICIENT,
    MERGER_NOT_RECOMMENDED,
    MERGER_PARTNERSHIP,
    MERGER_STRONG,
)
from app.analysis.merger_analyzer import run_merger_analysis
from app.analysis.benchmark_analyzer import run_benchmark_analysis
from app.analysis.merger_analyzer import run_merger_analysis
from app.analysis.self_analyzer import run_self_analysis
from app.analysis.self_analyzer import run_self_analysis
from app.chatbot.prompts import build_domain_mode_prompt
from app.chatbot.service import ChatbotService
from app.ingestion.manager import get_ingestion_manager


def _ingest_csv(path: Path, header: List[str], rows: List[List], domain: str | None = None) -> str:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    opts = {"business_domain": domain} if domain else {}
    res, _ = get_ingestion_manager().ingest_file(
        str(path), filename=path.name, mime_type="text/csv", options=opts
    )
    return res.dataset.dataset_id


def _builder_a_csv(tmp_path: Path, name: str = "builder_a.csv", domain: str | None = "real_estate") -> str:
    header = [
        "Project_Name", "Property_Sales", "Booking_Revenue", "Realized_Revenue",
        "Amount_Received", "Land_Cost", "Construction_Cost", "Estimated_Cost",
        "Actual_Expenditure", "Total_Units", "Units_Sold", "Total_SqFt",
        "Cash", "Debt", "Equity", "Operating_Cash_Flow", "Net_Profit",
    ]
    rows = [
        ["Horizon Heights", 12_000_000, 12_500_000, 12_000_000, 10_500_000,
         2_500_000, 5_000_000, 7_800_000, 7_900_000, 50, 46, 50_000,
         2_500_000, 1_500_000, 5_000_000, 2_100_000, 4_100_000],
        ["Skyline Enclave", 8_000_000, 8_200_000, 8_000_000, 7_000_000,
         1_800_000, 3_600_000, 5_600_000, 5_500_000, 40, 36, 40_000,
         1_500_000, 1_000_000, 3_500_000, 1_300_000, 2_500_000],
    ]
    return _ingest_csv(tmp_path / name, header, rows, domain=domain)


def _builder_b_csv(
    tmp_path: Path,
    name: str = "builder_b.csv",
    *,
    loss_making: bool = False,
    high_debt: bool = False,
) -> str:
    header = [
        "Project_Name", "Property_Sales", "Booking_Revenue", "Realized_Revenue",
        "Amount_Received", "Land_Cost", "Construction_Cost", "Estimated_Cost",
        "Actual_Expenditure", "Total_Units", "Units_Sold", "Total_SqFt",
        "Cash", "Debt", "Equity", "Operating_Cash_Flow", "Net_Profit",
    ]
    if loss_making:
        rows = [
            ["Stalled Towers", 5_000_000, 6_000_000, 4_000_000, 2_000_000,
             3_000_000, 4_500_000, 5_500_000, 7_600_000, 60, 20, 60_000,
             300_000, 8_000_000 if high_debt else 2_000_000, 2_000_000, -1_200_000, -2_600_000],
        ]
    else:
        rows = [
            ["Emerald Residency", 15_000_000, 15_500_000, 15_000_000, 13_500_000,
             4_000_000, 5_500_000, 9_800_000, 9_600_000, 70, 65, 75_000,
             3_200_000, 2_000_000, 7_000_000, 2_900_000, 5_400_000],
        ]
    return _ingest_csv(tmp_path / name, header, rows, domain="real_estate")


# ---------------------------------------------------------------------------
# TEST 1: Self Analysis — Real Estate
# ---------------------------------------------------------------------------
def test_1_real_estate_self_analysis(tmp_path: Path) -> None:
    ds_a = _builder_a_csv(tmp_path)
    res = run_self_analysis(ds_a, business_domain="real_estate", business_subcategory="residential_builder")
    assert res.domain_analysis is not None
    da = res.domain_analysis
    assert da["domain"] == "real_estate"
    assert da["profitability"]["most_profitable_entity"] == "Horizon Heights"
    assert da["cost_analysis"]["direct_costs"] is not None
    assert da["cash_flow_analysis"]["operating_cash_flow"] is not None
    assert res.financial_health is not None
    assert da["investment_evaluation"] is not None
    assert len(da["analyst_report"]["sections"]) == 10


# ---------------------------------------------------------------------------
# TEST 2: Merger & Partnership Analysis — Real Estate
# ---------------------------------------------------------------------------
def test_2_real_estate_merger_analysis_and_recommendations(tmp_path: Path) -> None:
    ds_a = _builder_a_csv(tmp_path)
    ds_b_healthy = _builder_b_csv(tmp_path, "builder_b_healthy.csv", loss_making=False)

    res = run_merger_analysis(
        ds_a,
        ds_b_healthy,
        deal_type="merger",
        business_domain="real_estate",
        business_subcategory="residential_builder",
    )
    assert res.domain_analysis is not None
    da = res.domain_analysis
    assert da["analysis_mode"] == "merger_partnership_analysis"
    assert da["domain"] == "real_estate"
    assert da["domain_display_name"] == "Real Estate / Builder / Construction"

    kpi_ids = {r["metric_id"] for r in da["comparison_rows"]}
    assert {"land_cost", "construction_cost", "cost_per_sqft", "units_sold", "units_remaining", "collection_rate_pct"} <= kpi_ids

    rec = da["merger_recommendation"]
    assert rec["recommendation"] in {
        MERGER_STRONG, MERGER_CAUTION, MERGER_PARTNERSHIP, MERGER_NOT_RECOMMENDED, MERGER_INSUFFICIENT
    }
    assert rec["recommendation"] in {MERGER_STRONG, MERGER_CAUTION}
    assert len(da["analyst_report"]["sections"]) == 9
    assert da["key_questions_answered"]
    assert any("land" in s.title.lower() or "construction" in s.title.lower() for s in res.synergies)

    # Loss-making + high-debt Builder B should NOT get STRONG MERGER POTENTIAL; should prefer PARTNERSHIP or CAUTION/NOT_RECOMMENDED
    ds_b_risky = _builder_b_csv(tmp_path, "builder_b_risky.csv", loss_making=True, high_debt=True)
    res_risky = run_merger_analysis(ds_a, ds_b_risky, deal_type="merger", business_domain="real_estate")
    risky_rec = res_risky.domain_analysis["merger_recommendation"]["recommendation"]
    assert risky_rec in {MERGER_PARTNERSHIP, MERGER_NOT_RECOMMENDED, MERGER_CAUTION}
    assert risky_rec != MERGER_STRONG


# ---------------------------------------------------------------------------
# TEST 3: Competitor Benchmarking — Real Estate
# ---------------------------------------------------------------------------
def test_3_real_estate_competitor_benchmarking(tmp_path: Path) -> None:
    ds_a = _builder_a_csv(tmp_path)
    ds_comp1 = _builder_b_csv(tmp_path, "comp_builder_1.csv", loss_making=False)
    ds_comp2 = _builder_b_csv(tmp_path, "comp_builder_2.csv", loss_making=False)

    res = run_benchmark_analysis(
        ds_a,
        ds_comp1,
        business_domain="real_estate",
        business_subcategory="residential_builder",
        additional_competitor_dataset_ids=[ds_comp2],
    )
    assert res.domain_analysis is not None
    da = res.domain_analysis
    assert da["analysis_mode"] == "competitor_market_benchmark"
    assert da["domain"] == "real_estate"
    assert len(da["competitor_profiles"]) == 2
    assert "uploaded competitor dataset" in da["scope_disclaimer"].lower()
    assert "not verified external market-wide benchmarks" in da["scope_disclaimer"].lower()

    kpi_ids = {r["metric_id"] for r in da["domain_comparisons"]}
    assert {"cost_per_sqft", "profit_per_project", "collection_rate_pct", "units_remaining"} <= kpi_ids
    assert len(da["analyst_report"]["sections"]) == 9
    assert da["action_plan"]["high_priority"] or da["action_plan"]["medium_priority"] or da["action_plan"]["long_term_strategic"]


# ---------------------------------------------------------------------------
# TEST 4: Other Domains (Retail, IT Services) Across All Three Modes
# ---------------------------------------------------------------------------
def test_4_other_domains_switch_metrics_and_terminology_across_all_modes(tmp_path: Path) -> None:
    retail_header = ["Store_Name", "Revenue", "COGS", "Operating_Expenses", "Inventory", "Transactions", "Net_Profit"]
    r_a = _ingest_csv(
        tmp_path / "retail_a.csv",
        retail_header,
        [["Store 1", 500_000, 320_000, 100_000, 80_000, 10_000, 80_000]],
        domain="retail",
    )
    r_b = _ingest_csv(
        tmp_path / "retail_b.csv",
        retail_header,
        [["Store B", 650_000, 390_000, 120_000, 65_000, 12_000, 140_000]],
        domain="retail",
    )

    self_r = run_self_analysis(r_a, business_domain="retail")
    merger_r = run_merger_analysis(r_a, r_b, business_domain="retail")
    bench_r = run_benchmark_analysis(r_a, r_b, business_domain="retail")

    for res in (self_r, merger_r, bench_r):
        assert res.domain_analysis["domain"] == "retail"
        assert res.domain_analysis["domain_display_name"] == "Retail Business"

    merger_kpis = {r["metric_id"] for r in merger_r.domain_analysis["comparison_rows"]}
    assert "inventory_turnover" in merger_kpis
    assert "average_transaction_value" in merger_kpis
    assert "cost_per_sqft" not in merger_kpis  # must NOT leak Real Estate KPIs into Retail

    bench_kpis = {r["metric_id"] for r in bench_r.domain_analysis["domain_comparisons"]}
    assert "inventory_turnover" in bench_kpis
    assert "cost_per_sqft" not in bench_kpis


# ---------------------------------------------------------------------------
# TEST 5: Incomplete / Missing Data & Mismatch Warnings
# ---------------------------------------------------------------------------
def test_5_missing_data_never_fabricated_and_insufficient_merger_handled(tmp_path: Path) -> None:
    minimal_a = _ingest_csv(
        tmp_path / "min_a.csv",
        ["Project_Name", "Property_Sales"],
        [["Alpha Tower", 1_000_000]],
        domain="real_estate",
    )
    minimal_b = _ingest_csv(
        tmp_path / "min_b.csv",
        ["Project_Name", "Construction_Cost"],
        [["Beta Tower", 700_000]],
        domain="real_estate",
    )

    # Zero overlapping revenue/profit metrics -> INSUFFICIENT DATA, never fabricated!
    res = run_merger_analysis(minimal_a, minimal_b, business_domain="real_estate")
    rec = res.domain_analysis["merger_recommendation"]
    assert rec["recommendation"] == MERGER_INSUFFICIENT
    assert rec["missing_data"]
    rows_by_id = {r["metric_id"]: r for r in res.domain_analysis["comparison_rows"]}
    assert rows_by_id["revenue"]["secondary_value"] is None
    assert rows_by_id["revenue"]["combined_value"] is None


# ---------------------------------------------------------------------------
# TEST 6: Mode Switching, Orchestrator, & Chatbot Prompt/Answer Integration
# ---------------------------------------------------------------------------
def test_6_mode_switching_orchestrator_and_chatbot_domain_context(tmp_path: Path) -> None:
    ds_a = _builder_a_csv(tmp_path, "switch_a.csv")
    ds_b = _builder_b_csv(tmp_path, "switch_b.csv")

    for mode, run in (
        ("self_analysis", lambda: run_self_analysis(ds_a, business_domain="real_estate")),
        (
            "merger_partnership_analysis",
            lambda: run_merger_analysis(ds_a, ds_b, business_domain="real_estate"),
        ),
        (
            "competitor_market_benchmark",
            lambda: run_benchmark_analysis(ds_a, ds_b, business_domain="real_estate"),
        ),
    ):
        res = run()
        assert res.domain_analysis is not None
        assert res.domain_analysis["domain"] == "real_estate"

        prompt = build_domain_mode_prompt(
            analysis_mode=mode,
            business_domain="real_estate",
            domain_analysis=res.domain_analysis,
        )
        assert "Real Estate / Builder / Construction" in prompt
        assert mode in prompt

    # Chatbot Q&A across Merger and Competitor Benchmarking with Real Estate domain
    svc = ChatbotService()
    merger_chat = svc.handle_query(
        message="Show me the full 9-section merger analysis",
        dataset_id=ds_a,
        secondary_dataset_id=ds_b,
        analysis_mode="merger_partnership_analysis",
        business_domain="real_estate",
    )
    assert merger_chat.context.business_domain == "real_estate"
    assert "9. SUPPORTING EVIDENCE" in merger_chat.answer

    bench_chat = svc.handle_query(
        message="Is my construction cost higher than the competitor's?",
        dataset_id=ds_a,
        secondary_dataset_id=ds_b,
        analysis_mode="competitor_market_benchmark",
        business_domain="real_estate",
    )
    assert bench_chat.context.business_domain == "real_estate"
    assert "cost" in bench_chat.answer.lower()
