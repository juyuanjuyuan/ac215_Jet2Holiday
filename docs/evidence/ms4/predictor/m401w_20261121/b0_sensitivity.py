"""M4-01 group B rerun (withdrawn claims as not fulfilled): a sensitivity of B0, declared before any result and not deciding
(`docs/worklog/longtimenos/1121.md`, entry "M4-01 withdrawn claims").

B0 is the fold's base rate over every claim the fold may use, withdrawn claims counting as 0 (protocol section 4, as specified). At 90,
30 and 7 days before the release only the claims still open are scored, so a withdrawn claim no longer open at that point is a 0 in
B0 that B2 never sees at that point. Here B0_open recomputes the fold's base rate at each point without those withdrawn claims (a
withdrawn claim counts when it has a snapshot at that point; every other claim counts as in B0), and B2 and B2p are compared with it.

    PYTHONPATH=. src/predict/.venv/bin/python docs/evidence/ms4/predictor/m401w_20261121/b0_sensitivity.py \\
        --labels L --processed-dir P --records 'R*' --points-runs DIR... --m411-run DIR --out FILE

Development rows only (`dataset.development_claims`, `read_split`); writes aggregates.
"""
from __future__ import annotations

import argparse
import glob
import json

import pandas as pd

from src.predict import dataset, dynamic, groupb, points, predictor

MODELS = {"B2": "tpfnt_dyn_xg_px_cons", "B2p": "tpfnt_dyn_xg"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", required=True)
    ap.add_argument("--processed-dir", required=True)
    ap.add_argument("--records", nargs="+", required=True)
    ap.add_argument("--points-runs", nargs="+", required=True)
    ap.add_argument("--m411-run", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    before = predictor.heldout_log_lines()
    groupb.check_withdrawn([a.m411_run] + a.points_runs, "not_fulfilled")
    T = groupb.load(a.points_runs, a.m411_run, [])

    recs = sorted(p for g in a.records for p in glob.glob(g))
    X, _, _, _ = dataset.development_claims(a.labels, recs, "not_fulfilled")
    X = X[X.metric_family == dynamic.METRIC_FAMILY].reset_index(drop=True)
    filings = pd.read_parquet(f"{a.processed_dir}/filings.parquet",
                              columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    dim = pd.read_parquet(f"{a.processed_dir}/dim_company.parquet")
    X, cal, _ = dynamic.drop_without_release(X, dynamic.calendar(X, dim, dynamic.release_dates(filings)))
    S = dynamic.snapshots(X, cal)
    has_point = {p: set(S.i[S.point == p]) for p in points.POINTS}
    folds = dataset.folds(X)

    pid_fold_b0 = {}
    for y, f in folds.items():
        known = X[f["train"] | f["calib"]]
        b0 = float(known.fulfilled.mean())
        for p in points.POINTS:
            keep = ~known.withdrawn.astype(bool) | known.index.isin(has_point[p])
            pid_fold_b0[(y, p)] = {"b0": b0, "b0_open": float(known.fulfilled[keep].mean()),
                                   "withdrawn_known": int(known.withdrawn.sum()), "withdrawn_open": int((known.withdrawn & keep).sum())}
    T = T.assign(b0_open=[pid_fold_b0[(int(y), str(p))]["b0_open"] for y, p in zip(T.fold, T.point)])
    chk = [pid_fold_b0[(int(y), str(p))]["b0"] for y, p in zip(T.fold, T.point)]
    if not all(abs(u - v) < 1e-12 for u, v in zip(chk, T.b0)):
        raise AssertionError("the recomputed fold base rate differs from the dynamic run's B0")

    out = {"rule": __doc__.split("\n\n")[1].replace("\n", " "), "points": {}, "folds": {f"{y}_{p}": v for (y, p), v in pid_fold_b0.items()}}
    for p in points.POINTS:
        s = T[T.point == p]
        yv, cik = s.fulfilled.astype(int).to_numpy(), s.cik.to_numpy()
        b0sq, b0osq = (s.b0.to_numpy() - yv) ** 2, (s.b0_open.to_numpy() - yv) ** 2
        r = {"n_claims": int(len(s)), "brier_b0": float(b0sq.mean()), "brier_b0_open": float(b0osq.mean())}
        for k, m in MODELS.items():
            br = (s[f"p_{m}"].to_numpy() - yv) ** 2
            r[k] = {"brier": float(br.mean()), "d_vs_b0": dynamic.cluster_ci(br - b0sq, cik, a.bootstrap, predictor.models.SEED),
                    "d_vs_b0_open": dynamic.cluster_ci(br - b0osq, cik, a.bootstrap, predictor.models.SEED)}
        out["points"][p] = r
    out.update(predictor.git_state())
    after = predictor.heldout_log_lines()
    if after != before:
        raise AssertionError("the held-out access log changed")
    out["heldout_access_log_lines"] = {"before": before, "after": after}
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out["points"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
