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

M4-01.2 (docs/experiments/ms4-predictor-protocol.md): `--candidate A0 ... A7` runs a group A candidate of the protocol (`CANDIDATES`),
`--seed` sets the model seed (default `models.SEED`), `--withdrawn not_fulfilled` applies ADR-0035 and decision D-2 as first confirmed to
withdrawn claims (`--withdrawn reported_value`: D-2 as changed on 2026-11-21, a withdrawn claim also keeps its reported value as its value
target), and `--evaluate-only` writes only `rolling.parquet`, `metrics.json` and `run.json` (required for A2-A7, which are never served).
Without these flags the run is the M3-04 v0 run above, with the same predictions; `metrics.json` adds the Murphy decomposition.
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

# M4-01.2: the group A candidates of docs/experiments/ms4-predictor-protocol.md (section 4), each one change from A0.
#   model        lightgbm: `models.QuantileModel` (config c1, ADR-0028); linear: `models.LinearQuantileModel` (M3-04.3); empirical:
#                `models.EmpiricalQuantileModel` (the training target's quantiles per claim kind)
#   features     a `features.VARIANTS` key; None: no features (the empirical model uses only the claim kind)
#   calibration  per_kind: split-conformal per claim kind, at least `models.MIN_CALIB` claims, else pooled (ADR-0028); pooled: one
#                calibration group for all kinds; none: the raw quantiles, sorted per claim (the rearrangement A0 applies after its
#                shift, so p can be read off), no conformal step
CANDIDATES = {
    "A0": {"model": "lightgbm", "features": "base", "calibration": "per_kind"},
    "A1": {"model": "lightgbm", "features": "base+macro", "calibration": "per_kind"},
    "A2": {"model": "lightgbm", "features": "base_no_xbrl_history", "calibration": "per_kind"},
    "A3": {"model": "lightgbm", "features": "base_no_track_record", "calibration": "per_kind"},
    "A4": {"model": "lightgbm", "features": "base", "calibration": "pooled"},
    "A5": {"model": "lightgbm", "features": "base", "calibration": "none"},
    "A6": {"model": "linear", "features": "base", "calibration": "per_kind"},
    "A7": {"model": "empirical", "features": None, "calibration": "per_kind"},
}
# Only A0's model and calibration (A0, A1) get a final model, prediction table and model card. A2-A5 cannot replace A0 (protocol section
# 6, item 4); A6 and A7 have no saved-model format yet, and replacing A0 needs a new ADR and model run anyway (section 6, item 5).
FULL_RUN = ("A0", "A1")
WITHDRAWN_RULE = {
    "drop": "left out of every claim set (the M3-04 behaviour); rows counted",
    "not_fulfilled": "binary label not fulfilled in B2, the track record and every probability metric (ADR-0035 item 2); no value "
                     "target: left out of fitting, calibration and the value metrics (M4-01 decision D-2 as first confirmed); predicted",
    "reported_value": "binary label not fulfilled in B2, the track record and every probability metric (ADR-0035 item 2); value target "
                      "from the reported value when it exists and became public before 2025-01-01, the claim then resolved on that "
                      "date: fitted, calibrated and in the value metrics like any claim (M4-01 decision D-2 as changed on 2026-11-21); "
                      "without such a value as not_fulfilled; predicted",
}


def candidate_id(spec: dict) -> str | None:
    """The protocol id of a (model, features, calibration) spec, or None when it is not a group A candidate."""
    return next((k for k, v in CANDIDATES.items() if v == spec), None)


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


def make_model(model: str, nums: list[str], seed: int = models.SEED):
    """An unfitted model of a candidate's kind (`CANDIDATES`). Only LightGBM uses the seed; the other two are deterministic."""
    if model == "lightgbm":
        return models.QuantileModel(features.CATEGORICAL, nums, seed=seed)
    if model == "linear":
        return models.LinearQuantileModel(features.CATEGORICAL, nums)
    if model == "empirical":
        return models.EmpiricalQuantileModel()
    raise ValueError(f"unknown model {model!r}")


def calibration_groups(X: pd.DataFrame, calibration: str) -> np.ndarray:
    """The conformal groups: the claim kind (per_kind, A0) or one group for all claims (pooled, A4)."""
    if calibration == "per_kind":
        return X.quantity.to_numpy()
    if calibration == "pooled":
        return np.full(len(X), "pooled", dtype=object)
    raise ValueError(f"calibration {calibration!r} has no groups")


