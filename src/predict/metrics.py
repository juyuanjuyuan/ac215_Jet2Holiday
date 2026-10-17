"""Metrics and company-clustered bootstrap intervals for the M2-09 baselines (protocol section 4)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def auc(y: np.ndarray, score: np.ndarray) -> float | None:
    """Probability that a fulfilled claim scores above a not-fulfilled one (ties count half); None if undefined."""
    y = np.asarray(y, dtype=int)
    score = np.asarray(score, dtype=float)
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0 or np.all(score == score[0]):
        return None
    ranks = pd.Series(score).rank(method="average").to_numpy()
    return float((ranks[y == 1].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def classification(y, label, p=None) -> dict:
    y = np.asarray(y, dtype=int)
    label = np.asarray(label, dtype=int)
    nf = y == 0
    pred_nf = label == 0
    out = {
        "n": int(len(y)),
        "accuracy": float((y == label).mean()) if len(y) else None,
        "recall_not_fulfilled": float((pred_nf & nf).sum() / nf.sum()) if nf.sum() else None,
        "precision_not_fulfilled": float((pred_nf & nf).sum() / pred_nf.sum()) if pred_nf.sum() else None,
    }
    if p is not None:
        p = np.asarray(p, dtype=float)
        out["brier"] = float(np.mean((p - y) ** 2)) if len(y) else None
        out["auc"] = auc(y, p)
    return out


def numeric(quantity: str, realized, pred) -> dict:
    r = np.asarray(realized, dtype=float)
    v = np.asarray(pred, dtype=float)
    if quantity == "level":
        err = np.abs(v - r) / np.abs(r)
        name = "ape"
    else:
        err = np.abs(v - r)
        name = "abs_error_pp"
    return {"n": int(len(r)), f"mean_{name}": float(err.mean()) if len(r) else None,
            f"median_{name}": float(np.median(err)) if len(r) else None}


def bootstrap(df: pd.DataFrame, fn, group: str = "cik", n: int = 2000, seed: int = 20261017) -> dict:
    """95 % percentile intervals of every numeric value fn(df) returns, resampling whole companies."""
    rng = np.random.default_rng(seed)
    groups = np.array(sorted(df[group].unique()))
    by_group = {g: df.index[df[group] == g] for g in groups}
    draws: dict[str, list[float]] = {}
    for _ in range(n):
        pick = rng.choice(groups, size=len(groups), replace=True)
        sample = df.loc[np.concatenate([by_group[g] for g in pick])]
        for k, v in fn(sample).items():
            if isinstance(v, (int, float)) and v is not None and not (isinstance(v, float) and math.isnan(v)) and k != "n":
                draws.setdefault(k, []).append(float(v))
    return {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for k, v in sorted(draws.items())}
