# MS3 evidence (M3-06.3)

Index of the Milestone 3 evidence, by course requirement (the requirement table is in
[`docs/plans/milestone3/README.md`](../../plans/milestone3/README.md)). Each file below is in this folder; "added" is the commit that
added it, with its date and author. Written 2026-11-11 by paranxia919 (`docs/worklog/paranxia919/1111.md`).

Live service: https://claimledger-api-y4o5dixf6a-uc.a.run.app/docs. **Not investment advice. A missed claim is not an accusation of bad faith.**

## By requirement

| Req. | What is asked | Evidence | Added |
|---|---|---|---|
| C3.1 | Experiment tracking (W&B) | `m3-04_wandb_run_vertex.png`: W&B run `pipe_20261110_195722_011a05a5f686` (the M3-04 predictor's pipeline run; W&B id `1nznf3x7`), status Finished, metrics width, share fulfilled, pinball, n, coverage, companies. `m3-03_wandb_run_vertex.png`: the placeholder model's run. Run records and W&B ids: [`deploy/vertex/README.md`](../../../deploy/vertex/README.md) | `8de9cb6` 2026-11-10 longtimenos; `3da4a22` 2026-11-08 emilyyyliuu |
| C3.2 | Serverless training on Vertex AI, one run logged and reproducible | `m3-03_vertex_custom_job.png`: custom job `claimledger-train_20261109_033032_277a7dfa3c7d`, id `2742084770203697152`, us-central1, Finished, 31 s. Reproduction command and the recorded reproduction (same metrics on a Mac, under Docker and on Vertex, tolerance 1e-6): [`deploy/vertex/README.md`](../../../deploy/vertex/README.md), "Reproduce a training run" | `3da4a22` 2026-11-08 emilyyyliuu |
| C3.3 | Multi-GPU or distributed training, if applicable | Not applicable, stated with timings: [`deploy/vertex/README.md`](../../../deploy/vertex/README.md), "C3.3" (the M3-04 predictor trains in 192.9 s on one CPU machine) | — |
| C3.4 | API on Cloud Run, reachable, configuration and redeploy documented | `cloudrun_revisions.png`; `redeploy_rollback.txt` (owner: redeploy, rollback, forward); `second_run_paranxia919.txt` (a second person runs the runbook); `cloudrun_m305_closed.txt` (the deploy now serving, commit `86fd60e79b97`); runbook [`deploy/cloudrun/README.md`](../../../deploy/cloudrun/README.md) | `3d35343` 2026-11-03, `9c3d491` 2026-11-03, `408458b` 2026-11-09 juyuanjuyuan; `9d5c648` 2026-11-04 paranxia919 |
| C3.5 | Automated ML pipeline on Vertex AI Pipelines | `m3-04_vertex_pipeline_graph.png`: prepare (leakage gate) -> train (M3-04 predictor) -> evaluate (quality gate) -> export, all steps succeeded (run `claimledger-predictor-train-20261110145729`). `m3-03_vertex_pipeline_graph.png`: the first pipeline run. Definition: `deploy/vertex/pipeline/pipeline.py` | `8de9cb6` 2026-11-10 longtimenos; `f98243e` 2026-11-09 emilyyyliuu |
| C3.6 | Logging and what is monitored | `cloud_logging_console.png`, `cloud_logging_warning_422.png` (Logs Explorer, the application's request lines and a 422 WARNING with its request id), `cloud_logging_smoke.txt` (the same lines read with `gcloud logging read`); what is monitored and where: [`deploy/cloudrun/README.md`](../../../deploy/cloudrun/README.md), "Monitoring" | `3d35343`, `87168e4` 2026-11-03 juyuanjuyuan |
| C3.7 | Functional API with documented endpoints, examples and tests | Contract [`docs/api/openapi.yaml`](../../api/openapi.yaml) (1.1.0) and `cloudrun_docs.png` (`/docs`); `smoke_cloudrun.txt` and `cloudrun_curl_20261111.txt` (every endpoint answered); `cloudrun_predictions_m304_v0.txt` (the M3-04 predictions served); **tests:** `tests_20261111.txt`: every stage's offline suite on 2026-11-11, api 219 passed with 97% coverage of `src/api`; 2 predict tests failed on this machine because LightGBM could not load `libomp` (environment, not code; see the file); 15 data-level tests skipped (need local data) | `87168e4` 2026-11-03, `50b8b2e` 2026-11-08 juyuanjuyuan; 2026-11-11 paranxia919 |
| C3.8 | README: reproduce training, deploy, run the pipeline, use the API, changes since MS2 | Root [`README.md`](../../../README.md) (M3-06.2) | 2026-11-11 paranxia919 |
| C3.9 | Screenshot of a W&B-tracked run; screenshot of the deployed service answering a request | `m3-04_wandb_run_vertex.png`; `cloudrun_curl.png` (`POST /v1/predict`). **The curl screenshot is from 2026-11-02, when the service served the 5-company sample** (`model_version` `baseline`); a screenshot of the current service is still to be taken. `cloudrun_curl_20261111.txt` is the text record of the current service (model `m3-04-v0:m304_v0_base_20261108_r1`, 11 smoke requests, 0 failed) | `b779c0b` 2026-11-06 juyuanjuyuan; 2026-11-11 paranxia919 |

## Supporting files

| File or folder | What it shows | Added |
|---|---|---|
| `smoke_local_amd64.txt` | the Cloud Run image (`linux/amd64`) smoke-tested locally before the first deploy | `702b641` 2026-11-03 juyuanjuyuan |
| `runbook_fixes_check.txt` | the runbook fixes after the second-person run, checked | `ff04e43` 2026-11-04 juyuanjuyuan |
| `cloudrun_label_store.txt`, `cloudrun_heldout_served.txt` | the API serving the label store, and the held-out claims with their predictions withheld (ADR-0025) | `eeb0bdf`, `cd7f6b5` 2026-11-08 juyuanjuyuan |
| `frontend_cloudrun.txt`, `frontend_cloudrun_smoke.txt` | the MS2 web page run locally against the Cloud Run API | `b779c0b` 2026-11-06 juyuanjuyuan |
| `labels_20261106_r1/` | the label store build log, manifest, counts and coverage tables (M3-01.8, M3-01.11) | `763478a` 2026-11-06 ewu18 |
| `lineage/`, `tiers/`, `d6_counts/` | claim lineage (M3-01.2), the tier ladder (M3-01.3), the D6 count study (M3-01.10) | `19ef1aa`, `05bcf45`, `4c60ac6` 2026-11-10 ewu18 |
| `predictor_v0/` | the M3-04 v0 runs (`base`, `base+macro`) and the variants (M3-04.3, .5): metrics and reliability tables | `54677fe` 2026-11-08 longtimenos |

Results write-ups: [`docs/experiments/ms3-predictor.md`](../../experiments/ms3-predictor.md),
[`ms3-label-coverage.md`](../../experiments/ms3-label-coverage.md), [`ms3-tier-ladder.md`](../../experiments/ms3-tier-ladder.md),
[`ms3-resolver-counts.md`](../../experiments/ms3-resolver-counts.md). Costs: [`docs/experiments/ms3-costs.md`](../../experiments/ms3-costs.md).

## Gaps (as of 2026-11-11)

- C3.9: a screenshot of the current service answering a request (the existing one shows the sample-era revision).
- No accuracy figure for extraction or verdicts: the extraction review is not yet documented (ADR-0016); the verdict audit (M3-01.9) is not done.
- The cold run of the README recipes by someone who did not write them (M3-06.5) has not happened.
- Vertex costs in `ms3-costs.md` are estimates, not billed amounts.
- Tests: the 2 predict tests that failed here for want of `libomp` have not been re-run on a machine that has it.
