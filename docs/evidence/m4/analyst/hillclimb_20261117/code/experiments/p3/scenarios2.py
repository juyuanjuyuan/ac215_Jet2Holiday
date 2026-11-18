# scenarios2: scenarios.py plus --ref (benchmark column), the t0 point, and a fresh (consensus <= 10 days old) vs stale split.
"""P3: where does our model beat the consensus? Cells = horizon x kind x {dispersion, analysts, size} terciles x revised. For each
cell (>= 50 claims): Brier difference vs consensus with a company-cluster bootstrap CI and two-sided p; Benjamini-Hochberg across
all cells of a comparison. Selection folds only unless --years given."""
import sys, argparse, numpy as np, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument("--pred", nargs="+", required=True); ap.add_argument("--models", nargs="+", required=True)
ap.add_argument("--years", nargs="*", type=int, default=[2019, 2020, 2021, 2022]); ap.add_argument("--out", required=True); ap.add_argument("--ref", default="consensus"); a = ap.parse_args()
T = None
for p in a.pred:
    d = pd.read_parquet(p)
    T = d if T is None else T.merge(d[["sid"] + [c for c in d.columns if c.startswith("p_") and c not in T.columns]], on="sid")
T = T[T.fold.isin(a.years) & T.c_rel.notna() & T.point.isin(["t0", "90", "30", "7"])].copy()
# terciles fixed on the evaluation rows (descriptive cells; not used for any model)
for c, name in (("c_disp", "disp"), ("c_numest", "analysts"), ("log_revenue_q", "size")):
    T[name] = pd.qcut(T[c].rank(method="first"), 3, labels=["low", "mid", "high"]).astype(str)
T["fresh"] = np.where(T.c_age_days <= 10, "fresh", "stale"); T["kind"] = np.where(T.target_is_fy.astype(bool), "FY", "Q"); T["revised"] = np.where(T.g_n_update > 0, "revised", "current")
rng = np.random.default_rng(7)
def boot(d, cik, n=1000):
    g = pd.DataFrame({"d": d, "c": cik}).groupby("c").d.agg(["sum", "count"]); k = len(g)
    w = rng.multinomial(k, np.full(k, 1 / k), size=n); st = (w @ g["sum"].to_numpy()) / (w @ g["count"].to_numpy())
    est = g["sum"].sum() / g["count"].sum(); p = 2 * min((st >= 0).mean(), (st <= 0).mean())
    return est, np.percentile(st, 2.5), np.percentile(st, 97.5), max(p, 1 / n)
rows = []
dims = [("all",), ("kind",), ("kind", "disp"), ("kind", "analysts"), ("kind", "size"), ("kind", "revised"), ("kind", "revised", "fresh")]
for pt in ("t0", "90", "30", "7"):
    s0 = T[T.point == pt]
    for dm in dims:
        groups = [((), s0)] if dm == ("all",) else list(s0.groupby(list(dm)))
        for key, s in groups:
            if s.i.nunique() < 50: continue
            y = s.fulfilled.to_numpy(); bc = (s[f"p_{a.ref}"] - y) ** 2
            for m in a.models:
                est, lo, hi, p = boot(((s[f"p_{m}"] - y) ** 2 - bc).to_numpy(), s.cik.to_numpy())
                rows.append({"point": pt, "cell": "/".join(str(k) for k in (key if isinstance(key, tuple) else (key,))) or "all",
                             "dims": "+".join(dm), "model": m, "n_claims": int(s.i.nunique()), "ref": a.ref, "brier_ref": float(bc.mean()),
                             "diff": est, "lo": lo, "hi": hi, "p": p})
R = pd.DataFrame(rows)
for m, g in R.groupby("model"):           # Benjamini-Hochberg within each model's grid
    o = g.p.rank(method="first"); n = len(g); q = (g.p * n / o).sort_values(ascending=False).cummin().reindex(g.index).clip(upper=1)
    R.loc[g.index, "q_bh"] = q
R.to_csv(a.out, index=False)
W = R[(R.hi < 0)].sort_values(["model", "q_bh"])
print(f"cells: {len(R)}; cells where the model beats the consensus (CI < 0): {len(W)}; of those with q_bh < 0.10: {(W.q_bh < 0.10).sum()}")
print(W[["model", "point", "dims", "cell", "n_claims", "brier_ref", "diff", "lo", "hi", "q_bh"]].round(4).to_string(index=False))
