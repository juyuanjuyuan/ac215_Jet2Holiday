"""P2: logit stacking of the dynamic and consensus-only models, fitted on the calibration year (out of sample for the base models'
trees), with optional horizon-bucket interactions. Writes runs/outputs/<alias>/pred.parquet in the harness format."""
import sys, time, argparse
import numpy as np, pandas as pd
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "bench"))
import harness as H
from src.predict import dataset, dynamic
from sklearn.linear_model import LogisticRegression

ap = argparse.ArgumentParser(); ap.add_argument("--alias", default="stack"); ap.add_argument("--years", nargs="*", type=int, default=list(H.SEL_YEARS))
ap.add_argument("--extra", nargs="*", default=[]); a = ap.parse_args()
log = H.logger(H.CACHE.parent / "logs" / a.alias / "train.log", f"stack.{a.alias}")
D, X, extra = H.load(H.CACHE, a.extra)
sp = H.specs(["consensus", "dynamic", "both"] + (["dyn+x"] if extra else []), extra)
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
def bucket(d):
    x = d.days_to_release.to_numpy()
    return np.select([x > 120, x > 45, x > 15], [0, 1, 2], 3)
def design(d, P, dyn, inter):
    z1, z2 = lg(P[dyn]), lg(P["consensus"]); has = d.c_rel.notna().to_numpy().astype(float)
    z2 = np.where(has > 0, z2, 0.0)
    cols = [z1, z2, has]
    if inter:
        b = bucket(d); fy = d.target_is_fy.astype(bool).to_numpy().astype(float)
        for k in (1, 2, 3):
            cols += [z1 * (b == k), z2 * (b == k)]
        cols += [z1 * fy, z2 * fy]
    return np.column_stack(cols)
parts = []
for y, f in dataset.folds(X, years=tuple(a.years)).items():
    t = time.time()
    tr, ca = D[D.i.isin(X.index[f["train"]])], D[D.i.isin(X.index[f["calib"]])]
    te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
    cae = ca[ca.point.notna() | (ca.days_to_release % 7 == 0)]          # calibration snapshots used to fit the stack
    Pc, Pt = {}, {}
    for name, (fyn, qn) in sp.items():
        m = {"fy": dynamic.KindModel("fy", fyn).fit(tr, ca), "q": dynamic.KindModel("q", qn).fit(tr, ca)}
        Pc[name], Pt[name] = dynamic.predict_pair(m, cae), dynamic.predict_pair(m, te)
    T = te[[c for c in H.KEEP if c in te.columns]].copy()
    for name in sp:
        T[f"p_{name}"] = Pt[name]
    w = 1.0 / cae.groupby("i").i.transform("size").to_numpy()
    for dyn in ["dynamic"] + (["dyn+x"] if extra else []):
        for inter in (False, True):
            lr = LogisticRegression(C=1e4, max_iter=5000).fit(design(cae, Pc, dyn, inter), cae.fulfilled.astype(int), sample_weight=w)
            T[f"p_stack{'_h' if inter else ''}{'_x' if dyn != 'dynamic' else ''}"] = lr.predict_proba(design(te, Pt, dyn, inter))[:, 1]
    known = X[f["train"] | f["calib"]]; rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
    T["p_base"] = T.target_is_fy.astype(bool).map(rate).astype(float); T["fold"] = y
    parts.append(T); log.info(f"fold {y}: {len(te)} test, {len(cae)} stack-fit rows, {time.time() - t:.0f} s")
out = H.CACHE.parent / "outputs" / a.alias; out.mkdir(parents=True, exist_ok=True)
pd.concat(parts, ignore_index=True).to_parquet(out / "pred.parquet"); log.info("done")
