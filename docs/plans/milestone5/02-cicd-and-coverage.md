---
title: CI/CD - tests on every container and PR, 70% coverage, deploy to GKE on merge to main
plan_id: M5-02
milestone: 5
stage: mlops
status: done
owner: ewu18
reviewers: []
internal_due: 2026-12-09
depends_on: [M4-07, M5-01]
course_reqs: [C5.2]
proposal_refs: ["team proposal MS5: CI/CD that deploys on merge (>= 70% test coverage)", "skills/4-service-and-deploy.md 4.3"]
created: 2026-10-08
updated: 2026-12-10
---

# M5-02 CI/CD and 70% coverage

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

Every pull request runs unit tests for every container and integration tests against the exposed API; coverage on API and backend code is at least 70%; every merge to `main` builds images, deploys to GKE, runs a smoke test and rolls back on failure; the modules without tests are documented.

## Requirement trace

- C5.2: unit tests across every container; integration tests against the exposed API on every PR; deploy to the Kubernetes cluster when changes merge into the main branch; at least 70% line coverage for API and backend code; document which functions and modules lack tests.
- `skills/4-service-and-deploy.md` 4.3: deploy on merge only from `main`; CI jobs must not need GCS access unless a CI-specific least-privilege identity exists (ask first); never lower a threshold to merge.

## Current state (as of 2026-12-06)

