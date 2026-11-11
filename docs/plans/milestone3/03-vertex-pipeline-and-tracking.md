---
title: Outcome training, experiment tracking and Vertex pipeline
plan_id: M3-03
milestone: 3
stage: mlops
status: done
owner: emilyyyliuu
reviewers: [emilyyyliuu]
internal_due: 2026-11-06
depends_on: [M2-01, M2-02, M2-03, M3-01, M3-04]
course_reqs: [C3.1, C3.2, C3.3, C3.5]
proposal_refs: ["team proposal MS3: training and an automated pipeline on Vertex AI, tracked in Weights & Biases", "detailed proposal: every run logs config, seed, data version, metrics"]
created: 2026-10-08
updated: 2026-11-11
---

# M3-03 Outcome training, experiment tracking and Vertex pipeline

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Every outcome training/evaluation run logs a reproducible record; a Vertex custom job trains the outcome predictor and a pipeline runs preparation, training, evaluation and export. Extraction is a versioned inference/data-preparation dependency, not a second training component.

## Requirement trace

- C3.1 tracking, C3.2 at least one logged reproducible serverless training run, C3.3 distributed training if applicable, C3.5 automated pipeline. Prompt-only MS2 baselines do not replace MS3 trained-model evidence.
- The outcome predictor is the training component. Project setup/resources require D4/D10 approvals.

## Current state (as of 2026-11-11)

