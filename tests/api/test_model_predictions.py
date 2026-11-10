"""The M3-04 predictions in the serving bundle and the API (M3-05.2 and .5, ADR-0021 decision 7). Offline, on the SYNTHETIC label
store of test_bundle.py and a SYNTHETIC predictions table with the columns the M3-04 owner described (src/predict/README.md): one row
per mention keyed by claim_id, value_q10/q50/q90 with interval_level, unit, split, model_source (final or fold_<Y>), as_of and
first_issue_id. The builder refuses a table that touches a held-out or purged claim, and the API shows the model's value and interval
apart from the actual, keeps the base rate as the probability, and still withholds held-out claims."""
import datetime as dt
import hashlib
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from conftest import CIK_A
from test_bundle import FILES, _split, bundle_specs, make_inputs
from test_contract import REQUESTS, _response_schema, _validator
import src.api.bundle as bundle
import src.api.main as main
from src.resolve import split as splitmod

MODEL_VERSION = "m3-04-v0:m304_test_r1"
NOT_COVERED = {"a_gm"}          # pretend v0 does not cover this claim (like the qoq_pct claims of the real table)
LATER_MENTION = ("b01", "b00")  # b01 repeats b00's guidance: it keeps b00's prediction


def prediction_rows() -> list[dict]:
    """A predictions table like the M3-04 v0 one: development claims with a verdict from 2019 (rolling fold of the first issue year)
    and the open claims (final model). p_fulfilled is in the table but must not reach the bundle."""
    specs = {s["pid"]: s for s in bundle_specs()}
    rows = []
    for pid, s in specs.items():
        split = _split(s)
        first = LATER_MENTION[1] if pid == LATER_MENTION[0] else None
        as_of = specs[first]["t0"] if first else s["t0"]
        if pid in NOT_COVERED or s.get("unscorable"):
            continue
        if split == "development" and s["verdict"] in ("fulfilled", "not_fulfilled") and as_of.year >= 2019:
            source = f"fold_{as_of.year}"
        elif split == "live":
            source = "final"
        else:
            continue
        rows.append({"claim_id": pid, "first_issue_id": first, "split": split, "model_source": source,
                     "as_of": dt.datetime.combine(as_of, dt.time(16, 5)), "unit": "percent" if pid == "a_year" else "usd",
                     "value_q10": 9.5e9, "value_q50": 10.4e9, "value_q90": 11.2e9, "interval_level": 0.8, "p_fulfilled": 0.71,
                     "model_version": MODEL_VERSION, "label_run_id": "labels_test_r1"})
    return rows


