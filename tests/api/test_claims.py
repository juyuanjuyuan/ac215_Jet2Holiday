"""Claim endpoints of src/api (M2-07.4), offline, on a SYNTHETIC inline fixture (test-only, never used for the demo).

Company names, accessions, sentences and numbers below are invented. The fixture covers: a fulfilled claim with an actual and a
prediction, a claim with no first-reported fact, an unscorable (non-GAAP) claim, and a claim without a cached prediction.
"""
import datetime as dt
import json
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


def _res(pid, **kw):
    """One row of resolved_v0.parquet with the real column names (src/resolve/README.md)."""
    base = {"processed_run": "proc_test", "rule_version": "resolve_v0", "proposition_id": pid, "cik": CIK_A,
            "accession": "0000000001-20-000001", "doc_type": "8-K", "t0_date": dt.date(2020, 1, 30), "target_label": "FY2020Q2",
            "comparison_type": "level", "unit": "usd", "op": "between", "magnitude_source": "stated", "conditionality": "unconditional",
            "verdict": "fulfilled", "reason": None, "quantity": "level", "guided_low": 10e9, "guided_high": 11e9, "tolerance": None,
            "realized": 10.5e9, "target_revenue": 10.5e9, "base_revenue": None, "within_range": True, "above_high": False,
            "period_type": "quarter", "period_start": dt.date(2020, 4, 1), "period_end": dt.date(2020, 6, 30), "derived": False,
            "fact_accession": "0000000001-20-000009", "base_fact_accession": None, "resolved_at": dt.date(2020, 7, 30),
            "withdrawal_checked": False}
    base.update(kw)
    return base


def _rec(pid, **kw):
    """One schema-v0 extraction record (the fields the API reads)."""
    rec = {"proposition_id": pid, "cik": CIK_A,
           "source": {"accession": "0000000001-20-000001", "sent_id": "s1", "t0_date": "2020-01-30"},
           "raw_span": "We expect second quarter revenue of $10 billion to $11 billion.",
           "metric": {"family": "revenue", "concept": "revenue", "basis": "GAAP"},
           "target_period": {"label": "FY2020Q2", "kind": "explicit"}, "comparison": {"type": "level", "base_period": None},
           "magnitude": {"op": "between", "value": None, "low": 10e9, "high": 11e9, "unit": "usd", "source": "stated"},
           "conditionality": "unconditional", "unscorable_reason": None}
    rec.update(kw)
    return rec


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
        _res("p1"),
        _res("p2", target_label="FY2020", verdict="indeterminate", reason="not_yet_reported", realized=None, quantity=None,
             fact_accession=None, resolved_at=None),
        _res("p3", verdict="indeterminate", reason="non_gaap_basis", realized=None, quantity=None, fact_accession=None, resolved_at=None),
        _res("p4", target_label="FY2020H2", verdict="not_fulfilled", realized=12e9),
        _res("p5", quantity="yoy_pct", comparison_type="yoy", unit="pct", op=">=", guided_low=5.0, guided_high=None, realized=7.2),
    ])
    records = tmp_path / "records.jsonl"
    records.write_text("\n".join(json.dumps(r) for r in [
        _rec("p1"),
        _rec("p2", target_period={"label": "FY2020", "kind": "explicit"}),
        _rec("p3", metric={"family": "revenue", "concept": "organic revenue", "basis": "non_GAAP"}, unscorable_reason="non_gaap_basis"),
        _rec("p4", metric={"family": "capex", "concept": "capital expenditures", "basis": "GAAP"},
             target_period={"label": "FY2020H2", "kind": "explicit"}),
        _rec("p5", target_period={"label": "FY2020Q3", "kind": "explicit"}, comparison={"type": "yoy", "base_period": "FY2019Q3"},
             magnitude={"op": ">=", "value": 5.0, "low": None, "high": None, "unit": "pct", "source": "stated"}),
    ]) + "\n")
    preds = tmp_path / "out" / "predict" / "baselines_dev.parquet"
    _write(preds, [{"proposition_id": "p1", "b1_p": 1.0, "b1_label": 1, "b2_p": 0.9, "b2_label": 1, "b2_n_train": 21.0,
                    "b3_pred": 10.5e9, "b3_label": 1, "b4_pred": 10.8e9, "b4_label": 1, "b4_n_history": 7, "b4_fallback": False},
                   {"proposition_id": "p4", "b1_p": 1.0, "b1_label": 1, "b2_p": 0.9, "b2_label": 1, "b2_n_train": 21.0,
                    "b3_pred": 11.0e9, "b3_label": 1, "b4_pred": 11.0e9, "b4_label": 1, "b4_n_history": 0, "b4_fallback": True}])
    monkeypatch.setenv("SAMPLE_DIR", str(sample))
    monkeypatch.setenv("RESOLVED_PATH", str(resolved))
    monkeypatch.setenv("EXTRACTIONS_PATH", str(records))
    monkeypatch.setenv("PREDICTIONS_PATH", str(preds))
    monkeypatch.setenv("DATA_VERSION_API", DV)
    return TestClient(app)


