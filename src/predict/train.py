"""Training entry point for the outcome predictor, as run by the M3-03 Vertex job and pipeline (plan M3-03; ADR-0026).

    uv run --project src/predict python -m src.predict.train --labels <labels.parquet> --out <new dir> [--seed N] \\
        [--processed-dir <processed run dir> --records <record file globs> [--features base]]

With --processed-dir and --records it trains the M3-04 v0 predictor (`src.predict.predictor`: quantile LightGBM with conformal
calibration and its own fixed seed `models.SEED`) into --out, then writes the run record and the W&B run from its outputs; the Vertex job
and pipeline run this (deploy/vertex/). Without them it trains the PLACEHOLDER MODEL, kept for the M3-03 tests: a plain logistic
regression for "the claim is fulfilled" on fields known at t0. M3-04 (longtimenos) owns the predictor; its target, architecture (D8) and
features are team decisions and are not made here.

Data rules (AGENTS.md section 5, ADR-0025):
- Rows come only from `src.resolve.split.read_split(labels, "development")`; held-out rows are never read.
- Every training and evaluation row was issued and resolved before 2025-01-01 (asserted).
- Time-ordered folds: evaluation year Y is predicted by a model fit on claims issued and resolved before Y starts (M2-09 folds).
- The company track-record feature counts only that company's claims resolved before the claim's own t0 (asserted).

Outputs, in a directory that must not exist yet (create-only; on Vertex `/gcs/claimledger/models/<run_id>/`):
  predictor        model/, predictions.parquet, rolling.parquet, metrics.json, run.json, model_card.md (src/predict/predictor.py)
  placeholder      model.json (coefficients, scaler, feature names; no pickle) and metrics.json (with the M2-09 baselines)
  run_record.json  the M3-03.1 contract: config, seed, data versions, code commit, metrics, artifact URI
A W&B run with the same record is written unless WANDB_MODE=disabled (default mode: offline; set WANDB_MODE=online after `wandb login`).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from src.predict.baselines import always_fulfilled, base_rate
from src.predict.data import EVAL_YEARS, SCORED, build_claims, evaluation_mask, training_mask
from src.predict.metrics import classification
from src.predict.run import sha256
from src.resolve.split import HELDOUT_START, read_split

MODEL_NAME = "placeholder_logreg_v0"
PREDICTOR_NAME = "m3_04_v0_quantile_lgbm"
DEFAULT_SEED = 20261017
TRACK_PRIOR = (4.0, 1.0)  # pseudo-counts (fulfilled, not fulfilled) for a company with little history: shrinks its rate towards 0.8
FEATURES = [
    "q_level", "q_yoy_pct", "q_other", "op_between", "op_point", "op_bound", "doc_8k",
    "width_level_rel", "width_pct_pp", "tolerance", "quarters_ahead", "track_rate", "track_n_log", "added_300",
]


# ---- data ------------------------------------------------------------------------------------------------------------

def load_development(labels: Path, *, check: bool = True) -> tuple[pd.DataFrame, dict]:
    """One row per development claim (first mention), with the M2-09 exclusion counts; asserts the split boundaries.

    `read_split(..., "development")` already drops the purged rows (t0 before 2025-01-01, outcome reported on or after it or not yet),
    so build_claims finds none to purge; `purged_rows` counts them from `read_split(..., "purged")` instead (scored rows, as in M2-09).
    `check=False` leaves the boundary checks to the caller: the pipeline's prepare step runs them as its leakage gate (steps.py)."""
    rows = read_split(labels, "development")
    for c in ("t0_date", "resolved_at"):
        rows[c] = pd.to_datetime(rows[c])
    claims, counts = build_claims(rows)
    purged = read_split(labels, "purged", columns=["verdict"])
    counts["purged_rows"] = int(purged["verdict"].isin(SCORED).sum())
    counts["purged_rows_not_scored"] = int(len(purged) - counts["purged_rows"])
    counts["purged_by"] = "read_split"
    if not check:
        return claims, counts
    end = pd.Timestamp(HELDOUT_START)
    if len(claims) and not ((claims["t0_date"] < end).all() and (claims["resolved_at"] < end).all()):
        raise AssertionError("a training claim was issued or resolved on or after the held-out start")
    if "split" in claims and not (claims["split"] == "development").all():
        raise AssertionError("a non-development row reached training")
    return claims, counts


