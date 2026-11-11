"""M3-04 v0 (plan tasks M3-04.2-.4 and .7): train, evaluate and export the t0 outcome predictor on the label store, and write the
prediction table the API joins (C3.7; ADR-0021 decision 7). Development rows are used for fitting and evaluation, live rows for
prediction; the held-out split is never read (AGENTS.md section 5, ADR-0025). M3-03's tracked training entry point
(`src/predict/train.py`, PR #111) is meant to call this module in place of its placeholder model.

    uv run --project src/predict python -m src.predict.predictor \\
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \\
        --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \\
        --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' --features base \\
        --out ingest_outputs/predict_m304/m304_v0_base_20261108_r1

`--features base+macro --macro-dir ingest_outputs/macro_rt` adds the Philadelphia Fed real-time macro vintages (a team decision: the
source is outside ADR-0009's 22 indicators and the macro feature policy D23 is open).

Writes under --out: `model/` (19 LightGBM text files, prep.json, config.json, calibration.json), `predictions.parquet`,
`rolling.parquet` (the development evaluation's rows, with their outcomes; never served), `metrics.json`, `run.json`, `model_card.md`.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.resolve import split

from . import baselines, data, dataset, features, models

QCOLS = [f"q{t:.2f}" for t in models.QUANTILES]
PRED_COLUMNS = ["claim_id", "first_issue_id", "cik", "split", "as_of", "metric_family", "quantity", "unit", "guided_low",
                "guided_high", "side", "value_q10", "value_q50", "value_q90", "interval_level", "p_fulfilled", "calibration",
                "model_source", "model_version", "label_run_id"]


def sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def heldout_log_lines() -> int:
    p = split.ACCESS_LOG
    return sum(1 for _ in open(p)) if p.exists() else 0


def known_cols(X: pd.DataFrame) -> list[str]:
    return [c for c in X.columns if c.startswith("known_")]


def fit_calibrated(tr: pd.DataFrame, ca: pd.DataFrame, nums: list[str]) -> tuple[models.QuantileModel, dict]:
    m = models.QuantileModel(features.CATEGORICAL, nums).fit(tr, tr.target.to_numpy())
    cal = models.calibrate(m.predict(ca), ca.target.to_numpy(), ca.quantity.to_numpy())
    return m, cal


def predict_block(m: models.QuantileModel, cal: dict, X: pd.DataFrame) -> pd.DataFrame:
    q, src = models.apply_calibration(m.predict(X), X.quantity.to_numpy(), cal)
    out = pd.DataFrame(q, columns=QCOLS, index=X.index)
    out["calibration"] = src
    out["p_fulfilled"] = models.prob_fulfilled(q, X.threshold.to_numpy(), X.side.to_numpy())
    return out


def rolling(X: pd.DataFrame, nums: list[str]) -> pd.DataFrame:
    """Out-of-sample predictions of every development claim issued in a fold year, from the model of its fold, with the fold's base
    rate (share fulfilled among the claims the fold may use)."""
    parts = []
    for y, f in dataset.folds(X).items():
        m, cal = fit_calibrated(X[f["train"]], X[f["calib"]], nums)
        P = predict_block(m, cal, X[f["test"]])
        P["fold"] = y
        P["b2_p"] = float(X.loc[f["train"] | f["calib"], "fulfilled"].mean())
        parts.append(P)
    return pd.concat(parts)


def cluster_ci(d: pd.DataFrame, col: str, n: int, seed: int) -> list[float]:
    """Mean of `col` and its company-clustered 95% interval (multinomial resampling of companies)."""
    g = d.groupby("cik")[col].agg(["sum", "size"])
    sx, sw = g["sum"].to_numpy(), g["size"].to_numpy(float)
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(len(g), np.full(len(g), 1 / len(g)), size=n)
    stats = (draws @ sx) / (draws @ sw)
    return [round(float(sx.sum() / sw.sum()), 4), *[round(float(x), 4) for x in np.percentile(stats, [2.5, 97.5])]]


REL_BINS = 10  # reliability table and ECE: equal-width bins of p over [0, 1]


def b4_target(X: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """B4 prior surprise (M2-09, `baselines.prior_surprise`) in the target's units: the mean target of the company's development claims
    of the same quantity resolved strictly before t0, or 0 (the guidance midpoint) with fewer than `baselines.MIN_HISTORY` of them.
    Returns the prediction and the fallback flag."""
    pred, n = pd.Series(0.0, index=X.index), pd.Series(0, index=X.index, dtype=int)
    for _, g in X.groupby(["cik", "quantity"], sort=False):
        h = g.sort_values("resolved_at", kind="mergesort")
        csum = np.concatenate([[0.0], np.cumsum(h.target.to_numpy(float))])
        k = np.searchsorted(h.resolved_at.to_numpy("datetime64[ns]"), g.t0_date.to_numpy("datetime64[ns]"), side="left")
        n[g.index] = k
        pred[g.index] = np.where(k >= baselines.MIN_HISTORY, csum[k] / np.maximum(k, 1), 0.0)
    return pred, n < baselines.MIN_HISTORY


def reliability(p, f, bins: int = REL_BINS) -> tuple[float, list[dict]]:
    """Expected calibration error and reliability table of probabilities `p` against outcomes `f` (1 fulfilled, 0 not): equal-width
    bins over [0, 1], the last one including 1; ECE is the n-weighted mean of |mean p - share fulfilled| over the non-empty bins."""
    p, f = np.asarray(p, float), np.asarray(f, float)
    k = np.minimum((p * bins).astype(int), bins - 1)
    ece, rows = 0.0, []
    for b in range(bins):
        m = k == b
        if m.any():
            mp, sf = float(p[m].mean()), float(f[m].mean())
            ece += m.sum() / len(p) * abs(mp - sf)
            rows.append({"bin": [round(b / bins, 2), round((b + 1) / bins, 2)], "n": int(m.sum()), "mean_p": round(mp, 4),
                         "share_fulfilled": round(sf, 4)})
    return round(float(ece), 4), rows


def metrics(X: pd.DataFrame, P: pd.DataFrame, n_boot: int = 1000) -> dict:
    """Development metrics of the rolling predictions: quantiles (pinball; MAE and RMSE of the median against B3 the guidance midpoint
    and B4 the prior surprise; 80% coverage and width) and probabilities (Brier against B1 always fulfilled and B2 the fold's base
    rate; ECE in REL_BINS bins; the pooled reliability tables). B4 uses every development claim of `X` as history."""
    ok = P.calibration != "insufficient_support"
    P = P[ok]
    x = X.loc[P.index]
    b4, b4_fallback = (s.loc[P.index].to_numpy() for s in b4_target(X))
    qs, y, f = P[QCOLS].to_numpy(), x.target.to_numpy(), x.fulfilled.to_numpy(float)
    d = pd.DataFrame({"cik": x.cik.to_numpy(), "year": P.fold.to_numpy(), "group": x.company_group.astype(str).to_numpy(),
                      "quantity": x.quantity.to_numpy(), "f": f, "pinball": models.pinball(qs, y),
                      "ae": np.abs(y - qs[:, models.I50]), "ae_b3": np.abs(y),
                      "cov": ((y >= qs[:, models.I10]) & (y <= qs[:, models.I90])).astype(float),
                      "width": qs[:, models.I90] - qs[:, models.I10],
                      "brier": (P.p_fulfilled.to_numpy() - f) ** 2, "brier_b1": (1 - f) ** 2, "brier_b2": (P.b2_p.to_numpy() - f) ** 2,
                      "ae_b4": np.abs(y - b4), "se": (y - qs[:, models.I50]) ** 2, "se_b3": y ** 2, "se_b4": (y - b4) ** 2,
                      "b4_fallback": b4_fallback.astype(float), "p": P.p_fulfilled.to_numpy(), "p_b2": P.b2_p.to_numpy()})
    d["d_ae"], d["d_brier"], d["d_ae_b4"] = d.ae - d.ae_b3, d.brier - d.brier_b2, d.ae - d.ae_b4
    cols = ["pinball", "ae", "ae_b3", "cov", "width", "brier", "brier_b1", "brier_b2"]

    def block(s: pd.DataFrame, with_ci: bool) -> dict:
        r = {"n": int(len(s)), "companies": int(s.cik.nunique()), "share_fulfilled": round(float(s.f.mean()), 4)}
        r.update({c: round(float(s[c].mean()), 4) for c in cols})
        if with_ci:
            r["mae_minus_b3 [mean, 95% low, high]"] = cluster_ci(s, "d_ae", n_boot, models.SEED)
            r["brier_minus_b2 [mean, 95% low, high]"] = cluster_ci(s, "d_brier", n_boot, models.SEED)
        # M3-04.6, after the v0 keys (each interval draws from its own seeded generator, so the v0 values do not change)
        r.update({"ae_b4": round(float(s.ae_b4.mean()), 4), "b4_fallback_share": round(float(s.b4_fallback.mean()), 4),
                  "rmse": round(float(np.sqrt(s.se.mean())), 4), "rmse_b3": round(float(np.sqrt(s.se_b3.mean())), 4),
                  "rmse_b4": round(float(np.sqrt(s.se_b4.mean())), 4), "ece": reliability(s.p, s.f)[0],
                  "ece_b1": reliability(np.ones(len(s)), s.f)[0], "ece_b2": reliability(s.p_b2, s.f)[0]})
        if with_ci:
            r["mae_minus_b4 [mean, 95% low, high]"] = cluster_ci(s, "d_ae_b4", n_boot, models.SEED)
        return r
    return {"insufficient_support": int((~ok).sum()), "pooled": block(d, True),
            "by_year": {int(k): block(g, False) for k, g in d.groupby("year")},
            "by_quantity": {k: block(g, True) for k, g in d.groupby("quantity")},
            "by_company_group": {k: block(g, True) for k, g in d.groupby("group")},
            "reliability": {"bins": REL_BINS, "predictor": reliability(d.p, d.f)[1], "b2": reliability(d.p_b2, d.f)[1]}}


def claim_predictions(X: pd.DataFrame, P: pd.DataFrame, source: pd.Series, model_version: str) -> pd.DataFrame:
    """One row per predicted claim, the quantiles back on the claim's own scale (revenue in its unit; growth in percent). A claim
    without a prediction (`insufficient_support`) gets no row; `main` counts them."""
    keep = P.calibration != "insufficient_support"
    P, source = P[keep], source[keep]
    x = X.loc[P.index]
    val = {k: [dataset.value_from_surprise(q, s, m) for q, s, m in zip(x.quantity, P[f"q{t:.2f}"], x.midpoint)]
           for k, t in (("value_q10", 0.1), ("value_q50", 0.5), ("value_q90", 0.9))}
    return pd.DataFrame({
        "first_issue_id": x.proposition_id.to_numpy(), "cik": x.cik.to_numpy(), "split": x.split.to_numpy(),
        "as_of": x.t0_date.dt.date.astype(str).to_numpy(), "metric_family": x.metric_family.to_numpy(),
        "quantity": x.quantity.to_numpy(), "unit": np.where(x.quantity == "level", x.unit.astype(str), "percent"),
        "guided_low": x.guided_low.to_numpy(), "guided_high": x.guided_high.to_numpy(), "side": x.side.to_numpy(), **val,
        "interval_level": 0.8, "p_fulfilled": P.p_fulfilled.round(4).to_numpy(), "calibration": P.calibration.to_numpy(),
        "model_source": source.to_numpy(), "model_version": model_version, "label_run_id": x.label_run_id.to_numpy()})


def expand(pred: pd.DataFrame, mentions: pd.DataFrame) -> pd.DataFrame:
    """Every mention of a predicted claim gets its claim's first-issue prediction (`as_of` stays the first issue's t0)."""
    out = mentions.merge(pred, on="first_issue_id", how="inner", validate="m:1")
    return out[PRED_COLUMNS].sort_values(["cik", "as_of", "claim_id"], kind="mergesort").reset_index(drop=True)


def check_table(T: pd.DataFrame) -> None:
    """The prediction table's own invariants (also unit-tested)."""
    if list(T.columns) != PRED_COLUMNS or T.claim_id.duplicated().any():
        raise AssertionError("prediction table: wrong columns or a duplicated claim_id")
    if not set(T.split) <= {"development", "live"} or (pd.to_datetime(T.as_of[T.split == "development"]) >= pd.Timestamp(data.DEV_END)).any():
        raise AssertionError("prediction table: a row outside the development and live splits")
    v = T[["value_q10", "value_q50", "value_q90"]].dropna()
    if not ((v.value_q10 <= v.value_q50) & (v.value_q50 <= v.value_q90)).all():
        raise AssertionError("prediction table: quantiles out of order")
    p = T.p_fulfilled.dropna()
    if not ((p >= 0.025 - 1e-9) & (p <= 0.975 + 1e-9)).all():
        raise AssertionError("prediction table: a probability outside [0.025, 0.975]")