def test_companies_list_has_counts_and_data_version(client):
    r = client.get("/companies")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["data_version"] == DV and body["n"] == 2
    a = next(c for c in body["items"] if c["cik"] == CIK_A)
    assert a == {"cik": CIK_A, "ticker": "AAA", "name": "Company A", "fye_month": 12, "n_filings": 8, "n_claims": 5}
    assert "Not investment advice" in body["notice"]


def test_claim_list_and_detail_share_one_shape(client):
    listed = client.get(f"/companies/{CIK_A}/claims").json()
    assert listed["n"] == 5 and listed["note"] is None
    detail = client.get("/claims/p1").json()
    assert detail["data_version"] == DV
    item = next(i for i in listed["items"] if i["claim_id"] == "p1")
    assert item == detail["item"]
    assert set(item) == {"claim_id", "cik", "ticker", "claim", "source", "scorable", "verdict", "actual", "prediction", "dynamic",
                         "analyst_probability", "combined_probability", "family_probability", "resolver_version", "explanation"}


def test_fulfilled_claim_links_source_and_keeps_prediction_apart_from_actual(client):
    item = client.get("/claims/p1").json()["item"]
    v = item["verdict"]
    assert (v["status"], v["reason"], v["source"], v["resolved_at"]) == ("fulfilled", None, "xbrl", item["actual"]["reported_on"])
    # contract 1.4.0: the evidence is the first-reported XBRL fact, linked to its filing (ADR-0032; sample mode has no other source)
    assert v["evidence"] == [{"kind": "xbrl_fact", "accession": "0000000001-20-000009", "sent_id": None, "quote": None, "url": None,
                              "filing_url": "https://www.sec.gov/Archives/edgar/data/1/000000000120000009/", "retrieved_at": None,
                              "content_hash": None}]
    assert v["directional"]["status"] == "not_scored"   # the resolver output has no directional verdict
    assert item["source"]["text"].startswith("We expect second quarter revenue")
    assert item["source"]["form"] == "8-K"
    assert item["source"]["filing_url"] == "https://www.sec.gov/Archives/edgar/data/1/000000000120000001/"
    assert item["actual"]["status"] == "available" and item["actual"]["value"] == 10.5e9
    assert item["actual"]["fact_accession"] == "0000000001-20-000009"
    pred = item["prediction"]
    assert pred["status"] == "available" and pred["source"] == "m2_09_numeric_baselines" and pred["unit"] == "usd"
    by_id = {b["id"]: b for b in pred["baselines"]}
    assert list(by_id) == ["b1", "b2", "b3", "b4"]
    assert by_id["b3"]["value"] == 10.5e9 and by_id["b4"]["value"] == 10.8e9 and by_id["b1"]["p_fulfilled"] == 1.0
    assert by_id["b2"]["note"] == "fit on 21 earlier claims" and by_id["b4"]["note"] == "7 earlier resolved claims of this company"
    assert by_id["b3"]["implied_fulfilled"] is True
    assert item["actual"]["value"] == 10.5e9 and "value" not in pred  # the actual is never inside the prediction block


def test_unscorable_claim_is_returned_with_its_reason(client):
    item = client.get("/claims/p3").json()["item"]
    assert item["scorable"] is False
    v = item["verdict"]
    assert (v["status"], v["reason"], v["source"], v["evidence"], v["resolved_at"]) == ("not_scored", "non_gaap_basis", None, [], None)
    assert item["actual"]["status"] == "not_available"


def test_missing_fact_and_missing_prediction_say_why(client):
    item = client.get("/claims/p2").json()["item"]
    v = item["verdict"]
    assert (v["status"], v["reason"], v["evidence"], v["resolved_at"]) == ("indeterminate", "not_yet_reported", [], None)
    assert item["actual"] == {"status": "not_available", "value": None, "base_value": None, "unit": "usd", "fact_accession": None,
                              "reported_on": None, "filing_url": None, "reason": "not_yet_reported"}
    assert item["prediction"]["status"] == "not_available" and item["prediction"]["baselines"] == []
    assert "was not scored" in item["prediction"]["reason"]


