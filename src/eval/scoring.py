"""M4-02.6/.7: the held-out metrics of the protocol (docs/experiments/ms4-heldout-protocol.md, sections 5 and 6) as functions of a
per-claim frame. The definitions are those of the development evaluation (`src/predict/predictor.py`; M4-01 protocol section 5), so
development and held-out numbers compare:

  value        pinball loss averaged over the 19 levels, MAE and RMSE of the median, 80% coverage (q0.10-q0.90) and mean width
  probability  Brier with the Murphy decomposition, ECE and the reliability table, 10 equal-width bins of p over [0, 1]
  paired       the mean difference of a per-claim loss between two models on the same claims

Intervals: company-clustered bootstrap, `N_BOOT` draws, seed `SEED`, 95% percentile. Within a cell every metric uses the same company
resamples (as `predictor.cluster_ci`, which draws them again from the same seed for each metric), so an unweighted mean gets exactly
`predictor.cluster_ci`'s interval. A cell with fewer than `MIN_CELL` claims shows its counts only, no metric (protocol section 6).

The per-claim frame has one row per scored claim and the columns
  cik, quantity, year, company_group, w        identity, issue year, ADR-0020 group, the claim's weight in weighted cells
  f                                            1 fulfilled, 0 otherwise (withdrawn counts as not fulfilled, ADR-0035 item 2)
  withdrawn                                    bool, reported as a count
  value_ok                                     bool: the claim enters the value metrics (withdrawn claims follow M4-01 decision D-2)
and, per model m, any of
  m.pinball, m.ae, m.se, m.cov, m.width        per-claim value losses (in the target's units)
  m.p                                          p(fulfilled)
A metric is computed for a model when its column exists; a claim with a missing value for that model is left out of that metric (the
frame's count of claims is shown next to it).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.predict import models

SEED = 20261104
N_BOOT = 1000
MIN_CELL = 30
REL_BINS = 10
VALUE_MEANS = {"pinball": "pinball", "mae": "ae", "coverage80": "cov", "width80": "width"}   # metric -> per-claim column suffix
PAIR_METRICS = {"pinball": ("pinball", "value"), "mae": ("ae", "value"), "brier": ("brier", "prob")}
GROUP_COLUMNS = {   # ADR-0020 item 3: the 50; the 300 weighted by inclusion_prob; the 350 unweighted, for reference only
    "original_50": ("original_50", False),
    "added_300_weighted": ("added_300", True),
    "all_350_unweighted": (None, False),
}


# ---- per-claim losses ----------------------------------------------------------------------------------------------------------------

def quantile_losses(qs: np.ndarray, y: np.ndarray) -> dict[str, np.ndarray]:
    """Per-claim value losses of a 19-level quantile prediction (`models.QUANTILES`) against the target y. A row with any missing
    quantile (no prediction) or a missing target gets NaN."""
    qs, y = np.asarray(qs, dtype=float), np.asarray(y, dtype=float)
    ok = ~np.isnan(qs).any(axis=1) & ~np.isnan(y)
    out = {k: np.full(len(y), np.nan) for k in ("pinball", "ae", "se", "cov", "width")}
    if ok.any():
        q, t = qs[ok], y[ok]
        out["pinball"][ok] = models.pinball(q, t)
        out["ae"][ok] = np.abs(t - q[:, models.I50])
        out["se"][ok] = (t - q[:, models.I50]) ** 2
        out["cov"][ok] = ((t >= q[:, models.I10]) & (t <= q[:, models.I90])).astype(float)
        out["width"][ok] = q[:, models.I90] - q[:, models.I10]
    return out


def point_losses(pred: np.ndarray, y: np.ndarray) -> dict[str, np.ndarray]:
    """Per-claim absolute and squared error of a point prediction (NaN where either is missing)."""
    pred, y = np.asarray(pred, dtype=float), np.asarray(y, dtype=float)
    return {"ae": np.abs(y - pred), "se": (y - pred) ** 2}


# ---- weighted statistics -------------------------------------------------------------------------------------------------------------

def _wmean(x: np.ndarray, wt: np.ndarray) -> float:
    m = ~np.isnan(x) & (wt > 0)
    s = wt[m].sum()
    return float((wt[m] * x[m]).sum() / s) if s > 0 else math.nan


def _bins(p: np.ndarray, bins: int) -> np.ndarray:
    return np.minimum((p * bins).astype(int), bins - 1)


def probability_stats(p: np.ndarray, f: np.ndarray, wt: np.ndarray | None = None, bins: int = REL_BINS) -> dict[str, float]:
    """Brier, its Murphy decomposition over `bins` equal-width bins (reliability, resolution, uncertainty; `within_bin` is Brier minus
    rel - res + unc, zero when p is constant within each bin) and ECE (the weighted mean of |mean p - share fulfilled| over the bins).
    Unweighted, ECE equals `predictor.reliability`'s. Claims with a missing p are left out."""
    p, f = np.asarray(p, dtype=float), np.asarray(f, dtype=float)
    wt = np.ones(len(p)) if wt is None else np.asarray(wt, dtype=float)
    m = ~np.isnan(p) & (wt > 0)
    p, f, wt = p[m], f[m], wt[m]
    W = wt.sum()
    if W <= 0:
        return {k: math.nan for k in ("brier", "reliability", "resolution", "uncertainty", "within_bin", "ece")}
    brier = float((wt * (p - f) ** 2).sum() / W)
    obar = float((wt * f).sum() / W)
    k = _bins(p, bins)
    Wk = np.bincount(k, weights=wt, minlength=bins)
    nz = Wk > 0
    pk = np.bincount(k, weights=wt * p, minlength=bins)[nz] / Wk[nz]
    ok = np.bincount(k, weights=wt * f, minlength=bins)[nz] / Wk[nz]
    share = Wk[nz] / W
    rel = float((share * (pk - ok) ** 2).sum())
    res = float((share * (ok - obar) ** 2).sum())
    unc = obar * (1 - obar)
    return {"brier": brier, "reliability": rel, "resolution": res, "uncertainty": unc, "within_bin": brier - (rel - res + unc),
            "ece": float((share * np.abs(pk - ok)).sum())}


