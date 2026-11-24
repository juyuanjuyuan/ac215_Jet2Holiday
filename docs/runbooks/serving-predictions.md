# Runbook: serving predictions for live claims (M4-11.5, M5-04.6)

The commands that score the open claims of a label run with the frozen models and build the API's serving bundle, as first run on
2026-11-24 (`docs/worklog/longtimenos/1124.md`, "Serving predictions for live claims (continued)"). Run from the repository root. The
held-out split is read by none of these steps; every run records the held-out access log before and after.

| Step | Model | Where | Writes |
|---|---|---|---|
| 1. `serve.py t0` | the frozen A0 (`models/m401_A0_frozen_<date>_r1/`) | any machine, about 1 minute | `predictions.parquet` (development rows equal to the frozen run's, checked row by row; live rows) |
| 2. `serve.py dynamic` | the frozen B2p (`models/m401_B2p_frozen_<date>_r1/`) | a GCP VM (TabPFN on every weekly snapshot of every live revenue claim) | `predictions_dynamic.parquet` |
| 3. `families.py predict` | M4-15's family bundle | any machine, about 1 minute | `predictions_families.parquet` |
| 4. Publish | | a machine with ADC | `models/serving_<date>_r<N>/`, create-only, read back |
| 5. `src/api/bundle.py` | | any machine | the API bundle (deploying it to Cloud Run is a person's decision) |

```bash
L=ingest_outputs/labels/<label run>/labels.parquet; P=ingest_outputs/processed_local/<processed run>
R='ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl'          # every extraction run of the label run
uv run --project src/predict --group research --frozen python -m src.predict.serve t0 --labels $L --processed-dir $P --records "$R" \
    --model-run ingest_outputs/predict_m401/<frozen A0 run> --out ingest_outputs/predict_local/serve_t0_<date>_r1
uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic --labels $L --processed-dir $P --records "$R" \
    --bundle ingest_outputs/predict_local/<frozen B2p bundle> --as-of <the processed run's last acceptance date> --threads 30 \
    --out ingest_outputs/predict_local/serve_dynamic_<date>_r1                    # on the VM
uv run --project src/predict --group research --frozen python -m src.predict.families predict --bundle <family bundle> --labels $L \
    --processed-dir $P --threads 8 --out ingest_outputs/predict_local/serve_families_<date>_r1
uv run --project src/api --frozen python -m src.api.bundle --labels $L --label-manifest <its manifest.json> --processed $P \
    --records <the record files> --predictions <t0 table> --model-version m3-04-v0:<frozen A0 run> --predictions-sha256 <published> \
    --dynamic <dynamic table> --dynamic-sha256 <published> --families <family table> --families-sha256 <published> --out <bundle dir> \
    [--include-heldout]                                                          # ADR-0025, as deploy/cloudrun/deploy.sh does
```

Notes:
- **The VM for step 2** reads the label run, the processed tables and the B2p bundle from the bucket (read-only storage scope, no user
  credentials) and gets the record files by `gcloud compute scp`; no licensed data is needed for B2p. Delete it after the outputs are
  copied back.
- **On macOS, one Python process must not use both LightGBM and torch** (it crashes or hangs). `serve.py dynamic` uses TabPFN only;
  `families.py predict` ran locally without trouble on 2026-11-24.
- **Directional family rows:** M4-15 counts a directional claim open by its directional outcome, which can be open while the claim's row
  is held-out; the bundle skips such rows and counts them (`directional_rows_not_live_skipped`), because the API withholds predictions
  on held-out claims (ADR-0025).
- **Check locally** before any deploy: `BUNDLE_DIR=<bundle dir>` with `uv run --project src/api ...` and `GET /v1/claims/{claim_id}` for
  a live claim shows `family_probability` and `dynamic`.
