"""End-to-end tests for domain-aware chatbot Q&A, guardrail, and FastAPI routes via ASGI transport."""

from __future__ import annotations

import csv
from pathlib import Path

import httpx
import pytest


def _write_builder_csv(path: Path) -> None:
    rows = [
        [
            "Horizon Heights", 10_000_000, 12_000_000, 10_000_000, 8_500_000,
            2_500_000, 4_000_000, 7_200_000, 7_500_000, 50, 45, 50_000,
            1_500_000, 1_000_000, 3_000_000, 800_000,
        ],
        [
            "Metro Plaza", 4_000_000, 4_200_000, 4_000_000, 2_000_000,
            1_800_000, 2_500_000, 4_200_000, 5_000_000, 20, 10, 20_000,
            200_000, 1_200_000, 1_000_000, -300_000,
        ],
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "Project_Name", "Total_Sales", "Booking_Revenue", "Realized_Revenue",
            "Amount_Received", "Land_Cost", "Construction_Cost", "Estimated_Cost",
            "Actual_Expenditure", "Total_Units", "Units_Sold", "Total_SqFt",
            "Cash", "Debt", "Equity", "Operating_Cash_Flow",
        ])
        w.writerows(rows)


def test_guardrail_allows_business_investment_and_blocks_stock_tips() -> None:
    from app.chatbot.guardrail import evaluate

    assert evaluate("Should I invest in another construction project?").allowed is True
    assert evaluate("Should I acquire additional land?").allowed is True
    assert evaluate("What happens if construction costs increase by 10%?").allowed is True
    assert evaluate("Which of my projects is generating the highest profit?").allowed is True
    assert evaluate("Should I buy Tesla stock?").allowed is False


@pytest.mark.asyncio
async def test_e2e_domain_upload_mapping_analysis_scenario_and_chat(tmp_path: Path) -> None:
    from app.main import _build_app

    csv_path = tmp_path / "builder_portfolio.csv"
    _write_builder_csv(csv_path)

    app = _build_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Domain catalog
        dom_res = await client.get("/api/v1/analysis/domains")
        assert dom_res.status_code == 200
        assert any(d["domain_id"] == "real_estate" for d in dom_res.json()["domains"])

        # 2. Upload with domain + subcategory
        with csv_path.open("rb") as fh:
            up = await client.post(
                "/api/v1/ingestion/upload",
                files={"file": ("builder_portfolio.csv", fh, "text/csv")},
                data={"business_domain": "real_estate", "business_subcategory": "residential_builder"},
            )
        assert up.status_code == 201, up.text
        dataset_id = up.json()["dataset_id"]
        assert up.json()["metadata"]["business_domain"] == "real_estate"
        assert up.json()["metadata"]["business_subcategory"] == "residential_builder"

        # 3. Inspect & update column mapping
        mp = await client.get(f"/api/v1/datasets/{dataset_id}/mapping")
        assert mp.status_code == 200
        assert mp.json()["mapping"]["field_to_column"]["land_cost"] == "Land_Cost"

        mp_upd = await client.put(
            f"/api/v1/datasets/{dataset_id}/mapping",
            json={"overrides": {"Amount_Received": "collected_cash"}},
        )
        assert mp_upd.status_code == 200
        assert mp_upd.json()["mapping"]["field_to_column"]["collected_cash"] == "Amount_Received"

        # 4. Run Self Analysis -> includes deep domain_analysis
        sa = await client.post(
            "/api/v1/analysis/self",
            json={"dataset_id": dataset_id, "business_domain": "real_estate"},
        )
        assert sa.status_code == 200, sa.text
        body = sa.json()
        assert body["domain_analysis"] is not None
        da = body["domain_analysis"]
        assert da["domain"] == "real_estate"
        assert da["profitability"]["most_profitable_entity"] == "Horizon Heights"
        assert "Metro Plaza" in da["profitability"]["loss_making_entities"]
        assert len(da["analyst_report"]["sections"]) == 10

        # 5. Custom What-If Scenario endpoint
        sc = await client.post(
            "/api/v1/analysis/scenario",
            json={
                "dataset_id": dataset_id,
                "business_domain": "real_estate",
                "scenario_name": "Cost +10% & Price -5%",
                "construction_cost_change_pct": 10.0,
                "selling_price_change_pct": -5.0,
            },
        )
        assert sc.status_code == 200
        assert sc.json()["status"] == "scenario"
        assert sc.json()["deltas"]["net_profit"] < 0

        # 6. Investment Decision endpoint
        inv = await client.post(
            "/api/v1/analysis/investment",
            json={
                "dataset_id": dataset_id,
                "business_domain": "real_estate",
                "proposed_land_cost": 1_000_000,
                "proposed_construction_cost": 2_000_000,
                "expected_selling_revenue": 4_500_000,
                "discount_rate_pct": 12.0,
                "cash_flow_schedule": [-3_000_000, 1_500_000, 1_500_000, 1_500_000],
            },
        )
        assert inv.status_code == 200
        assert inv.json()["npv"] is not None
        assert inv.json()["irr_pct"] is not None

        # 7. Chatbot Domain Q&A
        q_inv = await client.post(
            "/api/v1/chat/query",
            json={
                "message": "Should I invest in another construction project?",
                "dataset_id": dataset_id,
                "analysis_mode": "self_analysis",
                "business_domain": "real_estate",
            },
        )
        assert q_inv.status_code == 200
        ans_inv = q_inv.json()
        assert ans_inv["intent"] == "investment_decision"
        assert "A. RECOMMENDATION:" in ans_inv["answer"]
        assert "G. MISSING DATA:" in ans_inv["answer"]

        q_proj = await client.post(
            "/api/v1/chat/query",
            json={
                "message": "Which of my projects is generating the highest profit?",
                "dataset_id": dataset_id,
                "analysis_mode": "self_analysis",
                "business_domain": "real_estate",
            },
        )
        assert q_proj.status_code == 200
        assert "Horizon Heights" in q_proj.json()["answer"]

        q_scen = await client.post(
            "/api/v1/chat/query",
            json={
                "message": "What happens if construction costs increase by 10%?",
                "dataset_id": dataset_id,
                "analysis_mode": "self_analysis",
                "business_domain": "real_estate",
            },
        )
        assert q_scen.status_code == 200
        assert q_scen.json()["classification"] == "scenario"

        q_rep = await client.post(
            "/api/v1/chat/query",
            json={
                "message": "Show me the full 10-section financial analysis",
                "dataset_id": dataset_id,
                "analysis_mode": "self_analysis",
                "business_domain": "real_estate",
            },
        )
        assert q_rep.status_code == 200
        assert "10. ACTIONABLE RECOMMENDATIONS" in q_rep.json()["answer"]
