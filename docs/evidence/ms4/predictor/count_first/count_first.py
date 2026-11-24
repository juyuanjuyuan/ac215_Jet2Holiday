"""M4-01 count-first record (protocol section 2): development claims of the chosen label run by quantity, test year and verdict,
withdrawn separately. Only dataset.development_claims (read_split development + purged); no feature, model or metric."""
import glob, json, sys
from pathlib import Path
import pandas as pd
from src.predict import dataset, predictor

labels, out = sys.argv[1], Path(sys.argv[2])
recs = sorted(glob.glob("ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl"))
before = predictor.heldout_log_lines()
res = {}
for mode in ("not_fulfilled", "drop"):
    X, counts, _, rows = dataset.development_claims(labels, recs, mode)
    X = X.copy()
    X["test_year"] = X.year.where(X.year.between(2019, 2024), other=0)
    by_qv = X.groupby(["quantity", "verdict"]).size().unstack(fill_value=0)
    by_yv = X.groupby(["year", "verdict"]).size().unstack(fill_value=0)
    folds = {}
    value = X.target.notna()
    for y, f in dataset.folds(X).items():
        folds[y] = {"test": int(f["test"].sum()), "test_withdrawn": int((f["test"] & X.withdrawn).sum()),
                    "test_by_quantity": X[f["test"]].quantity.value_counts().sort_index().to_dict(),
                    "train_value": int((f["train"] & value).sum()), "calib_value": int((f["calib"] & value).sum()),
                    "base_rate_claims": int((f["train"] | f["calib"]).sum())}
    res[mode] = {"counts": counts, "modelled_claims": int(len(X)),
                 "by_quantity_verdict": {q: r.to_dict() for q, r in by_qv.iterrows()},
                 "by_year_verdict": {int(y): r.to_dict() for y, r in by_yv.iterrows()},
                 "test_claims_2019_2024": int(X.year.between(2019, 2024).sum()),
                 "test_claims_2019_2024_withdrawn": int((X.year.between(2019, 2024) & X.withdrawn).sum()),
                 "folds": folds,
                 "development_rows_level_yoy_by_verdict": rows[rows.quantity.isin(["level", "yoy_pct"])].verdict.value_counts().sort_index().to_dict()}
after = predictor.heldout_log_lines()
assert before == after
res["heldout_access_log_lines"] = {"before": before, "after": after}
res["labels"] = labels
res["labels_sha256"] = predictor.sha256(labels)
res.update(predictor.git_state())
out.mkdir(parents=True, exist_ok=True)
(out / "counts.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
for mode in ("not_fulfilled", "drop"):
    r = res[mode]
    print(f"== {mode}: modelled claims {r['modelled_claims']}; test claims 2019-2024 {r['test_claims_2019_2024']} "
          f"(withdrawn {r['test_claims_2019_2024_withdrawn']})")
    print(" by quantity x verdict:", json.dumps(r["by_quantity_verdict"]))
    print(" by year x verdict:", json.dumps(r["by_year_verdict"]))
    print(" folds:", json.dumps(r["folds"]))
    c = r["counts"]
    print(" counts:", json.dumps({k: c[k] for k in c if k not in ("indeterminate_by_reason",)}, default=str))
    print(" dev rows level/yoy by verdict:", r["development_rows_level_yoy_by_verdict"])
print("heldout log lines", before, after)
