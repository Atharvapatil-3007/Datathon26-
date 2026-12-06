"""Tests for the Groq AI analyst: fact sheet, grounding, agent pipeline, API.

Groq is never called for real — HTTP traffic goes through an httpx
MockTransport (or the endpoint is exercised in its "not configured" state).
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.ai_analyst import agents, groq_client
from app.ai_analyst.facts import NumberIndex, build_fact_sheet, check_grounding, extract_numbers


def _row() -> Dict[str, Any]:
    return {
        "id": "ds-1",
        "original_filename": "it_services.csv",
        "row_count": 4,
        "column_count": 4,
        "profile": {
            "overview": {"rows": 4, "columns": 4},
            "quality": {"overall_score": 97.6, "grade": "A"},
            "column_profiles": [
                {"name": "company_name", "column_class": "categorical", "unique_count": 2, "missing_ratio": 0,
                 "sample_values": ["Alpha Ltd", "Beta Ltd"]},
                {"name": "period", "column_class": "datetime", "unique_count": 2, "missing_ratio": 0},
                {"name": "revenue", "column_class": "numerical", "unique_count": 4, "missing_ratio": 0,
                 "statistics": {"sum": 1000.0, "mean": 250.0, "min": 100.0, "max": 400.0}},
                {"name": "net_profit", "column_class": "numerical", "unique_count": 4, "missing_ratio": 0,
                 "statistics": {"sum": -50.0, "mean": -12.5, "min": -80.0, "max": 30.0}},
            ],
        },
    }


def _df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "company_name": ["Alpha Ltd", "Alpha Ltd", "Beta Ltd", "Beta Ltd"],
            "period": ["2024-01-31", "2024-02-29", "2024-01-31", "2024-02-29"],
            "revenue": [300.0, 400.0, 100.0, 200.0],
            "net_profit": [30.0, 20.0, -80.0, -20.0],
        }
    )


def _analysis() -> Dict[str, Any]:
    return {
        "mode": "self_analysis",
        "primary_entity": {"entity_id": "ds-1", "display_name": "it_services.csv"},
        "summary_text": "Financial health score: 24.7/100 (grade F).",
        "financial_health": {"overall_score": 24.7, "grade": "F", "dimensions": {"profitability": 0, "leverage": 74.2}, "notes": []},
        "metrics": [
            {"metric_id": "revenue", "display_name": "Revenue", "value": 1000.0, "unit": "currency", "status": "reported",
             "period_series": {"2024-01": 400.0, "2024-02": 600.0}},
        ],
        "ratios": [{"metric_id": "net_margin", "display_name": "Net margin", "value": -5.0, "unit": "percent", "status": "calculated"}],
        "risks": [{"severity": "high", "title": "Negative profitability", "description": "Net margin is -5%.", "supporting_metrics": []}],
        "strengths": ["Revenue trending up (+50.0%)"],
        "weaknesses": [],
        "opportunities": [],
        "insights": [],
        "recommendations": [{"kind": "recommendation", "text": "Review cost structure.", "priority": "high", "related_metrics": []}],
        "warnings": [],
        "confidence": {"overall": 0.8, "metric_coverage": 0.7},
    }


# ---------------------------------------------------------------------------
# Facts & grounding
# ---------------------------------------------------------------------------
def test_extract_numbers_understands_suffixes() -> None:
    values = dict(extract_numbers("Revenue 26.1B, margin -0.25%, debt 1,200, cash 3.5M"))
    assert values["26.1B"] == pytest.approx(26.1e9)
    assert values["-0.25%"] == pytest.approx(-0.25)
    assert values["1,200"] == pytest.approx(1200)
    assert values["3.5M"] == pytest.approx(3.5e6)


def test_fact_sheet_includes_structure_segments_and_results() -> None:
    data_text, brief, analysis_text, index = build_fact_sheet(_analysis(), [("Primary", _row(), _df())])
    assert "company_name" in data_text and "revenue" in data_text
    assert "Sample rows" in data_text and "Sample rows" not in brief  # brief is the compact variant
    assert "Alpha Ltd" in brief
    assert "2 distinct values of 'company_name'" in data_text
    assert "Alpha Ltd" in data_text  # per-entity breakdown
    assert "Entities with negative total net_profit: 1 of 2" in data_text
    assert "24.7 / 100" in analysis_text
    assert len(index) > 0


def test_grounding_accepts_rounded_facts_and_flags_invented_numbers() -> None:
    index = NumberIndex()
    index.add(26_118_453_254)
    index.add(-0.2485)
    ok = check_grounding(["Revenue reached 26.1B while net margin was -0.25%. Over 12 months."], index)
    assert ok["grounded"], ok
    bad = check_grounding(["Revenue will grow to 31.7B next year."], index)
    assert not bad["grounded"]
    assert "31.7B" in bad["unverified"]


# ---------------------------------------------------------------------------
# Agent pipeline (Groq mocked)
# ---------------------------------------------------------------------------
UNDERSTANDING = {
    "business_summary": "Two IT services firms selling projects and subscriptions.",
    "revenue_model": "Project and subscription revenue; salaries are the main cost.",
    "industry": "IT services",
    "what_a_row_is": "One company in one month.",
    "entities": "2 companies",
    "time_coverage": "2 months",
    "key_fields": [{"field": "revenue", "meaning": "Sales", "why_it_matters": "Top line"}],
    "how_to_read_totals": "Totals are summed across both companies.",
    "data_caveats": [],
}
REPORT = {
    "headline": "Growing sales, but one company is losing money",
    "verdict": "weak",
    "verdict_reason": "Health score is 24.7 with negative margins.",
    "executive_summary": "Revenue totals 1,000 but net margin is -5%.",
    "key_numbers": [{"label": "Health score", "value": "24.7", "meaning": "Poor"}],
    "story": [{"title": "Losses concentrated", "explanation": "Beta Ltd drives the losses."}],
    "working_well": [{"point": "Revenue growth", "evidence": "+50.0%"}],
    "needs_attention": [{"point": "Losses", "evidence": "-5%", "why_it_matters": "Burns cash", "severity": "HIGH"}],
    "actions": [{"action": "Fix Beta's costs", "why": "Losses", "expected_impact": "Margin", "priority": "urgent", "timeframe": "now"}],
    "questions_to_ask": ["Why is Beta loss-making?"],
    "limitations": ["Only 2 months of data."],
}


def _mock_groq(monkeypatch, replies: List[Dict[str, Any]], seen: List[Dict[str, Any]]) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    understanding, report = replies

    def handler(request: httpx.Request) -> httpx.Response:
        # The agents run in parallel, so answer by which agent is asking.
        body = json.loads(request.content)
        seen.append(body)
        payload = understanding if "onboarding" in body["messages"][0]["content"] else report
        return httpx.Response(200, json={"model": body["model"], "choices": [{"message": {"content": json.dumps(payload)}}], "usage": {}})

    real_client = httpx.Client
    monkeypatch.setattr(groq_client.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler)))
    agents.clear_caches()


def test_explain_pipeline_runs_both_agents_and_normalises(monkeypatch) -> None:
    seen: List[Dict[str, Any]] = []
    _mock_groq(monkeypatch, [UNDERSTANDING, REPORT], seen)

    out = agents.explain_analysis(_analysis(), [("Primary", _row(), _df())])

    assert len(seen) == 2
    agent1 = next(b for b in seen if "onboarding" in b["messages"][0]["content"])
    agent2 = next(b for b in seen if b is not agent1)
    assert agent1["response_format"] == {"type": "json_object"}
    assert "Sample rows" in agent1["messages"][1]["content"]     # agent 1 sees the raw data
    assert "Dataset facts" in agent2["messages"][1]["content"]   # agent 2 sees the dataset facts directly
    assert agent1["model"] == "openai/gpt-oss-20b"               # fast model, separate rate limit
    assert agent2["model"] == "openai/gpt-oss-120b"
    assert agent2["reasoning_effort"] == "low"
    assert out["understanding"]["what_a_row_is"] == "One company in one month."
    assert out["report"]["verdict"] == "weak"
    assert out["report"]["needs_attention"][0]["severity"] == "high"
    assert out["report"]["actions"][0]["priority"] == "medium"  # unknown value normalised
    assert out["meta"]["grounding"]["grounded"], out["meta"]["grounding"]

    # Second call is served from cache — no new HTTP traffic.
    again = agents.explain_analysis(_analysis(), [("Primary", _row(), _df())])
    assert again["meta"]["cached"] is True
    assert len(seen) == 2


def test_model_fallback_when_primary_model_missing(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setenv("GROQ_MODEL", "retired-model")
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "good-model")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    models: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        models.append(body["model"])
        if body["model"] == "retired-model":
            return httpx.Response(404, json={"error": {"code": "model_not_found", "message": "model_not_found"}})
        return httpx.Response(200, json={"model": "good-model", "choices": [{"message": {"content": "{\"ok\": true}"}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        data, reply = groq_client.chat_json([{"role": "user", "content": "hi"}], client=client)
    assert data == {"ok": True}
    assert reply.model == "good-model"
    assert models == ["retired-model", "good-model"]


def test_rate_limit_moves_to_next_model_instead_of_waiting(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setenv("GROQ_MODEL", "busy-model")
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "free-model")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    models: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        models.append(body["model"])
        if body["model"] == "busy-model":
            return httpx.Response(429, headers={"retry-after": "9"}, json={"error": {"message": "rate limit"}})
        return httpx.Response(200, json={"model": "free-model", "choices": [{"message": {"content": "{}"}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        _, reply = groq_client.chat_json([{"role": "user", "content": "hi"}], client=client)
    assert reply.model == "free-model"
    assert models == ["busy-model", "free-model"]


def test_unreachable_groq_fails_fast(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    calls: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content)["model"])
        raise httpx.ConnectError("connection reset")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(groq_client.AIUnavailableError) as err:
            groq_client.chat([{"role": "user", "content": "hi"}], client=client)
    assert err.value.code == "AI_UNREACHABLE"
    assert len(calls) == 2  # not 3 attempts x every model


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@pytest.fixture()
def client() -> TestClient:
    from app.main import app

    return TestClient(app)


def test_status_reports_disabled_without_key(client: TestClient) -> None:
    body = client.get("/api/v1/ai/status").json()
    assert body["enabled"] is False
    assert "GROQ_API_KEY" in body["setup_hint"]


def test_explain_requires_a_dataset_reference(client: TestClient) -> None:
    resp = client.post("/api/v1/ai/explain", json={"analysis": {"mode": "self_analysis"}})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "AI_NO_DATASET"


# ---------------------------------------------------------------------------
# Accuracy audit G1 / G4 / G6
# ---------------------------------------------------------------------------
def test_g1_wording_must_match_the_real_change() -> None:
    from app.ai_analyst.facts import check_multiplier_claims, growth_ratios

    growth = growth_ratios(_analysis())        # revenue 400 -> 600, x1.5
    assert growth == {"revenue": pytest.approx(1.5)}
    bad = check_multiplier_claims(["The company has doubled revenue in two months."], growth)
    assert bad and "x1.50" in bad[0]
    assert check_multiplier_claims(["Revenue rose 50%."], growth) == []
    assert check_multiplier_claims(["Profit tripled."], growth) == []   # no profit series: can't judge


def test_g1_g4_g6_briefing_post_checks(monkeypatch) -> None:
    analysis = {**_analysis(), "survival": {"cash": 5000.0, "monthly_burn": 111000.0, "runway_months": 0.04,
                                             "negative_equity": True, "equity": -305000.0}}
    report = {
        **REPORT,
        "executive_summary": "The company doubled revenue but is losing money.",
        "needs_attention": [
            {"point": "Losses", "evidence": "-5%", "why_it_matters": "Burns cash", "severity": "high"},
            {"point": "Negative equity", "evidence": "-305K", "why_it_matters": "Insolvent", "severity": "medium"},
        ],
    }
    seen: List[Dict[str, Any]] = []
    _mock_groq(monkeypatch, [UNDERSTANDING, report], seen)
    out = agents.explain_analysis(analysis, [("Primary", _row(), _df())])

    first = out["report"]["needs_attention"][0]
    assert first["point"] == "Negative equity" and first["severity"] == "high"       # G4
    g = out["meta"]["grounding"]
    assert g["grounded"] is False and any("doubled revenue" in w for w in g["wording_issues"])  # G1
    assert out["meta"]["analyst_model"] == "openai/gpt-oss-120b"                      # G6
    assert out["meta"]["analyst_fallback"] is False
    analyst_prompt = next(b for b in seen if "onboarding" not in b["messages"][0]["content"])
    assert "Cash runway: 0.04 months" in analyst_prompt["messages"][1]["content"]


def test_broken_model_array_fragments_are_not_shown_as_points():
    from app.ai_analyst.agents import _normalise_report

    report = _normalise_report({
        "working_well": ["Strong profitability", "{", "point", ":", "Robust liquidity", "evidence"],
    })
    assert [w["point"] for w in report["working_well"]] == ["Strong profitability", "Robust liquidity"]
