"""P2: residual boosting from the consensus. The consensus-only model's logit is the LightGBM init_score; trees on the dynamic
features learn only the correction (fewer trees). Training rows get out-of-fold consensus logits (4 company-group cross-fits), so the
base margin is not in-sample; calibration (Platt) on the calibration year. Same folds and seeds as the harness."""
import sys, time, argparse
import numpy as np, pandas as pd, lightgbm as lgb
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "bench"))
import harness as H
from src.predict import consensus, dataset, dynamic, models
ap = argparse.ArgumentParser(); ap.add_argument("--alias", default="resid"); ap.add_argument("--trees", type=int, default=200)
ap.add_argument("--years", nargs="*", type=int, default=list(H.SEL_YEARS)); a = ap.parse_args()
log = H.logger(H.CACHE.parent / "logs" / a.alias / "train.log", f"resid.{a.alias}")
D, X, _ = H.load(H.CACHE)
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
CONS_NUMS = dynamic.TIME + consensus.CONS
def cons_pair(tr, ca):
    return {"fy": dynamic.KindModel("fy", CONS_NUMS).fit(tr, ca), "q": dynamic.KindModel("q", CONS_NUMS).fit(tr, ca)}
def resid_fit(tr, z_tr, nums, kind, seed):
    sel = tr.target_is_fy.astype(bool).to_numpy() if kind == "fy" else np.ones(len(tr), bool)
    d, z = tr[sel], z_tr[sel]
    prep = models.Prep(dynamic.CATS, nums).fit(d)
    w = (1.0 / d.groupby("i").i.transform("size")).to_numpy()
    params = {**dynamic.LGBM, "n_estimators": a.trees}
    b = lgb.LGBMClassifier(objective="binary", random_state=seed, verbose=-1, n_jobs=1, **params).fit(prep.transform(d), d.fulfilled.astype(int), sample_weight=w, init_score=z).booster_
    return prep, b
parts = []
for y, f in dataset.folds(X, years=tuple(a.years)).items():
    t = time.time()
    tr, ca = D[D.i.isin(X.index[f["train"]])].reset_index(drop=True), D[D.i.isin(X.index[f["calib"]])]
    te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
    # out-of-fold consensus logits for training rows (company groups), full-train model for calibration and test rows
    grp = tr.cik.map({c: k % 4 for k, c in enumerate(sorted(tr.cik.unique()))}).to_numpy()
    z_tr = np.zeros(len(tr))
    for k in range(4):
        m = cons_pair(tr[grp != k], ca); z_tr[grp == k] = lg(dynamic.predict_pair(m, tr[grp == k]))
    mc = cons_pair(tr, ca); z_ca, z_te = lg(dynamic.predict_pair(mc, ca)), lg(dynamic.predict_pair(mc, te))
    T = te[[c for c in H.KEEP if c in te.columns]].copy(); T["p_consensus"] = 1 / (1 + np.exp(-z_te))
    out = np.full(len(te), np.nan)
    for kind, nums in (("fy", dynamic.FY_NUMS), ("q", H.BASE_Q)):
        fits = [resid_fit(tr, z_tr, nums, kind, s) for s in dynamic.SEEDS]
        raw = lambda d, z: np.mean([z + b.predict(p.transform(d), raw_score=True) for p, b in fits], axis=0)
        csel = ca.target_is_fy.astype(bool).to_numpy() if kind == "fy" else np.ones(len(ca), bool)
        wc = (1.0 / ca[csel].groupby("i").i.transform("size")).to_numpy()
        cal = dynamic.fit_calibration(1 / (1 + np.exp(-raw(ca[csel], z_ca[csel]))), ca[csel].fulfilled.astype(int).to_numpy(), wc, "platt")
        tsel = te.target_is_fy.astype(bool).to_numpy() == (kind == "fy")
        out[tsel] = dynamic.apply_calibration(1 / (1 + np.exp(-raw(te[tsel], z_te[tsel]))), cal)
    T["p_resid"] = out
    known = X[f["train"] | f["calib"]]; rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
    T["p_base"] = T.target_is_fy.astype(bool).map(rate).astype(float); T["fold"] = y
    parts.append(T); log.info(f"fold {y}: {len(te)} test, {time.time() - t:.0f} s")
o = H.CACHE.parent / "outputs" / a.alias; o.mkdir(parents=True, exist_ok=True)
pd.concat(parts, ignore_index=True).to_parquet(o / "pred.parquet"); log.info("done")
