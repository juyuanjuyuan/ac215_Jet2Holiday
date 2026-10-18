"""Metrics, the bootstrap, and the CLI (outputs written, byte-identical rerun, skeleton mode)."""
import json

import numpy as np
import pandas as pd

from src.predict import metrics, run


def test_auc_and_classification():
    y = np.array([1, 1, 0, 0])
    assert metrics.auc(y, np.array([0.9, 0.8, 0.2, 0.1])) == 1.0
    assert metrics.auc(y, np.array([0.5, 0.5, 0.5, 0.5])) is None
    c = metrics.classification(y, np.array([1, 0, 0, 1]), p=np.array([0.9, 0.4, 0.2, 0.6]))
    assert c["accuracy"] == 0.5 and c["recall_not_fulfilled"] == 0.5 and c["precision_not_fulfilled"] == 0.5
    assert np.isclose(c["brier"], np.mean((np.array([0.9, 0.4, 0.2, 0.6]) - y) ** 2))


def test_always_fulfilled_has_zero_recall_on_misses():
    y = np.array([1, 1, 1, 0])
    c = metrics.classification(y, np.ones(4, dtype=int), p=np.ones(4))
    assert c["accuracy"] == 0.75 and c["recall_not_fulfilled"] == 0.0 and np.isclose(c["brier"], 0.25)


def test_numeric_errors():
    lv = metrics.numeric("level", [100.0, 200.0], [110.0, 190.0])
    assert np.isclose(lv["mean_ape"], 0.075)
    pp = metrics.numeric("yoy_pct", [5.0, 7.0], [4.0, 9.0])
    assert np.isclose(pp["mean_abs_error_pp"], 1.5) and np.isclose(pp["median_abs_error_pp"], 1.5)


def test_bootstrap_is_seeded_and_resamples_companies():
    df = pd.DataFrame({"cik": list("aabbcc"), "x": [1, 1, 0, 0, 1, 0]})
    f = lambda d: {"n": len(d), "mean": float(d["x"].mean())}
    a = metrics.bootstrap(df, f, n=200, seed=1)
    assert a == metrics.bootstrap(df, f, n=200, seed=1)
    assert "n" not in a and 0.0 <= a["mean"][0] <= a["mean"][1] <= 1.0


def test_cli_writes_outputs_and_reruns_identically(resolved, tmp_path):
    o1, o2 = tmp_path / "o1", tmp_path / "o2"
    assert run.main(["--resolved", str(resolved), "--out-dir", str(o1), "--bootstrap", "50"]) == 0
    assert run.main(["--resolved", str(resolved), "--out-dir", str(o2), "--bootstrap", "50"]) == 0
    for name in ("baselines_dev.parquet", "metrics.json", "report.md"):
        assert (o1 / name).read_bytes() == (o2 / name).read_bytes(), name
    m = json.loads((o1 / "metrics.json").read_text())
    assert m["counts"]["claims"] == 7 and m["counts"]["purged_rows"] == 1
    assert m["input"]["rule_version"] == "resolve_v0" and m["config"]["seed"] == 20261017
    out = pd.read_parquet(o1 / "baselines_dev.parquet")
    assert (out["t0_date"] < pd.Timestamp(2025, 1, 1)).all() and out["year"].between(2018, 2024).all()
    assert "Not investment advice" in (o1 / "report.md").read_text()


def test_cli_skeleton_mode(tmp_path):
    assert run.main(["--out-dir", str(tmp_path)]) == 0
    assert json.loads((tmp_path / "stage_status.json").read_text())["implemented"] is False
