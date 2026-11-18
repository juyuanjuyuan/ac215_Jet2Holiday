"""Selection-fold results on the claims whose company reports RPO or contract liabilities (research, development only).

    python -I subset_eval.py --aliases fwdxbrl fwdxbrl_v2 ... --diag RUNS/outputs/fwdxbrl/diag.parquet
For each alias: pred.parquet (folds 2019-2022 only, snapshots with a consensus, as eval.py) joined by sid to the block's diag table.
The subset is point in time: at the snapshot date tau the company had already reported a contract-liability/deferred-revenue tag
or RPO (facts known by tau). Brier per model, differences vs the consensus model and the block's own contribution (dyn+x - dynamic,
both+x - both), company-clustered bootstrap 95% intervals (dynamic.cluster_ci, 1000 resamples, seed 20261104 as eval.py).
Writes RUNS/outputs/<alias>/subset_selection.json; logs to RUNS/logs/fwdxbrl/subset_<timestamp>.log."""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

RUNS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUNS / "bench"))
import harness as H  # noqa: E402
from src.predict import dynamic  # noqa: E402  (harness puts the repo on sys.path)

SUBSETS = {
    "cl_or_rpo": lambda d: (d.fx_has_cl == 1) | (d.fx_has_rpo == 1),
    "cl_or_rpo_current": lambda d: d.fx_cl_to_rev.notna() | d.fx_rpo_to_rev.notna(),
    "rpo": lambda d: d.fx_has_rpo == 1,
    "neither": lambda d: (d.fx_has_cl != 1) & (d.fx_has_rpo != 1),
}
PAIRS = [("dyn+x", "dynamic"), ("both+x", "both")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--aliases", nargs="+", required=True)
    ap.add_argument("--diag", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=20261104)
    ap.add_argument("--points", nargs="*", default=["t0", "90", "30", "7"])
    a = ap.parse_args()
    ts = time.strftime("%Y%m%d_%H%M%S")
    log_path = RUNS / "logs" / "fwdxbrl" / f"subset_{ts}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(log_path), logging.StreamHandler()])
    log = logging.getLogger("subset")
    dg = pd.read_parquet(a.diag, columns=["sid", "fx_has_cl", "fx_has_rpo", "fx_cl_to_rev", "fx_rpo_to_rev"]).set_index("sid")
    for alias in a.aliases:
        T = pd.read_parquet(RUNS / "outputs" / alias / "pred.parquet")
        T = T[T.fold.isin(H.SEL_YEARS) & T.c_rel.notna()]
        T = T.join(dg, on="sid")
        models = [c[2:] for c in T.columns if c.startswith("p_") and c != "p_base"]
        out: dict = {"alias": alias, "years": list(H.SEL_YEARS), "models": models}
        lines = []
        for sname, f in SUBSETS.items():
            S = T[f(T)]
            out[sname] = {}
            for g in ("all", "full_year", "single_quarter"):
                G = H.group(S, g)
                out[sname][g] = {}
                for pt in a.points:
                    s = G[G.point == pt]
                    if len(s) < 30:
                        continue
                    m = H.compare(s, models, "consensus", a.bootstrap, a.seed)
                    y = s.fulfilled.astype(int).to_numpy()
                    for x, b in PAIRS:
                        if f"p_{x}" in s and f"p_{b}" in s:
                            d = (s[f"p_{x}"].to_numpy() - y) ** 2 - (s[f"p_{b}"].to_numpy() - y) ** 2
                            m[f"d_{x}_vs_{b}"] = dynamic.cluster_ci(d, s.cik.to_numpy(), a.bootstrap, a.seed)
                    m["n_companies"] = int(s.cik.nunique())
                    out[sname][g][pt] = m
                    dv = m["d_vs_consensus"]
                    txt = " ".join(f"{k}-cons {v[0]:+.4f}[{v[1]:+.4f},{v[2]:+.4f}]" for k, v in dv.items() if k in ("dynamic", "dyn+x", "both+x"))
                    blk = " ".join(f"{x}-{b} {m[f'd_{x}_vs_{b}'][0]:+.4f}[{m[f'd_{x}_vs_{b}'][1]:+.4f},{m[f'd_{x}_vs_{b}'][2]:+.4f}]"
                                   for x, b in PAIRS if f"d_{x}_vs_{b}" in m)
                    br = " ".join(f"{k} {v:.4f}" for k, v in m["brier"].items() if k != "base")
                    lines.append(f"{sname:18s} {g:14s} {pt:>3s} n={m['n_claims']:4d} cos={m['n_companies']:3d} | {br} | {txt} | {blk}")
        H.save(out, RUNS / "outputs" / alias / "subset_selection.json")
        log.info(f"{alias} [selection folds {list(H.SEL_YEARS)}, snapshots with a consensus]\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
