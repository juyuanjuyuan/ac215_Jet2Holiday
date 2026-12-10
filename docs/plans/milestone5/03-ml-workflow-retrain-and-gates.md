---
title: ML workflow - automated retraining and a promotion gate so only qualifying models deploy
plan_id: M5-03
milestone: 5
stage: mlops
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-12-09
depends_on: [M3-03, M5-02, M5-04]
course_reqs: [C5.3]
proposal_refs: ["team proposal MS5: scheduled retraining that ships a new model only if it beats the current one", "skills/4-service-and-deploy.md 4.3: never on the held-out test"]
created: 2026-10-08
updated: 2026-12-10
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
- Only the outcome predictor is retrained (ADR-0005). Extraction model/prompt changes undergo preprocessing validation and create a new extraction/label-store version before predictor retraining.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-03.1 | Define promotion thresholds from development results M3-04.6/M4-01.4 before automation: numerical loss not worse than current within a declared margin, coverage within tolerance, acceptable interval width, minimum n, and Brier/ECE if probabilities are served. Extraction schema/field quality is checked before producing a new training data version | threshold ADR | none | done: thresholds in ADR-0047 (accepted 2026-11-23) and `src/predict/config/promotion.yaml`. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213 |
| M5-03.2 | check_new_data -> prepare (version/split/purge/t0 checks) -> train outcome predictor -> evaluate current/candidate on same development split -> gate -> register create-only model + append-only pointer -> log notification. Include numerical target/unit and extraction configuration in all artifacts | pipeline + tests | **[SIDE EFFECT]** jobs/model publication; D10/D17 | done: `prepare -> train -> evaluate -> gate -> export -> promote` (`deploy/vertex/pipeline/pipeline.py`, `src/predict/steps.py`): the model is exported create-only to `models/<run id>/`, and each promotion adds one pointer object under `models/_pointers/predictor/`; the new-data check is `ci.py should-retrain`. Two runs on `main` passed the gate on 2026-11-23. Notification: the gate's decision record (`runs/ml_workflow/<run id>/gate.json`, create-only, on promotion and rejection) and, on pull requests, the job summary; no e-mail. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213; [Entry](../../worklog/longtimenos/1209.md) "M5-03 (continued)"; PR #283 |
| M5-03.3 | CI filters on src/predict/** and pipeline code: evaluate-only on PRs, trained outcome update on approved main merges. src/extract/** prompt/parser changes run offline preprocessing checks and the independent development audit, changed production extraction requires versioned data regeneration | workflow | **[SIDE EFFECT]** approved pipeline/API calls | done: `.github/workflows/ml-workflow.yml` evaluates on pull requests that change `src/predict/**` or `deploy/vertex/**` (read-only account; a draft when it is marked ready) and runs the pipeline on merges to `main`; first runs on 2026-11-23 (the evaluate job on #164; the merges of #164 and #216). `src/extract/**`: every frozen extraction configuration is locked by `scripts/check_extract_frozen.py` (`src/extract/config/frozen.lock.json`: run id, models, example ids, prompt, examples and schema hashes); the CI test fails on any change to a frozen configuration, so a changed production extraction needs a new configuration and a new extraction run id, never an edit. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PRs #213, #219; [Entry](../../worklog/longtimenos/1209.md) "M5-03 (continued)"; PR #283 |
| M5-03.4 | Demonstrate promotion and rejection with same-set metrics, e.g. a degraded predictor using shuffled development labels; record reasons and figures | evidence pack | capped pipeline spend | done: local demonstration on `labels_20261123_r2`, development only (`docs/evidence/m5/m503_demo/`): the same specification is promoted (pinball difference 0.0 on 2,603 claims); A7 is rejected (pinball +0.0949 [+0.0568, +0.1389]; 2023 coverage 0.7920 against 0.8600). [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213 |
| M5-03.5 | Weekly new-label-version check triggers outcome retraining only if data changed; manual entry point shares the same gate. Never rebuild LLM baselines on a schedule without their own inference cap | scheduled workflow | approved scheduled CPU spend | done: the same workflow's weekly run (Mondays 06:00 UTC) submits the pipeline only when the newest label run in `data_versions.yaml` is not the current model's label file (`ci.py should-retrain`); manual runs (`workflow_dispatch`) and merges go through the same gate; credentials keyless (`docs/ci-credentials.md`, PR #209). Seen on GitHub: the scheduled run 47891289514 (2026-12-07) found the label file unchanged and submitted nothing. The pipeline makes no LLM call, so no LLM baseline is rebuilt. [Entry](../../worklog/longtimenos/1123.md) "M5-03"; [Entry](../../worklog/longtimenos/1209.md) "M5-03 (continued)" |
| M5-03.6 | API loads promoted predictor pointer; restart and smoke-test version; rollback appends prior-model pointer. Serve cached structured claims/predictions without a mandatory live LLM call | runbook | **[SIDE EFFECT]** deployment restart | done: the weekly refresh serves the model the newest pointer names (`scripts/weekly_refresh.py model-a0`), records it in the serving manifest (`a0_source`), and its smoke test checks `/v1/health` with `--expect-model`; rollback is one create-only pointer naming an earlier promoted run (`src.predict.steps rollback`, `deploy/vertex/rollback.sh`; runbook `docs/runbooks/incremental-update.md`). Cloud Run: run `refresh_20261209_r1` (image and template rebuilt from `main`, PRs #283 and #287) released `serving_20261209_r1`, and `/v1/health` reports `m3-04-v0:m503_ci_20261209_48371207259` (revision `claimledger-api-00025-hox`). GKE: juyuanjuyuan's data redeploy of 2026-12-10 01:07 UTC (PR #291) serves bundle `labels_20261209_r1-094fd671cfc9` with the same model; smoke 16/16 (`docs/evidence/ms5/gke/smoke_3578e2075278.txt`); rollback `deploy/gke/gke.sh rollback api`. [Entry](../../worklog/longtimenos/1209.md) "M5-03 (continued)"; PRs #283, #287, #291; [Entry](../../worklog/longtimenos/1210.md) "M5-03 closed" |
| M5-03.7 | Promotion decisions in W&B and run JSON; boundary/missing-metric/idempotency tests; log data/extraction versions | tests + records | approved run-record writes | done: every gate writes `gate.json` (decision, reasons, figures, the label file's sha256) to the pipeline root and, create-only, to `gs://claimledger/runs/ml_workflow/<run id>/`, on promotion and rejection; tests for boundaries, a missing metric, idempotency and the create-only record (`tests/predict/test_steps.py`). First cloud record: `runs/ml_workflow/m503_ci_20261209_48371207259/gate.json` (2026-12-09, the merge of #283): passed, 2,603 paired claims, pinball difference 0.0. W&B: the gate is logged offline inside the Vertex pipeline, so the decision is not in the W&B project; the record is `gate.json`. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213; [Entry](../../worklog/longtimenos/1209.md) "M5-03 (continued)"; PR #283 |
| M5-03.8 | Held-out loader never available to automatic selection; cap CPU job count/duration and uncached API calls separately; kill switch. Training resource use follows the D8 outcome architecture and D10 cap | code + docs | none | done: `prepare` fails on a held-out claim and the gate stops if the held-out access log changes (tests). Job cap: the retrain job stops before it submits when 4 pipeline runs started in the last 7 days (`ci.py budget`, `src/predict/config/ml_workflow.yaml`); each step stops after 1,800 s (`timeout` in the step command); the pipeline makes no LLM call. Kill switch: repository variable `ML_WORKFLOW_ENABLED=false` (retraining) and pausing the Cloud Scheduler job `claimledger-refresh` (weekly run). [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213; [Entry](../../worklog/longtimenos/1209.md) "M5-03 (continued)"; PR #283 |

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
| Gate strictness | candidate must beat the current; must not be worse than the current within a margin | not worse within the margin and beats the declared numerical baseline; probability base-rate check if served | "beat the current" on small n would reject almost everything |
| Extraction configuration changes | validate and version; automatic reuse of old cache | validate and publish a new data version | inference preprocessing is not retraining |

## Risks and fallbacks

- Thresholds set after seeing the candidate would make the gate meaningless: the ADR commit precedes the runs.
- With few rows, metrics are noisy and the gate flips: use the interval-aware rule above and log the margin used.
- A promoted model that worsens the live behaviour: rollback by pointer plus restart is rehearsed in M5-03.6.
- If the pipeline cannot run in time, the course minimum is the documented workflow with a promotion and a rejection run manually dispatched; say so.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-23 | longtimenos (agent session) | modify | longtimenos takes M5-03 (owner was TBD) and starts it: status `in-progress`; the gate's thresholds go to ADR-0047 (proposed) before any automated run. Tasks unchanged. |
| 2026-11-23 | longtimenos (owner; agent session) | follow | ADR-0047 accepted by longtimenos before any automated run; M5-03.1 done. Status, dates and dependencies unchanged. |
| 2026-11-23 | longtimenos (agent session) | follow | M5-03 rows brought up to date after the first runs on `main`: M5-03.4 done (the local demonstration); M5-03.2, .7 and .8 `in-progress` with what is built and what is not; M5-03.3 adds the `ready_for_review` trigger (PR #219). Plan status, owner, dates and dependencies unchanged. |
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: due moved to Tue 2026-12-15. Internal due 2026-12-09 (was 2026-12-04): M5-03.6 (the API loads the promoted pointer) is needed on the GKE deployment of M5-01 by then. Owner and status unchanged. Index and roadmap rows synced. |
| 2026-12-09 | longtimenos (owner; agent session) | follow | M5-03.2, .3 and .8 done; M5-03.6 built (the refresh serves the newest pointer's model; rollback by pointer) and waiting for the merge and the rebuilt refresh image; M5-03.7 waiting for its first cloud run (`docs/worklog/longtimenos/1209.md`). Plan status, owner, dates and dependencies unchanged. |
| 2026-12-09 | longtimenos (owner; agent session) | follow | M5-03.5 and .7 done (the scheduled run of 12-07 skipped on an unchanged label file; the first cloud gate record on 12-09). M5-03.6: Cloud Run serves the promoted model; the GKE redeploy is open. Plan status, owner, dates and dependencies unchanged. |
| 2026-12-10 | longtimenos (owner; agent session) | follow | M5-03.6 done: GKE serves the promoted model since juyuanjuyuan's data redeploy (PR #291). Every task is done, so the plan is `done`; index and roadmap rows synced. Owner, dates and dependencies unchanged. |
