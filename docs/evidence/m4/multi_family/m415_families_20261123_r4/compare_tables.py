"""Compare the M4-15 development tables of r3 (`labels_20261120_r7`) and r4 (`labels_20261123_r2`), claim by claim.

Both tables are built with `src.predict.families.build_table` at this commit; the label runs are read only through
`split.read_split(..., "development")`. Writes `tables_r7_vs_r2.json` next to this file.

    uv run --project src/predict python docs/evidence/m4/multi_family/m415_families_20261123_r4/compare_tables.py \\
        --r7 ingest_outputs/labels/labels_20261120_r7/labels.parquet --r2 ingest_outputs/labels/labels_20261123_r2/labels.parquet
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from src.predict import families as fm
from src.predict import predictor

E = "docs/evidence/m4"
NN_R7 = ["ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv"]
NN_R2 = NN_R7 + [f"{E}/non_numeric_pilot/v3_d25c/verdicts.csv", f"{E}/non_numeric_pilot/v3_d25d/verdicts.csv"]
NG_R7, ND_R7 = [fm.NONGAAP_FULL], [fm.NONGAAP_DIRECTION]
NG_R2 = NG_R7 + [f"{E}/nongaap_full/v1_d25c/verdicts.csv", f"{E}/nongaap_full/v1_d25d/verdicts.csv"]
ND_R2 = ND_R7 + [f"{E}/nongaap_direction/v1_d25c/verdicts.csv"]
RETURNED = [f"{E}/non_numeric_pilot/v3_d25c/verdicts.csv", f"{E}/non_numeric_pilot/v3_d25d/verdicts.csv",
            f"{E}/nongaap_full/v1_d25c/verdicts.csv", f"{E}/nongaap_full/v1_d25d/verdicts.csv"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--r7", required=True)
    ap.add_argument("--r2", required=True)
    a = ap.parse_args()
    before = predictor.heldout_log_lines()
    T7, c7 = fm.build_table(a.r7, NN_R7, NG_R7, ND_R7)
    T2, c2 = fm.build_table(a.r2, NN_R2, NG_R2, ND_R2)
    returned = sorted(set().union(*(set(pd.read_csv(p, dtype=str, usecols=["cik"]).cik.str.zfill(10)) for p in RETURNED)))
    k7, k2 = set(T7.key), set(T2.key)
    m = T7[["key", "family", "cik", "y", "t0_date", "resolved_at"]].merge(
        T2[["key", "family", "cik", "y", "t0_date", "resolved_at", "proposition_id"]], on="key", suffixes=("_r7", "_r2"))
    added, removed = T2[~T2.key.isin(k7)], T7[~T7.key.isin(k2)]
    out = {
        "label_runs": {"r7": a.r7, "r2": a.r2, "r7_sha256": predictor.sha256(a.r7), "r2_sha256": predictor.sha256(a.r2)},
        "claims": {"r7": c7["claims"], "r2": c2["claims"], "r7_total": c7["claims_total"], "r2_total": c2["claims_total"]},
        "returned_companies (cik in the d25c / d25d reader files)": returned,
        "claims_in_both (same family key)": int(len(m)),
        "claims_only_in_r2": {"total": int(len(added)), "by_family": fm._vc(added.family),
                              "of_returned_companies": int(added.cik.isin(returned).sum()),
                              "of_other_companies": int((~added.cik.isin(returned)).sum()),
                              "other_companies_by_family": fm._vc(added[~added.cik.isin(returned)].family)},
        "claims_only_in_r7": {"total": int(len(removed)), "by_family": fm._vc(removed.family),
                              "of_returned_companies": int(removed.cik.isin(returned).sum())},
        "in_both_family_differs": int((m.family_r7 != m.family_r2).sum()),
        "in_both_y_differs": {"total": int((m.y_r7 != m.y_r2).sum()), "by_family_r2": fm._vc(m.loc[m.y_r7 != m.y_r2, "family_r2"])},
        "in_both_t0_differs": int((m.t0_date_r7 != m.t0_date_r2).sum()),
        "in_both_outcome_date_differs": int((m.resolved_at_r7 != m.resolved_at_r2).sum()),
        "companies": {"r7": int(T7.cik.nunique()), "r2": int(T2.cik.nunique()),
                      "returned_with_claims_in_r2": int(T2.cik.isin(returned).groupby(T2.cik).any().sum()),
                      "returned_with_claims_in_r7": int(T7.cik.isin(returned).groupby(T7.cik).any().sum())},
        "label_rows_read": {"r7": c7["label_rows_read"], "r2": c2["label_rows_read"]},
        "heldout_access_log": {"lines_before": before, "lines_after": predictor.heldout_log_lines()},
    }
    if out["heldout_access_log"]["lines_after"] != before:
        raise AssertionError("the held-out access log changed")
    Path(__file__).with_name("tables_r7_vs_r2.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps({k: out[k] for k in ("claims", "claims_in_both (same family key)", "claims_only_in_r2", "claims_only_in_r7",
                                          "in_both_y_differs", "companies")}, indent=1, default=str))


if __name__ == "__main__":
    main()
