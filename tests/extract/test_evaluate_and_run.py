"""Scoring protocol (M2-05.1) on synthetic labels, and the run CLI end to end on a mini processed run (M2-05.5).

The labels below are made up to test arithmetic; they are not annotations of these sentences.
"""
import json

import numpy as np
import pytest

from src.extract import evaluate, run
from src.extract.baselines import finbert_fls, rules


def test_weights_from_strata():
    w = evaluate.weights_from_strata({"strata": {"a": {"available": 100, "quota": 10}, "b": {"available": 3, "quota": 3}, "c": {"available": 5, "quota": 0}}})
    assert w == {"a": 10.0, "b": 1.0}


def test_gold_from_annotation_normalises_and_rejects():
    assert evaluate.gold_from_annotation({"is_forward_looking": None}) is None
    assert evaluate.gold_from_annotation(None) is None
    g = evaluate.gold_from_annotation({"is_forward_looking": "yes", "metric": "Gross Margin", "direction": "Increase"})
    assert g == {"is_forward_looking": True, "metric": "gross_margin", "direction": "increase"}
    with pytest.raises(ValueError):
        evaluate.gold_from_annotation({"is_forward_looking": True, "metric": "eps", "direction": None})


def test_classification_metrics_weighted_by_hand():
    pred = [True, True, False, True]
    gold = [True, False, False, True]
    w = np.array([1.0, 3.0, 1.0, 1.0])
    m = evaluate.classification_metrics(pred, gold, w, (True, False))
    assert m["accuracy"] == pytest.approx(3 / 6)
    assert m["per_class"]["True"]["precision"] == pytest.approx(2 / 5)       # weighted tp 2 / predicted-positive weight 5
    assert m["per_class"]["True"]["recall_within_frame"] == pytest.approx(1.0)
    assert m["per_class"]["False"]["precision"] == pytest.approx(1.0)
    assert m["per_class"]["False"]["recall_within_frame"] == pytest.approx(1 / 4)
    u = evaluate.classification_metrics(pred, gold, np.ones(4), (True, False))
    assert u["accuracy"] == pytest.approx(0.75)


def test_cluster_bootstrap_is_seeded_and_brackets_the_estimate():
    clusters = [f"acc{i // 3}" for i in range(60)]
    pred = [i % 4 != 0 for i in range(60)]
    gold = [True] * 60

    def stat(idx):
        return evaluate.classification_metrics([pred[i] for i in idx], [gold[i] for i in idx], np.ones(len(idx)), (True, False))

    a = evaluate.cluster_bootstrap(clusters, stat, 300, seed=7)
    b = evaluate.cluster_bootstrap(clusters, stat, 300, seed=7)
    assert a == b
    lo, hi, n = a["accuracy"]
    assert lo <= 0.75 <= hi and n == 300
    assert "n" not in a and "weight" not in a


def synthetic(seed_rows):
    """Made-up gold for the fixture rows: forward-looking iff the rules said so, except every 4th row."""
    out = []
    for i, r in enumerate(seed_rows):
        b0 = rules.parse(r)
        out.append({**r, "annotation": {"is_forward_looking": b0["is_forward_looking"] != (i % 4 == 0),
                                        "metric": b0["metric"]["family"], "direction": "increase" if i % 2 else b0["direction"]}})
    return out


def test_score_with_synthetic_gold(seed_rows):
    rows = synthetic(seed_rows)
    preds = {r["sent_id"]: rules.parse(r) for r in rows}
    w = {}
    for r in rows:
        w[evaluate.stratum_key(r["sampling"])] = 2.0
    res = evaluate.score(preds, rows, w, samples=200, seed=1)
    t1 = res["tasks"]["T1_forward_looking"]
    assert res["n_labelled"] == 20 and t1["weighted"]["n"] == 20
    assert t1["weighted"]["accuracy"] == pytest.approx(15 / 20)               # every 4th row flipped
    assert t1["weighted"]["accuracy"] == pytest.approx(t1["unweighted"]["accuracy"])  # equal weights
    assert t1["ci_weighted"]["accuracy"][0] <= 0.75 <= t1["ci_weighted"]["accuracy"][1]
    assert res["tasks"]["T2_metric_family"]["weighted"]["accuracy"] == pytest.approx(1.0)
    assert sum(v["n"] for v in t1["per_stratum"].values()) == 20


