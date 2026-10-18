"""The four numeric outcome baselines of M2-09 (protocol section 3).

B1 always fulfilled, B2 development base rate (fit on the fold's training set), B3 guidance midpoint,
B4 prior surprise (company history resolved before the claim's t0). None of them reads the claim's own outcome.
Implied labels judge a predicted value with the resolver's own predicate (src.resolve.rule.predicate).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.resolve.rule import predicate

from .data import EVAL_YEARS, training_mask

MIN_HISTORY = 2


def always_fulfilled(claims: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"b1_p": 1.0, "b1_label": 1}, index=claims.index)


def base_rate(claims: pd.DataFrame, years=EVAL_YEARS) -> pd.DataFrame:
    """p = share of fulfilled claims in each evaluation year's training set; NaN outside the evaluation years."""
    p = pd.Series(np.nan, index=claims.index)
    n_train = pd.Series(np.nan, index=claims.index)
    for y in years:
        train = training_mask(claims, y)
        rows = claims["year"] == y
        if not rows.any():
            continue
        if not train.any():
            raise ValueError(f"evaluation year {y} has no training claims")
        p[rows] = claims.loc[train, "fulfilled"].mean()
        n_train[rows] = int(train.sum())
    return pd.DataFrame({"b2_p": p, "b2_label": (p >= 0.5).astype("Int64").where(p.notna()), "b2_n_train": n_train})


def midpoint(claims: pd.DataFrame) -> pd.DataFrame:
    pred = claims["midpoint"].astype(float)
    return pd.DataFrame({"b3_pred": pred, "b3_label": implied_label(claims, pred)})


def _surprise(quantity: str, realized: float, mid: float) -> float:
    return realized / mid - 1.0 if quantity == "level" else realized - mid


def _apply(quantity: str, mid: float, s: float) -> float:
    return mid * (1.0 + s) if quantity == "level" else mid + s


def prior_surprise(claims: pd.DataFrame, min_history: int = MIN_HISTORY) -> pd.DataFrame:
    """Mean past surprise of the same company and quantity over claims resolved strictly before this claim's t0."""
    pred = pd.Series(np.nan, index=claims.index)
    n_hist = pd.Series(0, index=claims.index, dtype=int)
    for (_, q), grp in claims.groupby(["cik", "quantity"], sort=True):
        hist = grp.sort_values("resolved_at", kind="mergesort")
        s = np.array([_surprise(q, r, m) for r, m in zip(hist["realized"], hist["midpoint"])], dtype=float)
        times = hist["resolved_at"].to_numpy()
        csum = np.concatenate([[0.0], np.cumsum(s)])
        for idx, row in grp.iterrows():
            k = int(np.searchsorted(times, row["t0_date"].to_datetime64(), side="left"))  # resolved_at < t0
            n_hist[idx] = k
            mean_s = csum[k] / k if k >= min_history else 0.0
            pred[idx] = _apply(q, row["midpoint"], mean_s)
    fallback = n_hist < min_history
    return pd.DataFrame({"b4_pred": pred, "b4_label": implied_label(claims, pred), "b4_n_history": n_hist, "b4_fallback": fallback})


def implied_label(claims: pd.DataFrame, pred: pd.Series) -> pd.Series:
    """1 if the predicted value would meet the claim under rule resolve_v0, else 0."""
    out = []
    for (op, lo, hi, tol), v in zip(claims[["op", "guided_low", "guided_high", "tolerance"]].itertuples(index=False), pred):
        out.append(int(predicate(op, lo, hi, float(v), 0.0 if pd.isna(tol) else float(tol))["verdict"] == "fulfilled"))
    return pd.Series(out, index=claims.index, dtype=int)


def all_baselines(claims: pd.DataFrame, years=EVAL_YEARS, min_history: int = MIN_HISTORY) -> pd.DataFrame:
    return pd.concat([always_fulfilled(claims), base_rate(claims, years), midpoint(claims),
                      prior_surprise(claims, min_history)], axis=1)
