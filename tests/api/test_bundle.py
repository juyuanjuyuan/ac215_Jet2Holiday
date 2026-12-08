"""The serving bundle (src/api/bundle.py) and the API in label-store mode (M3-05.2). Offline, on a SYNTHETIC label store built from
the conftest.py specs: the builder never reads a held-out row, rebuilds byte-identical, checks its inputs against the label store's
manifest, and the API serves the same claim items as in sample mode, minus the held-out claims."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from conftest import CIK_A, CIK_B, CIK_C, _record, _resolver_row, _write, claim_specs
from test_contract import REQUESTS, _response_schema, _validator
import src.api.bundle as bundle
import src.api.main as main
from src.api.rows import FLAT_COLUMNS, FlatRow
from src.resolve import split as splitmod

HELD_OUT_IDS = {"a_heldout", "a_heldout_ind"}
FILES = ("claims.parquet", "companies.parquet", "filings.parquet", "predictions.parquet", "dynamic.parquet", "families.parquet",
         "analyst.parquet", "combined.parquet", "ladder.json", "calibration.json", "explanations.jsonl", "published.parquet", "bundle.json")


def bundle_specs() -> list[dict]:
    """The conftest claims plus a second held-out row: issued in 2025, indeterminate for a reason other than `not_yet_reported`."""
    return claim_specs() + [{"pid": "a_heldout_ind", "cik": CIK_A, "t0": dt.date(2025, 5, 1), "resolved": None, "target": "FY2025Q2",
                             "verdict": "indeterminate", "reason": "fact_missing"}]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _split(s: dict) -> str:
    return splitmod.split_of(s["t0"], s["resolved"], s.get("reason"))


def make_inputs(root: Path) -> dict:
    """A synthetic label store (label_store_v1 columns the builder reads), its manifest, processed tables and records file."""
    specs = bundle_specs()
    labels = root / "labels" / "labels.parquet"
    _write(labels, [{**_resolver_row(s), "label_run_id": "labels_test_r1", "schema_version": "label_store_v1",
                     "extraction_run": "ext_test", "split": _split(s)} for s in specs])
    processed = root / "processed"
    _write(processed / "dim_company.parquet", [
        {"cik": c, "ticker_2015": t, "name_universe": f"Company {t}", "name_sec_now": None, "fye_month": 12, "n_10k": 1, "n_10q": 3,
         "n_8k": 4, "ff12": "BusEq", "inclusion_prob": p, "sic": "3571"}
        for c, t, p in ((CIK_A, "AAA", 1.0), (CIK_B, "BBB", 0.25), (CIK_C, "CCC", 0.5))])
    _write(processed / "filings.parquet", [{"accession": f"{s['cik']}-{s['t0'].year % 100:02d}-{s['pid']}", "cik": s["cik"], "form": "8-K",
                                            "filing_date": s["t0"], "t0_date": s["t0"], "in_scope": True} for s in specs])
    records = root / "extractions" / "ext_test" / "shard_1.records.jsonl"
    records.parent.mkdir(parents=True)
    records.write_text("\n".join(json.dumps(_record(s)) for s in specs) + "\n")
    totals = {w: sum(_split(s) == w for s in specs) for w in splitmod.SPLITS}
    manifest = root / "labels" / "manifest.json"
    manifest.write_text(json.dumps({
        "label_run_id": "labels_test_r1", "outputs": {"labels.parquet": _sha(labels)},
        "processed_inputs": {"dim_company.parquet": _sha(processed / "dim_company.parquet"),
                             "filings.parquet": _sha(processed / "filings.parquet")},
        "extraction_inputs": {"ext_test": {"shard_1.records.jsonl": _sha(records)}},
        "split_by_verdict": {w: {"total": totals[w]} for w in ("development", "purged", "live")} | {"heldout": {"total": totals["heldout"]}},
    }))
    return {"labels": labels, "processed": processed, "records": [records], "label_manifest": manifest}


@pytest.fixture()
def built(tmp_path, monkeypatch):
    log = tmp_path / "heldout_access.jsonl"
    monkeypatch.setattr(splitmod, "ACCESS_LOG", log)
    inputs = make_inputs(tmp_path / "in")
    out = tmp_path / "bundle"
    meta = bundle.build(inputs["labels"], inputs["processed"], inputs["records"], out, inputs["label_manifest"])
    return {"inputs": inputs, "out": out, "meta": meta, "log": log, "tmp": tmp_path}


@pytest.fixture()
def bundle_client(built, monkeypatch):
    monkeypatch.setenv("BUNDLE_DIR", str(built["out"]))
    monkeypatch.delenv("DATA_VERSION_API", raising=False)
    monkeypatch.delenv("DATA_NOTICE", raising=False)
    monkeypatch.delenv("MODEL_VERSION", raising=False)
    monkeypatch.setenv("PREDICTIONS_PATH", str(built["tmp"] / "no_baselines.parquet"))
    monkeypatch.setenv("STAGE_STATUS_DIR", str(built["tmp"] / "out"))
    return TestClient(main.app)


# ---- the builder ----------------------------------------------------------------------------------------------------

def test_cloud_run_image_copies_every_bundle_file(built):
    """deploy/cloudrun/Dockerfile copies every file the builder writes; a missing one makes the API serve that block as not available
    (revision claimledger-api-00008-grw of 2026-11-24 lacked dynamic.parquet and families.parquet; M4-11.6 adds analyst.parquet and
    combined.parquet)."""
    dockerfile = (Path(__file__).resolve().parents[2] / "deploy" / "cloudrun" / "Dockerfile").read_text()
    copy = " ".join(re.findall(r"(?ms)^COPY [^\n]*out/api_bundle/.*?/srv/data/bundle/", dockerfile))
    written = {p.name for p in built["out"].iterdir()}
    assert written == set(FILES)
    assert written <= set(re.findall(r"out/api_bundle/([\w.]+)", copy))



def test_gke_bundle_image_copies_every_bundle_file(built):
    """deploy/gke/bundle.Dockerfile (M5-01, the bundle image of the GKE init container) copies the same files as the Cloud Run image."""
    dockerfile = (Path(__file__).resolve().parents[2] / "deploy" / "gke" / "bundle.Dockerfile").read_text()
    copy = " ".join(re.findall(r"(?ms)^COPY [^\n]*out/api_bundle/.*?/bundle/", dockerfile))
    assert {p.name for p in built["out"].iterdir()} <= set(re.findall(r"out/api_bundle/([\w.]+)", copy))

def test_bundle_serves_no_heldout_row(built):
    t = pq.read_table(built["out"] / "claims.parquet")
    ids = set(t.column("proposition_id").to_pylist())
    assert ids == {s["pid"] for s in bundle_specs()} - HELD_OUT_IDS
    assert t.column_names == FLAT_COLUMNS + ["split", "extraction_run"]
    for row in t.to_pylist():
        if row["t0_date"] >= splitmod.HELDOUT_START:
            assert row["split"] == "live" and row["verdict_reason"] == splitmod.OPEN_REASON
    meta = built["meta"]
    assert meta["heldout_rows_read"] == 0 and meta["served_splits"] == ["development", "purged", "live"]
    assert meta["rows_by_split"] == {"development": len(ids) - 2, "purged": 1, "live": 1}
    assert not built["log"].exists()   # read_split logs every held-out read; there was none


def test_builder_never_asks_for_the_heldout_split(monkeypatch, tmp_path):
    asked = []
    real = splitmod.read_split

    def spy(path, which, **kw):
        asked.append(which)
        return real(path, which, **kw)
    monkeypatch.setattr(splitmod, "read_split", spy)
    inputs = make_inputs(tmp_path)
    bundle.build(inputs["labels"], inputs["processed"], inputs["records"], tmp_path / "b")
    assert asked == ["development", "purged", "live"]


def test_rebuild_is_byte_identical(built, tmp_path):
    i = built["inputs"]
    again = tmp_path / "again"
    bundle.build(i["labels"], i["processed"], i["records"], again, i["label_manifest"])
    assert {f: _sha(again / f) for f in FILES} == {f: _sha(built["out"] / f) for f in FILES}


def test_bundle_tables_and_manifest(built):
    meta, out = built["meta"], built["out"]
    assert meta["label_run_id"] == "labels_test_r1" and meta["processed_run"] == "proc_test"
    assert meta["outputs"] == {f: _sha(out / f) for f in FILES[:-1]}
    assert meta["inputs"]["records"] == {"ext_test/shard_1.records.jsonl": _sha(built["inputs"]["records"][0])}
    assert "labels:labels_test_r1@" in meta["data_version"] and f"bundle={bundle.BUNDLE_VERSION}@" in meta["data_version"]
    assert "held out" in meta["notice"]
    cos = pq.read_table(out / "companies.parquet").to_pylist()
    assert [c["cik"] for c in cos] == [CIK_A, CIK_B, CIK_C] and set(cos[0]) == set(bundle.COMPANY_COLUMNS)
    filings = pq.read_table(out / "filings.parquet").column("accession").to_pylist()
    assert filings == sorted(filings) and not any(a.endswith(tuple(HELD_OUT_IDS)) for a in filings)


def test_text_is_the_records_raw_span(built):
    rows = {r["proposition_id"]: r for r in pq.read_table(built["out"] / "claims.parquet").to_pylist()}
    assert rows["a00"]["raw_span"] == "SECRET SENTENCE a00: we expect revenue of $10 billion to $11 billion."
    assert rows["a_unscorable"]["unscorable_reason"] == "non_gaap_basis" and rows["a_gm"]["metric_family"] == "gross_margin"


def test_builder_stops_on_inputs_that_do_not_match(tmp_path):
    i = make_inputs(tmp_path)
    with i["records"][0].open("a") as f:
        f.write("\n")
    with pytest.raises(bundle.BundleError, match="does not match the label store manifest"):
        bundle.build(i["labels"], i["processed"], i["records"], tmp_path / "b", i["label_manifest"])


def test_builder_stops_on_wrong_split_totals(tmp_path):
    i = make_inputs(tmp_path)
    m = json.loads(i["label_manifest"].read_text())
    m["split_by_verdict"]["purged"]["total"] = 99
    i["label_manifest"].write_text(json.dumps(m))
    with pytest.raises(bundle.BundleError, match="rows by split"):
        bundle.build(i["labels"], i["processed"], i["records"], tmp_path / "b", i["label_manifest"])


def test_builder_stops_on_a_missing_or_duplicate_record(tmp_path):
    i = make_inputs(tmp_path)
    lines = i["records"][0].read_text().splitlines()
    i["records"][0].write_text("\n".join(lines[1:]) + "\n")
    with pytest.raises(bundle.BundleError, match="no extraction record"):
        bundle.build(i["labels"], i["processed"], i["records"], tmp_path / "b")
    i["records"][0].write_text("\n".join(lines + lines[:1]) + "\n")
    with pytest.raises(bundle.BundleError, match="more than one record"):
        bundle.build(i["labels"], i["processed"], i["records"], tmp_path / "b")


def test_cli_prints_the_summary(tmp_path, capsys):
    i = make_inputs(tmp_path)
    args = ["--labels", str(i["labels"]), "--label-manifest", str(i["label_manifest"]), "--processed", str(i["processed"]),
            "--records", *map(str, i["records"]), "--out", str(tmp_path / "b")]
    assert bundle.main(args) == 0
    assert json.loads(capsys.readouterr().out)["rows_by_split"]["live"] == 1


def test_flat_row_reads_like_a_dict():
    r = FlatRow._make(range(len(FLAT_COLUMNS)))
    assert r["proposition_id"] == 0 and r[1] == 1 and r.cik == 1 and r["resolver_version"] == FLAT_COLUMNS.index("resolver_version")
    assert r["content_hash"] == len(FLAT_COLUMNS) - 1


# ---- the API in label-store mode ------------------------------------------------------------------------------------

def test_heldout_claims_are_not_served(bundle_client):
    for pid in HELD_OUT_IDS:
        assert bundle_client.get(f"/v1/claims/{pid}").status_code == 404
        assert bundle_client.post("/v1/predict", json={"claim_id": pid}).status_code == 404
    ids = {i["claim_id"] for i in bundle_client.get(f"/v1/companies/{CIK_A}/claims?limit=500").json()["items"]}
    assert not ids & HELD_OUT_IDS and "a_open" in ids and "a_purge" in ids


def test_claim_items_equal_sample_mode(v1_client, bundle_client):
    """The bundle runs the sample mode's join offline, so a claim item is the same, except the text (sample mode prefers the
    sentences table) and the baseline block's reason (no M2-09 baselines for a label store)."""
    for pid in ("a00", "a05", "a_open", "a_unscorable", "a_purge", "a_gm", "b_year"):
        s, b = v1_client.get(f"/v1/claims/{pid}").json()["item"], bundle_client.get(f"/v1/claims/{pid}").json()["item"]
        for item in (s, b):
            item["source"].pop("text")
            item.pop("prediction")
        assert s == b, pid
    item = bundle_client.get("/v1/claims/a00").json()["item"]
    assert item["source"]["text"].startswith("SECRET SENTENCE a00:")
    assert "M3-04" in item["prediction"]["reason"]


