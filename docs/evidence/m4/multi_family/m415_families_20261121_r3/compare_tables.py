"""M4-15.9: the multi-family development tables of two label runs, compared claim by claim (r2 read labels_20261120_r6, r3 read r7).

The label stores are read only through `families.build_table`, that is `split.read_split(..., "development")`; the held-out split is
never requested. The output holds counts only, no claim rows. Run from the repository root:

    PYTHONPATH=. uv run --project src/predict --frozen python docs/evidence/m4/multi_family/m415_families_20261121_r3/compare_tables.py \\
        ingest_outputs/labels/labels_20261120_r6/labels.parquet ingest_outputs/labels/labels_20261120_r7/labels.parquet \\
        ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv ingest_outputs/processed_local/proc_20261120_r1/dim_company.parquet \\
        docs/evidence/m4/multi_family/m415_families_20261121_r3/tables_r6_vs_r7.json

For each family: claims in each table, claims in only one, changes of y and verdict, of t0 or outcome date and of the first-issue key
on the claims in both, and how many claims' feature values differ (`families.features`, with dim_company as in the runs).
"""
import json
import sys

import pandas as pd

from src.predict import families as F
from src.predict import predictor

a_path, b_path, nn, dim_path, out_path = sys.argv[1:6]
Ta, ca = F.build_table(a_path, nn)
Tb, cb = F.build_table(b_path, nn)
dim = pd.read_parquet(dim_path)
Xa, Xb = F.features(Ta, dim), F.features(Tb, dim)

out = {"inputs": {"labels_a": a_path, "labels_b": b_path, "non_numeric": nn, "dim_company": dim_path},
       "inputs_sha256": {"labels_a": predictor.sha256(a_path), "labels_b": predictor.sha256(b_path), "non_numeric": predictor.sha256(nn),
                         "dim_company": predictor.sha256(dim_path)},
       "label_run_id": [ca["label_run_id"], cb["label_run_id"]],
       "rule_version": [ca["label_store"]["rule_version"], cb["label_store"]["rule_version"]],
       "label_rows_read": [ca["label_rows_read"], cb["label_rows_read"]],
       "claims_total": [ca["claims_total"], cb["claims_total"]],
       "same_conflicting_keys": ca["conflicting_keys"] == cb["conflicting_keys"],
       "same_mentions_collapsed": ca["mentions_collapsed"] == cb["mentions_collapsed"],
       "same_evidence_vs_label_run": ca["evidence_vs_label_run"] == cb["evidence_vs_label_run"],
       "verdicts_of_decided_and_undecided_rows": [ca["verdicts"], cb["verdicts"]],
       "by_family": {}}
cols = ["proposition_id", "y", "verdict", "t0_date", "resolved_at", "key"]
feat = ["track_n_all", "track_share_all", "track_n_family", "track_share_family", "range_width", "horizon_q", "sic2", "target_kind"]
for f in F.FAMILIES:
    A, B = Xa[Xa.family == f], Xb[Xb.family == f]
    m = A[cols + feat].merge(B[cols + feat], on="proposition_id", how="outer", suffixes=("_a", "_b"), indicator=True)
    both = m[m._merge == "both"]
    changed = both[both.verdict_a != both.verdict_b]
    rec = {"claims": [int(len(A)), int(len(B))],
           "only_in_a": int((m._merge == "left_only").sum()), "only_in_b": int((m._merge == "right_only").sum()),
           "in_both": int(len(both)),
           "y_changed": {f"{int(r)} -> {int(s)}": int(n) for (r, s), n in both[both.y_a != both.y_b].groupby(["y_a", "y_b"]).size().items()},
           "verdict_changed": {f"{r} -> {s}": int(n) for (r, s), n in changed.groupby(["verdict_a", "verdict_b"]).size().items()},
           "t0_or_outcome_date_changed": int(((both.t0_date_a != both.t0_date_b) | (both.resolved_at_a != both.resolved_at_b)).sum()),
           "key_changed": int((both.key_a != both.key_b).sum()),
           "claims_by_verdict": [ca["claims_by_verdict"][f], cb["claims_by_verdict"][f]],
           "share_fulfilled": [round(float(A.y.mean()), 6), round(float(B.y.mean()), 6)],
           "claims_whose_feature_changed": {}}
    for c in feat:
        x, z = both[f"{c}_a"], both[f"{c}_b"]
        rec["claims_whose_feature_changed"][c] = int((~((x == z) | (x.isna() & z.isna()))).sum())
    out["by_family"][f] = rec
with open(out_path, "w") as fh:
    fh.write(json.dumps(out, indent=1, default=str) + "\n")
print(json.dumps({f: {k: r[k] for k in ("claims", "y_changed", "share_fulfilled")} for f, r in out["by_family"].items()}))
