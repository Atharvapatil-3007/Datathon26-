"""H8: balance-sheet sanity checks."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.analysis.sanity_checks import balance_sheet_checks
from app.analysis.types import MetricId as M
from app.main import app


def test_balanced_sheet_has_no_warnings():
    vm = {M.ASSETS: 1000.0, M.LIABILITIES: 600.0, M.EQUITY: 402.0, M.CURRENT_ASSETS: 400.0,
          M.CURRENT_LIABILITIES: 200.0, M.CASH: 50.0}
    assert balance_sheet_checks(vm) == []  # 0.2% gap is within tolerance


def test_unbalanced_sheet_is_flagged_with_the_gap():
    warnings = balance_sheet_checks({M.ASSETS: 1000.0, M.LIABILITIES: 300.0, M.EQUITY: 200.0}, "Acme")
    assert len(warnings) == 1
    assert warnings[0].startswith("Acme: The balance sheet doesn't balance")
    assert "1.00K" in warnings[0] and "500.00" in warnings[0] and "50%" in warnings[0]


def test_impossible_parts_and_negative_balances_are_flagged():
    vm = {M.ASSETS: 100.0, M.CURRENT_ASSETS: 150.0, M.LIABILITIES: 80.0, M.CURRENT_LIABILITIES: 90.0, M.CASH: -5.0}
    text = " | ".join(balance_sheet_checks(vm))
    assert "Current assets (150.00) are larger than total assets" in text
    assert "Current liabilities (90.00) are larger than total liabilities" in text
    assert "Cash is negative" in text
    assert "Cash (" not in text  # negative cash is not also reported as "larger than current assets"


def test_missing_items_mean_no_false_alarms():
    assert balance_sheet_checks({M.ASSETS: 1000.0}) == []
    assert balance_sheet_checks({M.ASSETS: 0.0, M.LIABILITIES: 10.0, M.EQUITY: 5.0}) == []


def test_self_analysis_report_includes_the_warning(tmp_path: Path):
    csv = tmp_path / "bs.csv"
    csv.write_text(
        "date,revenue,net profit,total assets,total liabilities,total equity\n"
        "2024-01-31,1000,100,5000,1000,1000\n"
        "2024-02-29,1100,120,5200,1100,1050\n",
        encoding="utf-8",
    )
    client = TestClient(app)
    with open(csv, "rb") as fh:
        ds = client.post("/api/v1/ingestion/upload", files={"file": ("bs.csv", fh, "text/csv")}).json()["dataset_id"]
    result = client.post("/api/v1/analysis/self", json={"dataset_id": ds}).json()
    assert any("doesn't balance" in w for w in result["warnings"]), result["warnings"]


def _upload(client: TestClient, path: Path, body: str) -> str:
    path.write_text(body, encoding="utf-8")
    with open(path, "rb") as fh:
        r = client.post("/api/v1/ingestion/upload", files={"file": (path.name, fh, "text/csv")})
    assert r.status_code == 201, r.text
    return r.json()["dataset_id"]


def test_merger_and_benchmark_label_the_company_with_the_problem(tmp_path: Path):
    client = TestClient(app)
    header = "date,revenue,net profit,total assets,total liabilities,total equity,current assets,current liabilities\n"
    good = _upload(client, tmp_path / "good.csv", header + "2024-01-31,1000,100,2000,1200,800,900,500\n2024-02-29,1100,110,2100,1250,850,950,520\n")
    bad = _upload(client, tmp_path / "bad.csv", header + "2024-01-31,900,80,5000,1000,1000,600,300\n2024-02-29,950,90,5200,1100,1050,650,320\n")

    merger = client.post(
        "/api/v1/analysis/merger",
        json={"primary_dataset_id": good, "secondary_dataset_id": bad, "deal_type": "merger"},
    )
    assert merger.status_code == 200, merger.text
    mw = merger.json()["warnings"]
    assert any(w.startswith("bad.csv: The balance sheet doesn't balance") for w in mw), mw
    assert not any(w.startswith("good.csv: The balance sheet") for w in mw)

    bench = client.post(
        "/api/v1/analysis/benchmark",
        json={"primary_dataset_id": good, "competitor_dataset_id": bad},
    )
    assert bench.status_code == 200, bench.text
    assert any(w.startswith("bad.csv: The balance sheet doesn't balance") for w in bench.json()["warnings"])