def test_companies_and_ledger(bundle_client):
    served = [s for s in claim_specs() if s["pid"] not in HELD_OUT_IDS]
    body = bundle_client.get("/v1/companies").json()
    counts = {c["cik"]: c["n_claims"] for c in body["items"]}
    assert counts == {CIK_A: sum(s["cik"] == CIK_A for s in served), CIK_B: sum(s["cik"] == CIK_B for s in served), CIK_C: 0}
    ledger = bundle_client.get(f"/v1/companies/{CIK_A}/ledger").json()
    assert "unweighted" in ledger["peer_group"]
    q = next(r for r in ledger["rows"] if r["metric_family"] == "revenue" and r["horizon"] == "quarter")
    own = [s for s in served if s["cik"] == CIK_A and s.get("family", "revenue") == "revenue" and s["target"][-2] == "Q"
           and s["verdict"] in ("fulfilled", "not_fulfilled") and not s.get("unscorable")]
    peer = [s for s in served if s["cik"] == CIK_B and s["target"][-2] == "Q" and s["verdict"] in ("fulfilled", "not_fulfilled")]
    assert (q["n_scored"], q["n_fulfilled"]) == (len(own), sum(s["verdict"] == "fulfilled" for s in own))
    assert (q["peer"]["n_companies"], q["peer"]["n_scored"]) == (1, len(peer))
    assert q["peer"]["n_fulfilled"] == sum(s["verdict"] == "fulfilled" for s in peer)


