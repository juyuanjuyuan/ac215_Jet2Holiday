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

import heapq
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


# M3-04.3: the linear quantile baseline (evaluation only; v0 above is unchanged). Fixed before any result was seen: no penalty, so
# nothing is tuned (`docs/worklog/longtimenos/1111.md`).


class LinearPrep:
    """Linear design matrix. Numerics: the training median imputed (0 when a column has no value in training) and a 0/1 missing flag for
    every numeric with a missing value in training. Categoricals: one-hot with the training levels, the first level dropped (an unseen
    level is coded as the first). Every column is then standardised with the training mean and sd (sd 0 -> 1)."""

    def __init__(self, cats: list[str], nums: list[str]):
        self.cats, self.nums = list(cats), list(nums)

    def _raw(self, X: pd.DataFrame) -> np.ndarray:
        Z = X[self.nums].astype(float)
        cols = [Z.fillna(self.median).fillna(0.0).to_numpy(), Z[self.flags].isna().to_numpy(float)]
        for c in self.cats:
            t = _text(X[c]).to_numpy()
            cols.append(np.column_stack([(t == lv).astype(float) for lv in self.levels[c][1:]]) if len(self.levels[c]) > 1
                        else np.zeros((len(X), 0)))
        return np.column_stack(cols)

    def fit(self, X: pd.DataFrame) -> "LinearPrep":
        Z = X[self.nums].astype(float)
        self.median = Z.median()
        self.flags = [c for c in self.nums if Z[c].isna().any()]
        self.levels = {c: sorted(_text(X[c]).unique()) for c in self.cats}
        D = self._raw(X)
        self.mean, sd = D.mean(axis=0), D.std(axis=0)
        self.sd = np.where(sd > 0, sd, 1.0)
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        return (self._raw(X) - self.mean) / self.sd


class LinearQuantileModel:
    """One linear quantile regression per level of QUANTILES (scikit-learn `QuantileRegressor`, no penalty, solver `highs`)."""

    def __init__(self, cats: list[str], nums: list[str]):
        self.prep = LinearPrep(cats, nums)

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "LinearQuantileModel":
        from sklearn.linear_model import QuantileRegressor
        Z = self.prep.fit(X).transform(X)
        self.coef = {}
        for q in QUANTILES:
            m = QuantileRegressor(quantile=q, alpha=0.0, solver="highs").fit(Z, y)
            self.coef[q] = (float(m.intercept_), np.asarray(m.coef_, dtype=float))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        Z = self.prep.transform(X)
        return np.column_stack([self.coef[q][0] + Z @ self.coef[q][1] for q in QUANTILES])


class EmpiricalQuantileModel:
    """M4-01 candidate A7 (docs/experiments/ms4-predictor-protocol.md, section 4): no features and no fitting choice. The prediction for a
    claim is the empirical quantile of the training target at each level of QUANTILES among the training claims of its kind (`group`,
    the claim kind `quantity`); numpy's default quantile definition (linear interpolation between order statistics). A kind with no
    training claim gets the quantiles of all training claims. Deterministic: no seed."""

    def __init__(self, group: str = "quantity"):
        self.group = group

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "EmpiricalQuantileModel":
        y, g = np.asarray(y, dtype=float), _text(X[self.group]).to_numpy()
        if len(y) == 0 or np.isnan(y).any():
            raise ValueError("the empirical model needs at least one training target and no missing one")
        self.pooled = np.quantile(y, QUANTILES)
        self.by_group = {str(k): np.quantile(y[g == k], QUANTILES) for k in np.unique(g)}
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        g = _text(X[self.group]).to_numpy()
        return np.array([self.by_group.get(k, self.pooled) for k in g], dtype=float).reshape(len(g), len(QUANTILES))


