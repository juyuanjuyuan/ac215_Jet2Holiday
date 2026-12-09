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


def _predictor_run(model_dir, ae=4.0, ae_b3=4.6, cov=0.80, brier=0.16):
    """A train step's outputs for the M3-04 predictor, as `predictor.main` and `train.train_predictor` write them."""
    (model_dir / "model").mkdir(parents=True)
    (model_dir / "model" / "q0.50.txt").write_text("tree")
    (model_dir / "model" / "calibration.json").write_text("{}")
    for name in ("predictions.parquet", "rolling.parquet", "run.json", "model_card.md"):
        (model_dir / name).write_text(name)
    pooled = {"n": 100, "ae": ae, "ae_b3": ae_b3, "pinball": 1.8, "cov": cov, "width": 13.0, "brier": brier, "brier_b1": 0.20,
              "brier_b2": 0.163, "mae_minus_b3 [mean, 95% low, high]": [ae - ae_b3, -0.4, -0.1],
              "brier_minus_b2 [mean, 95% low, high]": [brier - 0.163, -0.01, 0.003]}
    (model_dir / "metrics.json").write_text(json.dumps({"insufficient_support": 3, "pooled": pooled}))
    (model_dir / "run_record.json").write_text(json.dumps({"placeholder": False, "model": train.PREDICTOR_NAME}))


@pytest.mark.parametrize("bad", [{"ae": 4.7}, {"cov": 0.70}, {"cov": 0.90}, {"brier": 0.21}])
def test_predictor_evaluation_gate(tmp_path, bad):
    _predictor_run(tmp_path / "good")
    assert steps.main(["evaluate", "--model", str(tmp_path / "good"), "--out", str(tmp_path / "e1")]) == 0
    r = json.loads((tmp_path / "e1" / "evaluation.json").read_text())
    assert r["gate"] == "passed" and r["placeholder"] is False and r["coverage_80"] == 0.80 and r["beats_b2"] is True
    _predictor_run(tmp_path / "bad", **bad)
    assert steps.main(["evaluate", "--model", str(tmp_path / "bad"), "--out", str(tmp_path / "e2")]) == 1
    assert json.loads((tmp_path / "e2" / "evaluation.json").read_text())["gate"] == "failed"


def test_predictor_export_copies_the_published_files_not_the_development_rows(resolved, tmp_path):
    prep, model, ev, dest = tmp_path / "prep", tmp_path / "model", tmp_path / "eval", tmp_path / "models/run1"
    assert steps.main(["prepare", "--labels", str(resolved), "--out", str(prep)]) == 0
    _predictor_run(model)
    assert steps.main(["evaluate", "--model", str(model), "--out", str(ev)]) == 0
    assert steps.main(["export", "--prepared", str(prep), "--model", str(model), "--evaluation", str(ev), "--dest", str(dest)]) == 0
    assert {p.name for p in dest.iterdir()} == {"model", "predictions.parquet", "metrics.json", "run.json", "model_card.md",
                                                "run_record.json", "prepare.json", "evaluation.json"}   # no rolling.parquet (outcomes)
    assert {p.name for p in (dest / "model").iterdir()} == {"q0.50.txt", "calibration.json"}


def test_train_step_passes_the_predictor_inputs(resolved, tmp_path, monkeypatch):
    prep = tmp_path / "prep"
    assert steps.main(["prepare", "--labels", str(resolved), "--out", str(prep)]) == 0
    seen = []
    monkeypatch.setattr(train, "main", lambda cli: seen.append(cli) or 0)
    assert steps.main(["train", "--labels", str(resolved), "--prepared", str(prep), "--out", str(tmp_path / "m"), "--run-id", "r1",
                       "--processed-dir", "/gcs/b/processed/p", "--records", "/gcs/b/extractions/x*/*.jsonl"]) == 0
    cli = seen[0]
    assert cli[cli.index("--processed-dir") + 1] == "/gcs/b/processed/p" and cli[cli.index("--records") + 1] == "/gcs/b/extractions/x*/*.jsonl"
    assert cli[cli.index("--features") + 1] == "base"


# ---- M5-03: promotion gate and pointers (ADR-0047) -------------------------------------------------------------------------------
import datetime as dt  # noqa: E402

import numpy as np  # noqa: E402

from src.predict import predictor  # noqa: E402

CFG = {"adr": "ADR-0047", "min_paired_claims": 50, "pinball_noninferiority_margin": 0.05, "coverage_band": [0.75, 0.85],
       "coverage_year_drop": 0.05, "bootstrap_draws": 200}