def fit_calibrated(tr: pd.DataFrame, ca: pd.DataFrame, nums: list[str], model: str = "lightgbm", calibration: str = "per_kind",
                   seed: int = models.SEED) -> tuple:
    """The model fitted on `tr` and its conformal shifts from `ca` (None without a conformal step). The defaults are A0."""
    m = make_model(model, nums, seed).fit(tr, tr.target.to_numpy())
    cal = None if calibration == "none" else models.calibrate(m.predict(ca), ca.target.to_numpy(), calibration_groups(ca, calibration))
    return m, cal


def predict_block(m, cal: dict | None, X: pd.DataFrame, calibration: str = "per_kind") -> pd.DataFrame:
    if calibration == "none":
        q, src = np.sort(m.predict(X), axis=1), np.full(len(X), "none", dtype=object)
    else:
        q, src = models.apply_calibration(m.predict(X), calibration_groups(X, calibration), cal)
    out = pd.DataFrame(q, columns=QCOLS, index=X.index)
    out["calibration"] = src
    out["p_fulfilled"] = models.prob_fulfilled(q, X.threshold.to_numpy(), X.side.to_numpy())
    return out


def rolling(X: pd.DataFrame, nums: list[str], model: str = "lightgbm", calibration: str = "per_kind",
            seed: int = models.SEED) -> pd.DataFrame:
    """Out-of-sample predictions of every development claim issued in a fold year, from the model of its fold, with the fold's base
    rate (share fulfilled among the claims the fold may use). The defaults are A0. A claim without a value target (a withdrawn claim
    under `--withdrawn not_fulfilled`, or one without a usable reported value under `reported_value`) is predicted in its test year and
    counts in the base rate as not fulfilled, but is never fitted or calibrated on."""
    parts = []
    value = X.target.notna()
    for y, f in dataset.folds(X).items():
        m, cal = fit_calibrated(X[f["train"] & value], X[f["calib"] & value], nums, model, calibration, seed)
        P = predict_block(m, cal, X[f["test"]], calibration)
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


def murphy(p, f, bins: int = REL_BINS) -> dict:
    """Murphy decomposition of the Brier score of probabilities `p` against outcomes `f` (1 fulfilled, 0 not), in `reliability()`'s
    equal-width bins (k: the bin of a claim; n_k claims, mean p p_k and share fulfilled f_k in bin k; share fulfilled f over all N):
      reliability  sum_k n_k/N (p_k - f_k)^2                     (lower is better)
      resolution   sum_k n_k/N (f_k - f)^2                       (higher is better)
      uncertainty  f (1 - f)                                     (the outcomes' own variance; B2 of the same sample would reach it)
      within_bin   1/N sum_i (p_i - p_k(i))^2 - 2/N sum_i (p_i - p_k(i)) (f_i - f_k(i)): the two terms binning adds (Stephenson, Coelho
                   and Jolliffe 2008), 0 when p is constant within each bin
    so that brier = reliability - resolution + uncertainty + within_bin exactly. Unrounded floats; NaN for no claims."""
    p, f = np.asarray(p, dtype=float), np.asarray(f, dtype=float)
    if not len(p):
        return {k: float("nan") for k in ("brier", "reliability", "resolution", "uncertainty", "within_bin")}
    k = np.minimum((p * bins).astype(int), bins - 1)
    n_k = np.bincount(k, minlength=bins).astype(float)
    div = np.where(n_k > 0, n_k, 1.0)
    p_k, f_k = np.bincount(k, weights=p, minlength=bins) / div, np.bincount(k, weights=f, minlength=bins) / div
    w, f_all = n_k / len(p), float(f.mean())
    dp, df = p - p_k[k], f - f_k[k]
    return {"brier": float(np.mean((p - f) ** 2)), "reliability": float(np.sum(w * (p_k - f_k) ** 2)),
            "resolution": float(np.sum(w * (f_k - f_all) ** 2)), "uncertainty": f_all * (1.0 - f_all),
            "within_bin": float(np.mean(dp ** 2) - 2.0 * np.mean(dp * df))}


def _ci(d: pd.DataFrame, col: str, n: int) -> list[float] | None:
    """`cluster_ci` with the fixed bootstrap seed `models.SEED`; None for no claims."""
    return cluster_ci(d, col, n, models.SEED) if len(d) else None


