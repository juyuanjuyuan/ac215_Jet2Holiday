"""Incremental value of the xguide block on the SELECTION folds (research, development only): Brier differences with company-clustered
95% intervals (dynamic.cluster_ci, 1000 draws, seed 20261104) for dyn+x - dynamic, both+x - both, dyn+x - base, on the eval.py rows
(snapshots with a consensus). Variant predictions are joined to the main run's dynamic/both columns by (fold, sid)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RUNS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUNS / "bench"))
import harness as H  # noqa: E402
from src.predict import dynamic  # noqa: E402

main = pd.read_parquet(RUNS / "outputs/xguide/pred.parquet")
main = main[main.fold.isin(H.SEL_YEARS) & main.c_rel.notna()]
runs = {"v1_all": main}
for v in ("v2_split", "g_implied", "g_company", "g_own", "v3_imp_co", "v4_imp_co_mono", "v5_imp_co_t0rev"):
    P = pd.read_parquet(RUNS / f"outputs/xguide/variants/{v}/pred.parquet")[["fold", "sid", "p_dyn+x", "p_both+x"]]
    runs[v] = main.drop(columns=["p_dyn+x", "p_both+x"]).merge(P, on=["fold", "sid"], how="left", validate="1:1")
    assert runs[v]["p_dyn+x"].notna().all()
for name, T in runs.items():
    out = []
    for g, pts in (("all", ("t0", "90", "30", "7")), ("single_quarter", ("30",)), ("full_year", ("t0", "30"))):
        G = H.group(T, g)
        for pt in pts:
            s = G[G.point == pt]
            y = s.fulfilled.to_numpy()
            b = {m: (s[f"p_{m}"].to_numpy() - y) ** 2 for m in ("dynamic", "both", "dyn+x", "both+x", "base")}
            c = s.cik.to_numpy()
            f = lambda a, r: "{:+.4f}[{:+.4f},{:+.4f}]".format(*dynamic.cluster_ci(b[a] - b[r], c, 1000, 20261104))
            out.append(f"  {g:14s} {pt:>3s} n={s.i.nunique():4d} dyn+x-dynamic {f('dyn+x', 'dynamic')} both+x-both {f('both+x', 'both')}"
                       f" dyn+x-base {f('dyn+x', 'base')}")
    print(name, flush=True)
    print("\n".join(out), flush=True)
