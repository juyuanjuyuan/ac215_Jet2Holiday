"""Contract 1.5.0 (ADR-0051): `dynamic.published`, the probabilities earlier weekly serving runs published for a live claim.

Offline, on the SYNTHETIC label store of test_bundle.py (one live claim a_open, t0 2026-07-30; a held-out claim a_heldout; a development
claim a05) and SYNTHETIC serving-run folders with the dynamic table's columns. The builder checks each run's table against its
manifest, keeps a point only for a claim served as live now, before its current probability and not before t0, keeps the first
publication of a date published twice (a same-day rerun replaces its run), and counts republished values that moved. The API serves the points on the live claim only, never on a held-out claim (ADR-0025)."""
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from conftest import CIK_A
from test_dynamic_families import (CONTRACT_REQUESTS, DYN_VERSION, LIVE, _build, _check_contract, _client, analyst_rows,
                                   combined_rows, dynamic_rows)
import src.api.bundle as bundle
from src.resolve import split as splitmod


def run_row(claim_id: str, as_of: str, p: float, horizon: str = "90", status: str = "available") -> dict:
    """A row of an earlier run's predictions_dynamic.parquet (serve.py dynamic's columns)."""
    return {**dynamic_rows()[0], "claim_id": claim_id, "first_issue_id": claim_id, "status": status, "as_of": as_of,
            "p_fulfilled": p if status == "available" else None, "horizon": horizon if status == "available" else None}


def serving_run(root, run_id: str, rows: list[dict], sha: str | None = None):
    """An earlier serving run's folder: manifest.json (run_id, the table's sha256 under files) and predictions_dynamic.parquet."""
    d = root / run_id
    d.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(rows), d / "predictions_dynamic.parquet")
    files = {"predictions_dynamic.parquet": {"sha256": sha or bundle.sha256(d / "predictions_dynamic.parquet")}}
    (d / "manifest.json").write_text(json.dumps({"run_id": run_id, "files": files}))
    return d


def earlier_runs(root) -> list:
    """Five earlier runs: two kept points for a_open (10-15, first published by 10-15_r1 and republished, moved, on 10-23; 10-22,
    where the same-day rerun r2 replaces r1), and one point of each dropped kind."""
    return [
        serving_run(root, "serving_20261015_r1", [run_row(LIVE, "2026-10-15", 0.79),
                                                  run_row("a_heldout", "2026-10-15", 0.5),     # held out now: never served
                                                  run_row("a05", "2026-10-15", 0.4),           # development: not live
                                                  run_row(LIVE, "2026-07-01", 0.7, "t0"),      # before t0 (2026-07-30)
                                                  run_row("a_open", "2026-10-08", 0.0, status="not_available")]),
        serving_run(root, "serving_20261022_r1", [run_row(LIVE, "2026-10-22", 0.8)]),
        serving_run(root, "serving_20261022_r2", [run_row(LIVE, "2026-10-22", 0.81)]),
        serving_run(root, "serving_20261023_r1", [run_row(LIVE, "2026-10-15", 0.75)]),   # a later recomputation of 10-15: not shown
        serving_run(root, "serving_20261029_r1", [run_row(LIVE, "2026-10-29", 0.84)]),   # the current as_of: not repeated
    ]


@pytest.fixture()
def built(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "heldout_access.jsonl")
    runs = earlier_runs(tmp_path / "runs")
    meta = _build(tmp_path, dynamic_rows(), None, analyst_rows(), combined_rows(), published=list(reversed(runs)))
    return {"meta": meta, "out": tmp_path / "b", "tmp": tmp_path}


@pytest.fixture()
def client(built, monkeypatch):
    return _client(built["out"], built["tmp"], monkeypatch)


def test_bundle_keeps_published_points_of_live_claims_only(built):
    rows = pq.read_table(built["out"] / "published.parquet").to_pylist()
    assert rows == [
        {"claim_id": LIVE, "as_of": "2026-10-15", "horizon": "90", "p_fulfilled": 0.79, "model_version": DYN_VERSION,
         "serving_run": "serving_20261015_r1"},
        {"claim_id": LIVE, "as_of": "2026-10-22", "horizon": "90", "p_fulfilled": 0.81, "model_version": DYN_VERSION,
         "serving_run": "serving_20261022_r2"}]
    assert pq.read_table(built["out"] / "published.parquet").schema == bundle.PUBLISHED_SCHEMA
    m = built["meta"]["published"]
    assert m["points"] == 2 and m["claims"] == 1
    assert m["dropped"] == {"not_available": 1, "not_live_now": 2, "no_current_probability": 0, "not_before_current": 1,
                            "before_t0": 1, "replaced_by_same_day_rerun": 1, "republished_by_later_run": 1}
    assert m["republished_value_moved"] == 2 and m["current_value_moved"] == 1
    assert list(m["runs"]) == ["serving_20261015_r1", "serving_20261022_r1", "serving_20261022_r2", "serving_20261023_r1",
                               "serving_20261029_r1"]
    assert m["runs"]["serving_20261023_r1"]["points_kept"] == 0
    assert m["runs"]["serving_20261022_r2"]["points_kept"] == 1 and m["runs"]["serving_20261022_r1"]["points_kept"] == 0
    assert m["runs"]["serving_20261015_r1"]["as_of"] == ["2026-07-01", "2026-10-15"]
    assert "published.parquet" in built["meta"]["outputs"] and ",published_runs:5" in built["meta"]["data_version"]


