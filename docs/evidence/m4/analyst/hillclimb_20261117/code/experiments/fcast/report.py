"""Report lines for the fcast variants (selection folds 2019-2022 only): Brier vs consensus with the harness's intervals (from
metrics_selection.json), plus paired differences of the block against its own base model (dyn+x - dynamic, both+x - both) with
company-clustered bootstrap 95% intervals on the same comparison rows (claims with a consensus at the point).

    python report.py --aliases fcast fcast_z fcast_w4"""
import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

REPO = Path("<REPO>")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from src.predict import dynamic  # noqa: E402
import fcast_lib as L  # noqa: E402

RUNS = Path(__file__).resolve().parents[2]
SEL = (2019, 2020, 2021, 2022)
ROWS = [("all", "t0"), ("all", "180"), ("all", "90"), ("all", "30"), ("all", "7"), ("full_year", "90"), ("full_year", "30"),
        ("single_quarter", "90"), ("single_quarter", "30"), ("single_quarter", "7"), ("not_revised", "90"), ("not_revised", "30")]


def fmt(v):
    return f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aliases", nargs="+", default=["fcast"])
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args()
    log = L.logger(RUNS / "logs" / "fcast" / f"report_{time.strftime('%Y%m%d_%H%M%S')}.log", "report.fcast")
    out = {}
    for al in a.aliases:
        M = json.loads((RUNS / "outputs" / al / "metrics_selection.json").read_text())
        T = pd.read_parquet(RUNS / "outputs" / al / "pred.parquet")
        T = T[T.fold.isin(SEL) & T.c_rel.notna()]
        lines = [f"== {al} (selection folds {list(SEL)}; claims with a consensus) =="]
        for g, pt in ROWS:
            m = M.get(g, {}).get(pt)
            if not m:
                continue
            s = T[T.point == pt]
            s = {"all": s, "full_year": s[s.target_is_fy.astype(bool)], "single_quarter": s[~s.target_is_fy.astype(bool)],
                 "not_revised": s[s.g_n_update == 0]}[g]
            y = s.fulfilled.astype(int).to_numpy()
            br = {k: (s[f"p_{k}"].to_numpy() - y) ** 2 for k in ("dynamic", "both", "dyn+x", "both+x")}
            pdx = dynamic.cluster_ci(br["dyn+x"] - br["dynamic"], s.cik.to_numpy(), a.bootstrap, 20261104)
            pbx = dynamic.cluster_ci(br["both+x"] - br["both"], s.cik.to_numpy(), a.bootstrap, 20261104)
            d = m["d_vs_consensus"]
            b = m["brier"]
            out[f"{al}|{g}|{pt}"] = {"n": m["n_claims"], "brier": b, "d_vs_consensus": d, "dynx_minus_dynamic": pdx,
                                     "bothx_minus_both": pbx, "auc": m["auc"]}
            lines.append(f"{g:14s} {pt:>3s} n={m['n_claims']:4d} | cons {b['consensus']:.4f} dyn {b['dynamic']:.4f} both {b['both']:.4f} "
                         f"dyn+x {b['dyn+x']:.4f} both+x {b['both+x']:.4f} | dyn+x-cons {fmt(d['dyn+x'])} both+x-cons {fmt(d['both+x'])} | "
                         f"dyn+x-dyn {fmt(pdx)} both+x-both {fmt(pbx)}")
        log.info("\n".join(lines))
    (RUNS / "outputs" / "fcast" / "report_selection.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