- `ci.yml` (M4-07) runs ruff, ESLint and Vitest, pytest per stage in its locked environment, no-push image builds, the system test of the sample stack (HTTP and browser) and a per-stage coverage summary; `ml-workflow.yml` (M5-03) and `worklog-check` run beside it. The gated set (`src/api`, `src/resolve`, `src/predict`, `src/eval`, `src/selection`) is held at 70% per stage (M5-02.2; 87.7% together, lowest predict 84.4%, `docs/testing.md` section 4), and `docs/testing-gaps.md` lists the untested modules and functions with reasons (M5-02.3); the CI `report` job regenerates that list as an artifact on every full run.
- No `deploy.yml`. The deployment target comes from M5-01 (juyuanjuyuan): the cluster, the manifests and the deploy identity by 2026-12-08. M5-02.1-.3 need none of them and start first.
- Repository-level settings (branch protection, environments, secrets) are owner-only.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-02.1 | "Every container" guard: `scripts/check_containers_tested.py` maps every Dockerfile and every compose service to the CI job that tests its code and fails `test (scripts)` when one has no job, the job is not in `ci.yml` or its tests are missing (the matrix stays written out and is checked against the list, not generated from it); integration: the `system` job starts the compose sample stack and runs `tests/system` against the exposed API on `http://localhost:9000` (every `/v1` path of the contract, a 422 and a 404) on every non-draft PR | `scripts/check_containers_tested.py`, `tests/scripts/test_containers_tested.py`, `docs/testing.md` section 1 | none | done ([`docs/worklog/ewu18/1206.md`](../../worklog/ewu18/1206.md), PR #277) |
| M5-02.2 | Coverage ratchet from 50% to 70% line coverage on the gated set (`src/api`, `src/resolve`, `src/predict`, `src/selection`, plus any other backend module added since); `--cov-fail-under=70`; per-module table in the job summary | workflow + config | none | done ([`docs/worklog/ewu18/1206.md`](../../worklog/ewu18/1206.md), PR #276) |
| M5-02.3 | Document untested code: a script turns the coverage data into `docs/testing-gaps.md` (modules and functions with no coverage, with a short reason next to each: live provider/network, cloud jobs, data-level test that skips locally, etc.); regenerated before release. Cached extraction/baseline parsing and predictor logic are tested offline rather than treated as unavailable cloud coverage | script + doc | none | done ([`docs/worklog/ewu18/1206.md`](../../worklog/ewu18/1206.md), PR #276) |
| M5-02.4 | Continuous deployment: `.github/workflows/deploy.yml` on push to `main` (paths of the images and manifests; by hand on `main`): keyless auth as `claimledger-deployer@` (Workload Identity Federation, main only; created 2026-12-08 by M5-01) -> `gke.sh build` and `push` (`api-code:<commit>`, `frontend:<commit>`) -> `gke.sh apply` (showcase overlay, live bundle kept; waits for both rollouts) -> `smoke_cloudrun.py` on the public URL until `/v1/version` names the commit, then every `/v1` path -> on a failed apply or smoke, `rollout undo` of the deployments that run this commit, and the run fails | `.github/workflows/deploy.yml`, `tests/scripts/test_deploy_workflow.py`, `docs/deployment.md` section 8 | the workflow changes the cluster (identity created by M5-01) | done ([`docs/worklog/ewu18/1209.md`](../../worklog/ewu18/1209.md), PR #288; first run on `main` is M5-02.6) |
| M5-02.5 | Safety, checked 2026-12-10: deploys only from `main` (`deploy.yml` has no pull-request trigger and its job runs only on `refs/heads/main`); the deployer's Workload Identity Federation binding accepts only `refs/heads/main` tokens of this repository's provider (`docs/deployment.md` section 8), so no pull request, from a fork or not, gets a cloud credential; branch protection requires `ci result` (which needs every `ci` job, the integration tests of `system` included) and `worklog-check`. The optional `production` environment with a required reviewer is not created: a reviewer would hold every deploy for approval, and the showcase is protected by the code freeze from 2026-12-10 instead | `docs/deployment.md` section 8, this row | none (no setting changed) | done ([`docs/worklog/ewu18/1210.md`](../../worklog/ewu18/1210.md), PR #304) |
| M5-02.6 | Prove it: a merge into `main` ran `deploy.yml` to completion, both rollouts finished and `/v1/version` named the merge commit; five runs on 2026-12-10, all successful, each about 3 minutes (the first: run 48444672243, merge of #288). The failing-smoke demonstration on a scratch namespace is cut: `deploy.yml` targets only the showcase namespace, a scratch deploy path after the code freeze is new risk for no grade, and the undo the rollback step runs is shown under load by M5-01.5 (`docs/evidence/ms5/gke/rollout_20261208/`) | `docs/evidence/ms5/cicd/` | deploys (by the merges) | done ([`docs/worklog/ewu18/1210.md`](../../worklog/ewu18/1210.md), PR #304; the scratch-namespace rollback demonstration cut) |
| M5-02.7 | Test data policy: the `ci` and `worklog-check` workflows (the two checks branch protection requires) use committed fixtures only and no job of theirs reads the bucket; the workflows that read it (`ml-workflow.yml` as read-only `gha-eval` on pull requests, `gcp-credentials.yml`) use keyless workload identity and are not required for merge | `docs/testing.md` section 7 | none | done ([`docs/worklog/ewu18/1207.md`](../../worklog/ewu18/1207.md), PR #278) |
| M5-02.8 | Frontend in CI: ESLint (`--max-warnings 0`) and Vitest in `frontend (eslint, vitest)`, the Playwright browser test in `system` (from M4-07); `ci result` needs every job and is a required check, so a failure blocks the merge | `docs/testing.md` section 1 | none | done ([`docs/worklog/ewu18/1207.md`](../../worklog/ewu18/1207.md), PR #278) |

M5-02.1/.4/.7 cover inference-only extraction and ordinary-LLM prediction containers with versioned cached responses, plus a tiny trained outcome predictor. The integration/smoke flow returns a numerical prediction with unit/period and versions, and keeps later XBRL actuals separate. CI runs offline validation and cache replay; predictor retraining is the separately gated M5-03 workflow.

## Acceptance

- A PR run shows per-container unit test results, the integration job against the exposed API, lint, and the coverage table with the 70% gate.
- A merge to `main` ran `deploy.yml` to completion, and the deployed `/v1/version` equals the merge commit.
- `docs/testing-gaps.md` exists, was generated by the script from the latest coverage data, and is committed.
- Quote passed / failed / **skipped** counts from the run; skipped tests are listed.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The gated set can reach 70% with tests written in MS4 plus a week | the M4-07 coverage table |
| 2 | WIF can be configured by the project owner | IAM admin rights |
| 3 | A compose stack in a GitHub runner is fast enough for every PR | MS4 system-test timing |
| 4 | The smoke test can reach the public URL from a GitHub runner | first run |
| 5 | GitHub environment protection rules are available for this repository plan | repository settings |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| What counts as "API and backend code" | the MS4 set; the MS4 set plus `src/process` and `src/ingest` | the MS4 set (ingest and process have data-heavy paths that need the bucket) | the gap list must say why the others are excluded |
| Deploy mechanism | `kubectl set image`; kustomize apply; Helm | kustomize apply | the manifests are already kustomize |
| Rollback rule | automatic on failed smoke test; manual | automatic | a bad merge never stays live |
| Required reviewer on `production` | none; one reviewer | decided 2026-12-10 by the plan owner: none (M5-02.5); a team member may still ask for one | every merge deploys without waiting; the code freeze protects the demo |

## Risks and fallbacks

- Coverage short of 70% in the last week: write contract and error-path tests first; if some module cannot reach it, it leaves the gated set only by an explicit ADR and a line in `docs/testing-gaps.md` (not by editing the threshold).
- Auto-deploy during the showcase breaks the demo: freeze merges to `main` from the code freeze on Thu 2026-12-10 (a repository rule agreed in the team), with fixes only by explicit decision.
- Cloud credentials in CI are a security risk: WIF with a repository / branch condition and least-privilege roles.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: showcase Mon 2026-12-14, due Tue 2026-12-15. Owner ewu18 (was TBD); internal due 2026-12-09 (was 2026-12-04). Current state replaced (CI of M4-07 exists, coverage already above 70% per gated stage); M5-02.6 and the merge-freeze risk moved to the new dates. Index and roadmap rows synced. |
| 2026-12-06 | ewu18 (plan owner; agent session) | follow | M5-02.2 and .3 `done` (PR #276): gate 70% on the MS4 gated set (the default of "what counts as API and backend code"; `src/explain` reported, not gated, see `docs/testing-gaps.md`); assumption 1 holds (every gated stage at or above 84.4% before the change). `scripts/testing_gaps.py` writes `docs/testing-gaps.md` from the coverage XML, reasons in `docs/testing-gaps-reasons.toml`. Plan `in-progress`; index and roadmap rows synced. |
| 2026-12-06 | ewu18 (plan owner; agent session) | modify | M5-02.1 `done` (PR #277). Task text replaced: no separate `tests/integration/`, because the `system` job's `tests/system` already calls every `/v1` path on the exposed API on every non-draft PR (M4-07.3); the test matrix stays written out and the guard checks it against the container list (a generated matrix needs a second job and renames the checks). 13 Dockerfiles, 9 compose services, all mapped. |
| 2026-12-07 | ewu18 (plan owner; agent session) | modify | M5-02.7 and .8 `done` (PR #278, re-landed on `main` in PR #289 on 2026-12-09), docs only: both were already true (M4-07, M5-03), checked against the workflows, the branch protection of `main` (required: `ci result`, `worklog-check`; enforcement `non_admins`) and CI run 47730766499. .7's text replaced: the "nightly manifest check" it named does not exist and is not needed; the read-only identity is `gha-eval`. |
| 2026-12-09 | ewu18 (plan owner; agent session) | modify | M5-02.4 `done` (PR #288): `deploy.yml` written to `docs/deployment.md` section 8's outline; task text replaced with what it does (identity already created by M5-01 on 2026-12-08, so no IAM change here). It keeps the live bundle: a data release stays a manual `gke.sh` step. .5's `production` environment and branch-protection changes are not made (repository settings, ask-first); .6 is the first run after the merge. |
| 2026-12-10 | ewu18 (plan owner; agent session) | modify | M5-02.5 and .6 `done` (PR #304), plan `done`. .5: each safety item checked against the workflow, the identity's binding and branch protection; the optional `production` environment not created (decision for the auditor settled: none). .6: five successful runs on `main`, evidence in `docs/evidence/ms5/cicd/`; its scratch-namespace failing-smoke demonstration cut (reason in the row). Index and roadmap rows synced. |