def test_versions_notice_ready_and_version(bundle_client, built, monkeypatch):
    meta = built["meta"]
    assert bundle_client.get("/v1/health").json()["data_version"] == meta["data_version"]
    assert bundle_client.get("/v1/companies").json()["notice"].startswith(meta["notice"])
    ready = bundle_client.get("/v1/ready").json()
    assert ready["ready"] is True and ready["inputs"]["resolved"]["rows"] == meta["rows"]
    assert ready["inputs"]["sentences"]["available"] is False and ready["inputs"]["bundle"]["available"] is True
    version = bundle_client.get("/v1/version").json()
    assert version["processed_run"] == "proc_test" and version["resolved_file"] is True and "labels_test_r1" in version["note"]
    (built["out"] / "claims.parquet").unlink()
    assert bundle_client.get("/v1/ready").status_code == 503


def test_predict_on_open_claim_uses_served_rows(bundle_client):
    body = bundle_client.post("/v1/predict", json={"claim_id": "a_open"}).json()
    assert body["status"] == "available" and body["prediction"]["kind"] == "probability"


def test_startup_loads_the_bundle(built, monkeypatch):
    monkeypatch.setenv("BUNDLE_DIR", str(built["out"]))
    main._index_cache.clear()
    with TestClient(main.app):
        assert len(main._index_cache["by_pid"]) == built["meta"]["rows"]


