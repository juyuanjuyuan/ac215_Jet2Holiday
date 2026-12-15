"""Contract 1.6.0 (ADR-0052): `dynamic.events`, what became public for a live claim between its issue date and its current snapshot.

Offline, on the SYNTHETIC label store of test_bundle.py plus a few claims of company A (fiscal year end December) around the live claim
a_open (t0 2026-07-30, target FY2026Q4, dynamic as_of 2026-10-29): a later mention with the same guidance, one with other guidance, one
after as_of, one for another period, one unscorable, a 10-Q before t0 and one inside the window, and a resolved claim whose first-reported
fact was filed inside the window. The API derives the events from the served claims and filings at request time."""
import datetime as dt
import json

import pyarrow.parquet as pq
import pytest

import test_bundle
from conftest import CIK_A, _record
from test_dynamic_families import CONTRACT_REQUESTS, LIVE, _build, _check_contract, _client, dynamic_rows
import src.api.bundle as bundle
import src.api.main as main
from src.resolve import split as splitmod

OPEN = {"verdict": "indeterminate", "reason": "not_yet_reported", "resolved": None}
EXTRA = [
    {"pid": "a_reaff", "cik": CIK_A, "t0": dt.date(2026, 8, 10), "target": "FY2026Q4", **OPEN},            # same guidance
    {"pid": "a_upd", "cik": CIK_A, "t0": dt.date(2026, 9, 15), "target": "FY2026Q4", **OPEN},              # other magnitude
    {"pid": "a_late", "cik": CIK_A, "t0": dt.date(2026, 11, 5), "target": "FY2026Q4", **OPEN},             # after as_of
    {"pid": "a_other", "cik": CIK_A, "t0": dt.date(2026, 8, 20), "target": "FY2027Q1", **OPEN},            # another period
    {"pid": "a_nongaap", "cik": CIK_A, "t0": dt.date(2026, 8, 25), "target": "FY2026Q4", **OPEN,
     "reason": "non_gaap_basis", "unscorable": "non_gaap_basis"},                                            # not scorable
    {"pid": "a_q1", "cik": CIK_A, "t0": dt.date(2026, 5, 6), "target": "FY2026Q2", **OPEN},                # a 10-Q before t0
    {"pid": "a_q2", "cik": CIK_A, "t0": dt.date(2026, 8, 5), "target": "FY2026Q3", **OPEN},                # a 10-Q in the window
    {"pid": "a_res", "cik": CIK_A, "t0": dt.date(2026, 2, 1), "target": "FY2026Q3", "verdict": "fulfilled",
     "resolved": dt.date(2026, 10, 20)},                                                                     # held out; fact filed 10-20
]
TEN_Q = {"a_q1", "a_q2"}


def _acc(pid: str) -> str:
    return f"{CIK_A}-26-{pid}"


def _url(acc: str) -> str:
    return bundle._filing_url(CIK_A, acc)


@pytest.fixture()
def built(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "heldout_access.jsonl")
    base = test_bundle.bundle_specs
    monkeypatch.setattr(test_bundle, "bundle_specs", lambda: base() + EXTRA)

    def record(s):
        rec = _record(s)
        if s["pid"] == "a_upd":
            rec["magnitude"] = {**rec["magnitude"], "low": 11e9, "high": 12e9}
        return rec

    monkeypatch.setattr(test_bundle, "_record", record)
    real = test_bundle.make_inputs

    def make_inputs(root):
        i = real(root)
        path = i["processed"] / "filings.parquet"
        rows = pq.read_table(path).to_pylist()
        for r in rows:
            if r["accession"] in {_acc(p) for p in TEN_Q}:
                r["form"] = "10-Q"
        test_bundle._write(path, rows)
        man = json.loads(i["label_manifest"].read_text())
        man["processed_inputs"]["filings.parquet"] = test_bundle._sha(path)
        i["label_manifest"].write_text(json.dumps(man))
        return i

    monkeypatch.setattr(test_bundle, "make_inputs", make_inputs)
    import test_dynamic_families
    monkeypatch.setattr(test_dynamic_families, "make_inputs", make_inputs)
    meta = _build(tmp_path, dynamic_rows())
    return {"meta": meta, "out": tmp_path / "b", "tmp": tmp_path}


@pytest.fixture()
def client(built, monkeypatch):
    return _client(built["out"], built["tmp"], monkeypatch)


def test_live_claim_lists_reports_and_later_guidance_in_its_window(client):
    events = client.get(f"/v1/claims/{LIVE}").json()["item"]["dynamic"]["events"]
    assert events == [
        {"date": "2026-08-05", "kind": "quarter_reported", "source_id": _acc("a_q2"), "filing_url": _url(_acc("a_q2")), "form": "10-Q",
         "fiscal_period": "Q2"},
        {"date": "2026-08-10", "kind": "guidance_reaffirmed", "source_id": "a_reaff", "filing_url": _url(_acc("a_reaff")), "form": "8-K",
         "fiscal_period": None},
        {"date": "2026-09-15", "kind": "guidance_updated", "source_id": "a_upd", "filing_url": _url(_acc("a_upd")), "form": "8-K",
         "fiscal_period": None},
        {"date": "2026-10-20", "kind": "quarter_reported", "source_id": f"{CIK_A}-fact-a_res", "filing_url": _url(f"{CIK_A}-fact-a_res"),
         "form": None, "fiscal_period": "Q3"},
    ]


def test_predict_repeats_the_events_and_other_claims_have_none(client):
    d = client.get(f"/v1/claims/{LIVE}").json()["item"]["dynamic"]
    assert client.post("/v1/predict", json={"claim_id": LIVE}).json()["dynamic"]["events"] == d["events"]
    for cid in ("a_res", "a05", "a_reaff"):       # held out (withheld), development, live without a dynamic row: no events
        assert client.get(f"/v1/claims/{cid}").json()["item"]["dynamic"]["events"] == []
    assert client.get(f"/v1/claims/{LIVE}").json()["item"]["analyst_probability"].get("events") is None


def test_events_validate_against_the_contract(client):
    _check_contract(client, CONTRACT_REQUESTS)
    assert main.CONTRACT_VERSION == "1.6.0"


@pytest.mark.parametrize("date,fye,form,want", [
    ("2026-03-31", 11, "10-Q", "Q1"),    # McCormick (fiscal year ends November): quarters end Feb, May, Aug
    ("2026-06-25", 11, "10-Q", "Q2"),
    ("2026-10-01", 11, "10-Q", "Q3"),
    ("2026-01-22", 11, "10-K", "FY"),
    ("2026-04-21", 12, None, "Q1"),      # a December year end, form unknown (a fact's filing)
    ("2026-02-10", 12, None, "FY"),
    ("2026-02-10", 12, "10-Q", None),    # a 10-Q right after the year end: not labelled rather than wrong
    ("2026-04-21", None, "10-Q", None),  # no fiscal year end
    ("2026-04-21", 13, "10-Q", None),
])
def test_fiscal_period_counts_quarters_from_the_fiscal_year_end(date, fye, form, want):
    assert main._fiscal_period(date, fye, form) == want


def test_same_guidance_compares_op_and_magnitude():
    r = {"op": "between", "value": None, "low": 13.0, "high": 17.0}
    assert main._same_guidance(dict(r), r)
    assert main._same_guidance({**r, "low": 13.0 + 1e-12}, r)
    assert not main._same_guidance({**r, "low": 12.0}, r)
    assert not main._same_guidance({**r, "op": ">="}, r)
    assert not main._same_guidance({**r, "value": 15.0}, r)