def reliability_table(p, f, w=None, bins: int = REL_BINS) -> list[dict]:
    """The reliability table: per non-empty bin its interval, n, (weighted) mean p and share fulfilled. Unweighted, the rows equal
    `predictor.reliability`'s."""
    p, f = np.asarray(p, dtype=float), np.asarray(f, dtype=float)
    w = np.ones(len(p)) if w is None else np.asarray(w, dtype=float)
    m = ~np.isnan(p)
    p, f, w = p[m], f[m], w[m]
    k = _bins(p, bins)
    rows = []
    for b in range(bins):
        s = k == b
        if s.any():
            rows.append({"bin": [round(b / bins, 2), round((b + 1) / bins, 2)], "n": int(s.sum()),
                         "mean_p": round(float((w[s] * p[s]).sum() / w[s].sum()), 4),
                         "share_fulfilled": round(float((w[s] * f[s]).sum() / w[s].sum()), 4)})
    return rows


# ---- one cell ------------------------------------------------------------------------------------------------------------------------

def model_names(d: pd.DataFrame) -> list[str]:
    return sorted({c.split(".", 1)[0] for c in d.columns if "." in c})


def _arrays(d: pd.DataFrame) -> dict[str, np.ndarray]:
    """The cell's columns as float arrays, value losses already masked to `value_ok` rows."""
    vo = d["value_ok"].to_numpy(bool)
    A = {"f": d["f"].to_numpy(float)}
    for c in d.columns:
        if "." in c:
            x = d[c].to_numpy(float)
            A[c] = x if c.endswith(".p") else np.where(vo, x, np.nan)
    return A


def _stats(A: dict[str, np.ndarray], wt: np.ndarray, pairs: list[tuple[str, str, str]], value_cell: bool) -> dict[str, float]:
    """Every metric of the cell at row weights `wt` (the claim weights, times a bootstrap draw's company multiplicities)."""
    out: dict[str, float] = {}
    f = A["f"]
    for m in sorted({c.split(".", 1)[0] for c in A if "." in c}):
        if value_cell:
            for name, col in VALUE_MEANS.items():
                if f"{m}.{col}" in A:
                    out[f"{m}.{name}"] = _wmean(A[f"{m}.{col}"], wt)
            if f"{m}.se" in A:
                mse = _wmean(A[f"{m}.se"], wt)
                out[f"{m}.rmse"] = math.sqrt(mse) if not math.isnan(mse) else math.nan
        if f"{m}.p" in A:
            for k, v in probability_stats(A[f"{m}.p"], f, wt).items():
                out[f"{m}.{k}"] = v
    for a, b, metric in pairs:
        col, rows = PAIR_METRICS[metric]
        if rows == "value" and not value_cell:
            continue
        if col == "brier":
            if f"{a}.p" not in A or f"{b}.p" not in A:
                continue
            x = (A[f"{a}.p"] - f) ** 2 - (A[f"{b}.p"] - f) ** 2
        else:
            if f"{a}.{col}" not in A or f"{b}.{col}" not in A:
                continue
            x = A[f"{a}.{col}"] - A[f"{b}.{col}"]
        out[f"{a}-{b}.{metric}"] = _wmean(x, wt)
    return out


