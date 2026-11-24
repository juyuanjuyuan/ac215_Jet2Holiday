"""Contract 1.2.0 (M4-05): the dynamic probability (M4-11.5) and the family probabilities (M4-15.8) in the serving bundle and the API.
Offline, on the SYNTHETIC label store of test_bundle.py (one live claim, a_open) and SYNTHETIC tables with the columns of
`src/predict/serve.py dynamic` and of M4-15's predict. The builder refuses rows outside the live claims, another label run, two model
versions and impossible values; the API shows both blocks for the live claim, withholds them for held-out claims with a verdict
(ADR-0025), says why they are missing elsewhere, and every response validates against docs/api/openapi.yaml."""
import json
import re

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from conftest import CIK_A
from test_bundle import make_inputs
from test_contract import _response_schema, _validator
import src.api.bundle as bundle
import src.api.main as main
from src.resolve import split as splitmod

LIVE = "a_open"                      # t0 2026-07-30, outcome not reported
DYN_VERSION, FAM_VERSION = "m4-11-b2p:test_bundle", "m4-15-families:test_bundle"
QUARTER_ACC = "0000000011-26-000123"


def dynamic_rows() -> list[dict]:
    """serve.py's table: one row per mention, the M4-11.5 fields, `changes` with the event date (the bundle drops it)."""
    return [{"claim_id": LIVE, "first_issue_id": LIVE, "cik": CIK_A, "kind": "single_quarter", "status": "available", "reason": None,
             "p_fulfilled": 0.83, "horizon": "90", "as_of": "2026-10-29", "expected_release": "2027-02-10", "model": "B2p",
             "model_version": DYN_VERSION, "previous_as_of": "2026-10-22", "previous_horizon": "90", "previous_p_fulfilled": 0.8,
             "changes": json.dumps([{"date": "2026-10-28", "kind": "quarter_reported", "source_id": QUARTER_ACC},
                                    {"date": "2026-10-27", "kind": "guidance_reaffirmed", "source_id": "a23"}]),
             "history": json.dumps([{"as_of": "2026-07-30", "horizon": "t0", "p_fulfilled": 0.78},
                                    {"as_of": "2026-10-22", "horizon": "90", "p_fulfilled": 0.8},
                                    {"as_of": "2026-10-29", "horizon": "90", "p_fulfilled": 0.83}]),
             "released_on": None, "label_run_id": "labels_test_r1"}]


def family_rows(shown: bool = True) -> list[dict]:
    return [{"claim_id": LIVE, "first_issue_id": LIVE, "cik": CIK_A, "family": "revenue", "p_fulfilled": 0.77, "shown": shown,
             "base_rate": 0.8, "base_rate_low": 0.75, "base_rate_high": 0.84, "base_rate_n": 1200, "as_of": "2026-07-30",
             "model_version": FAM_VERSION, "label_run_id": "labels_test_r1"}]


