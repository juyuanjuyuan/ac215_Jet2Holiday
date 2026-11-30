#!/bin/bash
# runs inside refresh:7685f420ef7b at /app: serve_t0 exactly as refresh.sh, then the largest gap per development column
cd /app; B=gs://claimledger; export CLOUDSDK_CORE_PROJECT=ac215-508218 GOOGLE_CLOUD_PROJECT=ac215-508218
PROC=proc_20261125_r1; LAB=labels_20261125_r1; A0=m401_A0_frozen_20261123_r1
P=ingest_outputs/processed_local/$PROC; mkdir -p $P ingest_outputs/labels/$LAB ingest_outputs/predict_m401/$A0
gcloud storage cp "$B/processed/$PROC/*" $P/ > /dev/null
gcloud storage cp $B/labels/$LAB/labels.parquet ingest_outputs/labels/$LAB/ > /dev/null
for r in ext_doc_v1 ext_doc_v1_d25 ext_doc_v1_d25b ext_doc_v1_d25c ext_doc_v1_d25d ext_doc_v1_inc20261123; do
  mkdir -p ingest_outputs/extractions_gcs/$r
  gcloud storage cp --no-clobber "$B/extractions/$r/shard_*/shard_*.records.jsonl" ingest_outputs/extractions_gcs/$r/ > /dev/null
done
gcloud storage cp -r "$B/models/$A0/*" ingest_outputs/predict_m401/$A0/ > /dev/null
uv run --project src/predict --group research --frozen python -m src.predict.serve t0 --labels ingest_outputs/labels/$LAB/labels.parquet \
  --processed-dir $P --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' --model-run ingest_outputs/predict_m401/$A0 \
  --out /tmp/t0 > /tmp/t0.log 2>&1; echo "MEASURE serve_t0 exit $?"; tail -2 /tmp/t0.log | sed 's/^/MEASURE log: /'
uv run --project src/predict --frozen python - <<'PY'
import json, numpy as np, pandas as pd
from src.predict import predictor
a = pd.read_parquet("/tmp/t0/predictions.parquet"); f = pd.read_parquet("ingest_outputs/predict_m401/m401_A0_frozen_20261123_r1/predictions.parquet")
a, f = a[a.split == "development"].set_index("claim_id"), f[f.split == "development"].set_index("claim_id")
c = a.index.intersection(f.index); out = {"rows": len(c), "only_new": len(a.index.difference(f.index)), "only_frozen": len(f.index.difference(a.index)), "columns": {}}
for col in [x for x in predictor.PRED_COLUMNS if x not in ("label_run_id", "claim_id")]:
    x, y = a.loc[c, col], f.loc[c, col]
    if x.equals(y): continue
    if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
        xa, ya = x.to_numpy(float), y.to_numpy(float); d = np.abs(xa - ya); ok = ~(np.isnan(xa) & np.isnan(ya))
        rel = d / np.maximum(np.abs(ya), 1e-12)
        out["columns"][col] = {"rows_differ": int(((d > 0) & ok).sum()), "nan_mismatch": int((np.isnan(xa) != np.isnan(ya)).sum()),
                               "max_abs": float(np.nanmax(d[ok])), "max_rel": float(np.nanmax(rel[ok]))}
    else:
        out["columns"][col] = {"rows_differ": int((x != y).sum()), "non_numeric": True}
print("MEASURE " + json.dumps(out))
PY
echo "MEASURE done"