def test_filters_by_metric_and_horizon(client):
    ids = lambda q: sorted(i["claim_id"] for i in client.get(f"/companies/{CIK_A}/claims{q}").json()["items"])  # noqa: E731
    assert ids("?metric=capex") == ["p4"]
    assert ids("?horizon=year") == ["p2"]
    assert ids("?horizon=half") == ["p4"]
    assert ids("?metric=revenue&horizon=quarter") == ["p1", "p3", "p5"]


def test_unknown_ids_give_uniform_404(client):
    for path in ("/claims/nope", "/companies/9999999999/claims"):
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
    assert item["prediction"]["reason"] == "no baselines file (M2-09 not run)"


def test_version_reports_processed_run_and_files(client):
    body = client.get("/version").json()
    assert body["processed_run"] == "proc_test"
    assert body["resolved_file"] is True and body["predictions_file"] is True


def test_claim_fields_come_from_the_record_and_the_numbers_from_the_resolver(client):
    item = client.get("/claims/p5").json()["item"]
    assert item["claim"]["metric_family"] == "revenue" and item["claim"]["base_period"] == "FY2019Q3"
    assert item["claim"]["guidance"] == {"op": ">=", "value": 5.0, "low": None, "high": None, "unit": "pct"}
    assert item["verdict"]["status"] == "fulfilled"
    assert item["actual"]["value"] == 7.2 and item["actual"]["unit"] == "pct"
    assert item["resolver_version"] == "resolve_v0"
    assert client.get("/claims/p1").json()["item"]["actual"]["unit"] == "usd"


def test_list_reports_sample_sizes_and_filters_scored_claims(client):
    body = client.get(f"/companies/{CIK_A}/claims").json()
    assert body["counts"] == {"propositions": 5, "scored": 3, "by_status": {"fulfilled": 2, "not_fulfilled": 1, "indeterminate": 1, "not_scored": 1}}
    scored = client.get(f"/companies/{CIK_A}/claims?scored=true").json()
    assert sorted(i["claim_id"] for i in scored["items"]) == ["p1", "p4", "p5"]
    assert scored["counts"]["propositions"] == 5
    unscored = client.get(f"/companies/{CIK_A}/claims?scored=false").json()
    assert sorted(i["claim_id"] for i in unscored["items"]) == ["p2", "p3"]


def test_without_the_record_file_the_verdict_stays_and_the_claim_text_is_empty(client, monkeypatch, tmp_path):
    monkeypatch.setenv("EXTRACTIONS_PATH", str(tmp_path / "absent.jsonl"))
    item = client.get("/claims/p1").json()["item"]
    assert item["verdict"]["status"] == "fulfilled" and item["actual"]["value"] == 10.5e9
    assert item["claim"]["metric_family"] is None and item["source"]["sent_id"] is None


def test_baseline_fallback_is_flagged(client):
    pred = client.get("/claims/p4").json()["item"]["prediction"]
    b4 = next(b for b in pred["baselines"] if b["id"] == "b4")
    assert b4["note"] == "too little company history: falls back to the guidance midpoint"


def test_reasons_for_claims_without_a_baseline_row():
    from src.api.main import _prediction_block

    def row(t0, verdict="fulfilled", unscorable=None):
        return {"proposition_id": "x", "t0_date": t0, "actual_unit": "usd", "unit": "usd", "verdict": verdict, "unscorable_reason": unscorable,
                "verdict_reason": None, "fact_filed_date": None}
    assert "held-out" in _prediction_block(row(dt.date(2025, 2, 1)), {})["reason"]
    assert "was not scored" in _prediction_block(row(dt.date(2020, 2, 1), verdict="indeterminate"), {})["reason"]
    assert "was not scored" in _prediction_block(row(dt.date(2020, 2, 1), unscorable="non_gaap_basis"), {})["reason"]
    assert "before 2018" in _prediction_block(row(dt.date(2016, 2, 1)), {})["reason"]
    assert "mentioned more than once" in _prediction_block(row(dt.date(2020, 2, 1)), {})["reason"]
    assert _prediction_block(row(dt.date(2020, 2, 1)), None)["reason"] == "no baselines file (M2-09 not run)"
