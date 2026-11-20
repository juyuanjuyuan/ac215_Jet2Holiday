"""Rehearsal (1120 entry, step 3): score A0's development rolling predictions with src/eval/scoring.py and compare every value with the
M3-04 metrics.json of the same run. Development rows only; reads no held-out row.
usage: PYTHONPATH=<repo> uv run --project src/eval --frozen python compare_a0.py <rerun dir> <bucket metrics.json> <out.json>"""
import json
import sys

import numpy as np
import pandas as pd

from src.eval import scoring
from src.predict import models

run_dir, metrics_path, out_path = sys.argv[1:4]
M = json.load(open(metrics_path))
R = pd.read_parquet(f"{run_dir}/rolling.parquet")
n_insufficient = int((R.calibration == "insufficient_support").sum())
R = R[R.calibration != "insufficient_support"]
QCOLS = [f"q{q:.2f}" for q in models.QUANTILES]
qs, y, f = R[QCOLS].to_numpy(float), R.target.to_numpy(float), R.fulfilled.to_numpy(float)

d = pd.DataFrame({"cik": R.cik.to_numpy(), "quantity": R.quantity.to_numpy(), "year": R.fold.to_numpy(),
                  "company_group": R.company_group.astype(str).to_numpy(), "w": 1.0, "f": f, "withdrawn": False, "value_ok": True})
for k, v in scoring.quantile_losses(qs, y).items():
    d[f"cand.{k}"] = v
d["cand.p"] = R.p_fulfilled.to_numpy(float)
for k, v in scoring.point_losses(np.zeros(len(y)), y).items():      # B3: the guidance midpoint, surprise 0
    d[f"b3.{k}"] = v
d["b1.p"] = 1.0                                                       # B1: always fulfilled
d["b2.p"] = R.b2_p.to_numpy(float)                                    # B2: the fold's development base rate
pairs = [("cand", "b3", "mae"), ("cand", "b2", "brier")]
E = scoring.evaluate(d, pairs)

MAP = {"pinball": "cand.pinball", "ae": "cand.mae", "ae_b3": "b3.mae", "cov": "cand.coverage80", "width": "cand.width80",
       "brier": "cand.brier", "brier_b1": "b1.brier", "brier_b2": "b2.brier",
       "mae_minus_b3 [mean, 95% low, high]": "cand-b3.mae", "brier_minus_b2 [mean, 95% low, high]": "cand-b2.brier"}


def compare(name, a0, mine):
    rows = [(name, "n", a0["n"], mine["n"]), (name, "companies", a0["companies"], mine["companies"]),
            (name, "share_fulfilled", a0["share_fulfilled"], round(mine["fulfilled"] / mine["n"], 4))]
    for k, m in MAP.items():
        if k in a0:
            v = mine.get(m)
            rows.append((name, k, a0[k], v if k.endswith("]") else (v[0] if v else None)))
    return rows


rows = [("all", "insufficient_support", M["insufficient_support"], n_insufficient)]
rows += compare("pooled", M["pooled"], E["pooled"])
for y_, b in M["by_year"].items():
    rows += compare(f"year {y_}", b, E["by_year"][int(y_)])
for q, b in M["by_quantity"].items():
    rows += compare(f"quantity {q}", b, E["by_quantity"][q])
for g, b in M.get("by_company_group", {}).items():   # A0 reports every group unweighted; compare with an unweighted cell
    rows += compare(f"group {g} (unweighted)", b, scoring.cell(d[d.company_group == g], pairs, weighted=False))

T = pd.DataFrame(rows, columns=["cell", "metric", "a0_metrics_json", "scoring_py"])
T["equal"] = [a == b for a, b in zip(T.a0_metrics_json, T.scoring_py)]
pd.set_option("display.width", 200, "display.max_rows", 500, "display.max_colwidth", 60)
print(T.to_string(index=False))
print(f"\n{int(T.equal.sum())} of {len(T)} values equal; differences: {int((~T.equal).sum())}")
extra = {k: E["pooled"].get(k) for k in ("cand.ece", "cand.reliability", "cand.resolution", "cand.uncertainty", "cand.rmse")}
print("pooled extras (not in metrics.json):", json.dumps(extra))
json.dump({"rows": T.astype(str).to_dict("records"), "equal": int(T.equal.sum()), "total": len(T), "pooled_extras": extra,
           "metrics_json_keys": sorted(M)}, open(out_path, "w"), indent=1)
