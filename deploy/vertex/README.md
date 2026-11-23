# deploy/vertex: M3-03 Vertex AI training job and pipeline

Trains the outcome predictor on Vertex AI, on CPU, as a single custom job or as a four-step pipeline. The model is the M3-04 v0
predictor (`src.predict.predictor`, longtimenos: quantile LightGBM with conformal intervals), run by `src.predict.train` with the
label store's processed run (`PROCESSED_RUN`, default `proc_20261104_r1`) and the extraction records (`RECORDS`, a glob over
`ext_doc_v1`, `ext_doc_v1_d25`, `ext_doc_v1_d25b`). Without those two inputs `train.py` still trains the earlier placeholder
(`placeholder_logreg_v0`), kept for its tests; the M3-03 evidence images below come from placeholder runs. Budget and rules: ADR-0026 (CPU only, USD 10 for all
M3-03 jobs and pipeline runs in MS3, 30-minute maximum run time, every push and submission confirmed by the M3-03 owner). Costs:
`docs/experiments/ms3-costs.md`. Evidence: `docs/evidence/ms3/m3-03_*.png` (placeholder runs) and `m3-04_*.png` (the M3-04 predictor's pipeline run).

| | |
|---|---|
| Image | `us-central1-docker.pkg.dev/ac215-508218/claimledger/predict-train:<tag>` from `src/predict/Dockerfile.train`; the tag is the first 12 characters of the last commit that changed `src/predict`, `src/resolve` or `src/process` |
| Machine | custom job `n1-standard-4`; pipeline steps CPU 2 / 8 GB (Vertex chose `e2-highmem-2`); `us-central1`; 30-minute limit: the custom job's `scheduling.timeout: 1800s`, and `timeout 1800` around every pipeline step's command (KFP 2.18 has no per-task timeout) |
| Identity | the project's Compute Engine default service account (already a project editor; the bucket grants objects through project roles). No new account, role or key file; a least-privilege account (M3-03.3) is the project owner's call |
| Input | `/gcs/claimledger/labels/labels_20261106_r1/labels.parquet`, development rows only, through `src.resolve.split.read_split` |
| Output | `/gcs/claimledger/models/<RUN_ID>/` (create-only, D17): `model.json`, `metrics.json`, `run_record.json`, and from the pipeline also `prepare.json`, `evaluation.json`; `wandb/` (offline run) |
| Tracking | W&B offline inside Vertex; `train.sh sync <RUN_ID>` uploads it from the operator's machine (the W&B key never leaves it) |

## Commands (repository root)
```bash
deploy/vertex/train.sh check              # read-only: login, API, repository, label store, models/
deploy/vertex/train.sh build              # local, free
deploy/vertex/train.sh push               # [SIDE EFFECT] Artifact Registry
deploy/vertex/train.sh submit             # [SIDE EFFECT] one custom job; create-only write under models/
deploy/vertex/train.sh pipeline-compile   # offline: out/vertex/pipeline.json
deploy/vertex/train.sh pipeline-submit    # [SIDE EFFECT] one pipeline run; create-only writes under runs/vertex_pipelines/ and models/
LABEL_RUN=<labels_...> SEED=<n> deploy/vertex/train.sh submit | pipeline-submit   # another label store or seed
deploy/vertex/train.sh status <job>       # read-only
deploy/vertex/train.sh sync <RUN_ID>      # download models/<RUN_ID>/ and upload its W&B run
```
`make train-vertex` runs build, push and submit. Prerequisites: `gcloud auth login --update-adc`, Docker running, `wandb login` (W&B
entity `emilyliu-harvard-university`, project `claimledger`, host `forge.coreweave.com`).

## Pipeline
`deploy/vertex/pipeline/pipeline.py` (KFP 2.18, its own uv project) runs `python -m src.predict.steps <step>` in the training image:

1. **prepare: leakage gate.** Development rows through `read_split`; fails if any claim was issued, or any outcome reported, on or after
   2025-01-01 (purge), if a row is not `development`, or if proposition ids repeat. Writes `prepare.json`, with the purged rows counted
   from `read_split(..., "purged")` (597 scored rows in `labels_20261106_r1`). The gate is the last of three checks: `read_split` and
   `build_claims` already drop those rows, so on correct code it passes; `tests/predict/test_steps.py` shows it fails on a row that slips
   past both.
2. **train.** Checks that prepare passed on the same label file (sha256), then `src.predict.train` with `--processed-dir` and
   `--records`: the M3-04 predictor, its run record (`placeholder: false`) and the offline W&B run.
3. **evaluate: quality gate.** On the predictor's pooled development folds: claims scored; median absolute error no worse than B3 (the
   guidance midpoint); 80% interval coverage in [0.75, 0.85]; Brier no worse than B1 (always fulfilled). Brier against B2 is reported,
   not gated. (The placeholder: same claims as the baselines and Brier no worse than B1.) Writes `evaluation.json`.
4. **gate: promotion gate (M5-03, ADR-0047, proposed).** The model the newest pointer under `models/_pointers/predictor/` names is
   rerun from its own specification on the candidate's label file; both models' development predictions are paired by claim. Passes
   only with at least 2,000 paired claims, a paired pinball difference whose 95% interval ends at most +0.05 above zero, pooled
   coverage in [0.75, 0.85], no test year's coverage more than 0.05 below the current model's, and the evaluate gate's checks
   (`src/predict/config/promotion.yaml`). Writes `gate.json`; a failure stops the pipeline before the export.
5. **export.** Copies the run to `models/<RUN_ID>/`: for the predictor the files `src.predict.publish` publishes (`model/`,
   `predictions.parquet`, `metrics.json`, `run.json`, `model_card.md`; not `rolling.parquet`, which holds development outcomes) and
   `run_record.json`, `prepare.json`, `evaluation.json`, the W&B directory. Refuses a non-empty destination and a failed evaluation.