def _table(path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


def _build(root, dyn=None, fam=None, **kw):
    i = make_inputs(root / "in")
    paths = {}
    for name, rows in (("dynamic", dyn), ("families", fam)):
        if rows is not None:
            paths[name] = root / f"{name}.parquet"
            _table(paths[name], rows)
    return bundle.build(i["labels"], i["processed"], i["records"], root / "b", i["label_manifest"], include_heldout=True, **paths, **kw)


@pytest.fixture()
def built(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "heldout_access.jsonl")
    meta = _build(tmp_path, dynamic_rows(), family_rows())
    return {"meta": meta, "out": tmp_path / "b", "tmp": tmp_path}


@pytest.fixture()
def client(built, monkeypatch):
    monkeypatch.setenv("BUNDLE_DIR", str(built["out"]))
    for var in ("DATA_VERSION_API", "DATA_NOTICE", "MODEL_VERSION"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PREDICTIONS_PATH", str(built["tmp"] / "no_baselines.parquet"))
    monkeypatch.setenv("STAGE_STATUS_DIR", str(built["tmp"] / "out"))
    return TestClient(main.app)


def test_bundle_writes_both_tables_and_records_them(built):
    m = built["meta"]
    assert m["dynamic"]["model_version"] == DYN_VERSION and m["dynamic"]["rows_available"] == 1 and m["dynamic"]["display"] == "shown"
    assert m["dynamic"]["horizons"] == {"t0": 0, "90": 1, "30": 0, "7": 0}
    assert m["families"]["model_version"] == FAM_VERSION and m["families"]["families"] == ["revenue"] and m["families"]["shown_rows"] == 1
    assert ",dynamic:" in m["data_version"] and ",families:" in m["data_version"]
    row = pq.read_table(built["out"] / "dynamic.parquet").to_pylist()[0]
    a23 = next(r for r in pq.read_table(built["out"] / "claims.parquet").to_pylist() if r["proposition_id"] == "a23")
    assert json.loads(row["changes"]) == [
        {"kind": "quarter_reported", "source_id": QUARTER_ACC, "filing_url": "https://www.sec.gov/Archives/edgar/data/11/000000001126000123/"},
        {"kind": "guidance_reaffirmed", "source_id": "a23", "filing_url": bundle._filing_url(CIK_A, a23["accession"])}]
    assert pq.read_table(built["out"] / "families.parquet").column("as_of").type == pa.date32()


def test_live_claim_shows_both_blocks_and_predict_repeats_dynamic(client):
    item = client.get(f"/v1/claims/{LIVE}").json()["item"]
    d, f = item["dynamic"], item["family_probability"]
    assert d["status"] == "available" and d["display"] == "shown" and d["p_fulfilled"] == 0.83 and d["horizon"] == "90"
    assert d["model"] == "B2p" and d["model_version"] == DYN_VERSION and d["expected_release"] == "2027-02-10"
    assert d["previous"] == {"as_of": "2026-10-22", "horizon": "90", "p_fulfilled": 0.8}
    assert [h["horizon"] for h in d["history"]] == ["t0", "90", "90"] and [c["kind"] for c in d["changes"]] == ["quarter_reported", "guidance_reaffirmed"]
    assert f["status"] == "available" and f["display"] == "shown" and f["family"] == "revenue" and f["p_fulfilled"] == 0.77
    assert f["base_rate"] == {"p_fulfilled": 0.8, "n": 1200, "interval": {"low": 0.75, "high": 0.84, "level": 0.95, "method": "wilson"}}
    assert f["as_of"] == "2026-07-30" and f["model_version"] == FAM_VERSION
    assert client.post("/v1/predict", json={"claim_id": LIVE}).json()["dynamic"] == d


def test_other_claims_are_withheld_or_say_why(client):
    held = client.get("/v1/claims/a_heldout").json()["item"]
    assert held["dynamic"]["status"] == "withheld" and held["family_probability"]["status"] == "withheld"
    assert client.post("/v1/predict", json={"claim_id": "a_heldout"}).json()["dynamic"]["status"] == "withheld"
    dev = client.get("/v1/claims/a05").json()["item"]
    assert dev["dynamic"]["status"] == "not_available" and "open (live) claims" in dev["dynamic"]["reason"]
    assert dev["family_probability"]["status"] == "not_available" and dev["dynamic"]["p_fulfilled"] is None


def test_every_response_validates_against_the_contract(client):
    for method, template, path, body in [("get", "/v1/claims/{claim_id}", f"/v1/claims/{pid}", None)
                                         for pid in (LIVE, "a_heldout", "a05", "a_purge", "a_unscorable")] + [
            ("get", "/v1/companies/{cik}/claims", f"/v1/companies/{CIK_A}/claims?limit=100", None),
            ("post", "/v1/predict", "/v1/predict", {"claim_id": LIVE}), ("post", "/v1/predict", "/v1/predict", {"claim_id": "a05"})]:
        r = client.request(method.upper(), path, json=body)
        errors = sorted(_validator(_response_schema(template, method, r.status_code)).iter_errors(r.json()), key=str)
        assert not errors, f"{method.upper()} {path}: {errors[0].message}"


def test_display_follows_the_bundle_and_the_family_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    _build(tmp_path, dynamic_rows(), family_rows(shown=False), dynamic_display="reported_only")
    monkeypatch.setenv("BUNDLE_DIR", str(tmp_path / "b"))
    monkeypatch.setenv("PREDICTIONS_PATH", str(tmp_path / "none.parquet"))
    item = TestClient(main.app).get(f"/v1/claims/{LIVE}").json()["item"]
    assert item["dynamic"]["display"] == "reported_only" and item["family_probability"]["display"] == "reported_only"
    # ADR-0043 item 7: a family model that does not beat its base rate gives no probability, only the base rate
    assert item["family_probability"]["p_fulfilled"] is None and item["family_probability"]["base_rate"]["p_fulfilled"] is not None


def test_without_the_tables_the_blocks_say_so(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    meta = _build(tmp_path)
    assert meta["dynamic"] is None and meta["families"] is None
    assert pq.read_table(tmp_path / "b" / "dynamic.parquet").num_rows == 0
    monkeypatch.setenv("BUNDLE_DIR", str(tmp_path / "b"))
    monkeypatch.setenv("PREDICTIONS_PATH", str(tmp_path / "none.parquet"))
    item = TestClient(main.app).get(f"/v1/claims/{LIVE}").json()["item"]
    assert item["dynamic"]["reason"] == "no dynamic probability in this deployment"
    assert item["family_probability"]["reason"] == "no family probabilities in this deployment"


def _edit(**change):
    return lambda rows: [{**rows[0], **change}]


BAD_DYNAMIC = {
    "a development claim": (lambda rows: rows + [{**rows[0], "claim_id": "a05"}], "covers live claims only"),
    "a held-out claim": (lambda rows: [{**rows[0], "claim_id": "a_heldout"}], "covers live claims only"),
    "an unknown claim": (lambda rows: [{**rows[0], "claim_id": "zz"}], "not a served claim"),
    "another label run": (_edit(label_run_id="labels_other"), "the bundle serves"),
    "two model versions": (lambda rows: rows + [{**rows[0], "claim_id": "a05", "model_version": "m4-11-b2p:other"}], "more than one model_version"),
    "a duplicated mention": (lambda rows: rows + rows, "duplicate claim_id"),
    "a probability above 1": (_edit(p_fulfilled=1.2), "p_fulfilled in [0, 1]"),
    "an unknown horizon": (_edit(horizon="60"), "a horizon in"),
    "a snapshot before t0": (_edit(as_of="2026-07-01"), "before the claim's t0"),
    "a bad history entry": (_edit(history=json.dumps([{"as_of": "2026-07-30", "horizon": "t0", "p_fulfilled": 7}])), "history entry"),
    "an unknown change": (_edit(changes=json.dumps([{"kind": "price_moved", "source_id": "x"}])), "change kind"),
}
BAD_FAMILIES = {
    "a held-out claim": (lambda rows: [{**rows[0], "claim_id": "a_heldout"}], "covers live claims only"),
    "a base rate outside its interval": (_edit(base_rate_low=0.81), "does not hold it"),
    "a date after t0": (_edit(as_of="2026-08-01"), "not point in time"),
    "no family": (_edit(family=None), "needs its family"),
}


@pytest.mark.parametrize("case", sorted(BAD_DYNAMIC))
def test_builder_refuses_a_bad_dynamic_table(case, tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    change, message = BAD_DYNAMIC[case]
    with pytest.raises(bundle.BundleError, match=re.escape(message)):
        _build(tmp_path, change(dynamic_rows()))


@pytest.mark.parametrize("case", sorted(BAD_FAMILIES))
def test_builder_refuses_a_bad_families_table(case, tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    change, message = BAD_FAMILIES[case]
    with pytest.raises(bundle.BundleError, match=re.escape(message)):
        _build(tmp_path, fam=change(family_rows()))


def test_builder_checks_the_published_sha256(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    with pytest.raises(bundle.BundleError, match="published sha256"):
        _build(tmp_path, dynamic_rows(), dynamic_sha256="0" * 64)
    with pytest.raises(SystemExit):
        bundle.main(["--labels", "x", "--processed", "y", "--records", "z", "--dynamic", "d.parquet"])   # --dynamic-sha256 missing


def test_a_directional_row_of_a_held_out_claim_is_skipped_and_counted(tmp_path, monkeypatch):
    """M4-15 counts a directional claim open by its directional outcome, which can be open while the claim's row is held-out; the API
    withholds predictions there (ADR-0025), so the builder skips such a directional row and counts it. A revenue row is still refused."""
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    held = {**family_rows()[0], "claim_id": "a_heldout", "family": "directional"}
    meta = _build(tmp_path, fam=family_rows() + [held])
    assert meta["families"]["rows"] == 1 and meta["families"]["directional_rows_not_live_skipped"] == 1
    gone = {**held, "claim_id": "not_in_the_store"}                      # not served (e.g. a bundle built without held-out rows)
    meta = _build(tmp_path / "2", fam=family_rows() + [gone])
    assert meta["families"]["directional_rows_not_live_skipped"] == 1
    with pytest.raises(bundle.BundleError, match="covers live claims only"):
        _build(tmp_path / "3", fam=family_rows() + [{**held, "family": "revenue"}])