def track_record(claims: pd.DataFrame) -> pd.DataFrame:
    """Per claim: the company's earlier claims resolved before this claim's t0 (count and smoothed fulfilled rate)."""
    a, b = TRACK_PRIOR
    n = np.zeros(len(claims))
    k = np.zeros(len(claims))
    t0 = claims["t0_date"].to_numpy()
    res = claims["resolved_at"].to_numpy()
    ful = claims["fulfilled"].to_numpy()
    for cik, idx in claims.groupby("cik").indices.items():
        for i in idx:
            prior = idx[res[idx] < t0[i]]
            n[i] = len(prior)
            k[i] = ful[prior].sum()
            if len(prior) and not (res[prior] < t0[i]).all():
                raise AssertionError("track record used an outcome reported after t0")
    return pd.DataFrame({"track_n": n, "track_rate": (k + a) / (n + a + b)}, index=claims.index)


def features(claims: pd.DataFrame) -> pd.DataFrame:
    """Fields known at t0 only."""
    q, op = claims["quantity"], claims["op"]
    lo, hi = claims["guided_low"].astype(float), claims["guided_high"].astype(float)
    mid = (lo + hi) / 2.0
    width = (hi - lo).clip(lower=0)
    tr = track_record(claims)
    is_level = q == "level"
    is_pct = q.str.endswith("_pct")
    x = pd.DataFrame({
        "q_level": is_level.astype(float),
        "q_yoy_pct": (q == "yoy_pct").astype(float),
        "q_other": (~q.isin(["level", "yoy_pct"])).astype(float),
        "op_between": (op == "between").astype(float),
        "op_point": (op == "=").astype(float),
        "op_bound": op.isin([">=", "<="]).astype(float),
        "doc_8k": (claims["doc_type"] == "8-K").astype(float),
        "width_level_rel": np.where(is_level & (mid.abs() > 0), width / mid.abs(), 0.0).clip(0, 1),
        "width_pct_pp": np.where(is_pct, width, 0.0).clip(0, 20),
        "tolerance": claims["tolerance"].fillna(0.0).astype(float),
        "quarters_ahead": claims.get("quarters_ahead", pd.Series(np.nan, index=claims.index)).astype(float).fillna(2.0).clip(0, 8),
        "track_rate": tr["track_rate"],
        "track_n_log": np.log1p(tr["track_n"]),
        "added_300": (claims.get("company_group", pd.Series("", index=claims.index)) == "added_300").astype(float),
    }, index=claims.index)
    return x[FEATURES]


# ---- model -----------------------------------------------------------------------------------------------------------

def fit_model(x: pd.DataFrame, y: pd.Series, seed: int) -> tuple[StandardScaler, LogisticRegression]:
    scaler = StandardScaler().fit(x)
    model = LogisticRegression(max_iter=2000, C=1.0, random_state=seed).fit(scaler.transform(x), y)
    return scaler, model


def time_folds(claims: pd.DataFrame, x: pd.DataFrame, seed: int, years=EVAL_YEARS) -> pd.Series:
    """Out-of-sample p(fulfilled) for every evaluation-year claim; NaN elsewhere. Falls back to the training base rate when a fold
    has one class only."""
    p = pd.Series(np.nan, index=claims.index)
    for year in years:
        test = claims["year"] == year
        train = training_mask(claims, year)
        if not test.any() or not train.any():
            continue
        y_tr = claims.loc[train, "fulfilled"]
        if y_tr.nunique() < 2:
            p[test] = float(y_tr.mean())
            continue
        scaler, model = fit_model(x[train], y_tr, seed)
        p[test] = model.predict_proba(scaler.transform(x[test]))[:, 1]
    return p


def evaluate(claims: pd.DataFrame, p_model: pd.Series, years=EVAL_YEARS) -> dict:
    ev = evaluation_mask(claims, years) & p_model.notna()
    c = claims[ev]
    y = c["fulfilled"].to_numpy()
    b1 = always_fulfilled(c)
    b2 = base_rate(claims, years).loc[c.index]
    pm = p_model[ev].to_numpy()
    out = {
        MODEL_NAME: classification(y, (pm >= 0.5).astype(int), pm),
        "b1_always_fulfilled": classification(y, b1["b1_label"].to_numpy(), b1["b1_p"].to_numpy()),
        "b2_base_rate": classification(y, b2["b2_label"].astype(int).to_numpy(), b2["b2_p"].to_numpy()),
    }
    out["eval"] = {"years": [int(v) for v in years], "claims": int(len(c)), "fulfilled_rate": float(y.mean()) if len(y) else None,
                   "by_group": {g: int(n) for g, n in c.get("company_group", pd.Series(dtype=str)).value_counts().items()}}
    return out


