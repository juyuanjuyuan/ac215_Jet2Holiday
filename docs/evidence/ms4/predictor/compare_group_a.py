"""M4-01.3, group A (docs/experiments/ms4-predictor-protocol.md, sections 5 and 6): every candidate against A0 on the same claims, and
section 6's gates read off the runs. Development rows only: it reads each run's `rolling.parquet`, `metrics.json` and `run.json`
(written by `python -m src.predict.predictor`); no label file, no held-out row.

    PYTHONPATH=. uv run --python 3.13 --project src/predict --frozen python docs/evidence/ms4/predictor/compare_group_a.py \\
        ingest_outputs/predict_m401 20261104 docs/evidence/ms4/predictor/compare_group_a.json _r2

The run directories are `<root>/m401_<id>_s<seed><suffix>` (suffix `_r2`: the runs of record, at the commit that counts scored rows
without a quantity as group B does).

Paired differences (section 5), candidate minus A0, on the claims both runs scored, each with its company-clustered 95% interval
(`predictor.cluster_ci`, bootstrap seed `models.SEED` = 20261104, 1,000 draws, as the runs' own intervals):
  pinball  mean over the 19 levels, claims with a value target (`seedcheck.compare`, the "better" gate)
  mae      absolute error of the median, same claims
  brier    (p - f)^2 on every scored claim, withdrawn ones as not fulfilled (ADR-0035)
Gates of section 6, item 1, for A1, A6 and A7 (A2-A5 are not eligible, item 4); "seeds" is left to `seedcheck.py`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.predict import models, predictor, seedcheck

CANDIDATES = ["A1", "A2", "A3", "A4", "A5", "A6", "A7"]
ELIGIBLE = ("A1", "A6", "A7")                       # section 6, item 1; A2-A5 are ablations and calibration checks (item 4)
SIMPLER_FIRST = ("A7", "A6", "A1")                  # item 2's tie-break order among the eligible ones (A1 has more features than A0)
COVERAGE = (0.75, 0.85)
YEAR_DROP = 0.05
N_BOOT = 1000


def paired(cand: dict, ref: dict) -> dict:
    a, b = cand["rolling"].set_index("proposition_id"), ref["rolling"].set_index("proposition_id")
    common = a.index.intersection(b.index)
    a, b = a.loc[common], b.loc[common]
    ok = a[predictor.QCOLS].notna().all(axis=1) & b[predictor.QCOLS].notna().all(axis=1)
    val = ok & a.target.notna()
    out = {"pinball": seedcheck.compare(cand, ref, N_BOOT, models.SEED)}
    y = a.loc[val, "target"].to_numpy(float)
    d = pd.DataFrame({"cik": a.loc[val, "cik"].to_numpy(),
                      "d": np.abs(y - a.loc[val, "q0.50"].to_numpy(float)) - np.abs(y - b.loc[val, "q0.50"].to_numpy(float))})
    out["mae"] = {"claims": int(len(d)), "difference [mean, 95% low, high]": predictor.cluster_ci(d, "d", N_BOOT, models.SEED)}
    f = a.loc[ok, "fulfilled"].to_numpy(float)
    d = pd.DataFrame({"cik": a.loc[ok, "cik"].to_numpy(),
                      "d": (a.loc[ok, "p_fulfilled"].to_numpy(float) - f) ** 2 - (b.loc[ok, "p_fulfilled"].to_numpy(float) - f) ** 2})
    out["brier"] = {"claims": int(len(d)), "withdrawn": int((a.loc[ok, "verdict"] == "withdrawn").sum()),
                    "difference [mean, 95% low, high]": predictor.cluster_ci(d, "d", N_BOOT, models.SEED)}
    return out


def gates(cid: str, M: dict, M0: dict, diff: dict) -> dict:
    p, ci_pin, ci_b3 = M["pooled"], diff["pinball"]["difference [mean, 95% low, high]"], M["pooled"]["mae_minus_b3 [mean, 95% low, high]"]
    years = {y: {"cov": b["cov"], "a0_cov": M0["by_year"][y]["cov"], "drop": round(M0["by_year"][y]["cov"] - b["cov"], 4)}
             for y, b in M["by_year"].items()}
    g = {"better": {"pinball_minus_a0": ci_pin, "pass": ci_pin[2] < 0},
         "coverage": {"pooled": p["cov"], "pooled_in_range": COVERAGE[0] <= p["cov"] <= COVERAGE[1], "by_year": years,
                      "years_more_than_0.05_below_a0": [y for y, v in years.items() if v["drop"] > YEAR_DROP]},
         "numeric_baseline": {"mae_minus_b3": ci_b3, "pass": ci_b3[2] < 0},
         "seeds": "seedcheck.py (protocol section 3)"}
    g["coverage"]["pass"] = g["coverage"]["pooled_in_range"] and not g["coverage"]["years_more_than_0.05_below_a0"]
    g["passes_first_three"] = g["better"]["pass"] and g["coverage"]["pass"] and g["numeric_baseline"]["pass"]
    return g


def main(run_root: str, seed: str, out: str, suffix: str = "") -> int:
    root = Path(run_root)
    before = predictor.heldout_log_lines()
    runs = {c: seedcheck.load_run(root / f"m401_{c}_s{seed}{suffix}") for c in ["A0", *CANDIDATES]}
    if len({seedcheck._inputs(r) for r in runs.values()}) != 1:
        raise SystemExit("the runs differ in their label file, processed tables, extraction records or withdrawn handling")
    mets = {c: json.loads((root / f"m401_{c}_s{seed}{suffix}" / "metrics.json").read_text()) for c in runs}
    res = {"protocol": "docs/experiments/ms4-predictor-protocol.md, sections 5 and 6", "seed": int(seed),
           "bootstrap": {"draws": N_BOOT, "seed": models.SEED},
           "runs": {c: {"dir": r["dir"], "rolling_sha256": predictor.sha256(Path(r["dir"]) / "rolling.parquet"),
                        "code_commit": r["run"]["code_commit"]} for c, r in runs.items()},
           "labels_sha256": runs["A0"]["run"]["inputs"]["labels_sha256"], "candidates": {}}
    for c in CANDIDATES:
        diff = paired(runs[c], runs["A0"])
        res["candidates"][c] = {"eligible": c in ELIGIBLE, "pooled_pinball": mets[c]["pooled"]["pinball"], "paired_vs_a0": diff}
        if c in ELIGIBLE:
            res["candidates"][c]["gates"] = gates(c, mets[c], mets["A0"], diff)
    passing = [c for c in ELIGIBLE if res["candidates"][c]["gates"]["passes_first_three"]]
    res["pass_first_three_gates"] = passing
    if not passing:
        res["selection_before_seed_check"] = {"selected": "A0", "rule": "section 6, item 3: none passes, A0 stays"}
    elif len(passing) == 1:
        res["selection_before_seed_check"] = {"selected": passing[0], "rule": "section 6, item 1: the only candidate passing the first three gates"}
    else:
        low = min(passing, key=lambda c: res["candidates"][c]["pooled_pinball"])
        ci = {c: res["candidates"][c]["paired_vs_a0"]["pinball"]["difference [mean, 95% low, high]"] for c in passing}
        overlap = any(ci[c][1] <= ci[low][2] and ci[low][1] <= ci[c][2] for c in passing if c != low)
        pick = next(c for c in SIMPLER_FIRST if c in passing) if overlap else low
        res["selection_before_seed_check"] = {"selected": pick, "rule": "section 6, item 2", "lowest_pinball": low,
                                              "intervals_overlap": overlap}
    res.update(predictor.git_state())
    after = predictor.heldout_log_lines()
    if after != before:
        raise AssertionError("the held-out access log changed")
    res["heldout_access_log_lines"] = {"before": before, "after": after}
    Path(out).write_text(json.dumps(res, indent=1) + "\n")
    for c in CANDIDATES:
        d = res["candidates"][c]["paired_vs_a0"]
        g = res["candidates"][c].get("gates")
        print(f"{c} pinball {d['pinball']['candidate_pinball']:.4f} - A0 {d['pinball']['reference_pinball']:.4f} = "
              f"{d['pinball']['difference [mean, 95% low, high]']} on {d['pinball']['claims']}; MAE {d['mae']['difference [mean, 95% low, high]']}; "
              f"Brier {d['brier']['difference [mean, 95% low, high]']}" + (f"; first three gates {g['passes_first_three']}" if g else ""))
    print("selection before the seed check:", res["selection_before_seed_check"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:5]))
