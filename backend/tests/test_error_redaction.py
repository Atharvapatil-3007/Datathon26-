"""Internal details must never reach users in error responses."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.ingestion.exceptions import DatabaseConnectionError, FileParsingError
from app.main import app
from app.utils.errors import redact

SECRET_DSN = "postgresql://admin:Sup3rS3cret@db.internal:5432/prod"


def test_redact_scrubs_credentials_tokens_and_paths():
    text = (
        f"connect failed {SECRET_DSN} password=hunter2 Bearer abc.def.ghi "
        "key gsk_ABCDEFGHIJKLMNOP jwt eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl "
        r"file C:\Users\Lenovo\secret\data.csv and /home/alice/data.csv"
    )
    out = redact(text)
    for leaked in ("Sup3rS3cret", "hunter2", "abc.def.ghi", "ABCDEFGHIJKLMNOP", "eyJhbGciOi", "Lenovo", "alice"):
        assert leaked not in out, leaked
    assert "db.internal" in out  # the host alone is fine and useful
    assert len(redact("x" * 5000)) <= 400


def test_5xx_errors_are_generic_with_a_reference(monkeypatch):
    from app.ingestion import manager as manager_mod

    def boom(*_a, **_kw):
        raise DatabaseConnectionError(f"insert failed: {SECRET_DSN} at " + r"C:\Users\Lenovo\x.py")

    monkeypatch.setattr(manager_mod.IngestionManager, "list_datasets", boom)
    r = TestClient(app).get("/api/v1/datasets")
    assert r.status_code == 503
    body = r.json()
    assert "Sup3rS3cret" not in r.text and "Lenovo" not in r.text and "insert failed" not in r.text
    ref = body["error"]["details"]["reference"]
    assert ref in body["error"]["message"]
    assert body["error"]["message"].startswith("The database is unavailable")


def test_unexpected_crash_is_generic(monkeypatch):
    from app.ingestion import manager as manager_mod

    def crash(*_a, **_kw):
        raise RuntimeError(f"KeyError deep inside {SECRET_DSN}")

    monkeypatch.setattr(manager_mod.IngestionManager, "list_datasets", crash)
    r = TestClient(app, raise_server_exceptions=False).get("/api/v1/datasets")
    assert r.status_code == 500
    assert "Sup3rS3cret" not in r.text and "KeyError" not in r.text
    assert r.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"


def test_4xx_messages_stay_helpful_but_redacted(monkeypatch):
    from app.ingestion import manager as manager_mod

    def bad(*_a, **_kw):
        raise FileParsingError(
            r"Invalid JSON document at C:\Users\Lenovo\up.json: line 3",
            details={"reason": f"driver said {SECRET_DSN}"},
        )

    monkeypatch.setattr(manager_mod.IngestionManager, "list_datasets", bad)
    r = TestClient(app).get("/api/v1/datasets")
    assert r.status_code == 422
    err = r.json()["error"]
    assert "Invalid JSON document" in err["message"] and "line 3" in err["message"]
    assert "Lenovo" not in r.text and "Sup3rS3cret" not in r.text


def test_unexpected_ingest_failure_hides_internals(monkeypatch, csv_file: Path):
    from app.ingestion import manager as manager_mod

    def crash(*_a, **_kw):
        raise RuntimeError(f"pandas exploded reading {SECRET_DSN}")

    monkeypatch.setattr(manager_mod, "validate_dataset", crash)
    with open(csv_file, "rb") as fh:
        r = TestClient(app).post("/api/v1/ingestion/upload", files={"file": (csv_file.name, fh, "text/csv")})
    assert r.status_code == 500
    assert "Sup3rS3cret" not in r.text and "pandas exploded" not in r.text
    assert "reference" in r.json()["error"]["message"]


def test_chatbot_failure_hides_internals(monkeypatch):
    from app.chatbot import service as service_mod

    def crash(**_kw):
        raise RuntimeError(f"context exploded {SECRET_DSN}")

    monkeypatch.setattr(service_mod, "build_context", crash)
    resp = service_mod.ChatbotService().handle_query(message="What is my revenue?", dataset_id="ds-1")
    text = str(resp.to_dict())
    assert "Sup3rS3cret" not in text and "context exploded" not in text
    assert "reference" in text