def model_json(scaler: StandardScaler, model: LogisticRegression, n_train: int) -> dict:
    return {"model": MODEL_NAME, "placeholder": True, "kind": "logistic_regression", "target": "fulfilled (1) vs not_fulfilled (0)",
            "features": FEATURES, "scaler_mean": scaler.mean_.tolist(), "scaler_scale": scaler.scale_.tolist(),
            "coef": model.coef_[0].tolist(), "intercept": float(model.intercept_[0]), "n_train_claims": int(n_train)}


# ---- run record and tracking -----------------------------------------------------------------------------------------

def git_info() -> dict:
    """Code commit and dirty flag; GIT_COMMIT (set at image build) wins when there is no .git (in a container)."""
    env = os.environ.get("GIT_COMMIT")
    try:
        root = Path(__file__).resolve().parents[2]
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, cwd=root).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "src"], capture_output=True, text=True, cwd=root).stdout.strip())
        return {"code_commit": commit, "code_dirty": dirty}
    except Exception:
        return {"code_commit": env or "unknown", "code_dirty": None}


def label_manifest(labels: Path) -> dict:
    m = labels.parent / "manifest.json"
    if not m.is_file():
        return {}
    d = json.loads(m.read_text())
    return {k: d.get(k) for k in ("label_run_id", "processed_run", "rule_version", "schema_version", "code_commit")}


def log_wandb(record: dict, out: Path) -> str | None:
    """Write the run to W&B (mode from WANDB_MODE: online, offline or disabled; default offline). Returns the run URL or None."""
    mode = os.environ.get("WANDB_MODE", "offline")
    if mode == "disabled":
        return None
    import wandb  # imported here so `WANDB_MODE=disabled` runs need no W&B at all

    run = wandb.init(project=os.environ.get("WANDB_PROJECT", "claimledger"), entity=os.environ.get("WANDB_ENTITY") or None,
                     mode=mode, job_type="train", name=record["run_id"], config={**record["config"], **record["data"],
                     "code_commit": record["code"]["code_commit"], "seed": record["seed"], "placeholder": record["placeholder"]},
                     dir=str(out), tags=["m3-03", record["model"]])
    flat = {f"{m}/{k}": v for m, d in record["metrics"].items() if isinstance(d, dict) for k, v in d.items() if isinstance(v, (int, float))}
    run.log(flat)
    run.summary["artifact_uri"] = record["artifact_uri"]
    url = getattr(run, "url", None)
    run.finish()
    return url


def runtime(started: float) -> dict:
    return {"seconds": round(time.time() - started, 1), "python": platform.python_version(), "machine": platform.machine(),
            "host": "vertex" if os.environ.get("CLOUD_ML_JOB_ID") else "local", "vertex_job_id": os.environ.get("CLOUD_ML_JOB_ID")}


