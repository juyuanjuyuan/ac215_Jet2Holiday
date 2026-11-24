"""Evaluate the per-point table (outputs/ptstack/pred_<split>.parquet) against two benchmarks: the ADR-0041 consensus-only model
(LightGBM snapshot model, 'consensus') and the strongest consensus-only model found (TabPFN per point, 'tpf_cons'). Claims with a
consensus at the point; company-clustered 95% intervals (1,000 resamples, seed 20261104). Research, development only.

    python eval_final.py --split selection|confirmation
Writes outputs/ptstack/metrics_<split>.json and prints a compact table."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench"))
import harness as H  # noqa: E402
from src.predict import dynamic  # noqa: E402

REFS = ("consensus", "tpf_cons")
POINTS = ("t0", "90", "30", "7")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["selection", "confirmation"], required=True)
    ap.add_argument("--show", nargs="*", default=None, help="models to print (default: all)")
    a = ap.parse_args()
    out = H.CACHE.parent / "outputs" / "ptstack"
    T = pd.read_parquet(out / f"pred_{a.split}.parquet")
    years = H.SEL_YEARS if a.split == "selection" else H.CONF_YEARS
    assert set(T.fold.unique()) <= set(years), (sorted(T.fold.unique()), years)
    models = [c[2:] for c in T.columns if c.startswith("p_") and c != "p_base"]
    M = {"split": a.split, "years": sorted(int(y) for y in T.fold.unique()), "models": models}
    for g in ("all", "full_year", "single_quarter", "not_revised"):
        G = H.group(T, g)
        M[g] = {}
        for pt in POINTS:
            s = G[(G.point == pt) & G.c_rel.notna()]
            if len(s) < 30:
                continue
            y = s.fulfilled.astype(int).to_numpy()
            br = {m: (s[f"p_{m}"].to_numpy() - y) ** 2 for m in models + ["base"]}
            r = {"n_claims": int(s.i.nunique()), "fulfilled_rate": float(y.mean()), "brier": {m: float(v.mean()) for m, v in br.items()}}
            for ref in REFS:
                r[f"d_vs_{ref}"] = {m: dynamic.cluster_ci(br[m] - br[ref], s.cik.to_numpy(), 1000, 20261104) for m in models + ["base"]
                                    if m != ref}
            M[g][pt] = r
    s30 = T[(T.point == "30") & T.c_rel.notna()]
    M["decomposition_30"] = {m: H.decomposition(s30[f"p_{m}"].to_numpy(), s30.fulfilled.astype(int).to_numpy()) for m in models}
    M["by_year_30"] = {int(y): {m: float(((g[f"p_{m}"] - g.fulfilled) ** 2).mean()) for m in models} for y, g in s30.groupby("fold")}
    (out / f"metrics_{a.split}.json").write_text(json.dumps(M, indent=2, default=float))
    show = a.show or models
    for g in ("all", "full_year", "single_quarter", "not_revised"):
        for pt in POINTS:
            r = M[g].get(pt)
            if not r:
                continue
            print(f"\n[{g} {pt}] n={r['n_claims']} rate={r['fulfilled_rate']:.3f} base={r['brier']['base']:.4f}")
            for m in show:
                dc, dt = r["d_vs_consensus"].get(m), r["d_vs_tpf_cons"].get(m)
                fmt = lambda d: "        --          " if d is None else f"{d[0]:+.4f}[{d[1]:+.4f},{d[2]:+.4f}]"
                print(f"  {m:16s} {r['brier'][m]:.4f}  vs cons {fmt(dc)}  vs tpf_cons {fmt(dt)}")


if __name__ == "__main__":
    main()
