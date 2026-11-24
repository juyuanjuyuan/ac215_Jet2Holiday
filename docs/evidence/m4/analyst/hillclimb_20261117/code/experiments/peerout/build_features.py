"""T2-5 peers' guidance outcomes (research, development only): other companies' claims of the same kind whose target period ends
within 31 days of this claim's, resolved by tau, by SIC2 / SIC division / market: count, miss rate, mean margin over threshold."""
import numpy as np, pandas as pd, sys, time
C = sys.argv[1]; OUT = sys.argv[2]
t = time.time()
X = pd.read_parquet(f"{C}/claims.parquet"); D = pd.read_parquet(f"{C}/snapshots.parquet", columns=["sid", "i", "tau"])
cal = pd.read_parquet(f"{C}/calendar.parquet")
X["pe"] = cal.period_end.reindex(X.index); X["res_day"] = pd.to_datetime(X.resolved_at).dt.normalize()
X["margin"] = X.target - X.threshold; X["s2"] = X.sic2.astype(str); X["s1"] = X.s2.str[0]; X["fy"] = X.target_is_fy.astype(bool)
cols = [f"po_{v}_{t}" for t in ("s2", "s1", "mkt") for v in ("n", "miss", "margin")]
out = np.full((len(D), len(cols)), np.nan); known = np.full(len(D), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
win = pd.Timedelta(days=31)
for i, idx in D.groupby("i").indices.items():
    r = X.loc[i]
    if pd.isna(r.pe):
        continue
    P = X[(X.cik != r.cik) & (X.fy == r.fy) & ((X.pe - r.pe).abs() <= win)]
    rd = P.res_day.to_numpy()
    for j in idx:
        tau = np.datetime64(D.tau.iat[j], "ns"); k = P[rd <= tau]
        vals = []
        for tier, lab in (("s2", r.s2), ("s1", r.s1), ("mkt", None)):
            q = k if lab is None else k[k[tier] == lab]
            vals += [q.cik.nunique(), 1 - q.fulfilled.mean() if len(q) else np.nan, q.margin.mean() if len(q) else np.nan]
        out[j] = vals
        if len(k):
            known[j] = k.res_day.max()
F = pd.DataFrame(out, columns=cols); F.insert(0, "sid", D.sid.to_numpy()); F["peerout_known"] = known
F.to_parquet(f"{OUT}/features.parquet")
print(f"wrote {len(F)} rows, {time.time()-t:.0f} s; coverage po_n_mkt>0: {(F.po_n_mkt > 0).mean():.3f}", flush=True)
