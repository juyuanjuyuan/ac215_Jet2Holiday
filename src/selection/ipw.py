"""Path 2, inverse probability weighting (M4-03.3).

The propensity pi(X) = P(R = 1 | X) is fitted on the whole population with covariates known at t0 (tier, metric family, form, section,
issue year, quarters ahead, GAAP or non-GAAP basis), cross-fitted with folds grouped by company so no company's own rows score it. The family's rate is the
Hajek estimate sum(R Y / pi) / sum(R / pi) over its rows.

Assumption, stated wherever the number is shown: missing at random given X (whether a claim gets a verdict depends on Y only through X).
It cannot be tested from the data; the bounds (bounds.py) are what holds without it."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

CATEGORICAL = ["tier", "family", "metric_basis", "doc_type", "section", "year"]
NUMERIC = ["quarters_ahead"]
LEARNERS = ("logistic", "boosting")


def design(pop: pd.DataFrame) -> pd.DataFrame:
    """One-hot covariates (a missing category is its own level) and quarters ahead with a missing indicator."""
    cats = [c for c in CATEGORICAL if c in pop.columns]
    x = pd.get_dummies(pop[cats].astype(str).fillna("missing"), columns=cats, dtype=float)
    for c in NUMERIC:
        if c in pop.columns:
            v = pd.to_numeric(pop[c], errors="coerce")
            x[f"{c}_missing"] = v.isna().astype(float)
            x[c] = v.fillna(0).clip(-4, 12)
    return x


def _model(learner: str, seed: int):
    if learner == "logistic":
        return LogisticRegression(max_iter=2000, C=1.0)
    if learner == "boosting":
        return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, max_leaf_nodes=15, random_state=seed)
    raise ValueError(f"unknown learner {learner!r}; one of {LEARNERS}")


def propensity(pop: pd.DataFrame, learner: str = "logistic", folds: int = 5, seed: int = 20261129) -> np.ndarray:
    """Cross-fitted P(R = 1 | X), folds grouped by company (cik)."""
    x = design(pop).to_numpy()
    r = pop["R"].to_numpy()
    groups = pop["cik"].astype(str).to_numpy()
    k = min(folds, len(np.unique(groups)))
    pi = np.full(len(pop), np.nan)
    for train, test in GroupKFold(n_splits=k).split(x, r, groups):
        if np.unique(r[train]).size < 2:
            pi[test] = r[train].mean()
            continue
        m = _model(learner, seed).fit(x[train], r[train])
        pi[test] = m.predict_proba(x[test])[:, 1]
    return pi


def hajek(r: np.ndarray, y: np.ndarray, pi: np.ndarray, clip: float = 0.01) -> float:
    """sum(R Y / pi) / sum(R / pi), pi clipped from below at `clip`."""
    w = r / np.clip(pi, clip, 1.0)
    s = w.sum()
    return float(np.nansum(w * np.nan_to_num(y)) / s) if s > 0 else math.nan


def company_bootstrap(fam: pd.DataFrame, pi: np.ndarray, reps: int = 300, seed: int = 20261129, clip: float = 0.01) -> tuple[float, float]:
    """95% percentile interval of the Hajek estimate, resampling companies with replacement (claims of one company are not independent).
    The propensities are held fixed (the refit is not repeated), so the interval is somewhat too narrow; stated in the README."""
    rng = np.random.default_rng(seed)
    ciks = fam["cik"].astype(str).to_numpy()
    uniq = np.unique(ciks)
    idx = {c: np.flatnonzero(ciks == c) for c in uniq}
    r, y = fam["R"].to_numpy(), fam["Y"].to_numpy()
    est = []
    for _ in range(reps):
        take = np.concatenate([idx[c] for c in rng.choice(uniq, size=uniq.size, replace=True)])
        est.append(hajek(r[take], y[take], pi[take], clip))
    est = np.array([e for e in est if not math.isnan(e)])
    if est.size == 0:
        return (math.nan, math.nan)
    return (float(np.quantile(est, 0.025)), float(np.quantile(est, 0.975)))


def overlap(r: np.ndarray, pi: np.ndarray, clip: float = 0.01) -> dict:
    """Propensity quantiles for rows with and without a verdict, the share of scored rows with pi < 0.05, the largest weight's share
    of all weight and the effective sample size of the weights (Kish)."""
    w = (r / np.clip(pi, clip, 1.0))[r == 1]
    q = lambda a: [float(v) for v in np.quantile(a, [0.05, 0.25, 0.5, 0.75, 0.95])] if a.size else []   # noqa: E731
    return {"pi_scored_q05_q25_q50_q75_q95": q(pi[r == 1]), "pi_missing_q05_q25_q50_q75_q95": q(pi[r == 0]),
            "scored_below_0.05": float((pi[r == 1] < 0.05).mean()) if (r == 1).any() else math.nan,
            "max_weight_share": float(w.max() / w.sum()) if w.size else math.nan,
            "effective_n": float(w.sum() ** 2 / (w ** 2).sum()) if w.size else math.nan}


def estimates(pop: pd.DataFrame, learners: tuple[str, ...] = LEARNERS, clips: tuple[float, ...] = (0.01, 0.05), reps: int = 300,
              seed: int = 20261129) -> tuple[pd.DataFrame, dict, dict[str, np.ndarray]]:
    """Per family and learner: the Hajek estimate at each clip, its company-bootstrap interval (first clip), overlap diagnostics, and
    the cross-fitted propensities (by learner, aligned with `pop`'s rows; `pop` must have a 0..n-1 index)."""
    rows, diag, pis = [], {}, {}
    for learner in learners:
        pi = propensity(pop, learner, seed=seed)
        pis[learner] = pi
        diag[learner] = {"all": overlap(pop["R"].to_numpy(), pi)}
        for fam, g in pop.groupby("family"):
            p = pi[g.index.to_numpy()]
            r, y = g["R"].to_numpy(), g["Y"].to_numpy()
            row = {"family": fam, "learner": learner, "rows": len(g), "scored": int(r.sum())}
            for c in clips:
                row[f"ipw_clip_{c:g}"] = hajek(r, y, p, c)
            row["ipw_low"], row["ipw_high"] = company_bootstrap(g, p, reps=reps, seed=seed, clip=clips[0])
            rows.append(row)
            diag[learner][fam] = overlap(r, p)
    return pd.DataFrame(rows), diag, pis
