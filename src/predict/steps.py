"""M3-03 pipeline steps: prepare -> train -> evaluate -> export, each a subcommand run in the predict-train image by the Vertex AI pipeline
(deploy/vertex/pipeline/pipeline.py). Each step exits non-zero on a failed gate, which stops the pipeline.

  python -m src.predict.steps prepare  --labels <labels.parquet> --out <dir>
      leakage gate: development rows only through read_split; every t0 and every outcome report date before the first held-out issue
      date (purge), split == development, no duplicate proposition ids. Writes prepare.json (counts, label-store manifest and sha256).
  python -m src.predict.steps train    --labels <labels.parquet> --prepared <dir> --out <dir> --run-id <id> [--seed N] [--artifact-uri U]
                                       [--processed-dir <dir> --records <globs> [--features base]]
      src.predict.train, after checking that prepare passed on the same label file: the M3-04 predictor with --processed-dir and
      --records (the pipeline passes them), the placeholder model without. The pipeline passes the seed as a string parameter: Vertex AI
      formats integer parameters as floats with 5 significant digits (20261017 -> "2.0261e+07", which is a different number), so an int
      parameter would fail here (argparse, exit 2) rather than change the seed.
  python -m src.predict.steps evaluate --model <train dir> --out <dir>
      quality gate. M3-04 predictor, on its pooled development folds (`predictor.metrics`): claims scored; median absolute error no
      worse than B3 (the guidance midpoint); 80% interval coverage within PREDICTOR_COVERAGE; Brier no worse than B1 (always
      fulfilled); Brier against B2 is reported, not gated (the probability is no better than the base rate, docs/experiments/ms3-predictor.md).
      Placeholder: scored on the same claims as the baselines and Brier no worse than B1. Writes evaluation.json.
  python -m src.predict.steps export   --prepared <dir> --model <dir> --evaluation <dir> --dest <models/run_id dir>
      copies the run's files to the model registry prefix (gs://claimledger/models/<run_id>/ through /gcs, D17), create-only. For the
      predictor: the files `src.predict.publish` publishes (model/, predictions.parquet, metrics.json, run.json, model_card.md; not
      rolling.parquet, which holds development outcomes) and run_record.json.
  python -m src.predict.steps gate     --candidate <train dir> --current <promoted model dir> --labels <labels.parquet>
                                       --processed-dir <dir> --records <globs> --out <dir> [--thresholds config/promotion.yaml]
      promotion gate (M5-03, ADR-0047): the current model's specification (its run.json: candidate, seed, withdrawn handling) is rerun
      --evaluate-only on the candidate's label file, and both models' development predictions are paired by claim. Passes only if the
      paired claims reach the minimum, the paired pinball difference's interval stays under the non-inferiority margin, the pooled
      coverage is in its band, no test year's coverage drops more than the threshold below the current model's, and the M3-03
      evaluate gate holds. Writes gate.json (values, thresholds, reasons). M5-03.2/.7: with --record-dir the same gate.json is also
      written there create-only, on a pass and on a rejection (the pipeline passes /gcs/claimledger/runs/ml_workflow/<run id>/), and
      when WANDB_MODE is set (the pipeline sets offline) the decision and its figures are logged as a W&B run (job type "gate").
  python -m src.predict.steps promote  --gate <dir> --model <train dir> --pointers <dir> | --first --model <dir> --pointers <dir>
      writes one pointer object <UTC time>_<run id>.json, create-only, into the pointers directory (on Vertex AI
      /gcs/claimledger/models/_pointers/predictor/). The newest pointer names the model in service; a rollback is a new pointer
      naming an earlier run. --first writes the first pointer (no earlier model to compare with).
  python -m src.predict.steps rollback --to <run id> --pointers <dir> --reason <text>
      M5-03.6: a new pointer naming an earlier run that an existing pointer already named (a model that once passed the gate or was the
      first), create-only. Nothing in models/ is deleted. The weekly refresh serves the newest pointer's model (deploy/refresh/refresh.sh).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path

import pandas as pd
import yaml

from src.predict import train
from src.predict.publish import FILES as PREDICTOR_FILES
from src.predict.run import sha256
from src.resolve.split import HELDOUT_START

EXPORT_FILES = ("model.json", "metrics.json", "run_record.json")
PREDICTOR_COVERAGE = (0.75, 0.85)  # the 80% interval's pooled development coverage, nominal +- 5 points
PROMOTION = Path(__file__).parent / "config" / "promotion.yaml"   # ADR-0047
EPS = 1e-9                         # thresholds are inclusive; float differences at the boundary do not fail


class GateError(RuntimeError):
    """A pipeline gate failed; the step exits 1 and the pipeline stops."""


def leakage_report(claims: pd.DataFrame) -> dict:
    """Checks on the development claims that reach training; raises GateError on any violation."""
    cut = pd.Timestamp(HELDOUT_START)
    problems = []
    if (claims["t0_date"] >= cut).any():
        problems.append(f"{int((claims['t0_date'] >= cut).sum())} claims issued on or after {HELDOUT_START}")
    if (claims["resolved_at"] >= cut).any():
        problems.append(f"{int((claims['resolved_at'] >= cut).sum())} outcomes reported on or after {HELDOUT_START} (purge)")
    if "split" in claims and (claims["split"] != "development").any():
        problems.append("rows with split != development")
    if claims["proposition_id"].duplicated().any():
        problems.append(f"{int(claims['proposition_id'].duplicated().sum())} duplicate proposition ids")
    if problems:
        raise GateError("leakage gate failed: " + "; ".join(problems))
    return {"claims": int(len(claims)), "t0_min": str(claims["t0_date"].min().date()), "t0_max": str(claims["t0_date"].max().date()),
            "resolved_at_max": str(claims["resolved_at"].max().date()), "heldout_start": str(HELDOUT_START),
            "fulfilled_rate": round(float(claims["fulfilled"].mean()), 4)}


def prepare(labels: Path, out: Path) -> dict:
    claims, counts = train.load_development(labels, check=False)   # the checks below are the gate, not train's asserts
    report = {"gate": "passed", "labels_path": str(labels), "labels_sha256": sha256(labels), **train.label_manifest(labels),
              "counts": counts, **leakage_report(claims)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "prepare.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    return report


def is_predictor(model_dir: Path) -> bool:
    """The train step's run record says which model it trained (no record: the placeholder's metrics alone, as in its tests)."""
    record = model_dir / "run_record.json"
    return record.is_file() and json.loads(record.read_text()).get("placeholder") is False


def evaluate_predictor(model_dir: Path, out: Path) -> dict:
    metrics = json.loads((model_dir / "metrics.json").read_text())
    m = metrics["pooled"]
    lo, hi = PREDICTOR_COVERAGE
    problems = []
    if not m["n"]:
        problems.append("no development claim was scored")
    if m["ae"] > m["ae_b3"]:
        problems.append(f"median absolute error {m['ae']:.4f} worse than B3 guidance midpoint {m['ae_b3']:.4f}")
    if not lo <= m["cov"] <= hi:
        problems.append(f"80% interval coverage {m['cov']:.4f} outside [{lo}, {hi}]")
    if m["brier"] > m["brier_b1"]:
        problems.append(f"Brier {m['brier']:.4f} worse than B1 always-fulfilled {m['brier_b1']:.4f}")
    report = {"gate": "failed" if problems else "passed", "problems": problems, "placeholder": False, "n": m["n"],
              "insufficient_support": metrics["insufficient_support"], "mae": m["ae"], "mae_b3": m["ae_b3"],
              "mae_minus_b3 [mean, 95% low, high]": m["mae_minus_b3 [mean, 95% low, high]"], "pinball": m["pinball"],
              "coverage_80": m["cov"], "coverage_band": list(PREDICTOR_COVERAGE), "width_80": m["width"], "brier": m["brier"],
              "brier_b1": m["brier_b1"], "brier_b2": m["brier_b2"], "beats_b2": m["brier"] < m["brier_b2"],
              "brier_minus_b2 [mean, 95% low, high]": m["brier_minus_b2 [mean, 95% low, high]"]}
    out.mkdir(parents=True, exist_ok=True)
    (out / "evaluation.json").write_text(json.dumps(report, indent=1) + "\n")
    if problems:
        raise GateError("evaluation gate failed: " + "; ".join(problems))
    return report


def evaluate(model_dir: Path, out: Path) -> dict:
    if is_predictor(model_dir):
        return evaluate_predictor(model_dir, out)
    metrics = json.loads((model_dir / "metrics.json").read_text())
    m, b1, b2 = metrics[train.MODEL_NAME], metrics["b1_always_fulfilled"], metrics["b2_base_rate"]
    problems = []
    if not m["n"] or m["n"] != b1["n"] or m["n"] != b2["n"]:
        problems.append(f"model and baselines not scored on the same claims (n {m['n']}, {b1['n']}, {b2['n']})")
    if m["brier"] > b1["brier"]:
        problems.append(f"Brier {m['brier']:.4f} worse than B1 always-fulfilled {b1['brier']:.4f}")
    report = {"gate": "failed" if problems else "passed", "problems": problems, "n": m["n"], "brier": m["brier"],
              "brier_b1": b1["brier"], "brier_b2": b2["brier"], "beats_b2": m["brier"] < b2["brier"], "auc": m.get("auc"),
              "recall_not_fulfilled": m["recall_not_fulfilled"], "placeholder": True}
    out.mkdir(parents=True, exist_ok=True)
    (out / "evaluation.json").write_text(json.dumps(report, indent=1) + "\n")
    if problems:
        raise GateError("evaluation gate failed: " + "; ".join(problems))
    return report


def export(prepared: Path, model_dir: Path, evaluation: Path, dest: Path) -> list[str]:
    if dest.exists() and any(dest.iterdir()):
        raise GateError(f"{dest} already exists; the model registry is create-only, choose a new run id")
    if json.loads((evaluation / "evaluation.json").read_text())["gate"] != "passed":
        raise GateError("evaluation gate did not pass; nothing exported")
    dest.mkdir(parents=True, exist_ok=True)
    if is_predictor(model_dir):
        for name in (*PREDICTOR_FILES, "run_record.json"):
            shutil.copy2(model_dir / name, dest / name)
        _copy_regular(model_dir / "model", dest / "model")
    else:
        for name in EXPORT_FILES:
            shutil.copy2(model_dir / name, dest / name)
    shutil.copy2(prepared / "prepare.json", dest / "prepare.json")
    shutil.copy2(evaluation / "evaluation.json", dest / "evaluation.json")
    if (model_dir / "wandb").is_dir():
        # symlinks are skipped: W&B's `latest-run` and `logs/debug-core.log` point into the train step's container (its cache), which
        # does not exist in this step's container on Vertex AI (each pipeline step is a separate container)
        _copy_regular(model_dir / "wandb", dest / "wandb")
    return sorted(p.name for p in dest.iterdir())


def _copy_regular(src: Path, dst: Path) -> None:
    """Copy the regular files and directories under src, skipping every symlink (and so everything reached only through one)."""
    dst.mkdir(parents=True, exist_ok=True)
    for p in src.iterdir():
        if p.is_symlink():
            continue
        if p.is_dir():
            _copy_regular(p, dst / p.name)
        elif p.is_file():
            shutil.copy2(p, dst / p.name)


def rerun_current(current: Path, labels: Path, processed_dir: str, records: list[str], out: Path) -> Path:
    """The current model's specification rerun --evaluate-only on the candidate's label file, at this commit: its development
    predictions on the same rolling folds (`rolling.parquet`, `metrics.json`, `run.json` under `out`)."""
    from src.predict import predictor
    run = json.loads((current / "run.json").read_text())
    cid = (run.get("candidate") or {}).get("id") or "A0"
    withdrawn = (run.get("withdrawn") or {}).get("handling", "drop")
    cli = ["--labels", str(labels), "--processed-dir", str(processed_dir), "--records", *records, "--candidate", cid,
           "--seed", str(run.get("seed", train.DEFAULT_SEED)), "--withdrawn", withdrawn, "--evaluate-only", "--out", str(out)]
    if predictor.main(cli) != 0:
        raise GateError("the current model's specification did not run on the candidate's label file")
    return out


def current_from_pointers(pointers: Path, models_root: Path) -> Path:
    """The model in service: the run named by the newest pointer (`promote`), under the models prefix."""
    existing = sorted(p for p in pointers.iterdir() if p.suffix == ".json") if pointers.is_dir() else []
    if not existing:
        raise GateError(f"no pointer under {pointers}: write the first one with promote --first")
    return models_root / json.loads(existing[-1].read_text())["run_id"]


def gate_checks(cand_metrics: dict, ref_metrics: dict, paired: dict, cfg: dict) -> list[str]:
    """The ADR-0047 checks on the candidate's and the current model's development metrics and their paired pinball difference."""
    p, problems = cand_metrics["pooled"], []
    lo, hi = cfg["coverage_band"]
    if paired["claims"] < cfg["min_paired_claims"]:
        problems.append(f"{paired['claims']} paired claims, fewer than {cfg['min_paired_claims']}")
    up = paired["difference [mean, 95% low, high]"][2]
    if up > cfg["pinball_noninferiority_margin"] + EPS:
        problems.append(f"pinball difference upper end {up:+.4f} above the margin +{cfg['pinball_noninferiority_margin']}")
    if not lo - EPS <= p["cov"] <= hi + EPS:
        problems.append(f"pooled 80% coverage {p['cov']:.4f} outside [{lo}, {hi}]")
    for y, b in sorted(cand_metrics["by_year"].items()):
        r = ref_metrics["by_year"].get(y)
        if r is not None and r["cov"] - b["cov"] > cfg["coverage_year_drop"] + EPS:
            problems.append(f"{y} coverage {b['cov']:.4f}, more than {cfg['coverage_year_drop']} below the current model's {r['cov']:.4f}")
    if p["ae"] > p["ae_b3"]:
        problems.append(f"median absolute error {p['ae']:.4f} worse than B3 {p['ae_b3']:.4f}")
    if p["brier"] > p["brier_b1"]:
        problems.append(f"Brier {p['brier']:.4f} worse than B1 {p['brier_b1']:.4f}")
    return problems


def write_record(report: dict, record_dir: Path) -> Path:
    """The gate decision, create-only, outside the pipeline's own artifacts (M5-03.2: the log of every promotion and rejection)."""
    record_dir.mkdir(parents=True, exist_ok=True)
    dest = record_dir / "gate.json"
    with open(dest, "x") as f:
        f.write(json.dumps(report, indent=1, default=str) + "\n")
    return dest