6. **promote.** Writes one pointer object `<UTC time>_<RUN_ID>.json` under `models/_pointers/predictor/`, create-only, naming the run,
   its label file and gate file hashes and the pointer it replaces. The newest pointer names the model in service; a rollback is a
   new pointer naming an earlier run. The first pointer is written by hand with `steps promote --first`. The train step passes
   `--withdrawn` (default `reported_value`, the frozen A0's). Local demonstration on `labels_20261123_r2`:
   `docs/evidence/m5/m503_demo/` (one promotion, one rejection).

`train.sh`'s `PROJECT`, `REGION`, `BUCKET`, `JOB_SA`, `LABEL_RUN`, `SEED`, `PROCESSED_RUN` and `RECORDS` reach both the custom job and the pipeline
(`pipeline.py submit --project --region --bucket --service-account --labels --seed`, which refuses a label path outside
`/gcs/<bucket>/labels/` and a non-integer seed). Every step's command runs under `timeout 1800` and fails with exit 124 after 30
minutes. A failed gate exits 1 and stops the pipeline. Parameters are strings (Vertex formats integer parameters as lossy floats: 20261017 became
`2.0261e+07`). Each step runs in its own container, so nothing may depend on another step's local files (W&B's symlinks are not exported).

## Reproduce a training run (M3-03.8)
Local, from a clean checkout of the run's commit (the label store is downloaded once, about 12 MB):
```bash
git checkout 616523332004
gcloud storage cp -r gs://claimledger/labels/labels_20261106_r1 ingest_outputs/labels_cache/
WANDB_MODE=disabled uv run --project src/predict python -m src.predict.train \
  --labels ingest_outputs/labels_cache/labels_20261106_r1/labels.parquet --out out/repro_1 --seed 20261017
```
Compare `out/repro_1/metrics.json` with `gs://claimledger/models/pipe_20261109_044759_616523332004/metrics.json`.

Recorded reproduction (2026-11-08/09, label store sha256 `d95536c6b68b...`, seed 20261017): the same metrics on a Mac (arm64, local
`uv`), in the image under Docker (x86_64) and on Vertex AI (custom job and pipeline): 3,045 evaluation claims, placeholder Brier
0.156372319, B2 0.158471920, B1 0.195730706, recall on misses 0.003356. AUC differs between machines in the 7th decimal (0.62302789 on
arm64, 0.62302755 on x86_64). **Tolerance: 1e-6 on every metric.**

| Run | Where | Run record |
|---|---|---|
| `train_20261109_033032_277a7dfa3c7d` | custom job `2742084770203697152` | W&B `8tojddpa`, `gs://claimledger/models/train_20261109_033032_277a7dfa3c7d/` |
| `pipe_20261109_044759_616523332004` | pipeline `claimledger-predictor-train-20261108234803` | W&B `62ny4bc6`, `gs://claimledger/models/pipe_20261109_044759_616523332004/` |
| `pipe_20261110_195722_011a05a5f686` (M3-04 predictor) | pipeline `claimledger-predictor-train-20261110145729` | W&B `1nznf3x7`, `gs://claimledger/models/pipe_20261110_195722_011a05a5f686/` |

The `prepare.json` and `run_record.json` of the two 2026-11-09 runs say `purged_rows: 0`: that code counted purged rows after `read_split` had
already dropped them. There were 597 purged scored rows (and 60 not scored); the training set (3,989 claims) is the same either way. The
count is fixed in the code since the review fixes of 2026-11-09; the 2026-11-10 run records 597.

The M3-04 predictor (2026-11-10, image `011a05a5f686`): the Vertex run's predictions and 22 model files are byte-identical to a local
run of the same image under Docker. Against the Mac run (the published `m304_v0_base_20261108_r1`) the trees and metrics are the same
and the quantiles differ by at most 3.05e-5 (floating-point rounding between x86_64 and arm64). Local command: `src/predict/README.md`.

`gs://claimledger/models/pipe_20261109_043041_39e2d94873df/` is an **incomplete export** of a failed pipeline run (export stopped while
copying `wandb/`): do not use it as a model. It is left in place because deleting bucket objects is a person's call.

## C3.3: multi-GPU or distributed training is not applicable (M3-03.9)
The outcome predictor is a small tabular model (ADR-0005; D8 decided by ADR-0028): the development set has 3,989 claims (6,757 scored rows), and a full
run of the placeholder, including the seven yearly refits of the 2018-2024 time folds, takes 0.8 s on one laptop core and 3.1 s in the
Vertex job (`run_record.json` `runtime.seconds`; the job's 31 s include container start). One CPU machine finishes far inside the
30-minute limit, so GPUs, multiple GPUs or distributed workers would add cost and setup with nothing to speed up. The model ADR-0028
decided and M3-04.3's linear quantile baseline are of the same size class. The M3-04 predictor (19 LightGBM
quantile models, one thread each, refit for six rolling folds and the final model) takes 20.4 s on a laptop (arm64) and 192.9 s in the
pipeline's train step on Vertex (`e2-highmem-2`, run `pipe_20261110_195722_011a05a5f686`), also far inside the limit. A later model
that needs more than one CPU machine needs its own approval (ADR-0026) and a revision of this statement.

## Logs
The steps' stdout and stderr are in Cloud Logging under log name `workerpool0-0` (resource type `ml_job`), not under the job-id label:
`gcloud logging read 'logName="projects/ac215-508218/logs/workerpool0-0" AND timestamp>="<start>"' --project ac215-508218 --limit 50`.