def _model_dir(d, shift: float, cov_by_year: dict, n: int = 120, cov: float = 0.8, version: str = "m3-04-v0:x"):
    """A run directory with a rolling table (quantiles around the target, offset by `shift`), metrics and run.json."""
    d.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    y = rng.normal(0, 1, n)
    q = y[:, None] + shift + np.linspace(-1.5, 1.5, len(predictor.QCOLS))[None, :]
    R = pd.DataFrame(q, columns=predictor.QCOLS)
    R["target"], R["proposition_id"], R["cik"] = y, [f"p{i}" for i in range(n)], [f"c{i % 12}" for i in range(n)]
    R.to_parquet(d / "rolling.parquet")
    pooled = {"n": n, "cov": cov, "ae": 1.0, "ae_b3": 1.2, "brier": 0.15, "brier_b1": 0.2, "pinball": 0.5}
    (d / "metrics.json").write_text(json.dumps({"pooled": pooled, "by_year": {y_: {"cov": c} for y_, c in cov_by_year.items()}}))
    (d / "run.json").write_text(json.dumps({"model_version": version, "candidate": {"id": "A0"}, "seed": 20261104,
                                            "withdrawn": {"handling": "reported_value"}, "inputs": {"labels_sha256": "abc"}}))
    return d


def _gate(tmp_path, cand_shift, cand_years, ref_years, n=120, cov=0.8):
    cand = _model_dir(tmp_path / "cand", cand_shift, cand_years, n=n, cov=cov, version="m3-04-v0:cand")
    cur = _model_dir(tmp_path / "cur", 0.0, ref_years, version="m3-04-v0:cur")
    labels = tmp_path / "labels.parquet"
    labels.write_bytes(b"x")
    thr = tmp_path / "promotion.yaml"
    thr.write_text(json.dumps(CFG))                                   # JSON is YAML
    return steps.gate(cand, cur, labels, "proc", ["recs"], tmp_path / "gate", thr, rerun=lambda c, *a: c)


def test_gate_passes_an_equal_candidate_and_records_why(tmp_path):
    r = _gate(tmp_path, 0.0, {"2023": 0.8, "2024": 0.8}, {"2023": 0.8, "2024": 0.8})
    assert r["gate"] == "passed" and r["paired_pinball"]["claims"] == 120 and r["paired_pinball"]["difference"] == 0
    g = json.loads((tmp_path / "gate" / "gate.json").read_text())
    assert g["adr"] == "ADR-0047" and g["heldout_access_log_lines"]["before"] == g["heldout_access_log_lines"]["after"]


def test_gate_fails_a_worse_candidate_a_year_drop_and_too_few_claims(tmp_path):
    with pytest.raises(steps.GateError, match="pinball difference upper end"):
        _gate(tmp_path / "a", 1.0, {"2024": 0.8}, {"2024": 0.8})
    with pytest.raises(steps.GateError, match="2024 coverage 0.7400, more than 0.05 below"):
        _gate(tmp_path / "b", 0.0, {"2024": 0.74}, {"2024": 0.8})
    with pytest.raises(steps.GateError, match="fewer than 50"):
        _gate(tmp_path / "c", 0.0, {"2024": 0.8}, {"2024": 0.8}, n=30)
    with pytest.raises(steps.GateError, match="outside"):
        _gate(tmp_path / "d", 0.0, {"2024": 0.8}, {"2024": 0.8}, cov=0.70)
    assert json.loads((tmp_path / "d" / "gate" / "gate.json").read_text())["gate"] == "failed"


def test_gate_boundaries_are_inclusive():
    m = {"pooled": {"cov": 0.75, "ae": 1.0, "ae_b3": 1.0, "brier": 0.2, "brier_b1": 0.2}, "by_year": {"2024": {"cov": 0.75}}}
    ref = {"by_year": {"2024": {"cov": 0.80}}}
    paired = {"claims": 50, "difference [mean, 95% low, high]": [0.0, -0.05, 0.05]}
    assert steps.gate_checks(m, ref, paired, CFG) == []
    with pytest.raises(KeyError):
        steps.gate_checks({"pooled": {"cov": 0.8}, "by_year": {}}, ref, paired, CFG)    # a missing metric is an error, not a pass


