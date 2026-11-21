"""M3-04.3 and M3-04.5: development-only variants of the v0 predictor, on v0's claims, rolling folds, probability and metrics. Nothing
here is served or published, and v0 (`predictor.py`) is unchanged. The specifications were fixed before any result was seen
(`docs/worklog/longtimenos/1111.md`):

  linear       M3-04.3: one linear quantile regression per level (`models.LinearQuantileModel`) with v0's per-kind split-conformal
               calibration
  aci_<step>   M3-04.5: v0's LightGBM quantiles with adaptive conformal inference (`models.aci_calibrate`, the paper's rule) for
               each step in `models.ACI_STEPS`; `aci_declared_<step>` the same with the rule as first declared (it runs away once the
               levels cross; kept because every variant tried is reported). Step 0 must give v0's quantiles exactly (checked).

    uv run --project src/predict python -m src.predict.variants \\
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \\
        --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \\
        --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' --features base \\
        --out ingest_outputs/predict_m304/variants_base_20261111

Writes under --out: `metrics_<variant>.json` (v0, recomputed as the reference; linear; every ACI rule and step), `variants.json` (pooled
numbers, coverage by year and the ACI levels side by side), `run.json` (inputs with sha256, code commit, specifications, counts, held-out
log) and `rolling_<variant>.parquet` (the development predictions with their outcomes, for reports; never served). The held-out split is
never read.

M4-01 (M4-01.2): candidate A6 of docs/experiments/ms4-predictor-protocol.md is this linear model, run through `predictor.py --candidate
A6` so that it has the M4-01 options (withdrawn claims, seed, run record); on the same claims its predictions equal `linear` here
(tests/predict/test_m401.py).
"""
from __future__ import annotations

import argparse
import glob
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import dataset, features, models, predictor

SUMMARY_KEYS = ["n", "pinball", "ae", "ae_b3", "rmse", "cov", "width", "brier", "brier_b2", "ece", "mae_minus_b3 [mean, 95% low, high]",
                "brier_minus_b2 [mean, 95% low, high]", "mae_minus_b4 [mean, 95% low, high]"]
SPEC = {
    "linear": "one scikit-learn QuantileRegressor per level 0.05 ... 0.95 (alpha 0, solver highs) on models.LinearPrep (training "
              "medians imputed with a missing flag, one-hot categoricals without the first level, standardised); v0's per-kind "
              "split-conformal calibration, probability and folds",
    "aci": "v0's LightGBM quantiles; per level one effective level shared by the claim kinds, starting at the level in the first test "
           "year (2019) and carried across the folds; rank ceil((n+1) * level) of the kind's sorted calibration residuals (pooled "
           "below models.MIN_CALIB), clipped to [1, n] for the quantile shown; update level += step * (level0 - hit) when the "
           "claim's outcome becomes public (resolved_at), applied to claims with a later t0",
    "paper": "hit = 1{y <= the level's own calibrated quantile}, 1 when the level is >= 1 and 0 when it is <= 0 (ACI's whole-line "
             "interval); added after the declared rule ran away",
    "declared": "hit = 1{y <= the level's column of the sorted quantiles shown}, the rule as first declared",
}


def _ns(s: pd.Series) -> np.ndarray:
    return s.to_numpy("datetime64[ns]").astype("int64")


def fold_parts(X: pd.DataFrame, nums: list[str]) -> list[dict]:
    """Per fold: v0's model and calibration (the calls of `predictor.rolling`), its raw test quantiles and calibration residuals, and
    the linear model's calibrated predictions."""
    parts = []
    for y, f in dataset.folds(X).items():
        tr, ca, te = X[f["train"]], X[f["calib"]], X[f["test"]]
        b2 = float(X.loc[f["train"] | f["calib"], "fulfilled"].mean())
        m, cal = predictor.fit_calibrated(tr, ca, nums)
        lin = models.LinearQuantileModel(features.CATEGORICAL, nums).fit(tr, tr.target.to_numpy())
        lcal = models.calibrate(lin.predict(ca), ca.target.to_numpy(), ca.quantity.to_numpy())
        parts.append({"year": y, "index": te.index, "b2_p": b2, "v0": predictor.predict_block(m, cal, te),
                      "linear": predictor.predict_block(lin, lcal, te), "q_raw": m.predict(te),
                      "residuals": models.calibration_residuals(m.predict(ca), ca.target.to_numpy(), ca.quantity.to_numpy())})
    return parts


