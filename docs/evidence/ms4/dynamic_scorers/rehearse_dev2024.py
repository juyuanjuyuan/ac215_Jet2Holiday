"""M4-02 held-out scorers (`src/eval/dynamic_scorers.py`): a rehearsal of their data path on development rows. No held-out row and no
row of the I/B/E/S held-out pull is read.

The claims issued in 2024 (development) go through `dynamic_scorers.snapshot_features` as if they were held-out rows. Their snapshot
features at t0 and 90, 30 and 7 days are compared, column by column, with `points.development_tables`' for the same claims and points
(the tables the B2/B2p bundles were fitted from). Then the consensus-only model of fold 2024 (`FrozenConsensus(year=2024)`, fitted here
and kept in a temporary directory) is applied through the scorer's child process and compared with the fold-2024 points run's
`p_consensus` (B0 there).

    PYTHONPATH=. src/predict/.venv/bin/python docs/evidence/ms4/dynamic_scorers/rehearse_dev2024.py --labels L --processed-dir P \\
        --records 'R*' --ibes-dir I --crsp-dir C --points-run DIR --out FILE

Writes aggregates only (counts and differences).
"""
from __future__ import annotations

import argparse
import glob
import json
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.eval import candidates
from src.eval import dynamic_scorers as DS
from src.predict import consensus, dataset, dynamic, freeze, points, predictor, price, xguide


class _Guard:
    """`candidates.data` for this rehearsal only: its held-out guards (`heldout_claims`, `check_point_in_time`) refuse any claim issued
    before `DEV_END`; here they refuse claims issued before 2024-01-01, so the development claims of 2024 pass. Nothing else changes."""

    def __init__(self, real, dev_end: str):
        self._real, self.DEV_END = real, dev_end

    def __getattr__(self, k):
        return getattr(self._real, k)


def same(a: pd.Series, b: pd.Series) -> np.ndarray:
    a, b = a.to_numpy(dtype=float), b.to_numpy(dtype=float)
    return (np.isnan(a) & np.isnan(b)) | (a == b)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    for k in ("--labels", "--processed-dir", "--ibes-dir", "--crsp-dir", "--points-run", "--out"):
        ap.add_argument(k, required=True)
    ap.add_argument("--records", nargs="+", required=True)
    a = ap.parse_args(argv)
    t, before = time.time(), predictor.heldout_log_lines()
    tb = points.development_tables(a.labels, a.processed_dir, a.records, a.ibes_dir, a.crsp_dir, xg=True, withdrawn="not_fulfilled")
    Dd, Xd, qn = tb["D"], tb["X"], tb["qn"]
    recs = sorted(p for g in a.records for p in glob.glob(g))
    dev, _, _, _ = dataset.development_claims(a.labels, recs, "not_fulfilled")
    dev = dev[dev.metric_family == dynamic.METRIC_FAMILY].reset_index(drop=True)
    allrows = dataset._read(a.labels, "development")
    rows = allrows[allrows.t0_date.dt.year == 2024].copy()
    rows["eval_group"] = np.where(rows.reason.isna(), "scored", "indeterminate")
    candidates.data = _Guard(candidates.data, "2024-01-01")
    S = {"inputs": DS.Inputs(Path(a.processed_dir), [Path(r) for r in recs], Path(a.ibes_dir), Path(a.crsp_dir)), "dev": dev, "qn": qn,
         "mentions": allrows[allrows.t0_date.dt.year < 2024]}                     # as the preflight passes the rows outside the scored set
    Dh, Xh, counts, excluded = DS.snapshot_features(rows, S, heldout_ibes=False)

    key = ["proposition_id", "point"]
    dd = Dd[Dd.point.isin(points.POINTS) & Dd.i.isin(Xd.index[Xd.year == 2024])]
    J = dd.merge(Dh, on=key, how="outer", suffixes=("_dev", "_h"), indicator=True)
    both = J[J._merge == "both"]
    cols = sorted(set(dynamic.FY_NUMS) | set(qn) | set(xguide.XG) | set(price.PX) | set(consensus.CONS) | {"fulfilled", "target_is_fy"})
    diff = {}
    for c in cols:
        ok = same(both[f"{c}_dev"].astype(float), both[f"{c}_h"].astype(float))
        if not ok.all():
            d = (both[f"{c}_dev"].astype(float) - both[f"{c}_h"].astype(float)).abs()
            diff[c] = {"rows": int((~ok).sum()), "max_abs_diff": float(np.nanmax(d.to_numpy())) if d.notna().any() else None}

    run = pd.read_parquet(Path(a.points_run) / "points_predictions.parquet")
    run = run[run.fold == 2024][["proposition_id", "point", "p_consensus"]]
    with tempfile.TemporaryDirectory(prefix="claimledger-rehearsal-") as tmp:
        freeze.FrozenConsensus(qn, year=2024).fit(Dd, Xd).save(Path(tmp) / "cons")
        Dh = Dh.assign(p_frozen=DS.consensus_probabilities(Path(tmp) / "cons", Dh))
    C = run.merge(Dh[key + ["p_frozen"]], on=key, how="inner")
    after = predictor.heldout_log_lines()
    if after != before:
        raise AssertionError("the held-out access log changed")
    out = {"rule": "development claims issued in 2024 through the held-out data path, compared with the development tables",
           "claims": counts, "excluded_by_reason": excluded.reason.value_counts().sort_index().to_dict(),
           "snapshots": {"development": int(len(dd)), "heldout_path": int(len(Dh)), "matched": int(len(both)),
                         "only_development": int((J._merge == "left_only").sum()), "only_heldout_path": int((J._merge == "right_only").sum())},
           "columns_compared": len(cols), "columns_differing": diff,
           "consensus_only_fold_2024": {"matched": int(len(C)), "max_abs_diff": float((C.p_consensus - C.p_frozen).abs().max()),
                                        "rows_with_diff_over_1e-9": int(((C.p_consensus - C.p_frozen).abs() > 1e-9).sum())},
           **predictor.git_state(), "heldout_access_log_lines": {"before": before, "after": after}, "seconds": round(time.time() - t, 1)}
    Path(a.out).write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps({k: out[k] for k in ("snapshots", "columns_differing", "consensus_only_fold_2024")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