def test_promote_first_then_gated_then_idempotent(tmp_path):
    ptr = tmp_path / "pointers"
    cur = _model_dir(tmp_path / "cur", 0.0, {}, version="m3-04-v0:cur")
    cand = _model_dir(tmp_path / "cand", 0.0, {}, version="m3-04-v0:cand")
    t1, t2 = dt.datetime(2026, 11, 23, 20, 0, tzinfo=dt.timezone.utc), dt.datetime(2026, 11, 24, 1, 0, tzinfo=dt.timezone.utc)
    with pytest.raises(steps.GateError, match="no pointer yet"):
        steps.promote(cand, ptr, tmp_path / "g", now=t1)
    first = steps.promote(cur, ptr, first=True, now=t1)
    assert first.name == "20261123T200000Z_cur.json" and json.loads(first.read_text())["previous"] is None
    with pytest.raises(steps.GateError, match="already exist"):
        steps.promote(cand, ptr, first=True, now=t2)
    (tmp_path / "g").mkdir()
    (tmp_path / "g" / "gate.json").write_text(json.dumps({"gate": "failed"}))
    with pytest.raises(steps.GateError, match="did not pass"):
        steps.promote(cand, ptr, tmp_path / "g", now=t2)
    (tmp_path / "g" / "gate.json").write_text(json.dumps({"gate": "passed"}))
    second = steps.promote(cand, ptr, tmp_path / "g", now=t2)
    rec = json.loads(second.read_text())
    assert rec["previous"] == first.name and rec["run_id"] == "cand" and rec["gate_sha256"]
    assert steps.promote(cand, ptr, tmp_path / "g", now=t2 + dt.timedelta(hours=1)) is None      # already in service
    assert sorted(p.name for p in ptr.iterdir()) == [first.name, second.name]


def test_gate_writes_its_decision_record_create_only_on_pass_and_fail(tmp_path, monkeypatch):
    """M5-03.2: the decision is also written to the record directory (runs/ml_workflow/<run id>/ on Vertex AI), pass or fail."""
    monkeypatch.delenv("WANDB_MODE", raising=False)                  # no W&B run without WANDB_MODE (M5-03.7)
    cand = _model_dir(tmp_path / "cand", 0.0, {"2024": 0.8}, version="m3-04-v0:cand")
    cur = _model_dir(tmp_path / "cur", 0.0, {"2024": 0.8}, version="m3-04-v0:cur")
    labels, thr = tmp_path / "labels.parquet", tmp_path / "promotion.yaml"
    labels.write_bytes(b"x")
    thr.write_text(json.dumps(CFG))
    r = steps.gate(cand, cur, labels, "proc", ["recs"], tmp_path / "g1", thr, rerun=lambda c, *a: c, record_dir=tmp_path / "rec1")
    assert json.loads((tmp_path / "rec1" / "gate.json").read_text())["gate"] == "passed" and r["wandb_url"] is None
    with pytest.raises(FileExistsError):                              # create-only: a second decision for the same run id is refused
        steps.write_record(r, tmp_path / "rec1")
    bad = _model_dir(tmp_path / "bad", 1.0, {"2024": 0.8}, version="m3-04-v0:bad")
    with pytest.raises(steps.GateError):
        steps.gate(bad, cur, labels, "proc", ["recs"], tmp_path / "g2", thr, rerun=lambda c, *a: c, record_dir=tmp_path / "rec2")
    rec = json.loads((tmp_path / "rec2" / "gate.json").read_text())
    assert rec["gate"] == "failed" and rec["problems"]


def test_rollback_points_back_to_an_earlier_model_only(tmp_path):
    """M5-03.6: a rollback is a new pointer naming a run an earlier pointer named; nothing is deleted."""
    ptr = tmp_path / "pointers"
    a = _model_dir(tmp_path / "a", 0.0, {}, version="m3-04-v0:a")
    b = _model_dir(tmp_path / "b", 0.0, {}, version="m3-04-v0:b")
    t = [dt.datetime(2026, 12, d, 6, 0, tzinfo=dt.timezone.utc) for d in (1, 2, 3, 4)]
    first = steps.promote(a, ptr, first=True, now=t[0])
    (tmp_path / "g").mkdir()
    (tmp_path / "g" / "gate.json").write_text(json.dumps({"gate": "passed"}))
    second = steps.promote(b, ptr, tmp_path / "g", now=t[1])
    with pytest.raises(steps.GateError, match="already the model in service"):
        steps.rollback("b", ptr, "test", now=t[2])
    with pytest.raises(steps.GateError, match="no pointer has named"):
        steps.rollback("never", ptr, "test", now=t[2])
    with pytest.raises(steps.GateError, match="needs a reason"):
        steps.rollback("a", ptr, "  ", now=t[2])
    back = steps.rollback("a", ptr, "live values looked wrong", now=t[2])
    rec = json.loads(back.read_text())
    assert back.name == "20261203T060000Z_a.json" and rec["run_id"] == "a" and rec["previous"] == second.name
    assert rec["rollback"] == {"from": "b", "restores": first.name, "reason": "live values looked wrong"}
    assert sorted(p.name for p in ptr.iterdir()) == [first.name, second.name, back.name]
    assert steps.current_from_pointers(ptr, tmp_path).name == "a"
