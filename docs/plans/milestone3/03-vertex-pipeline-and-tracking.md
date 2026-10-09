---
title: Experiment tracking, Vertex AI training jobs and one automated Vertex AI pipeline
plan_id: M3-03
milestone: 3
stage: mlops
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-06
depends_on: [M2-01, M2-02, M2-03, M3-01, M3-04]
course_reqs: [C3.1, C3.2, C3.5]
proposal_refs: ["team proposal MS3: training and an automated pipeline on Vertex AI, tracked in Weights & Biases", "detailed proposal: every run logs config, seed, data version, metrics"]
created: 2026-10-08
updated: 2026-10-08
---

# M3-03 Vertex pipeline and tracking

> Part of Milestone 3 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
Every training or evaluation run, wherever it executes, logs the same record to W&B; a Vertex AI custom job can be launched from a committed command and reproduced by a second person; and one Vertex AI Pipeline runs data preparation (with leakage assertions), training, evaluation and export end to end. The pipeline is first proven on the cheap CPU predictor, then extended with the LoRA step.

## Requirement trace
- C3.1 tracking; C3.2 serverless training, at least one run logged and reproducible; C3.5 at least one automated pipeline covering preprocessing, training and/or evaluation (Vertex AI Pipelines or equivalent).
- AGENTS.md section 5 ("every run logs config, seed, data version, code commit and metrics"); section 6 item 4 (tracker choice is an ask-first, D4); `skills/4-service-and-deploy.md` 4.3 (a CI/pipeline job needs a least-privilege identity; ask before creating it).

## Current state (as of 2026-10-08)
- No tracker, no Vertex usage, no Artifact Registry repository, no service account for jobs are recorded in the repo. The proposals disagree: the team version names Vertex AI + W&B; the detailed version names no tracker and says to "reuse an existing scheduler and logging conventions" from a 480-configuration grid a team member ran before (not in this repo).
- Containers (M2-01) and data versions (M2-02) are the prerequisites; `data_versions.yaml` is the source of the data-version fields in every run.

## Tasks

