"""Path 1, the resolvability ladder (M4-03.2): the fulfilment rate by tier on one predicate (ADR-0027's directional verdict), its
trend, a monotone fit and the tier-stratified extrapolation to the claims without a verdict.

Extrapolation assumption, written next to the number: within a tier, claims without a verdict come true as often as the tier's scored
claims (missing at random given the tier)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

Z95 = 1.959963984540054


def wilson(k: float, n: float, z: float = Z95) -> tuple[float, float]:
    """95% Wilson score interval for k successes in n trials; (nan, nan) when n = 0."""
    if n <= 0:
        return (math.nan, math.nan)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def by_tier(pop: pd.DataFrame) -> pd.DataFrame:
    """Per tier: rows N, scored n, fulfilled k, rate k/n with its Wilson interval, coverage n/N."""
    rows = []
    for t, g in pop.groupby("tier"):
        n_all, n, k = len(g), int(g["R"].sum()), float(g["Y"].sum(skipna=True))
        lo, hi = wilson(k, n)
        rows.append({"tier": int(t), "rows": n_all, "scored": n, "fulfilled": int(k), "rate": k / n if n else math.nan,
                     "low": lo, "high": hi, "coverage": n / n_all if n_all else math.nan})
    return pd.DataFrame(rows)


def trend_test(pop: pd.DataFrame) -> dict:
    """Cochran-Armitage test for a linear trend of the fulfilment rate across tiers (scored rows; tier as the score). z > 0: more
    specific claims come true more often. Two-sided normal p-value."""
    s = pop[pop["R"] == 1]
    t = s["tier"].to_numpy(dtype=float)
    y = s["Y"].to_numpy(dtype=float)
    n = len(s)
    if n < 2 or np.unique(t).size < 2:
        return {"z": math.nan, "p": math.nan, "n": n}
    p = y.mean()
    num = float(np.sum(t * (y - p)))
    var = p * (1 - p) * float(np.sum((t - t.mean()) ** 2))
    if var <= 0:
        return {"z": math.nan, "p": math.nan, "n": n}
    z = num / math.sqrt(var)
    return {"z": z, "p": math.erfc(abs(z) / math.sqrt(2)), "n": n}


def isotonic(rates: list[float], weights: list[float]) -> list[float]:
    """Weighted pool-adjacent-violators fit, non-decreasing in the order given (tiers ascending)."""
    blocks = [[r, w, 1] for r, w in zip(rates, weights)]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] > blocks[i + 1][0] + 1e-15:
            r1, w1, c1 = blocks[i]
            r2, w2, c2 = blocks[i + 1]
            w = w1 + w2
            blocks[i] = [(r1 * w1 + r2 * w2) / w if w else (r1 + r2) / 2, w, c1 + c2]
            del blocks[i + 1]
            i = max(i - 1, 0)
        else:
            i += 1
    out: list[float] = []
    for r, _, c in blocks:
        out += [r] * c
    return out


def extrapolate(pop: pd.DataFrame) -> dict:
    """The population rate if each tier's claims without a verdict came true at the tier's (monotone-fitted) scored rate. Tiers with
    no scored claim cannot be extrapolated; their rows are reported in `rows_not_covered`."""
    t = by_tier(pop)
    have = t[t["scored"] > 0].sort_values("tier")
    if have.empty:
        return {"rate": math.nan, "rows_covered": 0, "rows_not_covered": int(t["rows"].sum())}
    fit = isotonic(have["rate"].tolist(), have["scored"].tolist())
    rate = float(np.sum(np.array(fit) * have["rows"].to_numpy()) / have["rows"].sum())
    return {"rate": rate, "rows_covered": int(have["rows"].sum()), "rows_not_covered": int(t.loc[t["scored"] == 0, "rows"].sum()),
            "fit": dict(zip(have["tier"].astype(int), fit))}
