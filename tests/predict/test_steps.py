"""M3-03 pipeline steps (src/predict/steps.py), offline: the chain prepare -> train -> evaluate -> export on the conftest fixture, the leakage
gate on a planted held-out claim, the evaluation gate, and create-only export."""
import json

import pandas as pd
import pytest

from src.predict import steps, train


@pytest.fixture(autouse=True)
def _no_wandb(monkeypatch):
    monkeypatch.setenv("WANDB_MODE", "disabled")


def _chain(resolved, tmp_path):
    prep, model, ev, dest = (tmp_path / n for n in ("prep", "model", "eval", "models/run1"))
    assert steps.main(["prepare", "--labels", str(resolved), "--out", str(prep)]) == 0
    assert steps.main(["train", "--labels", str(resolved), "--prepared", str(prep), "--out", str(model), "--run-id", "run1",
                       "--seed", "7"]) == 0
    return prep, model, ev, dest


def test_chain_exports_model_and_reports(resolved, tmp_path):
    prep, model, ev, dest = _chain(resolved, tmp_path)
    # the tiny fixture (4 evaluation claims) does not beat B1, so the evaluation gate is tested separately; here it is marked passed
    ev.mkdir()
    (ev / "evaluation.json").write_text('{"gate": "passed"}')
    assert steps.main(["export", "--prepared", str(prep), "--model", str(model), "--evaluation", str(ev), "--dest", str(dest)]) == 0
    assert {"model.json", "metrics.json", "run_record.json", "prepare.json", "evaluation.json"} <= {p.name for p in dest.iterdir()}
    p = json.loads((prep / "prepare.json").read_text())
    assert p["gate"] == "passed" and p["t0_max"] < "2025-01-01" and p["resolved_at_max"] < "2025-01-01" and p["labels_sha256"]


def test_leakage_gate_fails_on_a_heldout_claim(resolved):
    claims, _ = train.load_development(resolved)
    assert steps.leakage_report(claims)["claims"] == len(claims)
    bad = claims.copy()
    bad.loc[bad.index[0], "t0_date"] = pd.Timestamp(2025, 3, 1)
    with pytest.raises(steps.GateError, match="issued on or after"):
        steps.leakage_report(bad)
    bad = claims.copy()
    bad.loc[bad.index[0], "resolved_at"] = pd.Timestamp(2025, 2, 1)
    with pytest.raises(steps.GateError, match="purge"):
        steps.leakage_report(bad)


def test_prepare_step_reaches_its_leakage_gate(resolved, tmp_path, monkeypatch):
    # The reader (read_split) and build_claims both drop purged rows; the gate is the last check on what reaches training. A row that
    # slips past both must stop at the gate (GateError, exit 1), not at train's own asserts, which prepare leaves to the gate.
    real = train.build_claims

    def leaky(rows):
        claims, counts = real(rows)
        claims.loc[claims.index[0], "resolved_at"] = pd.Timestamp(2025, 2, 1)
        return claims, counts

    monkeypatch.setattr(train, "build_claims", leaky)
    with pytest.raises(steps.GateError, match="purge"):
        steps.prepare(resolved, tmp_path / "prep")
    assert steps.main(["prepare", "--labels", str(resolved), "--out", str(tmp_path / "prep2")]) == 1


def test_train_refuses_without_a_passed_prepare(resolved, tmp_path):
    prep = tmp_path / "prep"
    prep.mkdir()
    (prep / "prepare.json").write_text(json.dumps({"gate": "passed", "labels_sha256": "other file"}))
    assert steps.main(["train", "--labels", str(resolved), "--prepared", str(prep), "--out", str(tmp_path / "m"), "--run-id", "r"]) == 1
    assert not (tmp_path / "m").exists()


def _metrics(model_dir, brier, b1=0.19, n=100):
    model_dir.mkdir(parents=True)
    m = {train.MODEL_NAME: {"n": n, "brier": brier, "auc": 0.6, "recall_not_fulfilled": 0.1},
         "b1_always_fulfilled": {"n": n, "brier": b1, "recall_not_fulfilled": 0}, "b2_base_rate": {"n": n, "brier": 0.16}}
    (model_dir / "metrics.json").write_text(json.dumps(m))


def test_evaluation_gate(tmp_path):
    _metrics(tmp_path / "good", 0.15)
    assert steps.main(["evaluate", "--model", str(tmp_path / "good"), "--out", str(tmp_path / "e1")]) == 0
    assert json.loads((tmp_path / "e1" / "evaluation.json").read_text())["beats_b2"] is True
    _metrics(tmp_path / "bad", 0.25)
    assert steps.main(["evaluate", "--model", str(tmp_path / "bad"), "--out", str(tmp_path / "e2")]) == 1
    assert json.loads((tmp_path / "e2" / "evaluation.json").read_text())["gate"] == "failed"


def test_export_is_create_only_and_needs_a_passed_evaluation(resolved, tmp_path):
    prep, model, ev, dest = _chain(resolved, tmp_path)
    ev.mkdir()
    (ev / "evaluation.json").write_text('{"gate": "failed"}')
    assert steps.main(["export", "--prepared", str(prep), "--model", str(model), "--evaluation", str(ev), "--dest", str(dest)]) == 1
    (ev / "evaluation.json").write_text('{"gate": "passed"}')
    dest.mkdir(parents=True)
    (dest / "model.json").write_text("{}")
    assert steps.main(["export", "--prepared", str(prep), "--model", str(model), "--evaluation", str(ev), "--dest", str(dest)]) == 1
    assert (dest / "model.json").read_text() == "{}"



def test_float_formatted_seed_is_refused_not_rounded(resolved, tmp_path):
    # "2.0261e+07" is 20261000, not 20261017: refusing it is the only safe answer
    with pytest.raises(SystemExit) as err:
        steps.main(["train", "--labels", str(resolved), "--prepared", str(tmp_path), "--out", str(tmp_path / "m"), "--run-id", "r",
                    "--seed", "2.0261e+07"])
    assert err.value.code == 2


def test_export_skips_wandb_symlinks_that_point_into_another_container(resolved, tmp_path):
    # on Vertex AI the train step's W&B symlinks dangle in the export step's container
    prep, model, ev, dest = _chain(resolved, tmp_path)
    run = model / "wandb" / "offline-run-x"
    (run / "logs").mkdir(parents=True)
    (run / "run-x.wandb").write_text("record")
    (run / "logs" / "debug-core.log").symlink_to("/nonexistent/cache/core-debug.log")
    (model / "wandb" / "latest-run").symlink_to(run)
    ev.mkdir()
    (ev / "evaluation.json").write_text('{"gate": "passed"}')
    assert steps.main(["export", "--prepared", str(prep), "--model", str(model), "--evaluation", str(ev), "--dest", str(dest)]) == 0
    assert (dest / "wandb" / "offline-run-x" / "run-x.wandb").read_text() == "record"
    assert not (dest / "wandb" / "latest-run").exists() and not (dest / "wandb" / "offline-run-x" / "logs" / "debug-core.log").exists()
