"""Claim endpoints of src/api (M2-07.4), offline, on a SYNTHETIC inline fixture (test-only, never used for the demo).

Company names, accessions, sentences and numbers below are invented. The fixture covers: a fulfilled claim with an actual and a
prediction, a claim with no first-reported fact, an unscorable (non-GAAP) claim, and a claim without a cached prediction.
"""
import datetime as dt
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.api.main import app  # noqa: E402

CIK_A, CIK_B = "0000000001", "0000000002"
DV = "DATA_VERSION container=api profile=test"


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


def _claim(pid, **kw):
    base = {"proposition_id": pid, "cik": CIK_A, "accession": "0000000001-20-000001", "sent_id": "s1", "t0_date": dt.date(2020, 1, 30),
            "raw_span": "span", "metric_family": "revenue", "metric_text": "revenue", "basis": "GAAP", "target_period": "FY2020Q2",
            "target_period_kind": "explicit", "comparison": "level", "base_period": None, "op": "between", "value": None,
            "low": 10e9, "high": 11e9, "unit": "usd", "conditionality": "unconditional", "unscorable_reason": None,
            "verdict": "fulfilled", "verdict_reason": None, "realized_value": 10.5e9, "base_value": None,
            "fact_accession": "0000000001-20-000009", "fact_filed_date": dt.date(2020, 7, 30), "resolver_version": "resolve-test"}
    base.update(kw)
    return base


@pytest.fixture()
def client(tmp_path, monkeypatch):
    sample = tmp_path / "sample" / "processed"
    _write(sample / "dim_company.parquet", [
        {"cik": CIK_A, "ticker_2015": "AAA", "name_universe": "Company A", "name_sec_now": "Company A Inc", "fye_month": 12, "n_10k": 1, "n_10q": 3, "n_8k": 4},
        {"cik": CIK_B, "ticker_2015": "BBB", "name_universe": None, "name_sec_now": "Company B Inc", "fye_month": 6, "n_10k": 1, "n_10q": 0, "n_8k": 0},
    ])
    _write(sample / "filings.parquet", [{"accession": "0000000001-20-000001", "cik": CIK_A, "form": "8-K",
                                         "filing_date": dt.date(2020, 1, 30), "t0_date": dt.date(2020, 1, 30)}])
    _write(sample / "sentences.parquet", [{"sent_id": "s1", "text": "We expect second quarter revenue of $10 billion to $11 billion."}])
    (tmp_path / "sample" / "SAMPLE.json").write_text('{"source_run_id": "proc_test"}')
    resolved = tmp_path / "out" / "resolve" / "resolved_v0.parquet"
    _write(resolved, [
        _claim("p1"),
        _claim("p2", target_period="FY2020", verdict="indeterminate", verdict_reason="missing_fact", realized_value=None,
               fact_accession=None, fact_filed_date=None),
        _claim("p3", basis="non_GAAP", metric_text="organic revenue", unscorable_reason="non_gaap_basis", verdict=None,
               realized_value=None, fact_accession=None, fact_filed_date=None),
        _claim("p4", metric_family="capex", metric_text="capital expenditures", target_period="FY2020H2", verdict="not_fulfilled",
               realized_value=12e9),
    ])
    preds = tmp_path / "out" / "predict" / "predictions_v0.parquet"
    _write(preds, [{"proposition_id": "p1", "model_id": "llm-test", "predicted_value": 10.8e9, "q10": 10.1e9, "q50": 10.8e9,
                    "q90": 11.6e9, "p_fulfilled": 0.8, "unit": "usd", "created_at": dt.datetime(2020, 1, 30, 22, 0)}])
    monkeypatch.setenv("SAMPLE_DIR", str(sample))
    monkeypatch.setenv("RESOLVED_PATH", str(resolved))
    monkeypatch.setenv("PREDICTIONS_PATH", str(preds))
    monkeypatch.setenv("DATA_VERSION_API", DV)
    return TestClient(app)


def test_companies_list_has_counts_and_data_version(client):
    r = client.get("/companies")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["data_version"] == DV and body["n"] == 2
    a = next(c for c in body["items"] if c["cik"] == CIK_A)
    assert a == {"cik": CIK_A, "ticker": "AAA", "name": "Company A", "fye_month": 12, "n_filings": 8, "n_claims": 4}
    assert "Not investment advice" in body["notice"]


