"""Supabase Auth enforcement on the HTTP API."""

from __future__ import annotations

import time
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api.auth import clear_token_cache_for_tests
from app.config.settings import get_settings
from app.main import app

SECRET = "test-jwt-secret-with-enough-length-0123456789"
ALICE = "11111111-1111-1111-1111-111111111111"
BOB = "22222222-2222-2222-2222-222222222222"


def _token(sub: str, *, exp_in: int = 3600, secret: str = SECRET, aud: str = "authenticated") -> str:
    now = int(time.time())
    return jwt.encode({"sub": sub, "aud": aud, "role": "authenticated", "iat": now, "exp": now + exp_in}, secret, algorithm="HS256")


def _auth(sub: str, **kw) -> dict:
    return {"Authorization": f"Bearer {_token(sub, **kw)}"}


@pytest.fixture
def auth_on(monkeypatch):
    # Storage stays on the local fallback (service-role key is empty);
    # only Supabase *Auth* is switched on.
    monkeypatch.setenv("SUPABASE_URL", "https://project-ref.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon.public.key")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    clear_token_cache_for_tests()
    yield
    get_settings.cache_clear()
    clear_token_cache_for_tests()


def _upload(client: TestClient, csv_file: Path, headers: dict) -> str:
    with open(csv_file, "rb") as fh:
        r = client.post("/api/v1/ingestion/upload", files={"file": (csv_file.name, fh, "text/csv")}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["dataset_id"]


def test_auth_disabled_without_supabase_config():
    client = TestClient(app)
    assert client.get("/api/v1/auth/config").json()["enabled"] is False
    assert client.get("/api/v1/datasets").status_code == 200


def test_data_routes_require_a_token(auth_on):
    client = TestClient(app)
    r = client.get("/api/v1/datasets")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "AUTH_REQUIRED"
    # X-User-Id is no longer trusted once auth is on.
    assert client.get("/api/v1/datasets", headers={"X-User-Id": ALICE}).status_code == 401
    # Public endpoints stay open.
    assert client.get("/health").status_code == 200
    cfg = client.get("/api/v1/auth/config").json()
    assert cfg == {"enabled": True, "supabase_url": "https://project-ref.supabase.co", "anon_key": "anon.public.key"}
    assert "service" not in str(cfg).lower()


def test_bad_tokens_are_rejected(auth_on):
    client = TestClient(app)
    assert client.get("/api/v1/datasets", headers=_auth(ALICE, secret="wrong-secret-wrong-secret-wrong-secret")).status_code == 401
    expired = client.get("/api/v1/datasets", headers=_auth(ALICE, exp_in=-60))
    assert expired.status_code == 401 and expired.json()["error"]["code"] == "TOKEN_EXPIRED"
    assert client.get("/api/v1/datasets", headers=_auth(ALICE, aud="anon")).status_code == 401
    assert client.get("/api/v1/datasets", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_me_returns_verified_user(auth_on):
    client = TestClient(app)
    r = client.get("/api/v1/auth/me", headers=_auth(ALICE))
    assert r.status_code == 200
    assert r.json() == {"user_id": ALICE, "auth_enabled": True}


def test_users_only_see_their_own_datasets(auth_on, csv_file: Path):
    client = TestClient(app)
    alice_id = _upload(client, csv_file, _auth(ALICE))

    alice_list = client.get("/api/v1/datasets", headers=_auth(ALICE)).json()
    bob_list = client.get("/api/v1/datasets", headers=_auth(BOB)).json()
    assert alice_id in str(alice_list)
    assert alice_id not in str(bob_list)

    assert client.get(f"/api/v1/datasets/{alice_id}", headers=_auth(BOB)).status_code == 404
    assert client.get(f"/api/v1/datasets/{alice_id}", headers=_auth(ALICE)).status_code == 200
