"""Point-in-time test of the fcast block: multiply the revenue of every quarter made public after D by a random factor (known dates
kept), rebuild, and require every feature of every snapshot dated on or before D to be bit-identical to the unperturbed build.
Snapshots after D must change (the test has power).

    python pit_test.py --date 2020-06-30            (needs RUNS/outputs/fcast/features.parquet from build_features.py)"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fcast_lib as L  # noqa: E402

RUNS = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2020-06-30")
    ap.add_argument("--W", type=int, default=1)
    a = ap.parse_args()
    log = L.logger(RUNS / "logs" / "fcast" / f"pit_test_{time.strftime('%Y%m%d_%H%M%S')}.log", "pit.fcast")
    D = pd.Timestamp(a.date)
    out = RUNS / "outputs" / f"fcast_pit_{a.date}"
    out.mkdir(parents=True, exist_ok=True)
    Q = pd.read_parquet(RUNS / "cache" / "quarters.parquet")
    late = Q.known > D
    rng = np.random.default_rng(7)
    Q.loc[late, "rev"] = Q.loc[late, "rev"] * rng.uniform(0.5, 1.5, late.sum())
    Q.to_parquet(out / "quarters_perturbed.parquet")
    log.info(f"perturbed {int(late.sum())} of {len(Q)} quarters public after {D.date()}")
    subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "build_features.py"), "--alias", f"fcast_pit_{a.date}", "--W", str(a.W),
                    "--quarters", str(out / "quarters_perturbed.parquet")], check=True)
    A = pd.read_parquet(RUNS / "outputs" / "fcast" / "features.parquet").set_index("sid")
    B = pd.read_parquet(out / "features.parquet").set_index("sid").reindex(A.index)
    tau = pd.read_parquet(RUNS / "cache" / "snapshots.parquet", columns=["sid", "tau"]).set_index("sid").tau.reindex(A.index)
    cols = [c for c in A.columns if c.startswith("fc_")] + ["fcast_known"]
    before = (tau <= D).to_numpy()
    res = {}
    for c in cols:
        x, y = A[c].to_numpy(), B[c].to_numpy()
        same = (x == y) | (pd.isna(x) & pd.isna(y))
        res[c] = (int((~same[before]).sum()), int((~same[~before]).sum()))
    log.info(f"snapshots on or before {D.date()}: {int(before.sum())}, after: {int((~before).sum())}")
    log.info("changed rows (on/before D, after D): " + ", ".join(f"{c} {v}" for c, v in res.items()))
    bad = {c: v[0] for c, v in res.items() if v[0]}
    if bad:
        raise SystemExit(f"POINT-IN-TIME FAILURE: features changed before {D.date()}: {bad}")
    log.info("PASS: no feature dated on or before D depends on any quarter made public after D")


if __name__ == "__main__":
    main()
