"""Regression tests for the critical fixes from the December 2026 audit."""

from __future__ import annotations

import pandas as pd

from app.analysis.metric_extractor import _extract_latest_value
from app.analysis.metric_registry import get_definition
from app.analysis.ratio_engine import compute_ratios
from app.analysis.semantic_matcher import match_columns
from app.analysis.trend_analyzer import analyze_trends
from app.analysis.types import MetricId
from app.api.ingestion import SQLIngestRequest, _validate_sql_request
from app.chatbot.session_store import SessionStore
from app.config.settings import Settings


# --------------------------------------------------------------------------- SQL
def _sql(query=None, table=None, url="postgresql://db/x"):
    return _validate_sql_request(SQLIngestRequest(connection_string=url, query=query, table_name=table))


def test_sql_accepts_plain_select():
    assert _sql("SELECT id, 'drop' AS label FROM sales -- updated") is None
    assert _sql(table="public.sales") is None


def test_sql_rejects_writes_stacked_statements_and_sqlite():
    assert _sql("DELETE FROM sales") is not None
    assert _sql("SELECT 1; DROP TABLE sales") is not None
    assert _sql("WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x") is not None
    assert _sql("SELECT 1", url="sqlite:///C:/secrets.db") is not None
    assert _sql(table="sales; drop table x") is not None


def test_sql_ingestion_disabled_by_default():
    assert Settings(_env_file=None).sql_ingestion_enabled is False


def test_cors_never_wildcard():
    s = Settings(_env_file=None, app_cors_origins="*")
    assert "*" not in s.cors_origins_list
    assert s.cors_origins_list


# --------------------------------------------------------------------------- Chat
def test_chat_session_cannot_be_hijacked_by_another_user():
    store = SessionStore()
    alice = store.get_or_create(None, dataset_id="ds-a", owner_id="alice")
    store.append_user(alice, "secret question")

    # Bob reusing Alice's session id gets a brand-new, empty session.
    bob = store.get_or_create(alice.session_id, dataset_id="ds-b", owner_id="bob")
    assert bob.session_id != alice.session_id
    assert len(bob.history) == 0
    assert bob.owner_id == "bob"

    # Alice still owns her session.
    again = store.get_or_create(alice.session_id, owner_id="alice")
    assert again.session_id == alice.session_id
    assert len(again.history) == 1


# --------------------------------------------------------------------------- Ratios
def _ratio(values, metric_id):
    return next((m for m in compute_ratios(values) if m.metric_id == metric_id), None)


def test_quick_ratio_excludes_inventory():
    vm = {MetricId.CURRENT_ASSETS: 200.0, MetricId.INVENTORY: 80.0, MetricId.CURRENT_LIABILITIES: 100.0}
    assert _ratio(vm, MetricId.CURRENT_RATIO).value == 2.0
    assert _ratio(vm, MetricId.QUICK_RATIO).value == 1.2


def test_operating_margin_fallback_subtracts_cogs():
    vm = {MetricId.REVENUE: 1000.0, MetricId.COGS: 600.0, MetricId.OPERATING_EXPENSES: 300.0}
    assert round(_ratio(vm, MetricId.OPERATING_MARGIN).value, 6) == 10.0


def test_profit_lines_are_not_matched_as_revenue():
    matches = match_columns(["operating income", "gross income", "net sales"])
    revenue_cols = [m.column for m in matches.get(MetricId.REVENUE, [])]
    assert "operating income" not in revenue_cols
    assert "gross income" not in revenue_cols
    assert "net sales" in revenue_cols
    assert get_definition(MetricId.REVENUE) is not None


# --------------------------------------------------------------------------- Balances / trends
def test_latest_balance_totals_all_entities_on_latest_date():
    df = pd.DataFrame(
        {
            "date": ["2024-01-31", "2024-01-31", "2024-02-29", "2024-02-29"],
            "company": ["A", "B", "A", "B"],
            "total assets": [100.0, 50.0, 110.0, 60.0],
        }
    )
    assert _extract_latest_value(df, "total assets", [{"name": "date"}]) == 170.0


def test_trend_compares_period_totals_not_individual_rows():
    # Small company B is listed first each month; a row-level comparison
    # would report growth from B's January to A's February.
    df = pd.DataFrame(
        {
            "date": ["2024-01-01", "2024-01-01", "2024-02-01", "2024-02-01"],
            "company": ["B", "A", "A", "B"],
            "revenue": [10.0, 1000.0, 1100.0, 10.0],
        }
    )
    trends = analyze_trends(df, "date", ["revenue"])
    rev = trends[MetricId.REVENUE]
    assert rev.period_count == 2
    assert round(rev.growth_rate, 4) == round((1110 - 1010) / 1010 * 100, 4)


def test_trend_skips_growth_from_near_zero_base():
    df = pd.DataFrame({"date": ["2024-01-01", "2024-02-01", "2024-03-01"], "revenue": [0.001, 500.0, 520.0]})
    rev = analyze_trends(df, "date", ["revenue"])[MetricId.REVENUE]
    assert rev.growth_rate is None
    assert rev.direction == "insufficient_data"


# --------------------------------------------------------------------------- API-level re-verification
from fastapi.testclient import TestClient  # noqa: E402

from app.config.settings import get_settings  # noqa: E402
from app.main import app  # noqa: E402


def test_c2_chat_session_api_is_scoped_to_its_owner():
    from app.chatbot.session_store import get_session_store

    sess = get_session_store().get_or_create(None, dataset_id="ds-a", owner_id="alice")
    client = TestClient(app)
    assert client.get(f"/api/v1/chat/sessions/{sess.session_id}", headers={"X-User-Id": "alice"}).status_code == 200
    assert client.get(f"/api/v1/chat/sessions/{sess.session_id}", headers={"X-User-Id": "bob"}).status_code == 404
    # Bob can't delete it either.
    client.delete(f"/api/v1/chat/sessions/{sess.session_id}", headers={"X-User-Id": "bob"})
    assert client.get(f"/api/v1/chat/sessions/{sess.session_id}", headers={"X-User-Id": "alice"}).status_code == 200


def test_c3_sql_endpoint_disabled_by_default_and_validated_when_enabled(monkeypatch):
    client = TestClient(app)
    body = {"connection_string": "postgresql://db/x", "query": "SELECT 1"}
    r = client.post("/api/v1/ingestion/sql", json=body)
    assert r.status_code == 403 and r.json()["error"]["code"] == "SQL_INGESTION_DISABLED"

    monkeypatch.setenv("SQL_INGESTION_ENABLED", "true")
    get_settings.cache_clear()
    try:
        bad = client.post("/api/v1/ingestion/sql", json={"connection_string": "sqlite:///C:/x.db", "query": "SELECT 1"})
        assert bad.status_code == 400 and bad.json()["error"]["code"] == "SQL_REQUEST_REJECTED"
        drop = client.post("/api/v1/ingestion/sql", json={**body, "query": "SELECT 1; DROP TABLE t"})
        assert drop.status_code == 400
    finally:
        get_settings.cache_clear()


def test_c4_cors_rejects_unknown_origins():
    client = TestClient(app)
    evil = client.options(
        "/api/v1/datasets",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert evil.headers.get("access-control-allow-origin") is None
    ok = client.options(
        "/api/v1/datasets",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_c5_default_bind_is_loopback():
    assert Settings(_env_file=None).app_host == "127.0.0.1"
