"""Variant feature blocks of xguide (research, development only): column subsets of outputs/xguide/features.parquet.

  v2_split   all features, xg_impl_rel split by claim kind into xg_fyimpl_rel (full-year) and xg_qimpl_rel (single-quarter), so the
             single-quarter model (fitted on all claims) does not share one split variable between the two meanings
  g_implied  v2_split, implied-target group only;  g_company  company-level revisions only;  g_own  own-target timing/narrowing only
  v3_imp_co  implied + company groups (own-target group dropped); also fitted with train_mono.py as v4_imp_co_mono
  v5_imp_co_t0rev  v3 + the claim's own t0 mention vs the previous mention day of the same target and quantity (known by t0 <= tau):
             xg_own_t0_rev (+1 raise, -1 cut, 0 reaffirm, NaN initiation) and xg_own_t0_dmid (its midpoint change, % or points)
Each keeps xguide_known (the harness checks it against tau)."""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_features as B  # noqa: E402

RUNS = HERE.parents[1]
OUT = RUNS / "outputs" / "xguide" / "variants"


def main():
    F = pd.read_parquet(RUNS / "outputs" / "xguide" / "features.parquet")
    S = pd.read_parquet(RUNS / "cache" / "snapshots.parquet", columns=["sid", "i"])
    fy = S.set_index("sid").i.map(pd.read_parquet(RUNS / "cache" / "claims.parquet", columns=["target_is_fy"]).target_is_fy)
    is_fy = fy.reindex(F.sid).astype(bool).to_numpy()
    V = F.copy()
    V.insert(V.columns.get_loc("xg_impl_rel"), "xg_fyimpl_rel", V.xg_impl_rel.where(is_fy))
    V.insert(V.columns.get_loc("xg_impl_rel"), "xg_qimpl_rel", V.xg_impl_rel.where(~is_fy))
    V = V.drop(columns="xg_impl_rel")
    imp = ["xg_fyimpl_rel", "xg_qimpl_rel"] + [c for c in B.GROUPS["implied"] if c != "xg_impl_rel"]
    sets = {"v2_split": [c for c in V.columns if c.startswith("xg_")], "g_implied": imp,
            "g_company": B.GROUPS["company"], "g_own": B.GROUPS["own"], "v3_imp_co": imp + B.GROUPS["company"]}
    X = pd.read_parquet(RUNS / "cache" / "claims.parquet", columns=["cik", "target_label", "quantity", "t0_date"])
    E = B.day_events(pd.read_parquet(RUNS / "cache" / "mentions.parquet")).set_index(["cik", "key", "known"])
    k = list(zip(X.cik, X.target_label + "|" + X.quantity, X.t0_date.dt.normalize()))
    i_of = S.set_index("sid").i.reindex(V.sid).to_numpy()
    for col, src in (("xg_own_t0_rev", "cls"), ("xg_own_t0_dmid", "dmid")):
        per_claim = pd.Series([E[src].get(t, float("nan")) for t in k], index=X.index)
        V[col] = per_claim.reindex(i_of).to_numpy()
    sets["v5_imp_co_t0rev"] = sets["v3_imp_co"] + ["xg_own_t0_rev", "xg_own_t0_dmid"]
    for name, cols in sets.items():
        p = OUT / name / "features.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        V[["sid"] + cols + ["xguide_known"]].to_parquet(p)
        print(f"{name}: {len(cols)} columns -> {p}", flush=True)


if __name__ == "__main__":
    main()