Order matters: M3-03.9 (the GPU quota request) is filed first, on 2026-10-21, because of its lead time; M3-03.1-.4 are the setup M3-02 needs and finish by Fri 2026-10-30; M3-03.5 integrates the label store (M3-01) and the predictor code (M3-04) and finishes by Fri 2026-11-06.

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-03.1 | Decide D4 (default W&B) with an ADR; create the W&B team/project; API key handling: local environment variable and Secret Manager in cloud, never in git or images; write the run-logging contract: run name `<stage>-<purpose>-<yyyymmdd>-<seed>`, config, seed(s), processed run id, annotation export id, code commit, dirty flag, metrics, artifact URI | `docs/experiments/README.md`, ADR | creating a W&B project / account use (credentials stay personal) | todo |
| M3-03.2 | Artifact Registry repository and image build/push for `extract-train`, `predict-train` and pipeline component images (build from the repo root; tags = git commit) | images in the registry; tag table in `docs/pipeline.md` | **[SIDE EFFECT]** creates a registry, pushes images; approval D10 | todo |
| M3-03.3 | Service account for jobs and pipelines with least privilege (read `processed/`, `annotations/`, the labels prefix; write `runs/`, models prefix, W&B secret access), no keys downloaded. Ask before creating | IAM doc in `docs/setup.md` | **[SIDE EFFECT]** IAM change; approval = bucket / project owner | todo |
| M3-03.4 | Custom job spec and one command for a tracked training run: `deploy/vertex/custom_job.yaml` plus `make train-vertex STAGE=predict`; README gets the exact reproduction recipe (image tag, job command, config file, seed, data versions) | files + README section | **[SIDE EFFECT]** a job, CPU first | todo |
| M3-03.5 | Vertex AI Pipeline (KFP v2) on the **predictor**: `prepare_data` (build the dataset from the label store; run the split, purge and point-in-time assertions from M3-01.6; fail the pipeline on any violation) -> `train` -> `evaluate` (metrics against the baselines, written to W&B and JSON) -> `export` (artifact to the models prefix + W&B artifact). Compile to `pipeline.json`; run once; save the graph screenshot | `src/pipelines/` (or `deploy/vertex/pipeline.py`), run id | **[SIDE EFFECT]** pipeline run; small CPU spend | todo |
| M3-03.6 | Add the LoRA training step as an optional component (GPU) to the same pipeline; parameters select base model, rank, seed, data version. Automation by schedule or event is M5-03, not here | component + test of the compile step | GPU spend only when run | todo |
| M3-03.7 | Cost log: per job and pipeline run, machine type, duration, estimated cost, running total against the approved cap (D10) | `docs/experiments/ms3-costs.md` | none | todo |
| M3-03.8 | Reproducibility check: re-run the logged configuration (pipeline or job) once from the README alone and compare metrics to the stated tolerance; failures are folded back into the README. A second person doing it is optional (the course asks for "at least one reproducible logged run") | record in the Audit log | repeat job spend | todo |
| M3-03.9 | GPU quota request for the LoRA runs: Vertex AI custom training, one GPU type, one region (the bucket's region, to avoid egress), the count M3-02 needs (e.g. 1 x A100 or 1-2 x L4; confirm what the project allows). Record request id and date here. Ask the TF what other teams do | quota request (no cost by itself) | none; needs the billing owner | todo |

## Acceptance
- A W&B run page (link and screenshot) shows config, seed, data versions, commit, metrics and artifact for the predictor run and, if done, a LoRA run.
- Vertex AI shows a succeeded custom job (id recorded) and a succeeded pipeline run (id recorded, graph screenshot) whose first step fails on a deliberately leaky input in a negative test run.
- The logged configuration was re-run once from the README alone and the metric is within the stated tolerance (a second person is optional).
- No secret appears in git, images or logs: `git grep -nE "WANDB_API_KEY=|private_key"` is empty (record the result).

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | The project has Vertex AI and Artifact Registry enabled and billing attached | `gcloud services list --enabled` (project owner) |
| 2 | A student W&B account or team is available | team |
| 3 | KFP v2 components can read the label store with the service account | smoke pipeline run |
| 4 | The predictor trains in minutes on CPU | M3-04 timing; this makes the first pipeline cheap |
| 5 | Vertex AI Pipelines are acceptable as the course's "ML pipeline" even though the first one trains a small model | the page lists "data preprocessing, model training, and/or evaluation"; confirm with the TF |
| 6 | A100/L4 quota is not already available, and students can still get it quickly | GCP console > IAM > Quotas, filter "custom model training"; unknown how fast: that is why M3-03.9 is first |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| D4 tracker | W&B; MLflow; Vertex Experiments only | W&B | the course names W&B; the detailed proposal is silent; an ADR records it as the choice |
| Pipeline-first model | predictor (CPU) first; LoRA first | predictor first | finds IAM / registry / KFP problems at CPU prices |
| Where run metadata also lives | W&B only; W&B plus a JSON in the `runs/` prefix | both | `runs/` already holds reports (`skills/2-data-stage.md` 2.2) and survives a tracker change |
| GPU type, region, count | A100 x1; L4 x1-2; both | decide with the billing owner and from D8 (7-8B LoRA: L4 24 GB needs QLoRA, A100 does bf16) | the region should be the bucket's; check `gcloud storage buckets describe gs://claimledger --format='value(location)'` |
| Pipeline code location | `src/pipelines/`; `deploy/vertex/` | `deploy/vertex/` for specs, `src/pipelines/` for component code | decided with D15 |

## Risks and fallbacks
- IAM and quota friction eats days: start 10-21 with a hello-world custom job on CPU.
- W&B outage or account problems: the JSON record under `runs/` is the fallback source of truth.
- If Vertex Pipelines cannot be run in time, the course accepts "an equivalent"; the fallback is a documented compose-based pipeline plus a Vertex custom job, with the gap written in README. This is a fallback, not the plan.
- Costs: Vertex jobs bill per second; set the cap and the stop rule before the first job.
- GPU quota can take days or be refused. Fallbacks for M3-02: a smaller GPU, a rented GPU outside GCP (an ask-first item; the Vertex requirement then needs a documented equivalent per the course page), or a smaller model.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