# M3-04.5: adaptive conformal inference (ACI; Gibbs and Candès 2021, the method the detailed proposal names for regime shifts) on top of
# the split-conformal calibration above. Evaluation only; v0's calibration is unchanged. Fixed before any result was seen
# (`docs/worklog/longtimenos/1111.md`): one effective level per quantile level, shared by the claim kinds; it starts at the level itself,
# picks the rank ceil((n+1) * level) of the kind's sorted calibration residuals (clipped to [1, n] for the quantile that is shown), and
# after each claim's outcome becomes public moves by step * (level - hit). Two rules for the hit (`ACI_RULES`):
#   "declared"  1{y <= the level's column of the sorted quantiles shown at t0}: the rule as first declared. Once the levels cross, a
#               column belongs to another level, and the levels run away (the first run, `docs/worklog/longtimenos/1111.md`).
#   "paper"     the paper's rule, added after that run: 1{y <= the level's own calibrated quantile}, where a level >= 1 stands for +inf
#               (hit 1) and a level <= 0 for -inf (hit 0), as ACI's whole-line interval; this keeps every level within about
#               [-step, 1 + step].
ACI_STEPS = (0.005, 0.02)
ACI_RULES = ("paper", "declared")


def calibration_residuals(q_cal: np.ndarray, y_cal: np.ndarray, groups_cal: np.ndarray) -> dict:
    """Per group (and 'pooled'): the calibration residuals y - q, each level's column sorted, or None below MIN_CALIB rows (the groups and
    the fallback of `calibrate`)."""
    def res(qs, ys):
        return None if len(ys) < MIN_CALIB else np.sort(ys[:, None] - qs, axis=0)
    out = {"pooled": res(q_cal, y_cal)}
    for g in np.unique(groups_cal):
        m = groups_cal == g
        out[str(g)] = res(q_cal[m], y_cal[m])
    return out


def shifts_at(res: np.ndarray, levels: np.ndarray) -> np.ndarray:
    """Each level's additive shift at the effective levels: the ceil((n+1) * level)-th smallest residual, the rank clipped to [1, n].
    At the nominal levels this is `calibrate`'s shift."""
    n = res.shape[0]
    k = np.clip(np.ceil((n + 1) * np.asarray(levels, dtype=float)).astype(int), 1, n)
    return res[k - 1, np.arange(res.shape[1])]


def aci_calibrate(q: np.ndarray, groups: np.ndarray, res: list[dict], t0: np.ndarray, resolved: np.ndarray, y: np.ndarray,
                  step: float, rule: str = "paper") -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """ACI over the rows in time order. Row i has raw quantiles q[i], claim kind groups[i], its fold's residuals res[i] (from
    `calibration_residuals`), issue time t0[i], the time its outcome became public resolved[i] and its target y[i]; `rule` is one of
    `ACI_RULES`.

    A row is calibrated with the effective levels after every update from rows whose outcome became public strictly before its t0 (the
    point-in-time rule of the features). Returns (calibrated sorted quantiles, source per row as in `apply_calibration`, the effective
    levels each row used). With step 0 the result equals `apply_calibration` with `calibrate`'s shifts."""
    if rule not in ACI_RULES:
        raise ValueError(f"unknown ACI rule {rule!r}")
    taus = np.array(QUANTILES)
    level = taus.copy()
    n = len(q)
    out = np.full((n, len(taus)), np.nan)
    used = np.full((n, len(taus)), np.nan)
    hit = np.full((n, len(taus)), np.nan)
    src = np.empty(n, dtype=object)
    order = np.lexsort((np.arange(n), t0))                 # by t0, ties in row order
    fb = np.lexsort((np.arange(n), resolved))             # feedback in the order outcomes became public
    pending = []                                          # rows predicted, outcome not yet applied, in `fb` order
    pos_fb = np.empty(n, dtype=int)
    pos_fb[fb] = np.arange(n)
    for i in order:
        while pending and resolved[pending[0][1]] < t0[i]:
            _, j = heapq.heappop(pending)
            if not np.isnan(hit[j]).any():
                level = level + step * (taus - hit[j])
        r, g = res[i], str(groups[i])
        s = r.get(g) if r.get(g) is not None else r.get("pooled")
        src[i] = g if r.get(g) is not None else ("pooled" if r.get("pooled") is not None else "insufficient_support")
        used[i] = level
        if s is not None:
            own = q[i] + shifts_at(s, level)
            out[i] = np.sort(own)
            if rule == "declared":
                hit[i] = (y[i] <= out[i]).astype(float)
            else:
                hit[i] = np.where(level >= 1, 1.0, np.where(level <= 0, 0.0, (y[i] <= own).astype(float)))
        heapq.heappush(pending, (pos_fb[i], i))
    return out, src, used