- Built and run (PR #111, and PR #116 for the M3-04 predictor): W&B tracking (`src/predict/train.py`, contract in `docs/experiments/README.md`), the training image
  `predict-train`, one Vertex AI custom job and two successful Vertex AI pipeline runs, of the placeholder and of the M3-04 predictor (prepare leakage gate -> train -> evaluate quality
  gate -> export to `models/<run_id>/`). Runbook, reproduction record and the C3.3 statement: `deploy/vertex/README.md`; costs:
  `docs/experiments/ms3-costs.md` (about USD 0.31 of the USD 10 cap, estimate pending billing).
- The job and the pipeline train the M3-04 predictor (`src/predict/predictor.py`, PR #113) when given the processed run and the
  extraction records (PR #116; run `pipe_20261110_195722_011a05a5f686`). Without them they train the **placeholder** logistic regression
  (`placeholder_logreg_v0`), labelled as one in every run.
- Training reads only development rows of `labels/labels_20261106_r1/` through `src.resolve.split.read_split` (M3-01.6); no held-out
  access was logged.
- Job identity: the project's Compute Engine default service account (project editor), because the bucket grants objects only through
  project roles. A least-privilege account (M3-03.3) is cut for MS3 (row .3).
- **Done for MS3** (2026-11-11): every task `done` or `cut`. Follow-ups from the PR #111 review (models/ write safety, a quality gate
  against B2, the image URI in the run record) are listed in the Handoff of `docs/worklog/emilyyyliuu/1109.md`.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-03.1 | Decide D4 and configure W&B. Logging contract: config, seed, processed and label-store versions, extraction model/prompt/example/schema hashes, split/calibration hashes, outcome target/unit, code commit, metrics and artifact URI. LLM inference runs also log provider settings/tokens/cost | `docs/experiments/README.md` + ADR | account setup; personal credentials remain outside git | done ([entry](../../worklog/emilyyyliuu/1108.md), PR #111): `run_record.json` + W&B run per training run; contract in `docs/experiments/README.md`; ADR-0026 |
| M3-03.2 | Build/push `predict-train` and pipeline component images; optionally an extraction inference image | image tags + pipeline doc | **[SIDE EFFECT]** Artifact Registry setup/push; D10 | done ([entry](../../worklog/emilyyyliuu/1108.md), PR #111): `src/predict/Dockerfile.train`, image `predict-train:616523332004` (one image serves every pipeline step); no extraction image |
| M3-03.3 | Least-privilege job identity: read processed, extraction and labels; write run/model artifacts, access required secrets. No downloaded service-account keys | IAM doc | **[SIDE EFFECT]** owner-approved IAM change | cut for MS3 ([entry](../../worklog/emilyyyliuu/1111.md)): every M3-03 job ran as the existing Compute default service account (project editor; no new account, role or key file, so no downloaded key). A least-privilege account is an IAM change that needs the project owner, and the bucket grants objects only through project roles, so it also needs bucket-level grants; neither is needed for the MS3 runs, which are done. Revisit with M5-03 (automated retraining) |
| M3-03.4 | Custom job and reproduction command for trained outcome prediction, CPU first; record image/config/seed and exact dataset | `deploy/vertex/custom_job.yaml`, `make train-vertex STAGE=predict` | **[SIDE EFFECT]** Vertex training job; D10 | done ([entry](../../worklog/emilyyyliuu/1108.md), PR #111): `deploy/vertex/train.sh submit` (config generated in the script instead of `custom_job.yaml`), `make train-vertex`; job `2742084770203697152` succeeded |
| M3-03.5 | Pipeline: prepare label-store dataset with split/purge/t0 assertions -> train outcome model -> evaluate numerical loss, uncertainty and available probability metrics against same-set baselines -> export. Fail on leakage violations; compile and run once | pipeline + graph/run id | **[SIDE EFFECT]** capped CPU spend; D10 | done ([entry](../../worklog/emilyyyliuu/1108.md), PR #111; [entry](../../worklog/longtimenos/1110.md), PR #116): `deploy/vertex/pipeline/pipeline.py`; run `claimledger-predictor-train-20261108234803` succeeded with the placeholder, and run `claimledger-predictor-train-20261110145729` with the M3-04 predictor, whose evaluate step gates the median's MAE against B3, the 80% interval's coverage and Brier against B1 |
| M3-03.6 | Optional preparation/evaluation integration: consume validated extraction cache and cached ordinary LLM outcome predictions; uncached provider calls are explicit, capped steps | compile/offline tests | API spend only with D5 approval | cut for MS3 ([entry](../../worklog/emilyyyliuu/1111.md)): optional; the pipeline reads the published label store and extraction records directly and calls no provider, so there is no cache to integrate; the LLM outcome baseline is scored in M4-02 |
| M3-03.7 | Separate CPU/Vertex training cost and extraction/prediction API cost; per-run totals and stop limits | `docs/experiments/ms3-costs.md` | none | done ([entry](../../worklog/emilyyyliuu/1108.md), PR #111): `docs/experiments/ms3-costs.md` (Vertex only; no API spend in M3-03); estimate, billed amount pending |
| M3-03.8 | Reproduce a logged trained-predictor run from README and record metric tolerance; offline cache replay reproduces LLM scoring, not guaranteed fresh provider output | reproducibility record | repeat job spend under D10 | done ([entry](../../worklog/emilyyyliuu/1108.md), PR #111): reproduction record in `deploy/vertex/README.md`: same metrics on Mac, Docker and Vertex; tolerance 1e-6 |
| M3-03.9 | Document C3.3 applicability for the outcome architecture chosen under D8: specify the CPU runtime for the quantile predictor and justify whether distributed training is applicable. Record compute needs and any resource approvals | README applicability statement | none | done ([entry](../../worklog/emilyyyliuu/1108.md), PR #111; [entry](../../worklog/longtimenos/1110.md), PR #116): statement in `deploy/vertex/README.md`: the placeholder 0.8 s local and 3.1 s on Vertex; the M3-04 predictor 20.4 s local and 192.9 s on Vertex (`e2-highmem-2`); one CPU machine, no distributed training |

## Acceptance

- A logged outcome model training job and automated pipeline have actual ids, artifacts and reproduction evidence.
- Negative leakage tests stop preparation; no outcome-heldout rows are loaded.
- All input/model/prompt versions are recorded; secrets never enter git/images/logs.
- C3.3 applicability is justified against the selected outcome architecture and its measured compute needs.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Vertex, registry and billing are enabled | project owner's setup checks |
| 2 | Outcome model trains within CPU budget | M3-04 measured timing (placeholder: 3.1 s on Vertex, 2026-11-09; the M3-04 predictor: 192.9 s on Vertex, 2026-11-10) |
| 3 | Pipeline can read the versioned label store | identity smoke run (checked 2026-11-09: prepare read it on Vertex) |
| 4 | Provider calls can be omitted from offline/CI runs | compile test and cached fixtures |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D4 tracker | W&B; equivalent | **decided 2026-11-08: W&B (ADR-0026)** | one shared run contract (M3-03.1) |
| D10 training budget | CPU machine/time/cap; different compute | **decided 2026-11-08: CPU only, USD 10 for all M3-03 jobs and pipeline runs in MS3, 30-minute job limit (ADR-0026)** | more compute needs a new approval |
| D17 artifacts | approved prefix layout | decided 2026-10-27: separate top-level prefixes (`models/` later), create-only versions and pointers (ADR-0017 C2) | layout recorded in `docs/architecture.md` |

## Risks and fallbacks

- IAM/setup can delay deployment; prove a small CPU job early. A local reproduction alone is not a claimed successful Vertex run.
- W&B unavailable: retain the versioned JSON record; record missing course evidence.
- The M3-04 predictor not wired into the job and the pipeline by the freeze: they run a placeholder model trained on the same development rows,
  labelled as a placeholder in W&B, in the model card and in the README, and the shortfall is recorded. An inference-only LLM baseline is
  not silently called a training job.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-27 | juyuanjuyuan (team decision; agent session) | modify | D17 row: decided, separate top-level prefixes (ADR-0017 C2, accepted 2026-10-27). Tasks unchanged. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | follow | Owner assigned by the team: emilyyyliuu. Tasks, dates and dependencies unchanged; status stays `proposed` until the plan is audited. |
| 2026-11-08 | emilyyyliuu (owner; agent session) | modify | Audited and started (`in-progress`, M3-03.1 `doing`). Current state rewritten: label store `labels_20261106_r1` and `read_split` as the only training input; no M3-04 entry point yet, so a labelled placeholder model behind a fixed command line (risk row rewritten). D4 and D10 still open; the owner proposes W&B and a CPU-only cap of about USD 10. Open question for the project owner: the Vertex job identity of M3-03.3 next to ADR-0017 B1 (no service accounts for the pipeline operator). Assumption 1: the Artifact Registry repository exists (M3-05); Vertex API state to be checked after login. |
| 2026-11-08 | emilyyyliuu (team decision; agent session) | follow | D4 (W&B) and D10's Vertex line item (CPU only, USD 10) decided by the team, ADR-0026; Decisions table and Current state updated. Assumption 1 checked: Vertex AI and Artifact Registry APIs enabled, repository `claimledger` exists, the owner's account has project owner/editor. |
| 2026-11-09 | emilyyyliuu (owner; agent session) | modify | Tasks .1, .2, .4, .5, .7, .8, .9 done (PR #111): custom job and pipeline run on Vertex AI with the placeholder model; Current state rewritten. .3 stays `doing` (existing Compute default service account; least-privilege account for the project owner), .6 optional and not started, so the plan stays `in-progress`. .4 uses a script-generated config instead of `custom_job.yaml`; .5 has no uncertainty metric until M3-04. Assumptions 2 and 3 checked. |
| 2026-11-09 | emilyyyliuu (owner; agent session) | modify | Teammate review of PR #111: .5 and .9 back to `doing` (they ask for the quantile predictor's numerical loss, uncertainty and run time, not the placeholder's); pipeline steps get the 30-minute limit (`timeout` in each step); `prepare.json` and `run_record.json` count the 597 purged scored rows (were 0). |
| 2026-11-10 | longtimenos (M3-04 owner; agent session) | modify | .5 and .9 done with the M3-04 predictor: pipeline run `claimledger-predictor-train-20261110145729` (W&B `1nznf3x7`), its CPU run time in the C3.3 statement; Current state updated (`docs/worklog/longtimenos/1110.md`, PR #116). The plan stays `in-progress` (.3 doing, .6 todo). |
| 2026-11-11 | longtimenos (M3-04 owner; agent session) | follow | D8 decided by the team (ADR-0028): the pipeline trains the decided model (quantile LightGBM, split-conformal intervals per claim kind); M3-03.9's C3.3 statement stands (one CPU machine). Tasks and status unchanged (`docs/worklog/longtimenos/1111.md`). |
| 2026-11-11 | emilyyyliuu (owner; agent session) | modify | .3 and .6 `cut` for MS3 with reasons (rows); every task is `done` or `cut`, so the plan is `done`. MS3 index, roadmap and STATUS synced. |
