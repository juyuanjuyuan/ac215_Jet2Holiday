"""Diagnostics for design choices, on historical forecast errors public before a cutoff (default 2019-01-01, before the first selection
test year): srw drift window W, and (given an analog_errors.parquet from build_features.py) srw vs xs accuracy by state.
No claims, no labels: only first-reported quarterly revenue.

    python diag_engines.py --windows 1 2 3 4 [--cutoff 2019-01-01] [--analogs RUNS/outputs/fcast/analog_errors.parquet]"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fcast_lib as L  # noqa: E402

RUNS = Path(__file__).resolve().parents[2]


def summary(A: pd.DataFrame, cut: int) -> pd.DataFrame:
    A = A[A.e_known < cut]
    g = A.groupby(["engine", "state"]).e
    return pd.DataFrame({"n": g.size(), "rmse_clip": g.apply(lambda e: float(np.sqrt(np.mean(np.minimum(e ** 2, 0.25))))),
                         "mae": g.apply(lambda e: float(np.mean(np.abs(e)))), "median_abs": g.apply(lambda e: float(np.median(np.abs(e)))),
                         "bias": g.mean()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--windows", nargs="*", type=int, default=[1, 2, 3, 4])
    ap.add_argument("--cutoff", default="2019-01-01")
    ap.add_argument("--analogs", default=None)
    ap.add_argument("--scale", action="store_true", help="compare scale estimators for sigma")
    a = ap.parse_args()
    log = L.logger(RUNS / "logs" / "fcast" / f"diag_{time.strftime('%Y%m%d_%H%M%S')}.log", "diag.fcast")
    cut = int(L.days([a.cutoff])[0])
    pd.set_option("display.width", 200)
    if a.windows:
        Q = pd.read_parquet(RUNS / "cache" / "quarters.parquet")
        dim = pd.read_parquet(RUNS / "cache" / "dim.parquet")
        P = L.panel(Q, dict(zip(dim.cik, dim.sic2)))
        parts = []
        for W in a.windows:
            A = L.analog_errors(P, W, None)
            s = summary(A, cut).reset_index()
            s["W"] = W
            parts.append(s)
        T = pd.concat(parts)
        T = T[T.state.isin(["q1", "q2", "fy3", "fy2", "fy1", "fy0L0", "fy0L1"])]
        log.info(f"srw drift window, errors public before {a.cutoff}:\n" +
                 T.pivot_table(index="state", columns="W", values=["rmse_clip", "mae"]).round(4).to_string())
    if a.scale:
        # scale estimator: for each srw (W=1) error public before the cutoff, the company's scale from its errors public >= 80 days
        # earlier, shrunk (N0) to the pooled scale of errors public before then; Spearman(scale, |e|) = how well it ranks future errors
        from scipy.stats import spearmanr
        Q = pd.read_parquet(RUNS / "cache" / "quarters.parquet")
        dim = pd.read_parquet(RUNS / "cache" / "dim.parquet")
        A = L.analog_errors(L.panel(Q, dict(zip(dim.cik, dim.sic2))), 1, None)
        A = A[A.e_known < cut].sort_values("e_known", kind="mergesort")
        est = {"rms_clip0.5": (lambda x: np.minimum(x ** 2, .25), np.sqrt), "rms_clip0.25": (lambda x: np.minimum(x ** 2, .0625), np.sqrt),
               "mae*1.2533": (np.abs, lambda m: 1.2533 * m), "mae_clip1*1.2533": (lambda x: np.minimum(np.abs(x), 1.0), lambda m: 1.2533 * m)}
        out = []
        for st in ("q1", "fy3", "fy2"):
            B = A[A.state == st].reset_index(drop=True)
            ek, e, ck = B.e_known.to_numpy(), B.e.to_numpy(), B.cik.to_numpy()
            for name, (f, back) in est.items():
                v = f(e)
                cs = np.concatenate([[0], np.cumsum(v)])
                sc = np.full(len(B), np.nan)
                for c in np.unique(ck):
                    ix = np.flatnonzero(ck == c)
                    csc = np.concatenate([[0], np.cumsum(v[ix])])
                    for j in ix:
                        d = ek[j] - 80
                        n_p = int(np.searchsorted(ek, d, "right"))
                        if n_p >= 20:
                            n_c = int(np.searchsorted(ek[ix], d, "right"))
                            sc[j] = back((csc[n_c] + L.N0 * cs[n_p] / n_p) / (n_c + L.N0))
                ok = ~np.isnan(sc)
                out.append({"state": st, "estimator": name, "n": int(ok.sum()), "spearman": spearmanr(sc[ok], np.abs(e[ok])).correlation})
        log.info(f"scale estimators (srw W=1), errors public before {a.cutoff}:\n" +
                 pd.DataFrame(out).pivot_table(index="estimator", columns="state", values="spearman").round(4).to_string())
    if a.analogs:
        A = pd.read_parquet(a.analogs)
        # same targets for both engines: keep (state, cik, e_known) pairs present in both
        s = summary(A, cut).reset_index()
        log.info(f"engines, errors public before {a.cutoff} (each engine's own analog set):\n" +
                 s.pivot_table(index="state", columns="engine", values=["n", "rmse_clip", "mae", "bias"]).round(4).to_string())


if __name__ == "__main__":
    main()