def log_gate_wandb(report: dict, out: Path, run_name: str) -> str | None:
    """The gate decision as a W&B run (M5-03.7). Only when WANDB_MODE is set and not `disabled` (the pipeline sets offline; the offline
    run directory is under `out`); tests and local runs without it log nothing."""
    mode = os.environ.get("WANDB_MODE")
    if not mode or mode == "disabled":
        return None
    import wandb
    pinball = report["paired_pinball"]["difference [mean, 95% low, high]"]
    run = wandb.init(project=os.environ.get("WANDB_PROJECT", "claimledger"), entity=os.environ.get("WANDB_ENTITY") or None, mode=mode,
                     job_type="gate", name=f"gate_{run_name}", dir=str(out), tags=["m5-03", "gate", report["gate"]],
                     config={"thresholds": report["thresholds"], "candidate": report["candidate"]["model_version"],
                             "current": report["current"]["model_version"], "labels_sha256": report["labels_sha256"]})
    run.log({"gate/passed": int(report["gate"] == "passed"), "gate/problems": len(report["problems"]),
             "gate/paired_claims": report["paired_pinball"]["claims"], "gate/pinball_diff_mean": pinball[0],
             "gate/pinball_diff_upper": pinball[2], "gate/coverage_80": report["candidate"]["pooled"]["cov"]})
    run.summary["decision"], run.summary["problems"] = report["gate"], "; ".join(report["problems"])
    url = getattr(run, "url", None)
    run.finish()
    return url