def company_draws(cik: pd.Series, n: int = N_BOOT, seed: int = SEED) -> np.ndarray:
    """(n, rows) multiplicities: each draw resamples the companies with replacement (multinomial, as `predictor.cluster_ci`), and each
    row gets its company's count."""
    ciks = np.sort(cik.unique())
    rng = np.random.default_rng(seed)
    C = rng.multinomial(len(ciks), np.full(len(ciks), 1 / len(ciks)), size=n)
    return C[:, np.searchsorted(ciks, cik.to_numpy())]


def cell(d: pd.DataFrame, pairs: list[tuple[str, str, str]] = (), weighted: bool = False, n_boot: int = N_BOOT, seed: int = SEED,
         min_cell: int = MIN_CELL) -> dict:
    """Counts, then every metric as [point, 95% low, 95% high]. Probability metrics need `min_cell` claims, value metrics `min_cell`
    claims with `value_ok`; below that the cell shows counts only. `weighted` uses the column `w` (else every claim weighs 1)."""
    n, n_value = int(len(d)), int(d["value_ok"].sum()) if len(d) else 0
    out = {"n": n, "n_value": n_value, "companies": int(d["cik"].nunique()) if n else 0,
           "fulfilled": int(d["f"].sum()) if n else 0, "withdrawn": int(d["withdrawn"].sum()) if n else 0, "weighted": weighted}
    if n < min_cell:
        out["sparse"] = True
        return out
    value_cell = n_value >= min_cell
    if not value_cell:
        out["value_sparse"] = True
    w = d["w"].to_numpy(float) if weighted else np.ones(n)
    A = _arrays(d)
    point = _stats(A, w, list(pairs), value_cell)
    C = company_draws(d["cik"], n_boot, seed)
    boots = {k: [] for k in point}
    for i in range(n_boot):
        s = _stats(A, C[i] * w, list(pairs), value_cell)
        for k in point:
            if not math.isnan(s.get(k, math.nan)):
                boots[k].append(s[k])
    for k, v in point.items():
        lo, hi = (np.percentile(boots[k], [2.5, 97.5]) if boots[k] else (math.nan, math.nan))
        out[k] = [_r(v), _r(lo), _r(hi)]
    return out


def _r(x: float) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 4)


# ---- the breakdowns ------------------------------------------------------------------------------------------------------------------

def evaluate(d: pd.DataFrame, pairs: list[tuple[str, str, str]] = (), n_boot: int = N_BOOT, seed: int = SEED,
             min_cell: int = MIN_CELL) -> dict:
    """Pooled, by claim kind, by issue year and in the three company-group columns of ADR-0020, each cell with its counts; plus the
    pooled reliability table of every model with a probability."""
    def c(sub, weighted=False):
        return cell(sub, pairs, weighted, n_boot, seed, min_cell)
    groups = {}
    for name, (g, weighted) in GROUP_COLUMNS.items():
        groups[name] = c(d if g is None else d[d["company_group"] == g], weighted)
    return {
        "pooled": c(d),
        "by_quantity": {str(k): c(g) for k, g in d.groupby("quantity", sort=True)},
        "by_year": {int(k): c(g) for k, g in d.groupby("year", sort=True)},
        "by_company_group": groups,
        "other_company_group_claims": int((~d["company_group"].isin([g for g, _ in GROUP_COLUMNS.values() if g])).sum()),
        "reliability": {m: reliability_table(d[f"{m}.p"], d["f"]) for m in model_names(d) if f"{m}.p" in d},
        "settings": {"bootstrap_draws": n_boot, "seed": seed, "min_cell": min_cell, "bins": REL_BINS, "interval": "95% percentile",
                     "cluster": "cik", "pairs": [f"{a}-{b}.{m}" for a, b, m in pairs]},
    }