def git_state() -> dict:
    """Code commit and uncommitted changes; in the training image (no git, no .git) the commit is GIT_COMMIT, set at build."""
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()
    try:
        commit = run("rev-parse", "HEAD")
    except FileNotFoundError:
        commit = ""
    if not commit:
        return {"code_commit": os.environ.get("GIT_COMMIT", "unknown"), "uncommitted_changes_in_src": None}
    return {"code_commit": commit, "uncommitted_changes_in_src": bool(run("status", "--porcelain", "--", "src"))}


def model_card(run: dict, M: dict) -> str:
    p, i = M["pooled"], run["inputs"]
    mae, bri = p["mae_minus_b3 [mean, 95% low, high]"], p["brier_minus_b2 [mean, 95% low, high]"]
    mae4 = p["mae_minus_b4 [mean, 95% low, high]"]
    years = " / ".join(f"{y} {b['cov']:.2f}" for y, b in M["by_year"].items())
    low_y, low_b = min(M["by_year"].items(), key=lambda kv: kv[1]["cov"])
    skill = ("no skill beyond the base rate on development (the interval of the Brier difference includes zero)" if bri[1] <= 0 <= bri[2]
             else "better than the base rate on development" if bri[2] < 0 else "worse than the base rate on development")
    return "\n".join([
        f"# Model card: outcome predictor v0 (`{run['model_version']}`)", "",
        "Not investment advice. A missed guidance is not an accusation of bad faith.", "",
        "## What it predicts",
        "- For a company's numeric revenue guidance (a revenue level, or year-over-year growth in percent), at the claim's t0 (EDGAR "
        "acceptance time): the distribution of the realized value, as 19 quantiles, and the probability that the guidance is met under "
        "resolver v0.",
        "- Target: the realized surprise against the guidance midpoint (percent of the midpoint for levels, percentage points for growth). "
        "The API gets the 10%, 50% and 90% quantiles on the claim's own scale (an 80% interval) and p(fulfilled).",
        "- Method: one LightGBM quantile regressor per level 0.05 ... 0.95 (config c1, seed 20261104), split-conformal calibration per "
        f"claim kind (minimum {models.MIN_CALIB} claims), p read off the calibrated distribution at the claim's threshold.", "",
        "## Inputs (all public at t0)",
        f"- Categorical: {', '.join(features.CATEGORICAL)}.",
        f"- Numeric ({run['features']['variant']}): {', '.join(run['features']['numeric'])}.",
        "- Sources: the claim (label store), its sentence and filing context and first-reported XBRL revenue (processed run), the "
        "company's earlier development claims resolved before t0"
        + (", Philadelphia Fed real-time macro vintages available at t0" if run["features"]["variant"] == "base+macro" else "")
        + ". No price or licensed data.", "",
        "## Data",
        f"- Label store `{i['label_run_id']}` (rule `resolve_v0`), processed run `{i['processed_run']}`, extraction runs "
        f"{', '.join(i['extraction_runs'])}. Development split only (issued and resolved before 2025-01-01).",
        f"- Development claims modelled: {run['counts']['development']['modelled_claims']} "
        f"({len(run['counts']['development']['implausible_excluded'])} implausible level claims left out).",
        "- Final model: trained on claims resolved before 2024-01-01, calibrated on claims resolved in 2024.",
        f"- Predicted: {run['counts']['predictions']['live_claims']} live claims (open, issued from 2025-01-01) and "
        f"{run['counts']['predictions']['development_claims']} development claims of 2019-2024 (each from its rolling fold, out of "
        "sample). Held-out claims are never read; the API withholds their predictions (ADR-0025).", "",
        "## Development evaluation (rolling folds, test years 2019-2024)", "",
        "| n | pinball | MAE | MAE midpoint (B3) | MAE - B3 | 80% coverage | Brier | Brier base rate (B2) | Brier - B2 |",
        "|---|---|---|---|---|---|---|---|---|",
        f"| {p['n']} | {p['pinball']:.3f} | {p['ae']:.3f} | {p['ae_b3']:.3f} | {mae[0]:+.3f} [{mae[1]:+.3f}, {mae[2]:+.3f}] | "
        f"{p['cov']:.3f} | {p['brier']:.4f} | {p['brier_b2']:.4f} | {bri[0]:+.4f} [{bri[1]:+.4f}, {bri[2]:+.4f}] |", "",
        f"80% coverage by test year: {years}. Company-clustered 95% intervals.", "",
        f"RMSE {p['rmse']:.3f} (B3 {p['rmse_b3']:.3f}, B4 {p['rmse_b4']:.3f}). B4 prior surprise (M2-09; the midpoint for the "
        f"{p['b4_fallback_share']:.0%} of claims with fewer than {baselines.MIN_HISTORY} earlier resolved claims of the company and kind): "
        f"MAE {p['ae_b4']:.3f}, MAE - B4 {mae4[0]:+.3f} [{mae4[1]:+.3f}, {mae4[2]:+.3f}]. ECE of p ({REL_BINS} bins) {p['ece']:.3f} "
        f"(B1 {p['ece_b1']:.3f}, B2 {p['ece_b2']:.3f}).", "",
        "## Limitations",
        f"- The probability shows {skill}. On the held-out test, the research t0 candidate (variant base+macro) was worse than the base "
        "rate (Brier 0.120 against 0.099; branch `longtimenos/predict-asof-research`, results file 4.9).",
        f"- The interval assumes the next year resembles the calibration year; its lowest coverage was {low_b['cov']:.2f} in {low_y}.",
        "- For live claims the track-record features stop at the development cutoff: held-out outcomes are not used for model work "
        "(AGENTS.md section 5).",
        "- Labels are the label store as published; the research branch's label corrections are not applied.",
        "- Revenue level and growth claims with numeric bounds only; other claims get no model prediction.", ""])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.predictor")
    ap.add_argument("--labels", required=True, help="label store labels.parquet (ADR-0023)")
    ap.add_argument("--processed-dir", required=True, help="the label store's processed run (dim_company, fin_periods, filing_context, sentences)")
    ap.add_argument("--records", nargs="+", required=True, help="extraction record files (globs)")
    ap.add_argument("--features", choices=list(features.VARIANTS), default="base",
                    help="base (default) or base+macro (Philadelphia Fed real-time vintages; a team decision, D23)")
    ap.add_argument("--macro-dir", default="ingest_outputs/macro_rt", help="used only with --features base+macro")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--run-id", default=None, help="default: the name of --out (a pipeline step's output directory is not the run id)")
    a = ap.parse_args(argv)
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    run_id = a.run_id or out.name
    model_version = f"m3-04-v0:{run_id}"
    log_before = heldout_log_lines()
    recs_paths = sorted(p for g in a.records for p in glob.glob(g))

    dev, dcounts, drecs, drows = dataset.development_claims(a.labels, recs_paths)
    live, lcounts, lrecs, lrows = dataset.live_claims(a.labels, recs_paths)
    nums = features.VARIANTS[a.features]
    macro_dir = a.macro_dir if a.features == "base+macro" else None
    Xd = features.build(dev, drecs, a.processed_dir, macro_dir)
    Xl = features.build(live, lrecs, a.processed_dir, macro_dir, history=dev)
    dataset.assert_point_in_time(Xd, known_cols(Xd))
    dataset.assert_point_in_time(Xl, known_cols(Xl), live=True)
    print(f"development claims {len(Xd)}, live claims {len(Xl)} ({time.time() - t_start:.0f} s)", flush=True)

    R = rolling(Xd, nums)
    M = metrics(Xd, R, a.bootstrap)
    keep = ["proposition_id", "cik", "company_group", "quantity", "t0_date", "resolved_at", "target", "threshold", "side", "fulfilled"]
    Xd.loc[R.index, keep].join(R).to_parquet(out / "rolling.parquet")   # development only: the evaluation's rows, for reports
    print(f"rolling folds: {json.dumps(M['pooled'])}", flush=True)

    f = dataset.folds(Xd, years=(2025,))[2025]
    m, cal = fit_calibrated(Xd[f["train"]], Xd[f["calib"]], nums)
    m.save(out / "model")
    (out / "model" / "calibration.json").write_text(json.dumps(models.calibration_to_json(cal), indent=1) + "\n")
    L = predict_block(m, cal, Xl)
    reloaded = models.QuantileModel.load(out / "model").predict(Xl)
    if not np.array_equal(reloaded, m.predict(Xl)):
        raise AssertionError("the saved model does not reproduce the fitted model's predictions")

    preds = pd.concat([claim_predictions(Xd, R, "fold_" + R.fold.astype(str), model_version),
                       claim_predictions(Xl, L, pd.Series("final", index=L.index), model_version)], ignore_index=True)
    scored_dev = drows[drows.verdict.isin(data.SCORED)]
    live_ok = lrows[lrows.quantity.isin(data.NUMERIC_QUANTITIES) & lrows.op.notna() & lrows.guided_low.notna() & lrows.guided_high.notna()]
    T = expand(preds, pd.concat([dataset.mentions(scored_dev, Xd.loc[R.index]), dataset.mentions(live_ok, Xl)], ignore_index=True))
    check_table(T)
    T.to_parquet(out / "predictions.parquet", index=False)

    log_after = heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the run")
    P = Path(a.processed_dir)
    run = {
        "model_version": model_version, "seed": models.SEED, "config": models.CONFIG, "quantiles": list(models.QUANTILES),
        "min_calib": models.MIN_CALIB, "features": {"variant": a.features, "categorical": features.CATEGORICAL, "numeric": nums},
        "final_model": {"train": "development claims resolved before 2024-01-01", "calibrate": "development claims resolved in 2024",
                        "n_train": int(f["train"].sum()), "n_calibrate": int(f["calib"].sum()),
                        "calibration_groups": {g: s is not None for g, s in cal.items()}},
        "inputs": {"labels": a.labels, "labels_sha256": sha256(a.labels),
                   "label_run_id": sorted(set(drows.label_run_id) | set(lrows.label_run_id)),
                   "processed_run": sorted(set(drows.processed_run) | set(lrows.processed_run)),
                   "processed_dir": a.processed_dir,
                   "processed_sha256": {n: sha256(P / n) for n in ("dim_company.parquet", "fin_periods.parquet", "filing_context.parquet", "sentences.parquet")},
                   "extraction_runs": sorted({Path(p).parent.name for p in recs_paths}),
                   "records_sha256": {p: sha256(p) for p in recs_paths},
                   "macro_sha256": ({f"{s}.xlsx": sha256(Path(macro_dir) / f"{s}.xlsx") for s in features.MACRO_FILES} if macro_dir else None)},
        **git_state(),
        "counts": {"development": dcounts, "live": lcounts,
                   "predictions": {"development_claims": int(len(R)), "live_claims": int(len(L)), "rows": int(len(T)),
                                   "rows_by_split": T.split.value_counts().to_dict(),
                                   "claims_without_prediction": int((R.calibration == "insufficient_support").sum()
                                                                    + (L.calibration == "insufficient_support").sum())}},
        "heldout_access_log_lines": {"before": log_before, "after": log_after},
        "seconds": round(time.time() - t_start)}
    run["inputs"]["label_run_id"] = run["inputs"]["label_run_id"][0] if len(run["inputs"]["label_run_id"]) == 1 else run["inputs"]["label_run_id"]
    run["inputs"]["processed_run"] = run["inputs"]["processed_run"][0] if len(run["inputs"]["processed_run"]) == 1 else run["inputs"]["processed_run"]
    (out / "metrics.json").write_text(json.dumps(M, indent=1) + "\n")
    (out / "run.json").write_text(json.dumps(run, indent=1, default=str) + "\n")
    (out / "model_card.md").write_text(model_card(run, M))
    print(f"done in {run['seconds']} s -> {out}: {len(T)} prediction rows ({run['counts']['predictions']['rows_by_split']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