def gate(candidate: Path, current: Path, labels: Path, processed_dir: str, records: list[str], out: Path,
         thresholds: Path = PROMOTION, rerun=rerun_current, record_dir: Path | None = None) -> dict:
    from src.predict import models, predictor, seedcheck
    cfg = yaml.safe_load(thresholds.read_text())
    before = predictor.heldout_log_lines()
    out.mkdir(parents=True, exist_ok=True)
    ref_dir = rerun(current, labels, processed_dir, records, out / "current_rerun")
    cand = {"rolling": pd.read_parquet(candidate / "rolling.parquet")}
    ref = {"rolling": pd.read_parquet(ref_dir / "rolling.parquet")}
    paired = seedcheck.compare(cand, ref, int(cfg["bootstrap_draws"]), models.SEED)
    cm = json.loads((candidate / "metrics.json").read_text())
    rm = json.loads((ref_dir / "metrics.json").read_text())
    problems = gate_checks(cm, rm, paired, cfg)
    crun, prun = json.loads((candidate / "run.json").read_text()), json.loads((current / "run.json").read_text())
    after = predictor.heldout_log_lines()
    if after != before:
        raise AssertionError("the held-out access log changed during the gate")
    report = {"gate": "failed" if problems else "passed", "problems": problems, "adr": cfg.get("adr"), "thresholds": cfg,
              "candidate": {"dir": candidate.name, "model_version": crun.get("model_version"), "pooled": cm["pooled"]},
              "current": {"dir": current.name, "model_version": prun.get("model_version"),
                          "rerun_pooled": rm["pooled"], "stored_pooled": json.loads((current / "metrics.json").read_text())["pooled"]
                          if (current / "metrics.json").is_file() else None},
              "paired_pinball": paired, "coverage_by_year": {y: {"candidate": b["cov"], "current": rm["by_year"].get(y, {}).get("cov")}
                                                             for y, b in sorted(cm["by_year"].items())},
              "labels_sha256": sha256(labels), "heldout_access_log_lines": {"before": before, "after": after}}
    report["wandb_url"] = log_gate_wandb(report, out, candidate.name)
    (out / "gate.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    if record_dir is not None:
        write_record(report, record_dir)
    if problems:
        raise GateError("promotion gate failed: " + "; ".join(problems))
    return report


def promote(model_dir: Path, pointers: Path, gate_dir: Path | None = None, first: bool = False, now: dt.datetime | None = None) -> Path | None:
    """One pointer object per promotion, create-only. Returns its path, or None when the newest pointer already names this run."""
    run = json.loads((model_dir / "run.json").read_text())
    run_id = str(run.get("model_version", "")).split(":")[-1] or model_dir.name
    pointers.mkdir(parents=True, exist_ok=True)
    existing = sorted(p for p in pointers.iterdir() if p.suffix == ".json")
    if first and existing:
        raise GateError("pointers already exist; --first writes only the first one")
    if not first:
        if not existing:
            raise GateError("no pointer yet: write the first one with --first")
        if gate_dir is None or json.loads((gate_dir / "gate.json").read_text()).get("gate") != "passed":
            raise GateError("the promotion gate did not pass; no pointer written")
    if existing and json.loads(existing[-1].read_text())["run_id"] == run_id:
        return None                                              # idempotent: already the model in service
    stamp = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    dest = pointers / f"{stamp}_{run_id}.json"
    record = {"run_id": run_id, "model_version": run.get("model_version"), "promoted_at": stamp, "first": first,
              "previous": existing[-1].name if existing else None, "adr": "ADR-0047",
              "labels_sha256": (run.get("inputs") or {}).get("labels_sha256"),
              "gate_sha256": None if first else sha256(gate_dir / "gate.json")}
    with open(dest, "x") as f:                                   # create-only
        f.write(json.dumps(record, indent=1) + "\n")
    return dest


def rollback(to_run: str, pointers: Path, reason: str, now: dt.datetime | None = None) -> Path:
    """A new pointer naming `to_run`, which an earlier pointer must already name (ADR-0047 rollback plan). Create-only."""
    existing = sorted(p for p in pointers.iterdir() if p.suffix == ".json") if pointers.is_dir() else []
    if not existing:
        raise GateError(f"no pointer under {pointers}; nothing to roll back")
    records = [(p, json.loads(p.read_text())) for p in existing]
    if records[-1][1]["run_id"] == to_run:
        raise GateError(f"{to_run} is already the model in service (newest pointer {existing[-1].name})")
    earlier = [(p, r) for p, r in records if r["run_id"] == to_run]
    if not earlier:
        raise GateError(f"no pointer has named {to_run}; a rollback goes back to a model that was in service before")
    if not reason.strip():
        raise GateError("a rollback needs a reason")
    src = earlier[-1][1]
    stamp = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    dest = pointers / f"{stamp}_{to_run}.json"
    record = {"run_id": to_run, "model_version": src.get("model_version"), "promoted_at": stamp, "first": False,
              "previous": existing[-1].name, "adr": "ADR-0047", "labels_sha256": src.get("labels_sha256"),
              "gate_sha256": src.get("gate_sha256"), "rollback": {"from": records[-1][1]["run_id"], "restores": earlier[-1][0].name,
                                                                  "reason": reason.strip()}}
    with open(dest, "x") as f:                                   # create-only
        f.write(json.dumps(record, indent=1) + "\n")
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--labels", type=Path, required=True); p.add_argument("--out", type=Path, required=True)
    t = sub.add_parser("train")
    t.add_argument("--labels", type=Path, required=True); t.add_argument("--prepared", type=Path, required=True)
    t.add_argument("--out", type=Path, required=True); t.add_argument("--run-id", required=True)
    t.add_argument("--seed", type=int, default=train.DEFAULT_SEED); t.add_argument("--artifact-uri", default=None)
    t.add_argument("--processed-dir", default=None); t.add_argument("--records", nargs="+", default=None)
    t.add_argument("--features", default="base")
    t.add_argument("--withdrawn", default="drop", choices=("drop", "not_fulfilled", "reported_value"))
    e = sub.add_parser("evaluate"); e.add_argument("--model", type=Path, required=True); e.add_argument("--out", type=Path, required=True)
    x = sub.add_parser("export")
    for name in ("prepared", "model", "evaluation", "dest"):
        x.add_argument(f"--{name}", type=Path, required=True)
    g = sub.add_parser("gate")
    for name in ("candidate", "labels", "out"):
        g.add_argument(f"--{name}", type=Path, required=True)
    g.add_argument("--current", type=Path, default=None, help="the promoted model's directory; default: the newest pointer's run")
    g.add_argument("--pointers", type=Path, default=None); g.add_argument("--models-root", type=Path, default=None)
    g.add_argument("--processed-dir", required=True); g.add_argument("--records", nargs="+", required=True)
    g.add_argument("--thresholds", type=Path, default=PROMOTION)
    g.add_argument("--record-dir", type=Path, default=None, help="also write gate.json here, create-only (pass or fail)")
    pr = sub.add_parser("promote")
    pr.add_argument("--model", type=Path, required=True); pr.add_argument("--pointers", type=Path, required=True)
    pr.add_argument("--gate", type=Path, default=None); pr.add_argument("--first", action="store_true")
    rb = sub.add_parser("rollback")
    rb.add_argument("--to", required=True, help="the earlier run id to serve again"); rb.add_argument("--pointers", type=Path, required=True)
    rb.add_argument("--reason", required=True)
    args = ap.parse_args(argv)
    try:
        if args.step == "prepare":
            r = prepare(args.labels, args.out)
            print(f"prepare: gate passed, {r['claims']} development claims, t0 {r['t0_min']}..{r['t0_max']}, "
                  f"outcomes reported up to {r['resolved_at_max']} (< {r['heldout_start']})")
        elif args.step == "train":
            prep = json.loads((args.prepared / "prepare.json").read_text())
            if prep.get("gate") != "passed" or prep.get("labels_sha256") != sha256(args.labels):
                raise GateError("prepare did not pass on this label file")
            cli = ["--labels", str(args.labels), "--out", str(args.out), "--run-id", args.run_id, "--seed", str(args.seed)]
            if args.artifact_uri:
                cli += ["--artifact-uri", args.artifact_uri]
            if args.processed_dir or args.records:
                cli += ["--processed-dir", str(args.processed_dir), "--records", *(args.records or []), "--features", args.features,
                        "--withdrawn", args.withdrawn]
            return train.main(cli)
        elif args.step == "evaluate":
            r = evaluate(args.model, args.out)
            extra = "" if r["placeholder"] else f", MAE {r['mae']:.4f} (B3 {r['mae_b3']:.4f}), 80% coverage {r['coverage_80']:.4f}"
            print(f"evaluate: gate passed, n {r['n']}{extra}, Brier {r['brier']:.4f} (B1 {r['brier_b1']:.4f}, B2 {r['brier_b2']:.4f})")
        elif args.step == "export":
            files = export(args.prepared, args.model, args.evaluation, args.dest)
            print(f"export: {args.dest}: {', '.join(files)}")
        elif args.step == "gate":
            if args.current is None and (args.pointers is None or args.models_root is None):
                raise GateError("gate needs --current, or --pointers and --models-root")
            current = args.current or current_from_pointers(args.pointers, args.models_root)
            r = gate(args.candidate, current, args.labels, args.processed_dir, args.records, args.out, args.thresholds,
                     record_dir=args.record_dir)
            print(f"gate: passed ({r['adr']}): pinball difference {r['paired_pinball']['difference [mean, 95% low, high]']} on "
                  f"{r['paired_pinball']['claims']} paired claims")
        elif args.step == "rollback":
            print(f"rollback: {rollback(args.to, args.pointers, args.reason)}")
        else:
            dest = promote(args.model, args.pointers, args.gate, args.first)
            print(f"promote: {dest}" if dest else "promote: the newest pointer already names this run; nothing written")
    except GateError as err:
        print(f"{args.step}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
