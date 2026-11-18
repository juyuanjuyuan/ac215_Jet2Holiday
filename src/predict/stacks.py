"""ADR-0041 (proposed): the hill-climb's logit stack `stack_x` (declared 2026-11-17 17:20, `docs/experiments/analyst-benchmark.md`),
ported from `docs/evidence/m4/analyst/hillclimb_20261117/code/experiments/p2/run_stack.py`. Development only.

Members (`dynamic.KindModel`, seeds `dynamic.SEEDS`, fitted on the fold's training claims and calibrated on its calibration claims):
  consensus   time + consensus features (B0 of ADR-0041)
  dx_xg       FY_NUMS + guidance block | Q features + guidance block (`xguide.XG`)
Stack: logistic regression (C=1e4) on [logit p_dx_xg, logit p_consensus (0 when the snapshot has no consensus), has-consensus flag],
fitted on the calibration claims' snapshots at the evaluation points or every 7th day before the release, each claim weighing 1 in
total. The calibration claims are out of sample for the members' trees, which are fitted on the training claims only.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from . import consensus, dataset, dynamic, xguide


def members(qn: list[str]) -> dict[str, tuple[list[str], list[str]]]:
    T, C, XG = list(dynamic.TIME), list(consensus.CONS), list(xguide.XG)
    return {"consensus": (T + C, T + C), "dx_xg": (list(dynamic.FY_NUMS) + XG, list(qn) + XG)}


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def design(d: pd.DataFrame, P: dict) -> np.ndarray:
    has = d.c_rel.notna().to_numpy().astype(float)
    return np.column_stack([logit(P["dx_xg"]), np.where(has > 0, logit(P["consensus"]), 0.0), has])


def run(D: pd.DataFrame, X: pd.DataFrame, qn: list[str], years=dataset.FOLD_YEARS, log=print) -> pd.DataFrame:
    """Out-of-fold p_stack_x (with its members p_dx_xg, p_consensus and the fold's base rate by kind) at every evaluation snapshot
    of the claims issued in each fold year. D needs the dynamic, consensus and guidance columns and `days_to_release`."""
    from sklearn.linear_model import LogisticRegression
    sp, parts = members(qn), []
    for y, f in dataset.folds(X, years=tuple(years)).items():
        t = time.time()
        tr, ca = D[D.i.isin(X.index[f["train"]])], D[D.i.isin(X.index[f["calib"]])]
        te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
        if te.empty:
            continue
        cae = ca[ca.point.notna() | (ca.days_to_release % 7 == 0)]          # calibration snapshots that fit the stack
        Pc, Pt = {}, {}
        for name, (fyn, qcols) in sp.items():
            m = {"fy": dynamic.KindModel("fy", fyn).fit(tr, ca), "q": dynamic.KindModel("q", qcols).fit(tr, ca)}
            Pc[name], Pt[name] = dynamic.predict_pair(m, cae), dynamic.predict_pair(m, te)
        T = te[["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "fulfilled", "c_rel"]].copy()
        for name in sp:
            T[f"p_{name}"] = Pt[name]
        w = 1.0 / cae.groupby("i").i.transform("size").to_numpy()
        lr = LogisticRegression(C=1e4, max_iter=5000).fit(design(cae, Pc), cae.fulfilled.astype(int), sample_weight=w)
        T["p_stack_x"] = lr.predict_proba(design(te, Pt))[:, 1]
        known = X[f["train"] | f["calib"]]
        rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
        T["p_base"] = T.target_is_fy.astype(bool).map(rate).astype(float)
        T["fold"] = y
        parts.append(T)
        log(f"fold {y}: {len(te)} evaluation snapshots, {len(cae)} stack-fit rows, {time.time() - t:.0f} s")
    return pd.concat(parts, ignore_index=True)