def metrics(X: pd.DataFrame, P: pd.DataFrame, n_boot: int = 1000) -> dict:
    """Development metrics of the rolling predictions: quantiles (pinball; MAE and RMSE of the median against B3 the guidance midpoint
    and B4 the prior surprise; 80% coverage and width) and probabilities (Brier against B1 always fulfilled and B2 the fold's base
    rate; ECE in REL_BINS bins; the pooled reliability tables). B4 uses every development claim of `X` with a target as history.

    M4-01.2: a claim without a value target (a withdrawn claim under `--withdrawn not_fulfilled`) enters only the probability metrics,
    as not fulfilled (n, share_fulfilled, Brier, ECE, the reliability tables, the Murphy decomposition; ADR-0035); the value metrics
    leave it out (decision D-2's default). After the M3-04.6 keys each block adds `n_value` (claims in the value metrics), `n_withdrawn`
    and the Murphy decomposition of the predictor's (`murphy`) and B2's (`murphy_b2`) Brier score. Without withdrawn claims every
    earlier key keeps its value."""
    ok = P.calibration != "insufficient_support"
    P = P[ok]
    x = X.loc[P.index]
    b4, b4_fallback = (s.reindex(P.index).to_numpy() for s in b4_target(X[X.target.notna()]))
    qs, y, f = P[QCOLS].to_numpy(), x.target.to_numpy(), x.fulfilled.to_numpy(float)
    d = pd.DataFrame({"cik": x.cik.to_numpy(), "year": P.fold.to_numpy(), "group": x.company_group.astype(str).to_numpy(),
                      "quantity": x.quantity.to_numpy(), "f": f, "pinball": models.pinball(qs, y),
                      "ae": np.abs(y - qs[:, models.I50]), "ae_b3": np.abs(y),
                      "cov": ((y >= qs[:, models.I10]) & (y <= qs[:, models.I90])).astype(float),
                      "width": qs[:, models.I90] - qs[:, models.I10],
                      "brier": (P.p_fulfilled.to_numpy() - f) ** 2, "brier_b1": (1 - f) ** 2, "brier_b2": (P.b2_p.to_numpy() - f) ** 2,
                      "ae_b4": np.abs(y - b4), "se": (y - qs[:, models.I50]) ** 2, "se_b3": y ** 2, "se_b4": (y - b4) ** 2,
                      "b4_fallback": b4_fallback.astype(float), "p": P.p_fulfilled.to_numpy(), "p_b2": P.b2_p.to_numpy(),
                      "value": ~np.isnan(y.astype(float)),
                      "withdrawn": x["withdrawn"].to_numpy(bool) if "withdrawn" in x else np.zeros(len(x), dtype=bool)})
    d["d_ae"], d["d_brier"], d["d_ae_b4"] = d.ae - d.ae_b3, d.brier - d.brier_b2, d.ae - d.ae_b4
    cols = ["pinball", "ae", "ae_b3", "cov", "width", "brier", "brier_b1", "brier_b2"]
    value_cols = {"pinball", "ae", "ae_b3", "cov", "width"}

    def block(s: pd.DataFrame, with_ci: bool) -> dict:
        v = s[s.value]                                          # the value metrics' claims (all of s without withdrawn claims)
        r = {"n": int(len(s)), "companies": int(s.cik.nunique()), "share_fulfilled": round(float(s.f.mean()), 4)}
        r.update({c: round(float((v if c in value_cols else s)[c].mean()), 4) for c in cols})
        if with_ci:
            r["mae_minus_b3 [mean, 95% low, high]"] = _ci(v, "d_ae", n_boot)
            r["brier_minus_b2 [mean, 95% low, high]"] = _ci(s, "d_brier", n_boot)
        # M3-04.6, after the v0 keys (each interval draws from its own seeded generator, so the v0 values do not change)
        r.update({"ae_b4": round(float(v.ae_b4.mean()), 4), "b4_fallback_share": round(float(v.b4_fallback.mean()), 4),
                  "rmse": round(float(np.sqrt(v.se.mean())), 4), "rmse_b3": round(float(np.sqrt(v.se_b3.mean())), 4),
                  "rmse_b4": round(float(np.sqrt(v.se_b4.mean())), 4), "ece": reliability(s.p, s.f)[0],
                  "ece_b1": reliability(np.ones(len(s)), s.f)[0], "ece_b2": reliability(s.p_b2, s.f)[0]})
        if with_ci:
            r["mae_minus_b4 [mean, 95% low, high]"] = _ci(v, "d_ae_b4", n_boot)
        # M4-01.2, after the M3-04.6 keys
        r.update({"n_value": int(len(v)), "n_withdrawn": int(s.withdrawn.sum()),
                  "murphy": {k: round(val, 6) for k, val in murphy(s.p, s.f).items()},
                  "murphy_b2": {k: round(val, 6) for k, val in murphy(s.p_b2, s.f).items()}})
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
        f"- Method: one LightGBM quantile regressor per level 0.05 ... 0.95 (config c1, seed {run['seed']}), split-conformal calibration per "
        f"claim kind (minimum {models.MIN_CALIB} claims), p read off the calibrated distribution at the claim's threshold.", "",
        "## Inputs (all public at t0)",
        f"- Categorical: {', '.join(features.CATEGORICAL)}.",
        f"- Numeric ({run['features']['variant']}): {', '.join(run['features']['numeric'])}.",
        "- Sources: the claim (label store), its sentence and filing context and first-reported XBRL revenue (processed run), the "
        "company's earlier development claims resolved before t0"
        + (", Philadelphia Fed real-time macro vintages available at t0" if run["features"]["variant"] == "base+macro" else "")
        + ". No price or licensed data.", "",
        "## Data",
        f"- Label store `{i['label_run_id']}` (rule `{', '.join(i.get('rule_version') or ['resolve_v0'])}`), processed run "
        f"`{i['processed_run']}`, extraction runs "
        f"{', '.join(i['extraction_runs'])}. Development split only (issued and resolved before 2025-01-01).",
        f"- Development claims modelled: {run['counts']['development']['modelled_claims']} "
        f"({len(run['counts']['development']['implausible_excluded'])} implausible level claims left out)."
        + ("" if run.get("withdrawn", {}).get("handling", "drop") == "drop" else
           f" {run['counts']['development']['withdrawn']['modelled_claims']} of them withdrawn: not fulfilled in every probability "
           "metric (ADR-0035); " + ("in the value model and the value metrics with their reported value when it was public before "
           f"2025-01-01 ({run['counts']['development']['withdrawn'].get('modelled_with_value_target', 0)} claims; decision D-2 as "
           "changed on 2026-11-21)." if run["withdrawn"]["handling"] == "reported_value" else
           "left out of the value model and the value metrics.")),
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


