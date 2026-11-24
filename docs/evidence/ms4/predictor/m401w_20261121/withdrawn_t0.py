"""M4-01 group B rerun: where B2's change at t0 comes from. Post hoc and descriptive (written after the results, decides nothing).

For each point, B2 - B0 (mean squared-error difference) split into the withdrawn claims and the others, and for test year 2020 at t0
(62 of the 84 withdrawn t0 claims) the mean p of B2 and B2p by claim kind and by withdrawn or not.

    PYTHONPATH=. src/predict/.venv/bin/python docs/evidence/ms4/predictor/m401w_20261121/withdrawn_t0.py \\
        --points-runs DIR... --m411-run DIR --out FILE

Reads the group B prediction tables (development rows only); writes aggregates.
"""
from __future__ import annotations

import argparse
import json

from src.predict import groupb, points, predictor

MODELS = {"B2": "p_tpfnt_dyn_xg_px_cons", "B2p": "p_tpfnt_dyn_xg"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--points-runs", nargs="+", required=True)
    ap.add_argument("--m411-run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    before = predictor.heldout_log_lines()
    groupb.check_withdrawn([a.m411_run] + a.points_runs, "not_fulfilled")
    T = groupb.load(a.points_runs, a.m411_run, [])
    out = {"rule": __doc__.split("\n\n")[0].replace("\n", " "), "points": {}}
    for p in points.POINTS:
        s = T[T.point == p]
        w, y = s.withdrawn.astype(bool), s.fulfilled.astype(int)
        r = {"n_claims": int(len(s)), "n_withdrawn": int(w.sum())}
        for k, m in MODELS.items():
            d = (s[m] - y) ** 2 - (s.b0 - y) ** 2
            r[k] = {"d_vs_b0_all": float(d.mean()), "d_vs_b0_not_withdrawn": float(d[~w].mean()),
                    "d_vs_b0_withdrawn": float(d[w].mean()) if w.any() else None}
        out["points"][p] = r
    t = T[(T.point == "t0") & (T.fold == 2020)]
    w = t.withdrawn.astype(bool)
    y20 = {"n_claims": int(len(t)), "n_withdrawn": int(w.sum()), "b0": float(t.b0.mean()), "by_kind": {}}
    for k, m in MODELS.items():
        y20[f"mean_p_{k}"] = {"withdrawn": float(t.loc[w, m].mean()), "other": float(t.loc[~w, m].mean())}
    for fy, g in t.groupby("target_is_fy"):
        gw = g.withdrawn.astype(bool)
        y20["by_kind"]["full_year" if fy else "single_quarter"] = {
            "n_claims": int(len(g)), "n_withdrawn": int(gw.sum()), "fulfilled_rate": float(g.fulfilled.mean()),
            "mean_p_B2": float(g[MODELS["B2"]].mean()), "mean_p_B2_withdrawn": float(g.loc[gw, MODELS["B2"]].mean()) if gw.any() else None}
    out["test_year_2020_t0"] = y20
    out.update(predictor.git_state())
    after = predictor.heldout_log_lines()
    if after != before:
        raise AssertionError("the held-out access log changed")
    out["heldout_access_log_lines"] = {"before": before, "after": after}
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
