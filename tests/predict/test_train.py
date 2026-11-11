"""M3-03 training entry point (src/predict/train.py), offline: outputs, run-record contract, held-out exclusion, point-in-time track
record, create-only output, W&B offline run. Uses the tiny resolver-shaped fixture of conftest.py (held-out sentinel rows included)."""
import datetime as dt
import json

import pandas as pd
import pytest

from src.predict import train
from tests.predict.conftest import base_rows, row, write

CONTRACT = ("run_id", "seed", "config", "data", "code", "metrics", "artifact_uri", "placeholder")


def _run(resolved, out):
    return train.main(["--labels", str(resolved), "--out", str(out), "--run-id", "test_run", "--seed", "7"])


def test_writes_model_metrics_and_run_record(resolved, tmp_path, monkeypatch):
    monkeypatch.setenv("WANDB_MODE", "disabled")
    out = tmp_path / "run1"
    assert _run(resolved, out) == 0
    model = json.loads((out / "model.json").read_text())
    assert model["placeholder"] is True and model["features"] == train.FEATURES and len(model["coef"]) == len(train.FEATURES)
    record = json.loads((out / "run_record.json").read_text())
    assert all(k in record for k in CONTRACT)
    assert record["seed"] == 7 and record["run_id"] == "test_run"
    assert record["data"]["labels_sha256"] and record["data"]["split"].startswith("development")
    assert record["code"]["code_commit"]
    metrics = json.loads((out / "metrics.json").read_text())
    assert {train.MODEL_NAME, "b1_always_fulfilled", "b2_base_rate", "eval"} <= set(metrics)
    assert metrics[train.MODEL_NAME]["n"] == metrics["b1_always_fulfilled"]["n"] == metrics["eval"]["claims"]


def test_heldout_rows_never_reach_training(resolved, tmp_path, monkeypatch):
    # watch the access log read_split really writes (it is resolved at call time) and every split that is requested
    from src.resolve import split
    log = tmp_path / "heldout_access.jsonl"
    monkeypatch.setattr(split, "ACCESS_LOG", log)
    asked, real = [], split.read_split
    monkeypatch.setattr(train, "read_split", lambda path, which, **kw: asked.append(which) or real(path, which, **kw))
    claims, counts = train.load_development(resolved)
    assert set(asked) == {"development", "purged"}                         # never "heldout" or "live"
    assert not log.exists()
    assert (claims["t0_date"] < pd.Timestamp(2025, 1, 1)).all()
    assert (claims["resolved_at"] < pd.Timestamp(2025, 1, 1)).all()        # purged row p1 (resolved 2026) is out too
    assert counts["purged_rows"] >= 1                                      # and counted, not reported as 0
    assert "9999999999" not in set(claims["cik"])                          # held-out sentinel company
    assert not claims["realized"].isin([-1e9, 1e12]).any()                 # held-out sentinel values


def test_access_log_check_can_fail(resolved, tmp_path, monkeypatch):
    # the check above is not vacuous: a held-out read does write the log it watches
    from src.resolve import split
    log = tmp_path / "heldout_access.jsonl"
    monkeypatch.setattr(split, "ACCESS_LOG", log)
    split.read_split(resolved, "heldout", final_evaluation=True, purpose="test that the access log is written")
    assert log.exists()


def test_track_record_counts_only_outcomes_reported_before_t0(tmp_path):
    A = "0000000001"
    rows = [
        row("e1", A, "A-1", dt.date(2018, 1, 10), "FY2018", "not_fulfilled", 90.0, dt.date(2019, 2, 1)),
        # issued after e1 but before e1's outcome is public: e1 must not count
        row("e2", A, "A-2", dt.date(2018, 6, 1), "FY2018Q4", "fulfilled", 105.0, dt.date(2019, 1, 20)),
        # issued after both outcomes are public: both count
        row("e3", A, "A-3", dt.date(2019, 3, 1), "FY2019", "fulfilled", 105.0, dt.date(2020, 2, 1)),
    ]
    claims, _ = train.load_development(write(rows, tmp_path / "l.parquet"))
    tr = train.track_record(claims).set_index(claims["proposition_id"])
    assert tr.loc["e1", "track_n"] == 0 and tr.loc["e2", "track_n"] == 0 and tr.loc["e3", "track_n"] == 2
    a, b = train.TRACK_PRIOR
    assert tr.loc["e3", "track_rate"] == pytest.approx((1 + a) / (2 + a + b))


