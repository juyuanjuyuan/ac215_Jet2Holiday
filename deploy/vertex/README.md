# deploy/vertex: the M3-03 Vertex AI training job

Trains the outcome predictor (`src.predict.train`, currently the **placeholder** logistic regression until M3-04 has a training entry
point) as a Vertex AI custom job on one CPU machine. Budget and rules: ADR-0026 (CPU only, USD 10 for all M3-03 jobs and pipeline runs in
MS3, 30-minute maximum run time, every push and submission confirmed by the M3-03 owner). Costs are recorded in `docs/experiments/ms3-costs.md`.

| | |
|---|---|
| Image | `us-central1-docker.pkg.dev/ac215-508218/claimledger/predict-train:<12-char commit>` from `src/predict/Dockerfile.train` |
| Machine | `n1-standard-4`, `us-central1`, timeout 1800 s |
| Identity | the project's Compute Engine default service account (already a project editor; the bucket grants objects through project roles) |
| Input | `/gcs/claimledger/labels/labels_20261106_r1/labels.parquet` (development rows only, through `read_split`) |
| Output | `/gcs/claimledger/models/<RUN_ID>/`: `model.json`, `metrics.json`, `run_record.json`, `wandb/` (create-only, D17) |
| Tracking | W&B offline inside the job; `train.sh sync <RUN_ID>` uploads it from the operator's machine (the key never leaves it) |

```bash
deploy/vertex/train.sh check          # read-only
deploy/vertex/train.sh build          # local, free
deploy/vertex/train.sh push           # [SIDE EFFECT] Artifact Registry
deploy/vertex/train.sh submit         # [SIDE EFFECT] Vertex spend + create-only write under models/
deploy/vertex/train.sh status <job>
deploy/vertex/train.sh sync <RUN_ID>  # W&B upload
```
`make train-vertex` runs build, push and submit in one go. Prerequisites: `gcloud auth login --update-adc`, Docker running, `wandb login`
(W&B entity `emilyliu-harvard-university`, project `claimledger`, host `forge.coreweave.com`).

**Logs of a pipeline step.** The steps' stdout and stderr are in Cloud Logging under log name `workerpool0-0` (resource type `ml_job`),
not under the job-id label the custom job uses:
`gcloud logging read 'logName="projects/ac215-508218/logs/workerpool0-0" AND timestamp>="<start>"' --project ac215-508218 --limit 50`.