@pytest.mark.parametrize("method,template,path,body", REQUESTS, ids=[f"{m} {p}" for m, _, p, _ in REQUESTS])
def test_bundle_responses_match_contract(bundle_client, method, template, path, body):
    r = bundle_client.post(path, json=body) if method == "post" else bundle_client.get(path)
    errors = sorted(_validator(_response_schema(template, method, r.status_code)).iter_errors(r.json()), key=str)
    assert not errors, "\n".join(f"{list(e.absolute_path)}: {e.message}" for e in errors[:5])


# ---- held-out claims served (bundle.py --include-heldout, ADR-0025) ---------------------------------------------------

@pytest.fixture()
def built_heldout(tmp_path, monkeypatch):
    log = tmp_path / "heldout_access.jsonl"
    monkeypatch.setattr(splitmod, "ACCESS_LOG", log)
    inputs = make_inputs(tmp_path / "in")
    out = tmp_path / "bundle_heldout"
    meta = bundle.build(inputs["labels"], inputs["processed"], inputs["records"], out, inputs["label_manifest"], include_heldout=True)
    return {"inputs": inputs, "out": out, "meta": meta, "log": log, "tmp": tmp_path}


@pytest.fixture()
def heldout_client(built_heldout, monkeypatch):
    monkeypatch.setenv("BUNDLE_DIR", str(built_heldout["out"]))
    for var in ("DATA_VERSION_API", "DATA_NOTICE", "MODEL_VERSION"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PREDICTIONS_PATH", str(built_heldout["tmp"] / "no_baselines.parquet"))
    monkeypatch.setenv("STAGE_STATUS_DIR", str(built_heldout["tmp"] / "out"))
    return TestClient(main.app)


def test_include_heldout_serves_them_and_logs_the_read(built_heldout):
    ids = set(pq.read_table(built_heldout["out"] / "claims.parquet").column("proposition_id").to_pylist())
    assert ids == {s["pid"] for s in bundle_specs()}
    meta = built_heldout["meta"]
    assert meta["served_splits"] == ["development", "purged", "live", "heldout"]
    assert meta["heldout_rows_read"] == meta["rows_by_split"]["heldout"] == len(HELD_OUT_IDS)
    assert "ADR-0025" in meta["heldout_read_purpose"] and "must not be used to build or tune a model" in meta["notice"]
    lines = [json.loads(x) for x in built_heldout["log"].read_text().splitlines()]
    assert len(lines) == 1 and lines[0]["rows"] == len(HELD_OUT_IDS) and lines[0]["purpose"] == bundle.HELDOUT_PURPOSE


def test_include_heldout_asks_read_split_for_a_final_evaluation_read(monkeypatch, tmp_path):
    calls = []
    real = splitmod.read_split

    def spy(path, which, **kw):
        calls.append((which, kw.get("final_evaluation", False), kw.get("purpose", "")))
        return real(path, which, **kw)
    monkeypatch.setattr(splitmod, "read_split", spy)
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    inputs = make_inputs(tmp_path)
    bundle.build(inputs["labels"], inputs["processed"], inputs["records"], tmp_path / "b", include_heldout=True)
    assert [c[0] for c in calls] == ["development", "purged", "live", "heldout"]
    assert calls[-1][1:] == (True, bundle.HELDOUT_PURPOSE) and not any(c[1] for c in calls[:-1])


def test_cli_include_heldout_flag(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    i = make_inputs(tmp_path)
    args = ["--labels", str(i["labels"]), "--processed", str(i["processed"]), "--records", *map(str, i["records"]),
            "--out", str(tmp_path / "b"), "--include-heldout"]
    assert bundle.main(args) == 0
    assert json.loads(capsys.readouterr().out)["served_splits"][-1] == "heldout"


def test_heldout_claims_shown_with_predictions_withheld(heldout_client):
    item = heldout_client.get("/v1/claims/a_heldout").json()["item"]
    assert item["verdict"]["status"] == "fulfilled"
    assert item["prediction"]["status"] == "not_available" and "held-out" in item["prediction"]["reason"]
    body = heldout_client.post("/v1/predict", json={"claim_id": "a_heldout"}).json()
    assert body["status"] == "withheld" and body["prediction"] is None
    ids = {i["claim_id"] for i in heldout_client.get(f"/v1/companies/{CIK_A}/claims?limit=500").json()["items"]}
    assert HELD_OUT_IDS <= ids


def test_heldout_notes(heldout_client, built_heldout):
    assert "ADR-0025" in heldout_client.get(f"/v1/companies/{CIK_A}/ledger").json()["note"]
    assert "ADR-0025" in heldout_client.get("/v1/version").json()["note"]
    assert heldout_client.get("/v1/companies").json()["notice"].startswith(built_heldout["meta"]["notice"])


def test_ledger_note_without_heldout_does_not_mention_it(bundle_client):
    assert "ADR-0025" not in bundle_client.get(f"/v1/companies/{CIK_A}/ledger").json()["note"]


@pytest.mark.parametrize("method,template,path,body", REQUESTS, ids=[f"{m} {p}" for m, _, p, _ in REQUESTS])
def test_heldout_bundle_responses_match_contract(heldout_client, method, template, path, body):
    r = heldout_client.post(path, json=body) if method == "post" else heldout_client.get(path)
    errors = sorted(_validator(_response_schema(template, method, r.status_code)).iter_errors(r.json()), key=str)
    assert not errors, "\n".join(f"{list(e.absolute_path)}: {e.message}" for e in errors[:5])
