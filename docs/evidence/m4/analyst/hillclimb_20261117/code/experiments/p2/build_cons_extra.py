"""Stronger consensus features from the local I/B/E/S development pull (licensed; output stays in the scratch runs dir): highest and
lowest estimate relative to the threshold, an interpolated share of analysts above it, z = c_rel / dispersion, mean vs median."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "<REPO>")
from src.predict import consensus, dynamic
C, OUT = sys.argv[1], sys.argv[2]
X = pd.read_parquet(f"{C}/claims.parquet"); D = pd.read_parquet(f"{C}/snapshots.parquet", columns=["sid", "i", "tau", "c_rel", "c_disp"])
cal = pd.read_parquet(f"{C}/calendar.parquet")
summ, links = consensus.load_ibes("<REPO>/ingest_outputs/ibes_local")
by_tk = {k: g.sort_values("statpers", kind="mergesort") for k, g in summ.groupby("ticker")}
lk_by = {c: g for c, g in links.groupby("cik10")}
names = ["ce_hi_rel", "ce_lo_rel", "ce_share_above", "ce_mean_vs_med"]
out = np.full((len(D), len(names)), np.nan); known = np.full(len(D), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
for i, idx in D.groupby("i").indices.items():
    r, E = X.loc[i], cal.at[i, "period_end"]; L = lk_by.get(r.cik)
    if L is None or pd.isna(E): continue
    fiscalp, thr = ("ANN" if bool(r.target_is_fy) else "QTR"), dynamic.threshold_level(r)
    for j in idx:
        tau = D.tau.iat[j]
        lt = L[(L.sdate <= tau) & (L.edate >= tau)].sort_values("score", kind="mergesort")
        if lt.empty or lt.ticker.iat[0] not in by_tk: continue
        tk = by_tk[lt.ticker.iat[0]]
        g = tk[(tk.fiscalp == fiscalp) & ((tk.fpedats - E).abs() <= consensus.PERIOD_TOL) & (tk.statpers <= tau)]
        if g.empty: continue
        last = g.iloc[-1]; med, hi, lo, mean = (float(last[c]) if last[c] == last[c] else np.nan for c in ("medest", "highest", "lowest", "meanest"))
        if not med: continue
        if r.quantity == "level":
            f = lambda v: 100.0 * (v * 1e6 / thr - 1.0); thr_v = thr / 1e6
        else:
            prev = tk[(tk.fiscalp == fiscalp) & ((tk.fpedats - (E - pd.DateOffset(years=1))).abs() <= consensus.PERIOD_TOL) & (tk.anndats_act <= tau) & tk.actual.notna()]
            if prev.empty or not float(prev.actual.iat[-1]): continue
            pa = float(prev.actual.iat[-1]); f = lambda v: 100.0 * (v / pa - 1.0) - thr; thr_v = pa * (1 + thr / 100.0)
        share = 1.0 if lo > thr_v else 0.0 if hi < thr_v else ((hi - thr_v) / (hi - lo) if hi > lo else 0.5)
        out[j] = [f(hi), f(lo), share, 100.0 * (mean / med - 1.0) if mean == mean else np.nan]
        known[j] = np.datetime64(last.statpers, "ns")
F = pd.DataFrame(out, columns=names); F.insert(0, "sid", D.sid.to_numpy())
F["ce_z"] = D.c_rel.to_numpy() / np.maximum(D.c_disp.to_numpy(), 0.5); F["consx_known"] = known
F.to_parquet(f"{OUT}/features.parquet"); print(F.describe().round(3).loc[["count", "mean", "50%"]].to_dict())