def test_claim_list_and_detail_share_one_shape(client):
    listed = client.get(f"/companies/{CIK_A}/claims").json()
    assert listed["n"] == 4 and listed["note"] is None
    detail = client.get("/claims/p1").json()
    assert detail["data_version"] == DV
    item = next(i for i in listed["items"] if i["claim_id"] == "p1")
    assert item == detail["item"]
    assert set(item) == {"claim_id", "cik", "ticker", "claim", "source", "scorable", "verdict", "actual", "prediction", "resolver_version"}


def test_fulfilled_claim_links_source_and_keeps_prediction_apart_from_actual(client):
    item = client.get("/claims/p1").json()["item"]
    assert item["verdict"] == {"status": "fulfilled", "reason": None}
    assert item["source"]["text"].startswith("We expect second quarter revenue")
    assert item["source"]["form"] == "8-K"
    assert item["source"]["filing_url"] == "https://www.sec.gov/Archives/edgar/data/1/000000000120000001/"
    assert item["actual"]["status"] == "available" and item["actual"]["value"] == 10.5e9
    assert item["actual"]["fact_accession"] == "0000000001-20-000009"
    assert item["prediction"]["status"] == "available" and item["prediction"]["value"] == 10.8e9
    assert item["prediction"]["model_id"] == "llm-test"
    assert item["actual"]["value"] != item["prediction"]["value"]


def test_unscorable_claim_is_returned_with_its_reason(client):
    item = client.get("/claims/p3").json()["item"]
    assert item["scorable"] is False
    assert item["verdict"] == {"status": "not_scored", "reason": "non_gaap_basis"}
    assert item["actual"]["status"] == "not_available"


def test_missing_fact_and_missing_prediction_say_why(client):
    item = client.get("/claims/p2").json()["item"]
    assert item["verdict"] == {"status": "indeterminate", "reason": "missing_fact"}
    assert item["actual"] == {"status": "not_available", "value": None, "base_value": None, "unit": "usd", "fact_accession": None,
                              "reported_on": None, "filing_url": None, "reason": "missing_fact"}
    assert item["prediction"]["status"] == "not_available"
    assert item["prediction"]["reason"] == "no prediction for this claim"


def test_filters_by_metric_and_horizon(client):
    ids = lambda q: sorted(i["claim_id"] for i in client.get(f"/companies/{CIK_A}/claims{q}").json()["items"])  # noqa: E731
    assert ids("?metric=capex") == ["p4"]
    assert ids("?horizon=year") == ["p2"]
    assert ids("?horizon=half") == ["p4"]
    assert ids("?metric=revenue&horizon=quarter") == ["p1", "p3"]


def test_unknown_ids_give_uniform_404(client):
    for path in ("/claims/nope", f"/companies/9999999999/claims"):
        r = client.get(path)
        assert r.status_code == 404
        body = r.json()
        assert body["error"]["status"] == 404 and body["error"]["code"] == "not_found"
        assert body["data_version"] == DV


def test_invalid_filter_gives_uniform_422(client):
    r = client.get(f"/companies/{CIK_A}/claims?metric=eps")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_parameter" and r.json()["data_version"] == DV


def test_without_resolver_output_lists_are_empty_and_say_why(client, monkeypatch, tmp_path):
    monkeypatch.setenv("RESOLVED_PATH", str(tmp_path / "absent.parquet"))
    body = client.get(f"/companies/{CIK_B}/claims").json()
    assert body["n"] == 0 and "resolver output (M2-06) does not exist" in body["note"]
    assert client.get("/claims/p1").status_code == 404
    assert client.get("/companies").json()["items"][0]["n_claims"] == 0


def test_without_predictions_file_every_prediction_is_marked_unavailable(client, monkeypatch, tmp_path):
    monkeypatch.setenv("PREDICTIONS_PATH", str(tmp_path / "absent.parquet"))
    item = client.get("/claims/p1").json()["item"]
    assert item["prediction"]["status"] == "not_available"
    assert "M2-09 not run" in item["prediction"]["reason"]


def test_version_reports_processed_run_and_files(client):
    body = client.get("/version").json()
    assert body["processed_run"] == "proc_test"
    assert body["resolved_file"] is True and body["predictions_file"] is True