def train_predictor(args: argparse.Namespace, run_id: str, started: float) -> int:
    """Train the M3-04 v0 predictor into args.out, then write the M3-03.1 run record and the W&B run from its run.json and metrics.json.
    The predictor fixes its own seed (models.SEED); --seed is recorded as requested, not used."""
    from src.predict import models, predictor   # LightGBM is imported only for the predictor

    cli = ["--labels", str(args.labels), "--processed-dir", str(args.processed_dir), "--records", *args.records,
           "--features", args.features, "--withdrawn", args.withdrawn, "--out", str(args.out), "--run-id", run_id]
    if predictor.main(cli) != 0:
        return 1
    run = json.loads((args.out / "run.json").read_text())
    metrics = json.loads((args.out / "metrics.json").read_text())
    record = {
        "run_id": run_id, "placeholder": False, "model": PREDICTOR_NAME, "model_version": run["model_version"],
        "seed": models.SEED, "seed_requested": args.seed,
        "config": {"features": run["features"]["variant"], "withdrawn": args.withdrawn, "lightgbm": run["config"], "quantiles": run["quantiles"],
                   "min_calib": run["min_calib"], "final_model": run["final_model"]},
        "data": {"labels_path": str(args.labels), "labels_sha256": run["inputs"]["labels_sha256"], **label_manifest(args.labels),
                 "split": "development and live (read_split)", "counts": run["counts"],
                 "processed_dir": str(args.processed_dir), "processed_sha256": run["inputs"]["processed_sha256"],
                 "extraction_runs": run["inputs"]["extraction_runs"], "records_sha256": run["inputs"]["records_sha256"]},
        "code": git_info(),
        "metrics": {PREDICTOR_NAME: metrics["pooled"], "insufficient_support": metrics["insufficient_support"]},
        "artifact_uri": args.artifact_uri or str(args.out.resolve()),
        "runtime": runtime(started),
    }
    record["wandb_url"] = log_wandb(record, args.out)
    (args.out / "run_record.json").write_text(json.dumps(record, indent=1, default=str) + "\n")
    m = metrics["pooled"]
    print(f"train: {run_id} M3-04 predictor on {m['n']} development claims: median MAE {m['ae']:.4f} (B3 {m['ae_b3']:.4f}), "
          f"80% coverage {m['cov']:.4f}, Brier {m['brier']:.4f} (B1 {m['brier_b1']:.4f}, B2 {m['brier_b2']:.4f}); outputs {args.out}")
    return 0


# ---- main ------------------------------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", required=True, type=Path, help="label store parquet (labels/<run_id>/labels.parquet)")
    ap.add_argument("--out", required=True, type=Path, help="output directory; must not exist (create-only)")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--run-id", default=None, help="default: train_<UTC timestamp>")
    ap.add_argument("--artifact-uri", default=None, help="where the outputs live after the run, e.g. gs://claimledger/models/<run_id>/")
    ap.add_argument("--processed-dir", default=None, help="the label store's processed run: trains the M3-04 predictor (with --records)")
    ap.add_argument("--records", nargs="+", default=None, help="extraction record files (globs), for the M3-04 predictor")
    ap.add_argument("--features", default="base", help="the M3-04 predictor's feature variant (default base)")
    ap.add_argument("--withdrawn", default="drop", choices=("drop", "not_fulfilled", "reported_value"),
                    help="the predictor's withdrawn handling (default drop, M3-04; the frozen A0 of 2026-11-23: reported_value)")
    args = ap.parse_args(argv)
    if (args.processed_dir is None) != (args.records is None):
        ap.error("--processed-dir and --records go together (they select the M3-04 predictor)")

    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        # an existing EMPTY directory is accepted: Vertex AI pipelines create each step's output directory before the step starts
        print(f"train: {args.out} already exists and is not empty; outputs are create-only, choose a new directory", file=sys.stderr)
        return 2
    started = time.time()
    run_id = args.run_id or "train_" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.processed_dir is not None:
        return train_predictor(args, run_id, started)
    np.random.seed(args.seed)

    claims, counts = load_development(args.labels)
    x = features(claims)
    p = time_folds(claims, x, args.seed)
    metrics = evaluate(claims, p)
    scaler, model = fit_model(x, claims["fulfilled"], args.seed)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "model.json").write_text(json.dumps(model_json(scaler, model, len(claims)), indent=1) + "\n")
    (args.out / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n")
    record = {
        "run_id": run_id, "placeholder": True, "model": MODEL_NAME, "seed": args.seed,
        "config": {"features": FEATURES, "track_prior": list(TRACK_PRIOR), "C": 1.0, "max_iter": 2000, "threshold": 0.5,
                   "eval_years": [int(v) for v in EVAL_YEARS]},
        "data": {"labels_path": str(args.labels), "labels_sha256": sha256(args.labels), **label_manifest(args.labels),
                 "split": "development (read_split)", "counts": counts},
        "code": git_info(),
        "metrics": metrics,
        "artifact_uri": args.artifact_uri or str(args.out.resolve()),
        "runtime": runtime(started),
    }
    record["wandb_url"] = log_wandb(record, args.out)
    (args.out / "run_record.json").write_text(json.dumps(record, indent=1, default=str) + "\n")
    m = metrics[MODEL_NAME]
    print(f"train: {run_id} placeholder on {metrics['eval']['claims']} evaluation claims: brier {m['brier']:.4f}, auc {m['auc']}, "
          f"recall_not_fulfilled {m['recall_not_fulfilled']}; b2 brier {metrics['b2_base_rate']['brier']:.4f}; outputs {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
