"""Per-caller rate limiting."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.rate_limit import SlidingWindowLimiter, classify
from app.config.settings import get_settings
from app.main import app


@pytest.fixture
def tight_limits(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_DEFAULT_PER_MINUTE", "3")
    monkeypatch.setenv("RATE_LIMIT_AI_PER_MINUTE", "2")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_routes_are_classified():
    assert classify("POST", "/api/v1/ai/explain") == "ai"
    assert classify("POST", "/api/v1/chat/query") == "ai"
    assert classify("POST", "/api/v1/ingestion/upload") == "heavy"
    assert classify("POST", "/api/v1/analysis/self") == "heavy"
    assert classify("POST", "/api/v1/datasets/abc/reprofile") == "heavy"
    assert classify("GET", "/api/v1/datasets") == "default"
    assert classify("GET", "/api/v1/ai/status") == "default"
    assert classify("GET", "/health") is None
    assert classify("OPTIONS", "/api/v1/datasets") is None


def test_sliding_window_frees_up_after_a_minute():
    lim = SlidingWindowLimiter()
    assert lim.hit("ai", "k", 2, now=0.0) is None
    assert lim.hit("ai", "k", 2, now=1.0) is None
    wait = lim.hit("ai", "k", 2, now=2.0)
    assert wait is not None and 57.9 < wait <= 58.0
    assert lim.hit("ai", "other-user", 2, now=2.0) is None  # separate budget per caller
    assert lim.hit("ai", "k", 2, now=60.5) is None          # first hit expired


def test_api_returns_429_with_retry_after(tight_limits):
    client = TestClient(app)
    headers = {"X-User-Id": "alice"}
    codes = [client.get("/api/v1/datasets", headers=headers).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = client.get("/api/v1/datasets", headers=headers)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    assert r.json()["error"]["code"] == "RATE_LIMITED"
    # Another caller is unaffected; health is never limited.
    assert client.get("/api/v1/datasets", headers={"X-User-Id": "bob"}).status_code == 200
    assert client.get("/health").status_code == 200


def test_ai_budget_is_separate_and_stricter(tight_limits):
    client = TestClient(app)
    headers = {"X-User-Id": "carol"}
    body = {"message": "hi"}
    ai_codes = [client.post("/api/v1/chat/query", json=body, headers=headers).status_code for _ in range(3)]
    assert ai_codes[:2] != [429, 429] and ai_codes[2] == 429
    # The default budget is untouched by AI calls.
    assert client.get("/api/v1/datasets", headers=headers).status_code == 200


def test_rate_limit_can_be_disabled(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("RATE_LIMIT_DEFAULT_PER_MINUTE", "1")
    get_settings.cache_clear()
    client = TestClient(app)
    assert all(client.get("/api/v1/datasets").status_code == 200 for _ in range(3))
    get_settings.cache_clear()