def stack(parts: list[dict], key: str) -> pd.DataFrame:
    out = []
    for p in parts:
        P = p[key].copy()
        P["fold"], P["b2_p"] = p["year"], p["b2_p"]
        out.append(P)
    return pd.concat(out)


def aci(X: pd.DataFrame, parts: list[dict], step: float, rule: str = "paper") -> tuple[pd.DataFrame, np.ndarray]:
    """The rolling predictions with ACI at `step` under `rule` (same rows and columns as `predictor.rolling`), and the effective levels
    used."""
    idx = np.concatenate([np.asarray(p["index"]) for p in parts])
    x = X.loc[idx]
    res = [p["residuals"] for p in parts for _ in range(len(p["index"]))]
    qs, src, used = models.aci_calibrate(np.vstack([p["q_raw"] for p in parts]), x.quantity.to_numpy(), res, _ns(x.t0_date),
                                         _ns(x.resolved_at), x.target.to_numpy(float), step, rule)
    P = pd.DataFrame(qs, columns=predictor.QCOLS, index=idx)
    P["calibration"] = src
    P["p_fulfilled"] = models.prob_fulfilled(qs, x.threshold.to_numpy(), x.side.to_numpy())
    P["fold"] = np.concatenate([[p["year"]] * len(p["index"]) for p in parts])
    P["b2_p"] = np.concatenate([[p["b2_p"]] * len(p["index"]) for p in parts])
    return P, used


def same_predictions(A: pd.DataFrame, B: pd.DataFrame) -> bool:
    cols = predictor.QCOLS + ["p_fulfilled"]
    return (A.index.equals(B.index) and np.array_equal(A[cols].to_numpy(float), B[cols].to_numpy(float), equal_nan=True)
            and (A.calibration.to_numpy() == B.calibration.to_numpy()).all())


def level_summary(P: pd.DataFrame, used: np.ndarray) -> dict:
    """Mean effective level of q0.10 and q0.90 by test year (the nominal levels are 0.1 and 0.9)."""
    d = pd.DataFrame({"year": P.fold.to_numpy(), "q0.10": used[:, models.I10], "q0.90": used[:, models.I90]})
    return {int(y): {k: round(float(g[k].mean()), 4) for k in ("q0.10", "q0.90")} for y, g in d.groupby("year")}