def test_live_claim_serves_its_published_points(client):
    d = client.get(f"/v1/claims/{LIVE}").json()["item"]["dynamic"]
    assert d["status"] == "available" and d["as_of"] == "2026-10-29" and d["p_fulfilled"] == 0.83
    assert [(p["as_of"], p["p_fulfilled"], p["serving_run"]) for p in d["published"]] == [
        ("2026-10-15", 0.79, "serving_20261015_r1"), ("2026-10-22", 0.81, "serving_20261022_r2")]
    assert client.post("/v1/predict", json={"claim_id": LIVE}).json()["dynamic"] == d


def test_held_out_and_development_claims_have_no_published_points(client):
    held = client.get("/v1/claims/a_heldout").json()["item"]["dynamic"]
    assert held["status"] == "withheld" and held["published"] == [] and held["p_fulfilled"] is None
    assert client.post("/v1/predict", json={"claim_id": "a_heldout"}).json()["dynamic"]["published"] == []
    assert client.get("/v1/claims/a05").json()["item"]["dynamic"]["published"] == []


def test_only_dynamic_has_published(client):
    item = client.get(f"/v1/claims/{LIVE}").json()["item"]
    assert "published" not in item["analyst_probability"] and "published" not in item["combined_probability"]
    typed = client.post("/v1/predict", json={"cik": CIK_A, "metric_family": "revenue", "target_period": "FY2026Q4",
                                             "comparison": "yoy_pct", "guidance": {"op": ">=", "value": 5.0, "unit": "pct"}})
    assert typed.json()["dynamic"]["published"] == [] and "published" not in typed.json()["analyst_probability"]


def test_every_response_validates_against_the_contract(client):
    _check_contract(client, CONTRACT_REQUESTS)


def test_a_bundle_without_the_file_serves_an_empty_list(built, monkeypatch):
    """A bundle built before 1.5.0 has no published.parquet: the API still answers, with no points."""
    (built["out"] / "published.parquet").unlink()
    client = _client(built["out"], built["tmp"], monkeypatch)
    assert client.get(f"/v1/claims/{LIVE}").json()["item"]["dynamic"]["published"] == []


def test_without_published_runs_the_table_is_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    meta = _build(tmp_path, dynamic_rows())
    assert meta["published"] is None and pq.read_table(tmp_path / "b" / "published.parquet").num_rows == 0
    assert ",published_runs:" not in meta["data_version"]


@pytest.mark.parametrize("case,match", [
    ("sha", "not the"), ("no_dynamic", "needs --dynamic"), ("twice", "given twice"), ("prob", "p_fulfilled in"),
    ("no_manifest", "needs manifest.json")])
def test_the_builder_refuses_bad_runs(case, match, tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    root = tmp_path / "runs"
    if case == "sha":
        runs = [serving_run(root, "serving_20261015_r1", [run_row(LIVE, "2026-10-15", 0.79)], sha="0" * 64)]
    elif case == "prob":
        runs = [serving_run(root, "serving_20261015_r1", [run_row(LIVE, "2026-10-15", 1.2)])]
    elif case == "no_manifest":
        runs = [serving_run(root, "serving_20261015_r1", [run_row(LIVE, "2026-10-15", 0.79)])]
        (runs[0] / "manifest.json").unlink()
    else:
        runs = [serving_run(root, "serving_20261015_r1", [run_row(LIVE, "2026-10-15", 0.79)])]
        if case == "twice":
            runs = runs + runs
    with pytest.raises(bundle.BundleError, match=match):
        _build(tmp_path, None if case == "no_dynamic" else dynamic_rows(), published=runs)


def test_runs_sort_by_date_then_number():
    assert bundle._run_order("serving_20261022_r10") > bundle._run_order("serving_20261022_r9")
    assert bundle._run_order("serving_20261023_r1") > bundle._run_order("serving_20261022_r10")
