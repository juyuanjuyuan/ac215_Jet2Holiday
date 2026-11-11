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
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

from src.predict import train
from src.predict.publish import FILES as PREDICTOR_FILES
from src.predict.run import sha256
from src.resolve.split import HELDOUT_START

EXPORT_FILES = ("model.json", "metrics.json", "run_record.json")
PREDICTOR_COVERAGE = (0.75, 0.85)  # the 80% interval's pooled development coverage, nominal +- 5 points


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
    e = sub.add_parser("evaluate"); e.add_argument("--model", type=Path, required=True); e.add_argument("--out", type=Path, required=True)
    x = sub.add_parser("export")
    for name in ("prepared", "model", "evaluation", "dest"):
        x.add_argument(f"--{name}", type=Path, required=True)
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
                cli += ["--processed-dir", str(args.processed_dir), "--records", *(args.records or []), "--features", args.features]
            return train.main(cli)
        elif args.step == "evaluate":
            r = evaluate(args.model, args.out)
            extra = "" if r["placeholder"] else f", MAE {r['mae']:.4f} (B3 {r['mae_b3']:.4f}), 80% coverage {r['coverage_80']:.4f}"
            print(f"evaluate: gate passed, n {r['n']}{extra}, Brier {r['brier']:.4f} (B1 {r['brier_b1']:.4f}, B2 {r['brier_b2']:.4f})")
        else:
            files = export(args.prepared, args.model, args.evaluation, args.dest)
            print(f"export: {args.dest}: {', '.join(files)}")
    except GateError as err:
        print(f"{args.step}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
