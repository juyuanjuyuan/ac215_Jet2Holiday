"""P2 v2: LightGBM snapshot members, logit stacks, and the consensus-recalibration control (research, development only).

Members (dynamic.KindModel, set B, seeds 1-3, rolling folds):
  consensus   TIME + CONS
  dynamic     FY_NUMS | BASE_Q
  dx_xg       + xguide block (both kinds)                                   [P1 candidate declared 17:20]
  dx_xgpx     FY: + xguide + px_car_t0 (monotone +1); Q: + xguide + the 8 price columns
Stacks (logistic regression, C=1e4, fitted on calibration-year snapshots at the evaluation points or every 7th day, one weight per
claim; logit(p) inputs; consensus logit set to 0 where no consensus, plus a has-consensus flag):
  stack_cons, stack_cons_h          consensus alone (recalibration control for every stack below)
  stack_<m>, stack_<m>_h            m in dynamic, dx_xg, dx_xgpx, with the consensus
  _h adds horizon-bucket (>120, 45-120, 15-45, <15 days) and full-year interactions.
Writes outputs/<alias>/pred.parquet (test rows at the evaluation points, harness format) and calib.parquet (calibration-year rows at
the evaluation points with every member's prediction, for per-point stacks with TabPFN). Fold years 2023-2024 are written but are
evaluated only once, after the candidates are declared."""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench"))
import harness as H  # noqa: E402
from src.predict import consensus, dataset, dynamic  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--alias", default="stack2")
ap.add_argument("--years", nargs="*", type=int, default=list(H.SEL_YEARS + H.CONF_YEARS))
a = ap.parse_args()
RUNS = H.CACHE.parent
XG, PX = RUNS / "outputs" / "xguide" / "features.parquet", RUNS / "outputs" / "price" / "features.parquet"
log = H.logger(RUNS / "logs" / a.alias / "train.log", f"stack2.{a.alias}")
D, X, extra = H.load(H.CACHE, [str(XG), str(PX)])
xg = [c for c in extra if c.startswith("xg_")]
px = [c for c in extra if c.startswith("px_")]
assert len(xg) == 29 and len(px) == 8, (len(xg), len(px))
dynamic.MONO["px_car_t0"] = 1
T_, C_ = dynamic.TIME, consensus.CONS
SP = {"consensus": (T_ + C_, T_ + C_), "dynamic": (dynamic.FY_NUMS, H.BASE_Q),
      "dx_xg": (dynamic.FY_NUMS + xg, H.BASE_Q + xg),
      "dx_xgpx": (dynamic.FY_NUMS + xg + ["px_car_t0"], H.BASE_Q + xg + px)}
DYN = ["dynamic", "dx_xg", "dx_xgpx"]
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))


def bucket(d):
    x = d.days_to_release.to_numpy()
    return np.select([x > 120, x > 45, x > 15], [0, 1, 2], 3)


def design(d, P, dyn, inter):
    has = d.c_rel.notna().to_numpy().astype(float)
    zc = np.where(has > 0, lg(P["consensus"]), 0.0)
    zs = [zc] if dyn is None else [lg(P[dyn]), zc]
    cols = zs + [has]
    if inter:
        b, fy = bucket(d), d.target_is_fy.astype(bool).to_numpy().astype(float)
        for k in (1, 2, 3):
            cols += [z * (b == k) for z in zs]
        cols += [z * fy for z in zs]
    return np.column_stack(cols)


parts, calib_parts = [], []
for y, f in dataset.folds(X, years=tuple(a.years)).items():
    t = time.time()
    tr, ca = D[D.i.isin(X.index[f["train"]])], D[D.i.isin(X.index[f["calib"]])]
    te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
    cae = ca[ca.point.notna() | (ca.days_to_release % 7 == 0)]
    Pc, Pt = {}, {}
    for name, (fyn, qn) in SP.items():
        m = {"fy": dynamic.KindModel("fy", fyn).fit(tr, ca), "q": dynamic.KindModel("q", qn).fit(tr, ca)}
        Pc[name], Pt[name] = dynamic.predict_pair(m, cae), dynamic.predict_pair(m, te)
    T = te[[c for c in H.KEEP if c in te.columns]].copy()
    for name in SP:
        T[f"p_{name}"] = Pt[name]
    w = 1.0 / cae.groupby("i").i.transform("size").to_numpy()
    yc = cae.fulfilled.astype(int)
    for dyn in [None] + DYN:
        for inter in (False, True):
            lr = LogisticRegression(C=1e4, max_iter=5000).fit(design(cae, Pc, dyn, inter), yc, sample_weight=w)
            T[f"p_stack_{dyn or 'cons'}{'_h' if inter else ''}"] = lr.predict_proba(design(te, Pt, dyn, inter))[:, 1]
    known = X[f["train"] | f["calib"]]
    rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
    T["p_base"] = T.target_is_fy.astype(bool).map(rate).astype(float)
    T["fold"] = y
    parts.append(T)
    keep = cae.point.notna().to_numpy()
    Cc = cae.loc[keep, ["sid", "i", "point", "cik", "target_is_fy", "fulfilled"]].copy()
    Cc["has_cons"] = cae.c_rel.notna().to_numpy()[keep]
    for name in SP:
        Cc[f"p_{name}"] = Pc[name][keep]
    Cc["fold"] = y
    calib_parts.append(Cc)
    log.info(f"fold {y}: {len(te)} test, {len(cae)} stack-fit rows, {time.time() - t:.0f} s")
out = RUNS / "outputs" / a.alias
out.mkdir(parents=True, exist_ok=True)
pd.concat(parts, ignore_index=True).to_parquet(out / "pred.parquet")
pd.concat(calib_parts, ignore_index=True).to_parquet(out / "calib.parquet")
H.save({"alias": a.alias, "members": {k: {"fy": v[0], "q": v[1]} for k, v in SP.items()}, "years": a.years,
        "mono_added": {"px_car_t0": 1}}, out / "train_meta.json")
log.info("done")
