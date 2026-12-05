"""Regression tests for the Medium backend items of the December 2026 audit (M1-M7)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.ai_analyst import agents
from app.analysis.dataset_loader import clear_dataset_cache
from app.chatbot import context_builder
from app.main import app

CSV = (
    "date,revenue,net profit,total assets,total liabilities,total equity,current assets,current liabilities\n"
    "2024-01-31,1000,100,2000,1200,800,900,500\n"
    "2024-02-29,1100,110,2100,1250,850,950,520\n"
    "2024-03-31,1200,130,2200,1300,900,1000,540\n"
)


@pytest.fixture()
def client() -> TestClient:
    clear_dataset_cache()
    context_builder.clear_context_cache()
    agents.clear_caches()
    return TestClient(app)


def _upload(client: TestClient, tmp_path: Path, name: str = "co.csv", body: str = CSV) -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    with open(path, "rb") as fh:
        r = client.post("/api/v1/ingestion/upload", files={"file": (name, fh, "text/csv")})
    assert r.status_code == 201, r.text
    return r.json()["dataset_id"]


def _is_envelope(body: dict, code: str) -> bool:
    return body.get("success") is False and body.get("error", {}).get("code") == code and "detail" not in body


# --------------------------------------------------------------------------- M1
def test_m1_framework_errors_use_the_standard_envelope(client: TestClient):
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404 and _is_envelope(r.json(), "NOT_FOUND"), r.json()

    r = client.patch("/api/v1/datasets")
    assert r.status_code == 405 and _is_envelope(r.json(), "METHOD_NOT_ALLOWED"), r.json()


def test_m1_route_http_exceptions_use_the_envelope(client: TestClient, tmp_path: Path):
    ds = _upload(client, tmp_path)
    r = client.put(f"/api/v1/datasets/{ds}/domain", json={"business_domain": "not-a-domain"})
    assert r.status_code == 400 and _is_envelope(r.json(), "BAD_REQUEST"), r.json()
    assert "not-a-domain" in r.json()["error"]["message"]

    r = client.get("/api/v1/chat/sessions/missing-session")
    assert r.status_code == 404 and r.json()["success"] is False, r.json()


# --------------------------------------------------------------------------- M2
def test_m2_missing_investment_evaluation_is_a_422_not_a_crash(client: TestClient, tmp_path: Path, monkeypatch):
    ds = _upload(client, tmp_path)
    stub = SimpleNamespace(analyze=lambda **_: SimpleNamespace(investment_evaluation=None))
    monkeypatch.setattr("app.analysis.domains.factory.get_domain_analyzer", lambda _domain: stub)
    r = client.post("/api/v1/analysis/investment", json={"dataset_id": ds, "proposed_investment": 100})
    assert r.status_code == 422 and _is_envelope(r.json(), "INVESTMENT_NOT_AVAILABLE"), r.json()


# --------------------------------------------------------------------------- M3
@pytest.mark.parametrize(
    "path, body",
    [
        ("/api/v1/analysis/solutions", {"analysis": {"metrics": "x"}}),
        ("/api/v1/analysis/solutions", {"analysis": {"risks": [1, 2]}}),
        ("/api/v1/analysis/solutions", {"analysis": "not an object"}),
        ("/api/v1/ai/explain", {"analysis": {"primary_entity": "x"}}),
        ("/api/v1/analysis/self", {"dataset_id": "x", "investment_params": {"cash_flow_schedule": 5}}),
        ("/api/v1/analysis/self", {"dataset_id": "x", "investment_params": {"discount_rate_pct": "high"}}),
    ],
)
def test_m3_malformed_payloads_are_rejected_with_422(client: TestClient, path: str, body: dict):
    r = client.post(path, json=body)
    assert r.status_code == 422, (path, r.status_code, r.text)


def test_m3_real_analysis_results_are_still_accepted(client: TestClient, tmp_path: Path):
    a = _upload(client, tmp_path, "a.csv")
    b = _upload(client, tmp_path, "b.csv")
    results = [
        client.post("/api/v1/analysis/self", json={"dataset_id": a}).json(),
        client.post("/api/v1/analysis/merger", json={"primary_dataset_id": a, "secondary_dataset_id": b}).json(),
        client.post("/api/v1/analysis/benchmark", json={"primary_dataset_id": a, "competitor_dataset_id": b}).json(),
    ]
    for res in results:
        r = client.post("/api/v1/analysis/solutions", json={"analysis": res})
        assert r.status_code == 200, r.text


def test_m3_valid_investment_params_still_work(client: TestClient, tmp_path: Path):
    ds = _upload(client, tmp_path)
    r = client.post(
        "/api/v1/analysis/self",
        json={"dataset_id": ds, "investment_params": {"proposed_investment": 500, "cash_flow_schedule": [100, 200, 300]}},
    )
    assert r.status_code == 200, r.text


# --------------------------------------------------------------------------- M4
def test_m4_domain_detection_runs_off_the_event_loop(client: TestClient, tmp_path: Path, monkeypatch):
    import app.analysis.domain_detector as detector

    real = detector.detect_business_domain
    seen = []

    def spy(*args, **kwargs):
        try:
            asyncio.get_running_loop()
            seen.append("event-loop")
        except RuntimeError:
            seen.append("worker")
        return real(*args, **kwargs)

    monkeypatch.setattr(detector, "detect_business_domain", spy)
    ds = _upload(client, tmp_path)
    assert client.post("/api/v1/analysis/domains/detect", json={"dataset_id": ds}).status_code == 200
    assert client.post("/api/v1/analysis/domain", json={"dataset_id": ds}).status_code == 200
    assert seen and set(seen) == {"worker"}, seen


# --------------------------------------------------------------------------- M5
def test_m5_unreadable_file_is_reported_not_silent(client: TestClient, tmp_path: Path, monkeypatch):
    ds = _upload(client, tmp_path)
    clear_dataset_cache()

    def broken(self, storage_path, dest):
        raise OSError("disk gone")

    from app.database.supabase import SupabaseService

    monkeypatch.setattr(SupabaseService, "download_dataset_to_file", broken)
    res = client.post("/api/v1/analysis/self", json={"dataset_id": ds})
    assert res.status_code == 200, res.text
    assert any("couldn't be read back" in w for w in res.json()["warnings"]), res.json()["warnings"]

    dom = client.post("/api/v1/analysis/domain", json={"dataset_id": ds}).json()
    assert any("couldn't be read back" in w for w in dom["warnings"])

    other = _upload(client, tmp_path, "other.csv")  # upload doesn't download, so it still works
    merger = client.post("/api/v1/analysis/merger", json={"primary_dataset_id": other, "secondary_dataset_id": ds})
    assert any(w.startswith("co.csv: The original data file") for w in merger.json()["warnings"])
    assert "disk gone" not in res.text  # the raw error never reaches the client


# --------------------------------------------------------------------------- M6
def _chat(client: TestClient, ds: str) -> None:
    r = client.post("/api/v1/chat/query", json={"message": "What is my revenue?", "dataset_id": ds})
    assert r.status_code == 200, r.text


def _cached_for(ds: str) -> list:
    return [k for k in context_builder._cache._entries if ds in k.split("|")]


def test_m6_mapping_and_domain_changes_invalidate_chat_and_ai_caches(client: TestClient, tmp_path: Path):
    ds = _upload(client, tmp_path)
    keep = _upload(client, tmp_path, "keep.csv")
    _chat(client, ds)
    _chat(client, keep)
    assert _cached_for(ds) and _cached_for(keep)

    agents._understanding_cache.set(ds, {"business_summary": "old"})
    r = client.put(f"/api/v1/datasets/{ds}/mapping", json={"overrides": {"revenue": "revenue"}})
    assert r.status_code == 200, r.text
    assert _cached_for(ds) == [] and agents.cached_understanding(ds) is None
    assert _cached_for(keep), "other datasets' caches must survive"

    _chat(client, ds)
    r = client.put(f"/api/v1/datasets/{ds}/domain", json={"business_domain": "retail"})
    assert r.status_code == 200, r.text
    assert _cached_for(ds) == []

    _chat(client, ds)
    assert client.post(f"/api/v1/datasets/{ds}/reprofile").status_code == 200
    assert _cached_for(ds) == []


def test_m6_delete_drops_every_cache(client: TestClient, tmp_path: Path):
    from app.analysis import dataset_loader

    ds = _upload(client, tmp_path)
    client.post("/api/v1/analysis/self", json={"dataset_id": ds})
    _chat(client, ds)
    agents._understanding_cache.set(ds, {"business_summary": "x"})
    assert ds in dataset_loader._dataframe_cache

    assert client.delete(f"/api/v1/datasets/{ds}").status_code in (200, 204)
    assert ds not in dataset_loader._dataframe_cache
    assert _cached_for(ds) == [] and agents.cached_understanding(ds) is None


def test_m6_invalidation_matches_whole_ids_only():
    cache = context_builder._ContextCache()
    cache.set("u|self_analysis|ds-1|||", object())  # type: ignore[arg-type]
    cache.set("u|merger|ds-10|ds-1||", object())  # type: ignore[arg-type]
    cache.set("u|self_analysis|ds-10|||", object())  # type: ignore[arg-type]
    assert cache.invalidate("ds-1") == 2
    assert list(cache._entries) == ["u|self_analysis|ds-10|||"]


# --------------------------------------------------------------------------- M7
def test_m7_dead_code_is_gone(monkeypatch):
    import importlib.util

    from app.chatbot import llm_client

    assert importlib.util.find_spec("app.analysis.orchestrator") is None
    monkeypatch.setenv("CHATBOT_LLM_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert llm_client.is_enabled() is False  # no Groq key in tests -> no LLM at all
    assert llm_client.paraphrase("Revenue is 1,000.", []) == "Revenue is 1,000."
