"""Path 3, bounds (M4-03.4).

- Worst case (Manski): nothing is assumed about the claims without a verdict, so they are all false (lower bound) or all true (upper
  bound). Always holds; wide by construction.
- Monotone tightening: claims without a verdict come true no more often than scored ones. Upper bound = the naive rate.
- Sensitivity: the odds that a claim without a verdict came true are the scored claims' odds divided by Gamma (Gamma = 1 is missing at
  random). The table says how the population rate moves as Gamma grows, and `gamma_for` the smallest Gamma that brings it below a
  given rate."""
from __future__ import annotations

import math

import pandas as pd


def manski(rows: int, scored: int, fulfilled: float) -> tuple[float, float]:
    if rows <= 0:
        return (math.nan, math.nan)
    missing = rows - scored
    return (fulfilled / rows, (fulfilled + missing) / rows)


def monotone(rows: int, scored: int, fulfilled: float) -> tuple[float, float]:
    if rows <= 0 or scored <= 0:
        return (math.nan, math.nan)
    return (fulfilled / rows, fulfilled / scored)


def rate_under_gamma(rows: int, scored: int, fulfilled: float, gamma: float) -> float:
    """Population rate when the missing claims' odds of being fulfilled are the scored odds / gamma."""
    if rows <= 0 or scored <= 0:
        return math.nan
    p = fulfilled / scored
    if p in (0.0, 1.0):
        q = p
    else:
        odds = p / (1 - p) / gamma
        q = odds / (1 + odds)
    return (fulfilled + (rows - scored) * q) / rows


def gamma_for(rows: int, scored: int, fulfilled: float, target: float, hi: float = 1e6) -> float:
    """Smallest Gamma >= 1 at which the population rate falls to `target` (inf if it never does, nan if it is already below)."""
    if rate_under_gamma(rows, scored, fulfilled, 1.0) <= target:
        return math.nan
    if rate_under_gamma(rows, scored, fulfilled, hi) > target:
        return math.inf
    lo, up = 1.0, hi
    for _ in range(200):
        mid = math.sqrt(lo * up)
        if rate_under_gamma(rows, scored, fulfilled, mid) > target:
            lo = mid
        else:
            up = mid
    return up


def table(pop: pd.DataFrame, gammas: tuple[float, ...] = (1.0, 1.5, 2.0, 3.0, 5.0)) -> pd.DataFrame:
    """Per family: the worst-case and monotone bounds and the rate at each Gamma."""
    out = []
    for fam, g in pop.groupby("family"):
        rows, scored, k = len(g), int(g["R"].sum()), float(g["Y"].sum(skipna=True))
        lo, hi = manski(rows, scored, k)
        mlo, mhi = monotone(rows, scored, k)
        r = {"family": fam, "rows": rows, "scored": scored, "fulfilled": int(k), "manski_low": lo, "manski_high": hi,
             "monotone_low": mlo, "monotone_high": mhi}
        for gm in gammas:
            r[f"gamma_{gm:g}"] = rate_under_gamma(rows, scored, k, gm)
        r["gamma_to_half"] = gamma_for(rows, scored, k, 0.5)
        out.append(r)
    return pd.DataFrame(out)
