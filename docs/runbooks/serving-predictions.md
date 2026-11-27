# Runbook: serving predictions for live claims (M4-11.5, M5-04.6)

The commands that score the open claims of a label run with the frozen models and build the API's serving bundle, as first run on
2026-11-24 (`docs/worklog/longtimenos/1124.md`, "Serving predictions for live claims (continued)"). Run from the repository root. The
held-out split is read by none of these steps; every run records the held-out access log before and after.

| Step | Model | Where | Writes |
|---|---|---|---|
| 1. `serve.py t0` | the frozen A0 (`models/m401_A0_frozen_<date>_r1/`) | any machine, about 1 minute | `predictions.parquet` (development rows equal to the frozen run's, checked row by row; live rows) |
| 2. `serve.py dynamic` | the frozen B2p (`models/m401_B2p_frozen_<date>_r1/`) | a GCP VM (TabPFN on every weekly snapshot of every live revenue claim) | `predictions_dynamic.parquet` |
| 3. `families.py predict` | M4-15's family bundle (`models/m415_bundle_<date>_r1/`) | a Linux x86-64 machine (the bundle's platform; the step-2 VM): about 1 minute for the per-family bundle, 15 minutes for the unified TabPFN 3.5 bundle | `predictions_families.parquet` |
| 4. Publish | | a machine with ADC | `models/serving_<date>_r<N>/`, create-only, read back (layout below) |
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
    --processed-dir $P --threads 8 --out ingest_outputs/predict_local/serve_families_<date>_r1 \
    [--tabpfn35-checkpoint <dir>/tabpfn-v3.5-20260909.safetensors]            # when the bundle's group is tabpfn35 (M4-15.10)
uv run --project src/api --frozen python -m src.api.bundle --labels $L --label-manifest <its manifest.json> --processed $P \
    --records <the record files> --predictions <t0 table> --model-version m3-04-v0:<frozen A0 run> --predictions-sha256 <published> \
    --dynamic <dynamic table> --dynamic-sha256 <published> --families <family table> --families-sha256 <published> --out <bundle dir> \
    [--include-heldout]                                                          # ADR-0025, as deploy/cloudrun/deploy.sh does
```

Notes:
- **The VM for step 2** reads the label run, the processed tables and the B2p bundle from the bucket (read-only storage scope, no user
  credentials) and gets the record files by `gcloud compute scp`; no licensed data is needed for B2p. Delete it after the outputs are
  copied back.
- **Run the TabPFN steps (2 and 3) on Linux x86-64**, where the bundles were built and evaluated. TabPFN on CPU gives different
  probabilities on macOS arm64: on 2026-11-24 the same code and inputs gave family probabilities up to 0.021 apart (median 0.0015)
  between this Mac and the M4-15 VM. On one machine the thread count and the code version since the bundle changed nothing.
- **On macOS, one Python process must not use both LightGBM and torch** (it crashes or hangs).
- **A fresh Debian VM needs `libgomp1`** (`sudo apt-get install -y libgomp1`): LightGBM loads `libgomp.so.1`, which the image lacks. A
  run whose first fit is TabPFN works without it only because torch loads its own copy first.
- **TabPFN 3.5 weights** (the unified bundle `m415_bundle_20261124_r1`, M4-15.10; Prior Labs' evaluation license): copy
  `gs://claimledger/models/tabpfn_weights/tabpfn-v3.5-20260909.safetensors` (sha256 `ece4d67e…`) to the VM and pass it as `--tabpfn35-checkpoint`, keeping the file name (TabPFN reads the version from
  it). Without the file, score with `m415_bundle_20261123_r1` (TabPFN v2, public weights).
- **Publish layout** (`models/serving_<date>_r<N>/`): `predictions.parquet` and `run.json` from step 1, under the names
  `deploy/cloudrun/deploy.sh` reads with `PREDICT_RUN`; `predictions_dynamic.parquet` and `run_dynamic.json` from step 2;
  `predictions_families.parquet` and `run_families.json` from step 3; `manifest.json` with every file's sha256 and size. The script
  used on 2026-11-24 is `docs/evidence/m5/serving_20261124_r1/publish_dir.py` (the steps of `src/predict/publish.py`, which does not
  know this layout): it stops if the prefix holds anything, uploads with `--no-clobber` and downloads every object again.
- **Directional family rows:** M4-15 counts a directional claim open by its directional outcome, which can be open while the claim's row
  is held-out; the bundle skips such rows and counts them (`directional_rows_not_live_skipped`), because the API withholds predictions
  on held-out claims (ADR-0025).
- **Deploy** (a person's decision): `LABEL_RUN=<label run> SERVING_RUN=serving_<date>_r<N> SERVING_MANIFEST_SHA256=<its manifest hash>
  deploy/cloudrun/deploy.sh bundle`, then `make deploy-cloudrun` (`deploy/cloudrun/README.md`). For 2026-11-24: `labels_20261124_r1`,
  `serving_20261124_r1`, `8b9a403da6cd4d7e59e329ce756eeafb681af581a91fffdcde9c158c68b5901b`.
- **Check locally** before any deploy: `BUNDLE_DIR=<bundle dir>` with `uv run --project src/api ...` and `GET /v1/claims/{claim_id}` for
  a live claim shows `family_probability` and `dynamic`.
