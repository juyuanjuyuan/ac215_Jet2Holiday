"""T2-4b: sandbagging profile shrunk toward the pooled rate known by tau (K pseudo-claims), two features only."""
import numpy as np, pandas as pd, sys
C, SB, OUT, K = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
X = pd.read_parquet(f"{C}/claims.parquet"); D = pd.read_parquet(f"{C}/snapshots.parquet", columns=["sid", "i", "tau"])
F = pd.read_parquet(SB).set_index("sid").reindex(D.sid)
X["res_day"] = pd.to_datetime(X.resolved_at).dt.normalize()
glob = {}
for fy, g in X.groupby(X.target_is_fy.astype(bool)):
    g = g.sort_values("res_day")
    glob[fy] = (g.res_day.to_numpy(), np.cumsum(g.target.to_numpy()) / np.arange(1, len(g) + 1), np.cumsum(g.fulfilled.to_numpy()) / np.arange(1, len(g) + 1))
fy = D.i.map(X.target_is_fy.astype(bool)).to_numpy(); thr = D.i.map(X.threshold).to_numpy()
mu, hit, gk = np.full(len(D), np.nan), np.full(len(D), np.nan), np.full(len(D), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
for k in (True, False):
    rd, cm, ch = glob[k]; m = fy == k
    pos = np.searchsorted(rd, D.tau.to_numpy()[m].astype("datetime64[ns]"), side="right") - 1
    ok = pos >= 0
    mu[np.flatnonzero(m)[ok]], hit[np.flatnonzero(m)[ok]] = cm[pos[ok]], ch[pos[ok]]
    gk[np.flatnonzero(m)[ok]] = rd[pos[ok]]
n = F.sb_n_kind.fillna(0).to_numpy()
ms, hs = np.nan_to_num(F.sb_mean_surprise_kind.to_numpy()), np.nan_to_num(F.sb_hit_kind.to_numpy())
out = pd.DataFrame({"sid": D.sid.to_numpy(), "sb2_exp_margin": (n * ms + K * mu) / (n + K) - thr, "sb2_hit": (n * hs + K * hit) / (n + K)})
kn = pd.to_datetime(F.sandbag_known).to_numpy(); out["sandbag2_known"] = np.where(pd.isna(kn) | (gk > kn), gk, kn)
out.to_parquet(f"{OUT}/features.parquet"); print(out.describe().round(3).to_dict())