MODEL_CONFIG = {  # what run.json records under "config" for each model kind
    "linear": "one scikit-learn QuantileRegressor per level (alpha 0, solver highs) on models.LinearPrep (M3-04.3)",
    "empirical": "the training target's empirical quantiles per claim kind (numpy default), the pooled ones for a kind without claims",
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.predictor")
    ap.add_argument("--labels", required=True, help="label store labels.parquet (ADR-0023)")
    ap.add_argument("--processed-dir", required=True, help="the label store's processed run (dim_company, fin_periods, filing_context, sentences)")
    ap.add_argument("--records", nargs="+", required=True, help="extraction record files (globs)")
    ap.add_argument("--candidate", choices=list(CANDIDATES), default=None,
                    help="a group A candidate of the M4-01 protocol (docs/experiments/ms4-predictor-protocol.md, section 4): sets the "
                         "model, features and calibration (CANDIDATES). Default: A0's model and calibration with --features")
    ap.add_argument("--features", choices=list(features.VARIANTS), default=None,
                    help="base (default; A0), base+macro (Philadelphia Fed real-time vintages, ADR-0038; A1), base_no_xbrl_history (A2) "
                         "or base_no_track_record (A3)")
    ap.add_argument("--macro-dir", default="ingest_outputs/macro_rt", help="used only with --features base+macro")
    ap.add_argument("--seed", type=int, default=models.SEED,
                    help=f"LightGBM's seed (default {models.SEED}); the M4-01 seed check also runs 20261105 and 20261106")
    ap.add_argument("--withdrawn", choices=list(data.WITHDRAWN_HANDLING), default="drop",
                    help="drop (default; the M3-04 behaviour): withdrawn claims are left out. not_fulfilled (the first M4-01 runs, "
                         "protocol section 2): " + WITHDRAWN_RULE["not_fulfilled"] + ". reported_value (group A under decision D-2 as "
                         "changed on 2026-11-21): " + WITHDRAWN_RULE["reported_value"])
    ap.add_argument("--evaluate-only", action="store_true",
                    help="the rolling development evaluation only (rolling.parquet, metrics.json, run.json): no live claims, final "
                         "model, prediction table or model card. Required for every candidate other than A0 and A1")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--run-id", default=None, help="default: the name of --out (a pipeline step's output directory is not the run id)")
    a = ap.parse_args(argv)
    if a.candidate is None:
        spec = {**CANDIDATES["A0"], "features": a.features or "base"}
    else:
        spec = CANDIDATES[a.candidate]
        if a.features is not None and a.features != spec["features"]:
            ap.error(f"--features {a.features} contradicts --candidate {a.candidate}, whose features are {spec['features']}")
    cid = candidate_id(spec)
    if cid not in FULL_RUN and not a.evaluate_only:
        ap.error(f"candidate {cid} is evaluated on development folds only and never served (protocol section 6): add --evaluate-only")
    variant, ev_only = spec["features"], a.evaluate_only
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    run_id = a.run_id or out.name
    model_version = f"m3-04-v0:{run_id}"
    log_before = heldout_log_lines()
    recs_paths = sorted(p for g in a.records for p in glob.glob(g))

    dev, dcounts, drecs, drows = dataset.development_claims(a.labels, recs_paths, a.withdrawn)
    live, lcounts, lrecs, lrows = (None, None, None, None) if ev_only else dataset.live_claims(a.labels, recs_paths)
    nums = features.VARIANTS[variant] if variant is not None else []
    macro_dir = a.macro_dir if variant == "base+macro" else None
    Xd = features.build(dev, drecs, a.processed_dir, macro_dir)
    Xl = None if ev_only else features.build(live, lrecs, a.processed_dir, macro_dir, history=dev)
    dataset.assert_point_in_time(Xd, known_cols(Xd))
    if Xl is not None:
        dataset.assert_point_in_time(Xl, known_cols(Xl), live=True)
    print(f"candidate {cid}: development claims {len(Xd)}, " + ("live claims not read" if Xl is None else f"live claims {len(Xl)}")
          + f" ({time.time() - t_start:.0f} s)", flush=True)

    R = rolling(Xd, nums, spec["model"], spec["calibration"], a.seed)
    M = metrics(Xd, R, a.bootstrap)
    keep = ["proposition_id", "cik", "company_group", "quantity", "t0_date", "resolved_at", "target", "threshold", "side", "fulfilled"]
    if a.withdrawn != "drop":                                           # so reports can count the withdrawn claims, and group B's B1
        keep += ["verdict", "withdrawn"]                                # can be scored with or without them
    Xd.loc[R.index, keep].join(R).to_parquet(out / "rolling.parquet")   # development only: the evaluation's rows, for reports
    print(f"rolling folds: {json.dumps(M['pooled'])}", flush=True)
    rolling_counts = {"claims": int(len(R)), "insufficient_support": int((R.calibration == "insufficient_support").sum()),
                      "withdrawn": int(Xd.loc[R.index, "withdrawn"].sum())}

    final, L, T = None, None, None
    if not ev_only:
        f = dataset.folds(Xd, years=(2025,))[2025]
        value = Xd.target.notna()                                     # withdrawn claims without a value target are never fitted on
        m, cal = fit_calibrated(Xd[f["train"] & value], Xd[f["calib"] & value], nums, spec["model"], spec["calibration"], a.seed)
        m.save(out / "model")
        (out / "model" / "calibration.json").write_text(json.dumps(models.calibration_to_json(cal), indent=1) + "\n")
        L = predict_block(m, cal, Xl, spec["calibration"])
        reloaded = models.QuantileModel.load(out / "model").predict(Xl)
        if not np.array_equal(reloaded, m.predict(Xl)):
            raise AssertionError("the saved model does not reproduce the fitted model's predictions")

        preds = pd.concat([claim_predictions(Xd, R, "fold_" + R.fold.astype(str), model_version),
                           claim_predictions(Xl, L, pd.Series("final", index=L.index), model_version)], ignore_index=True)
        scored_dev = drows[drows.verdict.isin(data.SCORED + ((data.WITHDRAWN,) if a.withdrawn != "drop" else ()))]
        live_ok = lrows[lrows.quantity.isin(data.NUMERIC_QUANTITIES) & lrows.op.notna() & lrows.guided_low.notna() & lrows.guided_high.notna()]
        T = expand(preds, pd.concat([dataset.mentions(scored_dev, Xd.loc[R.index]), dataset.mentions(live_ok, Xl)], ignore_index=True))
        check_table(T)
        T.to_parquet(out / "predictions.parquet", index=False)
        final = {"train": "development claims resolved before 2024-01-01", "calibrate": "development claims resolved in 2024",
                 "n_train": int((f["train"] & value).sum()), "n_calibrate": int((f["calib"] & value).sum()),
                 "calibration_groups": {g: s is not None for g, s in cal.items()}}

    log_after = heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the run")
    P = Path(a.processed_dir)
    rows_used = [drows] + ([] if lrows is None else [lrows])
    run = {
        "candidate": {"id": cid, **spec, "evaluate_only": ev_only, "protocol": "docs/experiments/ms4-predictor-protocol.md, section 4"},
        "model_version": None if ev_only else model_version, "seed": a.seed,
        "config": models.CONFIG if spec["model"] == "lightgbm" else MODEL_CONFIG[spec["model"]], "quantiles": list(models.QUANTILES),
        "min_calib": models.MIN_CALIB,
        "features": ({"variant": variant, "categorical": features.CATEGORICAL, "numeric": nums} if variant is not None else
                     {"variant": None, "categorical": [], "numeric": [], "group": "quantity"}),
        "final_model": final,
        "inputs": {"labels": a.labels, "labels_sha256": sha256(a.labels),
                   "label_run_id": sorted(set().union(*(set(r.label_run_id) for r in rows_used))),
                   "processed_run": sorted(set().union(*(set(r.processed_run) for r in rows_used))),
                   "rule_version": sorted(set().union(*(set(r.rule_version.dropna()) for r in rows_used if "rule_version" in r))),
                   "processed_dir": a.processed_dir,
                   "processed_sha256": {n: sha256(P / n) for n in ("dim_company.parquet", "fin_periods.parquet", "filing_context.parquet", "sentences.parquet")},
                   "extraction_runs": sorted({Path(p).parent.name for p in recs_paths}),
                   "records_sha256": {p: sha256(p) for p in recs_paths},
                   "macro_sha256": ({f"{s}.xlsx": sha256(Path(macro_dir) / f"{s}.xlsx") for s in features.MACRO_FILES} if macro_dir else None)},
        **git_state(),
        "counts": {"development": dcounts, "live": lcounts,
                   "predictions": None if ev_only else {
                       "development_claims": int(len(R)), "live_claims": int(len(L)), "rows": int(len(T)),
                       "rows_by_split": T.split.value_counts().to_dict(),
                       "claims_without_prediction": int((R.calibration == "insufficient_support").sum()
                                                        + (L.calibration == "insufficient_support").sum())},
                   "rolling": rolling_counts},
        "withdrawn": {"handling": a.withdrawn, "rule": WITHDRAWN_RULE[a.withdrawn]},
        "bootstrap": {"draws": a.bootstrap, "seed": models.SEED},
        "heldout_access_log_lines": {"before": log_before, "after": log_after},
        "seconds": round(time.time() - t_start)}
    run["inputs"]["label_run_id"] = run["inputs"]["label_run_id"][0] if len(run["inputs"]["label_run_id"]) == 1 else run["inputs"]["label_run_id"]
    run["inputs"]["processed_run"] = run["inputs"]["processed_run"][0] if len(run["inputs"]["processed_run"]) == 1 else run["inputs"]["processed_run"]
    (out / "metrics.json").write_text(json.dumps(M, indent=1) + "\n")
    (out / "run.json").write_text(json.dumps(run, indent=1, default=str) + "\n")
    if not ev_only:
        (out / "model_card.md").write_text(model_card(run, M))
        print(f"done in {run['seconds']} s -> {out}: {len(T)} prediction rows ({run['counts']['predictions']['rows_by_split']})")
    else:
        print(f"done in {run['seconds']} s -> {out}: candidate {cid}, {len(R)} development claims evaluated (evaluate only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
