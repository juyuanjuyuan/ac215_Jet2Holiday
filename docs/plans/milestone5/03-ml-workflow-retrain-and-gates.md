---
title: ML workflow - automated retraining and a promotion gate so only qualifying models deploy
plan_id: M5-03
milestone: 5
stage: mlops
status: in-progress
owner: longtimenos
reviewers: []
internal_due: 2026-12-09
depends_on: [M3-03, M5-02, M5-04]
course_reqs: [C5.3]
proposal_refs: ["team proposal MS5: scheduled retraining that ships a new model only if it beats the current one", "skills/4-service-and-deploy.md 4.3: never on the held-out test"]
created: 2026-10-08
updated: 2026-12-06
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
| M5-03.2 | check_new_data -> prepare (version/split/purge/t0 checks) -> train outcome predictor -> evaluate current/candidate on same development split -> gate -> register create-only model + append-only pointer -> log notification. Include numerical target/unit and extraction configuration in all artifacts | pipeline + tests | **[SIDE EFFECT]** jobs/model publication; D10/D17 | in-progress: built and run: `prepare -> train -> evaluate -> gate -> export -> promote` (`deploy/vertex/pipeline/pipeline.py`, `src/predict/steps.py`): the model is exported create-only to `models/<run id>/`, and each promotion adds one pointer object under `models/_pointers/predictor/`; the new-data check is `ci.py should-retrain`. Two runs on `main` passed the gate on 2026-11-23. Not built: the notification step. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213 |
| M5-03.3 | CI filters on src/predict/** and pipeline code: evaluate-only on PRs, trained outcome update on approved main merges. src/extract/** prompt/parser changes run offline preprocessing checks and the independent development audit, changed production extraction requires versioned data regeneration | workflow | **[SIDE EFFECT]** approved pipeline/API calls | in-progress: the `src/predict` part runs: `.github/workflows/ml-workflow.yml` evaluates on pull requests that change `src/predict/**` or `deploy/vertex/**` (read-only account; a draft when it is marked ready) and runs the pipeline on merges to `main`; first runs on 2026-11-23 (the evaluate job on #164; the merges of #164 and #216). The `src/extract/**` checks are not built. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PRs #213, #219 |
| M5-03.4 | Demonstrate promotion and rejection with same-set metrics, e.g. a degraded predictor using shuffled development labels; record reasons and figures | evidence pack | capped pipeline spend | done: local demonstration on `labels_20261123_r2`, development only (`docs/evidence/m5/m503_demo/`): the same specification is promoted (pinball difference 0.0 on 2,603 claims); A7 is rejected (pinball +0.0949 [+0.0568, +0.1389]; 2023 coverage 0.7920 against 0.8600). [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213 |
| M5-03.5 | Weekly new-label-version check triggers outcome retraining only if data changed; manual entry point shares the same gate. Never rebuild LLM baselines on a schedule without their own inference cap | scheduled workflow | approved scheduled CPU spend | in-progress: the same workflow's weekly run (Mondays 06:00 UTC) submits the pipeline only when the newest label run in `data_versions.yaml` is not the current model's label file (`ci.py should-retrain`); credentials keyless (`docs/ci-credentials.md`, PR #209). [Entry](../../worklog/longtimenos/1123.md) "M5-03" |
| M5-03.6 | API loads promoted predictor pointer; restart and smoke-test version; rollback appends prior-model pointer. Serve cached structured claims/predictions without a mandatory live LLM call | runbook | **[SIDE EFFECT]** deployment restart | todo |
| M5-03.7 | Promotion decisions in W&B and run JSON; boundary/missing-metric/idempotency tests; log data/extraction versions | tests + records | approved run-record writes | in-progress: every gate writes `gate.json` (decision, reasons, figures); tests for boundaries, a missing metric and idempotency (`tests/predict/test_steps.py`). The decision is not logged to W&B yet. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213 |
| M5-03.8 | Held-out loader never available to automatic selection; cap CPU job count/duration and uncached API calls separately; kill switch. Training resource use follows the D8 outcome architecture and D10 cap | code + docs | none | in-progress: `prepare` fails on a held-out claim and the gate stops if the held-out access log changes (tests). Job caps and a kill switch are not built. [Entry](../../worklog/longtimenos/1123.md) "M5-03: promotion gate"; PR #213 |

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