def test_score_without_labels_says_so(seed_rows):
    res = evaluate.score({r["sent_id"]: rules.parse(r) for r in seed_rows}, seed_rows, {}, samples=10)
    assert res["n_labelled"] == 0 and "no gold labels" in res["note"]


class FakeFinbert:
    def __init__(self, model_id, revision, labels, batch_size, max_length, seed):
        self.model_id, self.revision, self.n_truncated = model_id, revision, 0

    def predict(self, texts):
        return [{"not_fls": 0.6, "non_specific": 0.3, "specific": 0.1} if len(t) % 2 else
                {"not_fls": 0.1, "non_specific": 0.2, "specific": 0.7} for t in texts]


def test_run_cli_end_to_end(mini_run, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(finbert_fls, "FinbertFls", FakeFinbert)
    out_root = tmp_path / "runs"
    args = ["--processed-dir", str(mini_run), "--out-root", str(out_root), "--baselines", "b0,b1"]
    assert run.main(["--run-id", "t1", *args]) == 0
    assert run.main(["--run-id", "t1", *args]) == 2          # create-only: same run id refused
    assert run.main(["--run-id", "t2", *args]) == 0
    m = json.loads((out_root / "t1" / "metrics.json").read_text())
    assert m["data_versions"]["processed_run"] == "proc_20261002_r2" and len(m["data_versions"]["sentences_sha256"]) == 64
    assert m["code"]["code_version"].startswith("extract-") and m["seed"] == 20261009
    for b in ("b0", "b1"):
        assert m["baselines"][b]["schema_validity_rate"] == 1.0 and m["baselines"][b]["summary"]["n"] == 20
        assert m["baselines"][b]["scores"]["n_labelled"] == 0
        assert len((out_root / "t1" / f"predictions_{b}.jsonl").read_text().splitlines()) == 20
    assert m["agreement_b0_b1_forward_looking"]["n"] == 20
    capsys.readouterr()
    assert run.main(["--compare", "t1", "t2", "--out-root", str(out_root)]) == 0
    assert "byte-identical" in capsys.readouterr().out


def test_run_cli_scores_a_gold_file(mini_run, tmp_path, seed_rows):
    gold = tmp_path / "gold.jsonl"
    gold.write_text("".join(json.dumps({"sent_id": r["sent_id"], "annotation": r["annotation"]}) + "\n" for r in synthetic(seed_rows)))
    out_root = tmp_path / "runs"
    assert run.main(["--run-id", "g1", "--processed-dir", str(mini_run), "--out-root", str(out_root), "--baselines", "b0", "--gold", str(gold)]) == 0
    m = json.loads((out_root / "g1" / "metrics.json").read_text())
    assert m["baselines"]["b0"]["scores"]["tasks"]["T1_forward_looking"]["weighted"]["accuracy"] == pytest.approx(0.75)


def test_run_refuses_wrong_processed_run(mini_run, tmp_path):
    (mini_run / "manifest.json").write_text(json.dumps({"run_id": "proc_other"}))
    assert run.main(["--run-id", "x", "--processed-dir", str(mini_run), "--out-root", str(tmp_path / "r"), "--baselines", "b0"]) == 2
    assert not (tmp_path / "r" / "x").exists()


def test_compare_detects_differences(tmp_path):
    for name, val in (("a", 0.5), ("b", 0.5000001), ("c", 0.6)):
        d = tmp_path / name
        d.mkdir()
        (d / "predictions_b1.jsonl").write_text(json.dumps({"proposition_id": "x#0", "extractor": {"scores": {"specific": val}}}) + "\n")
    assert run.compare(tmp_path, "a", "b", 1e-6) == 0
    assert run.compare(tmp_path, "a", "c", 1e-6) == 1
