---
title: ML workflow - automated retraining and a promotion gate so only qualifying models deploy
plan_id: M5-03
milestone: 5
stage: mlops
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-12-04
depends_on: [M3-03, M5-02, M5-04]
course_reqs: [C5.3]
proposal_refs: ["team proposal MS5: scheduled retraining that ships a new model only if it beats the current one", "skills/4-service-and-deploy.md 4.3: never on the held-out test"]
created: 2026-10-08
updated: 2026-10-08
---

# M5-03 ML workflow: retraining and promotion gates

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
The Vertex pipeline from MS3 (prepare, train, evaluate) gains a gate and a promotion step. It is triggered by a code change or by new data, evaluates the candidate against the current model on development folds only with thresholds that were written down beforehand, and publishes a new model pointer only when the candidate qualifies. One promotion and one rejection are demonstrated and recorded.

## Requirement trace
- C5.3: integrate preprocessing, training and evaluation into the pipeline; trigger automated retraining and deployment from new data or code updates; validate models against performance thresholds so only qualifying models deploy; define the thresholds and document the metrics and values.
- `skills/4-service-and-deploy.md` 4.3: a scheduled retrain ships a new model only if it beats the current one on the **development protocol, never on the held-out test**. AGENTS.md section 5: held-out not used for model or hyperparameter selection.

## Current state (as of 2026-10-08)
- No pipeline exists yet (M3-03 builds it on the predictor). No thresholds, no model registry beyond W&B artifacts and the models prefix (D17), no automatic trigger.
- New data arrives only through the ingest -> process -> resolve chain (M5-04), which creates new data versions (`processed` run id, label-store version).
- LoRA retraining costs GPU money; the predictor retrains in minutes on CPU. The automatic path should default to the predictor.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-03.1 | Define thresholds from the development results (M3-04.6, M4-01.4) **before** the first automated run, in an ADR: for the predictor, Brier skill against the base rate (the candidate must not be worse than the current model, and its interval must not cross below the base rate), ECE not worse than the current plus a stated margin, conformal coverage within a stated tolerance of 1 - alpha for every family with enough calibration rows, interval width not larger than the current by more than a stated percentage, minimum rows; for the extractor, schema validity >= 0.99 and macro field accuracy not below the current model's lower interval bound on the extraction test set. Values are numbers in the ADR, with the reasoning | `docs/decisions/ADR-NNNN-promotion-thresholds.md` | none | todo |
| M5-03.2 | Extend the pipeline: `check_new_data` (compare the data versions in `data_versions.yaml` and the bucket with the version of the current model) -> `prepare` (leakage assertions) -> `train` -> `evaluate` (candidate and current on the **same** development split) -> `gate` (apply the ADR thresholds; output decision and reasons as JSON) -> `register` (write the model to `models/<run_id>/` create-only; publish a new pointer file `models/pointers/<UTC stamp>.json`, append-only, latest name wins) -> `notify` (W&B alert / log) | pipeline code + tests | **[SIDE EFFECT]** writes to the models prefix; pipeline runs | todo |
| M5-03.3 | Trigger on code updates: a workflow with path filters on `src/predict/**`, `src/extract/train/**`, `deploy/vertex/**` runs the pipeline in evaluate-only mode on pull requests (CPU, cheap) and in full predictor-retrain mode on merge to `main`; LoRA retraining stays a manual `workflow_dispatch` (cost) | workflow | **[SIDE EFFECT]** pipeline runs from CI via Workload Identity | todo |
| M5-03.4 | Demonstrate the gate: run the pipeline with a good candidate (promoted, pointer written) and with a deliberately degraded candidate (for example trained on shuffled labels or on a truncated period) that the gate rejects with the reasons; save both decisions, the metrics next to thresholds, the W&B runs and the pipeline graphs | `docs/evidence/ms5/ml-workflow/` | pipeline runs | todo |
| M5-03.5 | Trigger on new data: a weekly scheduled workflow (or Cloud Scheduler) that starts `check_new_data`; if a new label-store version exists it runs the pipeline; the same entry point can be run manually with `workflow_dispatch` | scheduled workflow | scheduled runs; set a spend cap | todo |
| M5-03.6 | Deployment of a promoted model: the API reads the latest pointer at start; a rollout restart (`kubectl rollout restart deploy/api`) picks it up; the post-deploy smoke test checks `/v1/version` returns the new model version; rollback = append a pointer to the previous model and restart | `deploy/k8s` + runbook | **[SIDE EFFECT]** restarts the production deployment | todo |
| M5-03.7 | Records and tests: every decision (promote, reject, with metrics and thresholds) is written to W&B and as JSON under `runs/`; unit tests for the gate (table-driven, including the exact boundary and missing-metric cases); idempotency (the same trigger twice does not promote twice) | tests + records | writes to `runs/` | todo |
| M5-03.8 | Guardrails: an assertion that the evaluation step never loads the held-out split; a cap on automatic spend (at most one GPU job per week, none without a manual dispatch); a kill switch (a repository variable that disables the schedule) | code + docs | none | todo |

## Acceptance
- ADR with the numeric thresholds exists before the first automated run (compare commit dates).
- Evidence shows one promoted candidate with its pointer file and one rejected candidate with the failing reasons; the API served the promoted version after a rollout restart.
- Unit tests for the gate pass; the held-out assertion test passes; skipped counts quoted.
- A change under `src/predict/` on a pull request triggered the evaluate-only pipeline run (link).

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | The predictor retrains in minutes on CPU | M3-04 timing |
| 2 | Enough development rows exist for the thresholds to mean something (coverage by family needs about 30 rows) | label-store counts |
| 3 | A new data version changes the model enough to matter; if not, "no change, not promoted" is the right outcome | first run on the new data |
| 4 | The GitHub-to-Vertex path through WIF is allowed | M5-02.4 identity |
| 5 | The API can start without a pointer (falls back to the baked-in model and says so in `/v1/version`) | test |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Trigger mechanism | GitHub Actions schedule + dispatch; Cloud Scheduler + Pub/Sub + job | GitHub Actions | CI and WIF already exist |
| Pointer mutability | one mutable file; append-only pointer files | append-only | matches the create-only philosophy of the bucket and keeps the history |
| Gate strictness | candidate must beat the current; must not be worse than the current within a margin | not worse within the margin and beats the base rate | "beat the current" on small n would reject almost everything |
| Automatic LoRA retrain | allowed; manual only | manual only | GPU spend control |

## Risks and fallbacks
- Thresholds set after seeing the candidate would make the gate meaningless: the ADR commit precedes the runs.
- With few rows, metrics are noisy and the gate flips: use the interval-aware rule above and log the margin used.
- A promoted model that worsens the live behaviour: rollback by pointer plus restart is rehearsed in M5-03.6.
- If the pipeline cannot run in time, the course minimum is the documented workflow with a promotion and a rejection run manually dispatched; say so.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