def summary(M: dict) -> dict:
    return {**{k: M["pooled"][k] for k in SUMMARY_KEYS}, "insufficient_support": M["insufficient_support"],
            "cov_by_year": {y: b["cov"] for y, b in M["by_year"].items()},
            "width_by_year": {y: b["width"] for y, b in M["by_year"].items()}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.variants")
    ap.add_argument("--labels", required=True, help="label store labels.parquet (ADR-0023)")
    ap.add_argument("--processed-dir", required=True, help="the label store's processed run")
    ap.add_argument("--records", nargs="+", required=True, help="extraction record files (globs)")
    ap.add_argument("--features", choices=list(features.VARIANTS), default="base")
    ap.add_argument("--macro-dir", default="ingest_outputs/macro_rt", help="used only with --features base+macro")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args(argv)
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before = predictor.heldout_log_lines()
    recs_paths = sorted(p for g in a.records for p in glob.glob(g))

    dev, dcounts, drecs, _ = dataset.development_claims(a.labels, recs_paths)
    nums = features.VARIANTS[a.features]
    macro_dir = a.macro_dir if a.features == "base+macro" else None
    Xd = features.build(dev, drecs, a.processed_dir, macro_dir)
    dataset.assert_point_in_time(Xd, predictor.known_cols(Xd))
    print(f"development claims {len(Xd)} ({time.time() - t_start:.0f} s)", flush=True)

    parts = fold_parts(Xd, nums)
    runs = {"v0": stack(parts, "v0"), "linear": stack(parts, "linear")}
    if not same_predictions(runs["v0"], predictor.rolling(Xd, nums)):
        raise AssertionError("the v0 reference differs from predictor.rolling")
    levels = {}
    for rule in models.ACI_RULES:
        if not same_predictions(aci(Xd, parts, 0.0, rule)[0], runs["v0"]):
            raise AssertionError(f"ACI ({rule}) with step 0 does not reproduce v0's calibrated quantiles")
        for s in models.ACI_STEPS:
            name = f"aci_{s}" if rule == "paper" else f"aci_{rule}_{s}"
            runs[name], used = aci(Xd, parts, s, rule)
            levels[name] = level_summary(runs[name], used)
    print(f"variants fitted ({time.time() - t_start:.0f} s)", flush=True)

    M = {k: predictor.metrics(Xd, P, a.bootstrap) for k, P in runs.items()}
    keep = ["proposition_id", "cik", "company_group", "quantity", "t0_date", "resolved_at", "target", "threshold", "side", "fulfilled"]
    for k, m in M.items():
        (out / f"metrics_{k}.json").write_text(json.dumps(m, indent=1) + "\n")
        Xd.loc[runs[k].index, keep].join(runs[k]).to_parquet(out / f"rolling_{k}.parquet")
    (out / "variants.json").write_text(json.dumps({"features": a.features, "summary": {k: summary(m) for k, m in M.items()},
                                                   "aci_effective_levels_by_year": levels}, indent=1) + "\n")
    log_after = predictor.heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the run")
    P = Path(a.processed_dir)
    run = {
        "features": {"variant": a.features, "categorical": features.CATEGORICAL, "numeric": nums},
        "variants": {"v0": "predictor.rolling (the reference)", "linear": SPEC["linear"],
                     **{(f"aci_{s}" if r == "paper" else f"aci_{r}_{s}"): f"{SPEC['aci']}; {SPEC[r]}; step {s}"
                        for r in models.ACI_RULES for s in models.ACI_STEPS}},
        "checks": {"v0_equals_predictor_rolling": True, "aci_step_0_equals_v0": list(models.ACI_RULES)},
        "seed": models.SEED, "v0_config": models.CONFIG, "quantiles": list(models.QUANTILES), "min_calib": models.MIN_CALIB,
        "inputs": {"labels": a.labels, "labels_sha256": predictor.sha256(a.labels),
                   "processed_dir": a.processed_dir,
                   "processed_sha256": {n: predictor.sha256(P / n) for n in ("dim_company.parquet", "fin_periods.parquet",
                                                                              "filing_context.parquet", "sentences.parquet")},
                   "extraction_runs": sorted({Path(p).parent.name for p in recs_paths}),
                   "records_sha256": {p: predictor.sha256(p) for p in recs_paths},
                   "macro_sha256": ({f"{s}.xlsx": predictor.sha256(Path(macro_dir) / f"{s}.xlsx") for s in features.MACRO_FILES}
                                    if macro_dir else None)},
        **predictor.git_state(),
        "counts": {"development": dcounts, "rolling_claims": int(len(runs["v0"]))},
        "heldout_access_log_lines": {"before": log_before, "after": log_after},
        "seconds": round(time.time() - t_start)}
    (out / "run.json").write_text(json.dumps(run, indent=1, default=str) + "\n")
    for k, m in M.items():
        p = m["pooled"]
        print(f"{k:12s} pinball {p['pinball']:.3f}  MAE {p['ae']:.3f}  cov {p['cov']:.3f}  width {p['width']:.2f}  Brier {p['brier']:.4f}  "
              f"cov by year {[b['cov'] for b in m['by_year'].values()]}")
    print(f"done in {run['seconds']} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