def write_predictions(path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


@pytest.fixture()
def built_model(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "heldout_access.jsonl")
    inputs = make_inputs(tmp_path / "in")
    preds = tmp_path / "models" / "m304_test_r1" / "predictions.parquet"
    write_predictions(preds, prediction_rows())
    out = tmp_path / "bundle_model"
    meta = bundle.build(inputs["labels"], inputs["processed"], inputs["records"], out, inputs["label_manifest"], include_heldout=True,
                        predictions=preds, model_version=MODEL_VERSION)
    return {"inputs": inputs, "preds": preds, "out": out, "meta": meta, "tmp": tmp_path}


@pytest.fixture()
def model_client(built_model, monkeypatch):
    monkeypatch.setenv("BUNDLE_DIR", str(built_model["out"]))
    for var in ("DATA_VERSION_API", "DATA_NOTICE", "MODEL_VERSION"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PREDICTIONS_PATH", str(built_model["tmp"] / "no_baselines.parquet"))
    monkeypatch.setenv("STAGE_STATUS_DIR", str(built_model["tmp"] / "out"))
    return TestClient(main.app)


def _build(root, rows, **kw):
    """Build a bundle in a fresh folder under `root` from the synthetic label store and the predictions `rows`."""
    root = root / f"try{len(list(root.glob('try*')))}"
    inputs = make_inputs(root / "in")
    preds = root / "p.parquet"
    write_predictions(preds, rows)
    kw.setdefault("model_version", MODEL_VERSION)
    return bundle.build(inputs["labels"], inputs["processed"], inputs["records"], root / "b", inputs["label_manifest"],
                        include_heldout=True, predictions=preds, **kw)


# ---- the builder ----------------------------------------------------------------------------------------------------

def test_bundle_keeps_the_shown_columns_and_records_the_model(built_model):
    rows = prediction_rows()
    t = pq.read_table(built_model["out"] / "predictions.parquet")
    assert t.column_names == bundle.PREDICTION_COLUMNS and "p_fulfilled" not in t.column_names
    assert t.column("claim_id").to_pylist() == sorted(r["claim_id"] for r in rows)
    assert set(t.column("unit").to_pylist()) == {"usd", "pct"}            # "percent" -> the API's "pct"
    assert t.column("as_of").type == pa.date32()
    m = built_model["meta"]["predictions"]
    assert m["model_version"] == MODEL_VERSION and m["rows"] == len(rows)
    assert m["rows_by_split"] == {"development": len(rows) - 1, "live": 1} and m["first_fold_year"] == 2019
    assert m["claims"] == len(rows) - 1                                 # b01 is a later mention of b00
    assert m["input"] == {"predictions.parquet": hashlib.sha256(built_model["preds"].read_bytes()).hexdigest()}
    assert built_model["meta"]["outputs"]["predictions.parquet"] == hashlib.sha256((built_model["out"] / "predictions.parquet").read_bytes()).hexdigest()
    assert f"predictions:{m['input']['predictions.parquet'][:12]}" in built_model["meta"]["data_version"]


def test_bundle_with_predictions_rebuilds_byte_identical(built_model, tmp_path):
    i = built_model["inputs"]
    again = tmp_path / "again"
    bundle.build(i["labels"], i["processed"], i["records"], again, i["label_manifest"], include_heldout=True,
                 predictions=built_model["preds"], model_version=MODEL_VERSION)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    assert {f: sha(again / f) for f in FILES} == {f: sha(built_model["out"] / f) for f in FILES}


def test_bundle_without_predictions_has_an_empty_table(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    i = make_inputs(tmp_path / "in")
    meta = bundle.build(i["labels"], i["processed"], i["records"], tmp_path / "b", i["label_manifest"])
    assert meta["predictions"] is None and pq.read_table(tmp_path / "b" / "predictions.parquet").num_rows == 0
    assert ",predictions:" not in meta["data_version"]


def _edit(pid, **change):
    def f(rows):
        return [{**r, **change} if r["claim_id"] == pid else r for r in rows]
    return f


def _add(pid, split, source, as_of):
    def f(rows):
        return rows + [{**rows[0], "claim_id": pid, "first_issue_id": None, "split": split, "model_source": source,
                        "as_of": dt.datetime.combine(as_of, dt.time())}]
    return f


BAD_TABLES = {
    "a held-out claim": (_add("a_heldout", "heldout", "final", dt.date(2025, 4, 20)), "the heldout claim a_heldout"),
    "a purged claim": (_add("a_purge", "development", "fold_2024", dt.date(2024, 11, 1)), "the purged claim a_purge"),
    "an unknown claim": (_add("zz_unknown", "development", "fold_2020", dt.date(2020, 1, 1)), "not a served claim"),
    "a wrong split": (_edit("a10", split="live"), "development in the label store"),
    "as_of after t0": (_edit("a10", as_of=dt.datetime(2030, 1, 1)), "not point in time"),
    "a live claim from a fold": (_edit("a_open", model_source="fold_2026"), "final model"),
    "the wrong fold year": (_edit("a10", model_source="fold_2018"), "fold of its first issue year"),
    "unordered quantiles": (_edit("a10", value_q10=12e9), "not ordered"),
    "a missing quantile": (_edit("a10", value_q50=None), "missing or not ordered"),
    "a bad level": (_edit("a10", interval_level=80.0), "not between 0 and 1"),
    "an unknown unit": (_edit("a10", unit="eur"), "unknown unit"),
    "a first issue without a row": (_edit("a10", first_issue_id="a00"), "has no row"),
    "a duplicate claim id": (lambda rows: rows + [rows[0]], "duplicate claim_id"),
    "a missing column": (lambda rows: [{k: v for k, v in r.items() if k != "model_source"} for r in rows], "no column"),
    "another model version": (_edit("a10", model_version="m3-04-v0:other_run"), "model_version"),
    "another label store": (lambda rows: [{**r, "label_run_id": "labels_other_r1"} for r in rows], "label_run_id"),
}


def test_builder_accepts_a_table_without_its_own_version_columns(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    rows = [{k: v for k, v in r.items() if k not in ("model_version", "label_run_id")} for r in prediction_rows()]
    assert _build(tmp_path, rows)["predictions"]["rows"] == len(rows)


@pytest.mark.parametrize("name", BAD_TABLES)
def test_builder_refuses_a_bad_predictions_table(name, tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    change, message = BAD_TABLES[name]
    with pytest.raises(bundle.BundleError, match=message):
        _build(tmp_path, change(prediction_rows()))


def test_builder_needs_the_model_version_and_checks_the_published_sha(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    with pytest.raises(bundle.BundleError, match="--model-version"):
        _build(tmp_path, prediction_rows(), model_version=None)
    with pytest.raises(bundle.BundleError, match="published sha256"):
        _build(tmp_path, prediction_rows(), predictions_sha256="0" * 64)
    probe = tmp_path / "probe.parquet"
    write_predictions(probe, prediction_rows())
    good = hashlib.sha256(probe.read_bytes()).hexdigest()   # pyarrow writes the same bytes for the same rows
    assert _build(tmp_path, prediction_rows(), predictions_sha256=good.upper())["predictions"]["rows"] == len(prediction_rows())


def test_cli_predictions_flags(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    i = make_inputs(tmp_path)
    preds = tmp_path / "p.parquet"
    write_predictions(preds, prediction_rows())
    args = ["--labels", str(i["labels"]), "--processed", str(i["processed"]), "--records", *map(str, i["records"]),
            "--out", str(tmp_path / "b"), "--predictions", str(preds), "--model-version", MODEL_VERSION]
    with pytest.raises(SystemExit):   # the published sha256 is required with --predictions (longtimenos, PR #112 review)
        bundle.main(args)
    assert "--predictions-sha256" in capsys.readouterr().err
    sha = hashlib.sha256(preds.read_bytes()).hexdigest()
    assert bundle.main(args + ["--predictions-sha256", sha]) == 0
    assert json.loads(capsys.readouterr().out)["predictions"]["model_version"] == MODEL_VERSION


# ---- the API --------------------------------------------------------------------------------------------------------

def _model(client, pid):
    return client.get(f"/v1/claims/{pid}").json()["item"]["prediction"]["model"]


def test_model_version_comes_from_the_bundle(model_client, monkeypatch):
    assert model_client.get("/v1/health").json()["model_version"] == MODEL_VERSION
    body = model_client.get("/v1/version").json()
    assert body["model_version"] == MODEL_VERSION and body["predictions_file"] is True and MODEL_VERSION in body["note"]
    assert model_client.get("/v1/ready").json()["inputs"]["predictions"]["rows"] == len(prediction_rows())
    monkeypatch.setenv("MODEL_VERSION", "override")
    assert model_client.get("/v1/health").json()["model_version"] == "override"


def test_development_claim_shows_its_out_of_sample_estimate_apart_from_the_actual(model_client):
    item = model_client.get("/v1/claims/a10").json()["item"]
    m = item["prediction"]["model"]
    t0 = next(s["t0"] for s in bundle_specs() if s["pid"] == "a10")
    assert m["status"] == "available" and m["model_version"] == MODEL_VERSION and m["kind"] == "number"
    assert (m["low"], m["value"], m["high"], m["level"], m["unit"]) == (9.5e9, 10.4e9, 11.2e9, 0.8, "usd")
    assert m["fit"] == f"fold_{t0.year}" and "out of sample" in m["note"] and m["as_of"] == t0.isoformat()
    # the folds split by the date the outcome was reported, not by issue date (ADR-0021 review, longtimenos)
    assert f"reported before {t0.year - 1}" in m["note"] and f"reported in {t0.year - 1}" in m["note"] and "issued up to" not in m["note"]
    assert item["actual"]["status"] == "available" and item["actual"]["value"] != m["value"]   # two blocks, never merged


def test_open_claim_and_later_mention(model_client):
    m = _model(model_client, "a_open")
    assert m["status"] == "available" and m["fit"] == "final" and "not reported yet" in m["note"]
    later = _model(model_client, LATER_MENTION[0])
    first_t0 = next(s["t0"] for s in bundle_specs() if s["pid"] == LATER_MENTION[1])
    assert later["first_issue_id"] == LATER_MENTION[1] and later["as_of"] == first_t0.isoformat()
    assert _model(model_client, "a_year")["unit"] == "pct"


@pytest.mark.parametrize("pid,status,reason", [
    ("a_heldout", "withheld", "held-out test claim"),
    ("a_heldout_ind", "not_available", "covers open claims and development claims with a fulfilled"),   # indeterminate: as /v1/predict
    ("a_purge", "not_available", "purged"),
    ("a_unscorable", "not_available", "covers open claims and development claims with a fulfilled"),
    ("a00", "not_available", "issued before 2019"),
    ("a_gm", "not_available", "not predicted by this model version"),
])
def test_claims_without_a_model_row_say_why(model_client, pid, status, reason):
    m = _model(model_client, pid)
    assert m["status"] == status and reason in m["reason"] and m["value"] is None and m["model_version"] is None


def test_predict_keeps_the_base_rate_and_adds_the_outcome(model_client):
    body = model_client.post("/v1/predict", json={"claim_id": "a_open"}).json()
    p = body["prediction"]
    assert body["status"] == "available" and body["model_version"] == MODEL_VERSION
    assert p["kind"] == "probability" and p["method"].startswith("baseline: development base rate") and p["p_fulfilled"] != 0.71
    assert p["outcome"]["status"] == "available" and p["outcome"]["fit"] == "final" and p["outcome"]["value"] == 10.4e9
    purged = model_client.post("/v1/predict", json={"claim_id": "a_purge"}).json()["prediction"]
    assert purged["outcome"]["status"] == "not_available" and "purged" in purged["outcome"]["reason"]


def test_predict_still_withholds_heldout_claims(model_client):
    body = model_client.post("/v1/predict", json={"claim_id": "a_heldout"}).json()
    assert body["status"] == "withheld" and body["prediction"] is None


def test_without_predictions_the_model_block_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    i = make_inputs(tmp_path / "in")
    bundle.build(i["labels"], i["processed"], i["records"], tmp_path / "b", i["label_manifest"])
    monkeypatch.setenv("BUNDLE_DIR", str(tmp_path / "b"))
    for var in ("DATA_VERSION_API", "DATA_NOTICE", "MODEL_VERSION"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PREDICTIONS_PATH", str(tmp_path / "none.parquet"))
    client = TestClient(main.app)
    assert client.get("/v1/health").json()["model_version"] == "baseline"
    m = _model(client, "a10")
    assert m["status"] == "not_available" and m["reason"] == "no M3-04 predictions in this deployment"
    assert client.get("/v1/version").json()["predictions_file"] is False


MODEL_REQUESTS = REQUESTS + [
    ("get", "/v1/claims/{claim_id}", f"/v1/claims/{pid}", None) for pid in ("a10", "a_open", "a_heldout", "a_purge", "a_year")
] + [("post", "/v1/predict", "/v1/predict", {"claim_id": pid}) for pid in ("a10", "a_open", "a_heldout", "a_purge", "a_gm")] + [
    ("get", "/v1/companies/{cik}/claims", f"/v1/companies/{CIK_A}/claims?limit=500", None)]


@pytest.mark.parametrize("method,template,path,body", MODEL_REQUESTS, ids=[f"{m} {p} {b}" for m, _, p, b in MODEL_REQUESTS])
def test_model_bundle_responses_match_contract(model_client, method, template, path, body):
    r = model_client.post(path, json=body) if method == "post" else model_client.get(path)
    errors = sorted(_validator(_response_schema(template, method, r.status_code)).iter_errors(r.json()), key=str)
    assert not errors, "\n".join(f"{list(e.absolute_path)}: {e.message}" for e in errors[:5])
