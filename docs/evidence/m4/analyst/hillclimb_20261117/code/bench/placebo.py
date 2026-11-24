"""Placebo of an extra block: each company's rows get another company's values (a fixed random company permutation, same sid
dates kept), so the block has the same distribution but no information about this company."""
import sys, numpy as np, pandas as pd
src, out, cache = sys.argv[1], sys.argv[2], sys.argv[3]
E = pd.read_parquet(src); D = pd.read_parquet(f"{cache}/snapshots.parquet", columns=["sid", "cik", "tau"])
E = E.merge(D, on="sid")
ciks = np.array(sorted(E.cik.unique())); rng = np.random.default_rng(11); perm = dict(zip(ciks, rng.permutation(ciks)))
feat = [c for c in E.columns if c not in ("sid", "cik", "tau") and not c.endswith("_known")]
# donor rows: the donor company's latest row with tau <= this row's tau (keeps the timing structure; no information from the future)
E = E.sort_values("tau"); P = []
for c, g in E.groupby("cik"):
    donor = E[E.cik == perm[c]][["tau"] + feat].sort_values("tau")
    m = pd.merge_asof(g[["sid", "tau"]].sort_values("tau"), donor, on="tau", direction="backward")
    P.append(m)
P = pd.concat(P)[["sid"] + feat]
P.to_parquet(out); print(f"placebo of {src}: {len(P)} rows, {len(feat)} columns")
