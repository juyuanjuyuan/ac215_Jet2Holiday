"""Run A's non-unified columns (b0, per-family, pooled) against r4's predictions, and A's inputs against r4's.

    python3 check_vs_r4.py <run A dir> <r4 dir>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

a, r = Path(sys.argv[1]), Path(sys.argv[2])
A, R = pd.read_parquet(a / "predictions.parquet"), pd.read_parquet(r / "predictions.parquet")
ra, rr = json.loads((a / "run.json").read_text()), json.loads((r / "run.json").read_text())
cols = list(R.columns)
assert [c for c in A.columns if not c.startswith("p_uni_")] == cols, "column sets differ"
assert len(A) == len(R)
out = {}
for c in cols:
    x, y = A[c], R[c]
    if x.dtype.kind in "fi" and y.dtype.kind in "fi":
        xv, yv = x.to_numpy(float), y.to_numpy(float)
        same_nan = bool((np.isnan(xv) == np.isnan(yv)).all())
        d = np.nanmax(np.abs(xv - yv)) if (~np.isnan(xv)).any() else 0.0
        out[c] = {"equal": bool(same_nan and np.array_equal(xv[~np.isnan(xv)], yv[~np.isnan(yv)])), "max_abs_diff": float(d)}
    else:
        out[c] = {"equal": bool(x.astype(str).equals(y.astype(str)))}
print(json.dumps(out, indent=1))
print("all equal:", all(v["equal"] for v in out.values()))
for k in ("inputs_sha256", "dim_company_sha256", "fin_periods_sha256", "features", "counts"):
    print(k, "same as r4:", ra.get(k) == rr.get(k))
print("tabpfn", {k: ra["tabpfn"].get(k) for k in ("version", "torch", "threads")}, "r4", {k: rr["tabpfn"].get(k) for k in ("version", "torch", "threads")})
print("versions A", ra["versions"], "r4", rr["versions"])