def test_output_directory_is_create_only(resolved, tmp_path, monkeypatch):
    monkeypatch.setenv("WANDB_MODE", "disabled")
    out = tmp_path / "exists"
    out.mkdir()
    (out / "model.json").write_text("{}")
    assert _run(resolved, out) == 2
    assert [p.name for p in out.iterdir()] == ["model.json"] and (out / "model.json").read_text() == "{}"


def test_empty_output_directory_is_accepted(resolved, tmp_path, monkeypatch):
    # Vertex AI pipelines create each step's output directory before the step runs
    monkeypatch.setenv("WANDB_MODE", "disabled")
    out = tmp_path / "precreated"
    out.mkdir()
    assert _run(resolved, out) == 0
    assert (out / "run_record.json").is_file()


def test_features_use_no_outcome_columns(resolved):
    claims, _ = train.load_development(resolved)
    x = train.features(claims)
    assert list(x.columns) == train.FEATURES
    assert not {"realized", "verdict", "fulfilled", "resolved_at"} & set(x.columns)
    assert x.notna().all().all()


def test_wandb_offline_run_is_written(resolved, tmp_path, monkeypatch):
    pytest.importorskip("wandb")
    monkeypatch.setenv("WANDB_MODE", "offline")
    monkeypatch.setenv("WANDB_SILENT", "true")
    out = tmp_path / "run_wandb"
    assert _run(resolved, out) == 0
    assert list((out / "wandb").glob("offline-run-*")), "no offline W&B run directory"


def test_predictor_inputs_go_together(resolved, tmp_path):
    with pytest.raises(SystemExit):
        train.main(["--labels", str(resolved), "--out", str(tmp_path / "o"), "--processed-dir", str(tmp_path)])


def test_predictor_run_record_follows_the_contract(resolved, tmp_path, monkeypatch):
    # predictor.main itself is tested in test_predictor.py; here only the run record and the hand-over of the inputs
    from src.predict import models, predictor
    monkeypatch.setenv("WANDB_MODE", "disabled")
    seen = []

    def fake(cli):
        seen.append(cli)
        out = tmp_path / "run_p"
        out.mkdir(exist_ok=True)
        run = {"model_version": "m3-04-v0:r1", "features": {"variant": "base"}, "config": models.CONFIG, "quantiles": [0.1, 0.5, 0.9],
               "min_calib": 30, "final_model": {"n_train": 10}, "counts": {"development": {"purged_rows": 2}},
               "inputs": {"labels_sha256": "abc", "processed_sha256": {"dim_company.parquet": "d"}, "extraction_runs": ["ext_doc_v1"],
                          "records_sha256": {"r.jsonl": "e"}}}
        (out / "run.json").write_text(json.dumps(run))
        (out / "metrics.json").write_text(json.dumps({"insufficient_support": 0, "pooled": {
            "n": 5, "ae": 1.0, "ae_b3": 2.0, "cov": 0.8, "brier": 0.1, "brier_b1": 0.2, "brier_b2": 0.15}}))
        return 0

    monkeypatch.setattr(predictor, "main", fake)
    out = tmp_path / "run_p"
    assert train.main(["--labels", str(resolved), "--out", str(out), "--run-id", "r1", "--seed", "7",
                       "--processed-dir", "/p", "--records", "a*.jsonl", "b.jsonl"]) == 0
    assert seen[0][seen[0].index("--run-id") + 1] == "r1" and seen[0][seen[0].index("--records") + 1:][:2] == ["a*.jsonl", "b.jsonl"]
    record = json.loads((out / "run_record.json").read_text())
    assert all(k in record for k in CONTRACT)
    assert record["placeholder"] is False and record["model"] == train.PREDICTOR_NAME
    assert record["seed"] == models.SEED and record["seed_requested"] == 7          # the predictor's own fixed seed is the one used
    assert record["data"]["processed_sha256"] and record["data"]["records_sha256"] and record["metrics"][train.PREDICTOR_NAME]["n"] == 5
