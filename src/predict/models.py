"""M3-04.3/.4: the v0 outcome predictor. One LightGBM quantile regressor per level, split-conformal calibration (CQR) per claim kind,
and the probability that the claim is met, read off the calibrated distribution.

Frozen from the local exploration on development folds (branch `longtimenos/predict-asof-research`, results file sections 4.1-4.2):
config c1 of the six configs fixed there before any result was seen, 19 levels 0.05 ... 0.95, seed 20261104. Nothing is chosen here.

Calibration, one-sided per level: on the calibration block the residual of level tau is r = y - q_tau(x). The calibrated quantile is
q_tau(x) plus the ceil((n+1) tau)-th smallest r, per claim kind with at least MIN_CALIB rows, else pooled, else `insufficient_support`;
the calibrated quantiles are then sorted. P(fulfilled) comes from the piecewise-linear CDF through them, with 0.025 of tail mass on
each side, so p stays in [0.025, 0.975].
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

QUANTILES = tuple(round(0.05 * k, 2) for k in range(1, 20))
MIN_CALIB = 30
CONFIG = {"num_leaves": 7, "learning_rate": 0.05, "n_estimators": 400, "min_child_samples": 40}  # research config c1
SEED = 20261104
I10, I50, I90 = (QUANTILES.index(t) for t in (0.1, 0.5, 0.9))


def _text(v: pd.Series) -> pd.Series:
    """A categorical column as strings; a missing value becomes "NA"."""
    return v.map(lambda x: "NA" if pd.isna(x) else str(x))


class Prep:
    """LightGBM design matrix: numerics as float (NaN kept), then categoricals as pandas categories with the training levels."""

    def __init__(self, cats: list[str], nums: list[str]):
        self.cats, self.nums = list(cats), list(nums)

    def fit(self, X: pd.DataFrame) -> "Prep":
        self.levels = {c: sorted(_text(X[c]).unique()) for c in self.cats}
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        Z = X[self.nums].astype(float).copy()
        for c in self.cats:
            Z[c] = pd.Categorical(_text(X[c]), categories=self.levels[c])
        return Z

    def to_dict(self) -> dict:
        return {"cats": self.cats, "nums": self.nums, "levels": self.levels}

    @classmethod
    def from_dict(cls, d: dict) -> "Prep":
        p = cls(d["cats"], d["nums"])
        p.levels = d["levels"]
        return p


class QuantileModel:
    """One LightGBM quantile regressor per level of QUANTILES."""

    def __init__(self, cats: list[str], nums: list[str], config: dict | None = None, seed: int = SEED):
        self.config, self.seed = dict(config or CONFIG), seed
        self.prep = Prep(cats, nums)

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "QuantileModel":
        import lightgbm as lgb
        Z = self.prep.fit(X).transform(X)
        self.boosters = {}
        for q in QUANTILES:
            m = lgb.LGBMRegressor(objective="quantile", alpha=q, random_state=self.seed, verbose=-1, n_jobs=1, **self.config)
            self.boosters[q] = m.fit(Z, y).booster_
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        Z = self.prep.transform(X)
        return np.column_stack([self.boosters[q].predict(Z) for q in QUANTILES])

    def save(self, d: Path) -> None:
        d = Path(d)
        d.mkdir(parents=True, exist_ok=True)
        for q, b in self.boosters.items():
            b.save_model(str(d / f"q{q:.2f}.txt"))
        (d / "prep.json").write_text(json.dumps(self.prep.to_dict(), indent=1) + "\n")
        (d / "config.json").write_text(json.dumps({"config": self.config, "seed": self.seed, "quantiles": list(QUANTILES)}, indent=1) + "\n")

    @classmethod
    def load(cls, d: Path) -> "QuantileModel":
        import lightgbm as lgb
        d = Path(d)
        meta = json.loads((d / "config.json").read_text())
        if tuple(meta["quantiles"]) != QUANTILES:
            raise ValueError("the saved model has another quantile grid")
        m = cls([], [], meta["config"], meta["seed"])
        m.prep = Prep.from_dict(json.loads((d / "prep.json").read_text()))
        m.boosters = {q: lgb.Booster(model_file=str(d / f"q{q:.2f}.txt")) for q in QUANTILES}
        return m


def calibrate(q_cal: np.ndarray, y_cal: np.ndarray, groups_cal: np.ndarray) -> dict:
    """Per group (and 'pooled'): the additive shift of every quantile level, or None below MIN_CALIB rows."""
    def shifts(qs, ys):
        n = len(ys)
        if n < MIN_CALIB:
            return None
        r = ys[:, None] - qs
        out = []
        for j, tau in enumerate(QUANTILES):
            k = min(max(math.ceil((n + 1) * tau), 1), n)
            out.append(np.sort(r[:, j])[k - 1])
        return np.array(out)
    cal = {"pooled": shifts(q_cal, y_cal)}
    for g in np.unique(groups_cal):
        m = groups_cal == g
        cal[str(g)] = shifts(q_cal[m], y_cal[m])
    return cal


def apply_calibration(q: np.ndarray, groups: np.ndarray, cal: dict) -> tuple[np.ndarray, np.ndarray]:
    """(calibrated, sorted quantiles; source per row: the group, 'pooled' or 'insufficient_support' with NaN quantiles)."""
    out = np.full_like(q, np.nan, dtype=float)
    src = np.empty(len(q), dtype=object)
    for i, g in enumerate(groups):
        s = cal.get(str(g)) if cal.get(str(g)) is not None else cal.get("pooled")
        src[i] = str(g) if cal.get(str(g)) is not None else ("pooled" if cal.get("pooled") is not None else "insufficient_support")
        if s is not None:
            out[i] = np.sort(q[i] + s)
    return out, src


def calibration_to_json(cal: dict) -> dict:
    return {g: (None if s is None else [float(x) for x in s]) for g, s in cal.items()}


def calibration_from_json(d: dict) -> dict:
    return {g: (None if s is None else np.array(s, dtype=float)) for g, s in d.items()}


def prob_fulfilled(qs: np.ndarray, thr: np.ndarray, side: np.ndarray) -> np.ndarray:
    """P(target >= thr) ('ge') or P(target <= thr) ('le') from the piecewise-linear CDF through the quantiles; beyond the outer
    quantiles the tail mass is split evenly (0.025 each side), so p stays in [0.025, 0.975]."""
    taus = np.array(QUANTILES)
    p = np.full(len(thr), np.nan)
    for i in range(len(thr)):
        if np.isnan(qs[i]).any():
            continue
        x = qs[i]
        if thr[i] <= x[0]:
            cdf = 0.025
        elif thr[i] >= x[-1]:
            cdf = 0.975
        else:
            cdf = float(np.interp(thr[i], x, taus))
        p[i] = 1.0 - cdf if side[i] == "ge" else cdf
    return p


def pinball(qs: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Mean pinball loss over the grid, per row."""
    taus = np.array(QUANTILES)
    d = y[:, None] - qs
    return np.mean(np.maximum(taus * d, (taus - 1) * d), axis=1)
