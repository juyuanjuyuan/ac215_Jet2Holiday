---
title: Outcome training, experiment tracking and Vertex pipeline
plan_id: M3-03
milestone: 3
stage: mlops
status: proposed
owner: emilyyyliuu
reviewers: []
internal_due: 2026-11-06
depends_on: [M2-01, M2-02, M2-03, M3-01, M3-04]
course_reqs: [C3.1, C3.2, C3.3, C3.5]
proposal_refs: ["team proposal MS3: training and an automated pipeline on Vertex AI, tracked in Weights & Biases", "detailed proposal: every run logs config, seed, data version, metrics"]
created: 2026-10-08
updated: 2026-10-29
---

# M3-03 Outcome training, experiment tracking and Vertex pipeline

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Every outcome training/evaluation run logs a reproducible record; a Vertex custom job trains the outcome predictor and a pipeline runs preparation, training, evaluation and export. Extraction is a versioned inference/data-preparation dependency, not a second training component.

## Requirement trace

- C3.1 tracking, C3.2 at least one logged reproducible serverless training run, C3.3 distributed training if applicable, C3.5 automated pipeline. Prompt-only MS2 baselines do not replace MS3 trained-model evidence.
- The outcome predictor is the training component. Project setup/resources require D4/D10 approvals.

## Current state (as of 2026-10-09)

- No tracker/Vertex job/pipeline is recorded. Containers and data versions are prerequisites; initial labels can come from resolver v0.
- CPU quantile prediction is specified in M3-04, with a predictor training image and optional preprocessing inference image.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-03.1 | Decide D4 and configure W&B. Logging contract: config, seed, processed and label-store versions, extraction model/prompt/example/schema hashes, split/calibration hashes, outcome target/unit, code commit, metrics and artifact URI. LLM inference runs also log provider settings/tokens/cost | `docs/experiments/README.md` + ADR | account setup; personal credentials remain outside git | todo |
| M3-03.2 | Build/push `predict-train` and pipeline component images; optionally an extraction inference image | image tags + pipeline doc | **[SIDE EFFECT]** Artifact Registry setup/push; D10 | todo |
| M3-03.3 | Least-privilege job identity: read processed, extraction and labels; write run/model artifacts, access required secrets. No downloaded service-account keys | IAM doc | **[SIDE EFFECT]** owner-approved IAM change | todo |
| M3-03.4 | Custom job and reproduction command for trained outcome prediction, CPU first; record image/config/seed and exact dataset | `deploy/vertex/custom_job.yaml`, `make train-vertex STAGE=predict` | **[SIDE EFFECT]** Vertex training job; D10 | todo |
| M3-03.5 | Pipeline: prepare label-store dataset with split/purge/t0 assertions -> train outcome model -> evaluate numerical loss, uncertainty and available probability metrics against same-set baselines -> export. Fail on leakage violations; compile and run once | pipeline + graph/run id | **[SIDE EFFECT]** capped CPU spend; D10 | todo |
| M3-03.6 | Optional preparation/evaluation integration: consume validated extraction cache and cached ordinary LLM outcome predictions; uncached provider calls are explicit, capped steps | compile/offline tests | API spend only with D5 approval | todo |
| M3-03.7 | Separate CPU/Vertex training cost and extraction/prediction API cost; per-run totals and stop limits | `docs/experiments/ms3-costs.md` | none | todo |
| M3-03.8 | Reproduce a logged trained-predictor run from README and record metric tolerance; offline cache replay reproduces LLM scoring, not guaranteed fresh provider output | reproducibility record | repeat job spend under D10 | todo |
| M3-03.9 | Document C3.3 applicability for the outcome architecture chosen under D8: specify the CPU runtime for the quantile predictor and justify whether distributed training is applicable. Record compute needs and any resource approvals | README applicability statement | none | todo |

## Acceptance

- A logged outcome model training job and automated pipeline have actual ids, artifacts and reproduction evidence.
- Negative leakage tests stop preparation; no outcome-heldout rows are loaded.
- All input/model/prompt versions are recorded; secrets never enter git/images/logs.
- C3.3 applicability is justified against the selected outcome architecture and its measured compute needs.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Vertex, registry and billing are enabled | project owner's setup checks |
| 2 | Outcome model trains within CPU budget | M3-04 measured timing |
| 3 | Pipeline can read the versioned label store | identity smoke run |
| 4 | Provider calls can be omitted from offline/CI runs | compile test and cached fixtures |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D4 tracker | W&B; equivalent | W&B pending ADR | one shared run contract |
| D10 training budget | CPU machine/time/cap; different compute | CPU predictor first | resource cap follows the selected outcome architecture |
| D17 artifacts | approved prefix layout | decided 2026-10-27: separate top-level prefixes (`models/` later), create-only versions and pointers (ADR-0017 C2) | layout recorded in `docs/architecture.md` |

## Risks and fallbacks

- IAM/setup can delay deployment; prove a small CPU job early. A local reproduction alone is not a claimed successful Vertex run.
- W&B unavailable: retain the versioned JSON record; record missing course evidence.
- No working trained predictor by MS3: record the shortfall; an inference-only LLM baseline is not silently called a training job.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-27 | juyuanjuyuan (team decision; agent session) | modify | D17 row: decided, separate top-level prefixes (ADR-0017 C2, accepted 2026-10-27). Tasks unchanged. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | follow | Owner assigned by the team: emilyyyliuu. Tasks, dates and dependencies unchanged; status stays `proposed` until the plan is audited. |
| | | | |
