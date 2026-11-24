"""T2-4 sandbagging profile (no analyst data): the company's past guidance outcomes known by tau, in surprise units.
margin = realized surprise - threshold (how far the actual cleared the claim's own threshold; negative = missed). Only development
claims of the same company with resolved_at <= tau are used (a claim's own outcome is always after its snapshots)."""
import numpy as np, pandas as pd, sys, time
C = sys.argv[1]; OUT = sys.argv[2]
t = time.time()
X = pd.read_parquet(f"{C}/claims.parquet"); D = pd.read_parquet(f"{C}/snapshots.parquet", columns=["sid", "i", "tau"])
X["margin"] = X.target - X.threshold
X["res_day"] = pd.to_datetime(X.resolved_at).dt.normalize()
cols = [f"sb_{k}_{s}" for s in ("kind", "all") for k in ("n", "mean_margin", "ewm_margin", "std_margin", "last_margin", "hit", "mean_surprise")]
cols += ["sb_expected_margin"]
out = np.full((len(D), len(cols)), np.nan); known = np.full(len(D), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
byc = {c: g.sort_values("res_day") for c, g in X.groupby("cik")}
HALF = 365.0
for i, idx in D.groupby("i").indices.items():
    r = X.loc[i]; g = byc[r.cik]; g = g[g.index != i]
    rd, fy = g.res_day.to_numpy(), g.target_is_fy.astype(bool).to_numpy()
    for j in idx:
        tau = np.datetime64(D.tau.iat[j], "ns")
        m = rd <= tau
        row = []
        for sel in (m & (fy == bool(r.target_is_fy)), m):
            h = g[sel]
            if len(h) == 0:
                row += [0, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan]; continue
            age = (tau - h.res_day.to_numpy()) / np.timedelta64(1, "D")
            w = 0.5 ** (age / HALF)
            row += [len(h), h.margin.mean(), float(np.sum(w * h.margin) / np.sum(w)), h.margin.std() if len(h) > 1 else np.nan,
                    h.margin.iloc[-1], h.fulfilled.mean(), h.target.mean()]
        row += [row[6] - r.threshold if not np.isnan(row[6]) else np.nan]   # company's mean surprise (same kind) minus this threshold
        out[j] = row
        if m.any():
            known[j] = rd[m].max()
F = pd.DataFrame(out, columns=cols); F.insert(0, "sid", D.sid.to_numpy()); F["sandbag_known"] = known
F.to_parquet(f"{OUT}/features.parquet")
print(f"wrote {len(F)} rows, {time.time()-t:.0f} s; coverage sb_n_kind>0: {(F.sb_n_kind > 0).mean():.3f}", flush=True)
