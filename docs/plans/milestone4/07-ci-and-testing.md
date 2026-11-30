---
title: GitHub Actions CI (build, lint, test, coverage) and the automated test suite with its documentation
plan_id: M4-07
milestone: 4
stage: mlops
status: done
owner: juyuanjuyuan
reviewers: []
internal_due: 2026-11-27
depends_on: [M2-01]
course_reqs: [C4.3, C4.4, C4.5]
proposal_refs: ["team proposal MS4: CI on GitHub Actions; >= 50% test coverage", "skills/4-service-and-deploy.md 4.3"]
created: 2026-10-08
updated: 2026-11-30
---

# M4-07 CI and automated testing

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

Every pull request that is ready for review and every push to `main` that changes more than Markdown builds the images, lints the code, runs unit, integration and system tests, and reports results and coverage (a draft PR is linted only, M4-07.10); coverage on the API and backend code is at least 50% and enforced; the test strategy and the local commands are documented. CI needs no GCS or cloud credentials.

## Requirement trace

- C4.3: build, lint and test on every commit or PR with GitHub Actions or similar; CD excluded. C4.4: unit, integration and system tests for APIs and frontend, run in CI, **coverage >= 50%** for API and backend code, reported in CI. C4.5: testing strategy, tools, how to run locally.
- `skills/4-service-and-deploy.md` 4.3: add test, lint and image-build jobs per stage; no GCS in jobs unless a least-privilege identity exists (ask before creating it); never lower a threshold to merge. `skills/5-verify.md` 5.2: unit tests run offline.

## Current state (as of 2026-11-30)

- Two workflows: `.github/workflows/worklog-check.yml` (work log check + its own tests) and `.github/workflows/ci.yml` (M4-07.1: ruff, pytest per stage with JUnit and coverage XML, no-push builds of the API and frontend images, a per-stage summary of passed / failed / errors / skipped and line coverage from `scripts/ci_report.py`). Lint rules are in the root `ruff.toml`. Since M4-07.2 the gated set (`src/api`, `src/resolve`, `src/predict`; `src/selection` and `src/eval` when they exist) fails its test job under 50% line coverage; the other stages are reported only. `docs/testing.md` (M4-07.8) documents strategy, tools, commands and the not-tested list.
- Every stage has its own `uv` project; `tests/vertex` runs in `deploy/vertex/pipeline`. Data-level tests that need a local processed run skip in CI and are counted as skipped. Since PR #247 (2026-11-30) the frontend is the M4-06 React app; the CI job `frontend (eslint, vitest)` runs ESLint and its Vitest tests (since PR #260). Since 2026-11-23 `main` is protected: `ci result` and `worklog-check` are required (M4-07.7).
- Since the owner's GitHub Pro (2026-11-23) CI runs again, and M4-07.10's job selection holds on GitHub. The latest `main` push (run 45538807745, d8c647f, 2026-11-25) passed all 18 jobs; each gated stage is over 50% (api 96.1%, eval 85.9%, predict 83.0%, resolve 87.7%; per module in `docs/testing.md` section 4).
- Workflows start only for pull requests into `main`: a stacked PR (base is another branch) shows no check until it is retargeted to `main` and pushed (`docs/testing.md` section 1).
- 2026-11-27: PR #235 merged with only ruff run on GitHub. It was pushed and marked ready seconds apart; its one `ci` run (46031085371) had `draft: true` in the event payload and no `ready_for_review` run followed, so the draft run's green `ci result` satisfied branch protection (the post-merge `main` run 46031295979 was green on all jobs). Fixed in PR #237: `scope` reads the PR's draft state through the API when it runs, and a draft's `ci result` is red (M4-07.10 row).
- System layer (M4-07.3, first part, PR #180): the `system` job of `ci.yml` starts the sample stack (`make run`) and runs `tests/system/` over HTTP, through the frontend's `/api` proxy and directly against the API. Second part (PR #260, 2026-11-30): `tests/system/test_browser.py` drives the same flow in headless Chromium with Playwright.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-07.1 | CI skeleton by **Mon 2026-11-16**: `ci.yml` on `pull_request` and `push` to `main`: a matrix over stages doing `uv sync --frozen` and `pytest`; Python lint with ruff configured in one root `ruff.toml` (a stage's `pyproject.toml` does not reach `tests/` or `scripts/`); ESLint for the frontend, run once `src/frontend/package.json` exists (M4-06 provides `npm run lint`); keep `worklog-check` | `.github/workflows/ci.yml`, `ruff.toml` | none until merged (workflows run on GitHub) | done 2026-11-14 ([`docs/worklog/juyuanjuyuan/1114.md`](../../worklog/juyuanjuyuan/1114.md), PR #156); the ESLint job first ran, green, on PR #247 (2026-11-29); Vitest joined that job, renamed `frontend (eslint, vitest)`, on 2026-11-30 ([`docs/worklog/juyuanjuyuan/1130.md`](../../worklog/juyuanjuyuan/1130.md), PR #260) |
| M4-07.2 | Define "API and backend code" for the coverage gate in `docs/testing.md`: `src/api`, `src/resolve`, `src/predict`, `src/selection`, `src/eval` (the last two from when their directories exist; ingest / process / extraction inference / audit / vertex / scripts are measured and reported but not gated until MS5 decides); gate = 50% line coverage of each gated stage by its own tests via `pytest --cov` and `--cov-fail-under`, so the set is >= 50% too. Extraction inference checks cover schema/cache/parser behavior | `docs/testing.md`, config | none | done 2026-11-18 (`gate: 50` on the api, resolve and predict rows of `ci.yml`; gate table in the run summary; [`docs/worklog/juyuanjuyuan/1118.md`](../../worklog/juyuanjuyuan/1118.md), PR #169) |
| M4-07.3 | Test layers: **unit** (pure logic; inline fixtures), **integration** (API with the sample parquet and a tiny model; resolver on a fixture processed run), **system** (compose stack in CI: wait for health, run an end-to-end test of the primary user flow against the frontend with Playwright and a direct API smoke); all offline, no GCS | `tests/` per stage; `tests/system/` | none | done 2026-11-30. First part (2026-11-19): CI job `system` starts the sample stack as `make run` does, waits for health and runs `tests/system/test_stack.py` (the primary flow through the frontend's `/api` proxy and directly against the API with the checks of `scripts/smoke_cloudrun.py`, the page and its route fallback, the proxy reaches this stack's API); `make system-test`; CI run 44666406121: `system` 4 passed, 0 skipped ([`docs/worklog/juyuanjuyuan/1119.md`](../../worklog/juyuanjuyuan/1119.md), PR #180); since 2026-11-20 the job runs only when `scope` runs the full set, and `ci result` judges it (M4-07.10; [`docs/worklog/juyuanjuyuan/1120.md`](../../worklog/juyuanjuyuan/1120.md)). Second part (2026-11-30): `tests/system/test_browser.py`, Playwright 1.65.2 with headless Chromium in the same job: `/` opens a company's ledger, the picker and the metric filter, a claim's detail page and back, the footer's disclaimer and versions, the error state and "Try again" while the API answers 502, an unknown claim and page, each checked against the API's answer; 6 browser tests, 10 system tests in all; the selectors also pass on the redesign of PR #248 ([`docs/worklog/juyuanjuyuan/1130.md`](../../worklog/juyuanjuyuan/1130.md), PR #260) |
| M4-07.4 | Skipped tests: the CI summary prints passed / failed / **skipped** counts per stage (reporting only; no budget that fails the run); data-level tests that need a local processed run are marked and listed (they do not count as coverage evidence) | CI summary step | none | done 2026-11-14 (`scripts/ci_report.py`: counts per stage and skip reasons in the job summary; PR #156) |
| M4-07.5 | Build step in CI (no push): the images of the two deployables, the API and the frontend, build from a clean checkout (the page asks CI to automate "building"); no layer-cache tuning or size reporting required | job | none | done 2026-11-14 (`build` job, PR #156) |
| M4-07.6 | Results reported on each PR: job summary with test counts and coverage per stage and the coverage XML as an artifact (the page asks for coverage reports in CI); no comment bot or badge; link to the latest run in `docs/evidence/ms4/` | CI config | none | done 2026-11-14 except the evidence link, which points at the submitted commit's run and is added in M4-09.4 (PR #156) |
| M4-07.7 | Branch protection on `main` with the required checks `worklog-check` and `ci result` (the job that aggregates `ci.yml`, M4-07.10); this is a repository setting for the owner/admin, approved by the owner. GitHub refuses it for a private repository on GitHub Free (HTTP 403); possible once the owner's GitHub Pro (GitHub Education) is active, about 2026-11-23 | setting | **[SIDE EFFECT]** repo settings change; owner approves | done 2026-11-23: `main` requires `ci result` and `worklog-check` (GitHub Actions, app id 15368), not up to date with `main` (`strict: false`), no review count, admins not enforced, no force-push or deletion ([`docs/worklog/juyuanjuyuan/1123.md`](../../worklog/juyuanjuyuan/1123.md), PR #215) |
| M4-07.8 | `docs/testing.md`: strategy (pyramid), tools (pytest, pytest-cov, FastAPI test client, Vitest, Playwright, ruff / flake8, ESLint), how to run each layer locally with exact commands, how to reproduce a CI failure, fixtures policy, what is not tested (the honest list; M5-02 needs it) | doc | none | done 2026-11-18 (`docs/testing.md`; [`docs/worklog/juyuanjuyuan/1118.md`](../../worklog/juyuanjuyuan/1118.md), PR #169) |
| M4-07.9 | Fill the gaps the coverage report shows in the gated set until >= 50% (raise toward 70% for MS5 as tests land in M4-05 and M4-06); record the number per module | tests | none | done 2026-11-18 for MS4: every gated stage over 50% (api 96.7%, predict 85.9%, resolve 85.4%, set 87.2%); the two modules under 50%, `src/predict/features.py` (41% -> 100%) and `variants.py` (48% -> 50%), got `tests/predict/test_features.py`; numbers per module in `docs/testing.md` section 4 ([`docs/worklog/juyuanjuyuan/1118.md`](../../worklog/juyuanjuyuan/1118.md), PR #169). Raising toward 70% is M5-02. 2026-11-25: still over 50% on `main` (run 45538807745: api 96.1%, eval 85.9%, predict 83.0%, resolve 87.7%); one module under 50%, `src/predict/serve.py` 40%; table refreshed in `docs/testing.md` section 4 ([`docs/worklog/juyuanjuyuan/1125.md`](../../worklog/juyuanjuyuan/1125.md)); 2026-11-27: `serve.py` (39% after PR #232) to 99% with `tests/predict/test_serve_run.py` (`t0_main` end to end against a frozen A0 run, `dynamic_main` with a stub classifier, the consensus child, the CLI); predict 84.6% (4788/5663) in a fresh environment with the default dependency group, as CI installs it ([`docs/worklog/juyuanjuyuan/1127.md`](../../worklog/juyuanjuyuan/1127.md), PR #238) |
| M4-07.10 | CI minutes (added 2026-11-20, when the account's Actions minutes ran out): the heavy jobs (ESLint, stage tests with coverage, image builds, report) run for a pull request that is ready for review and for a push to `main`, and only when a file that is not Markdown changed; a draft runs ruff only; a Markdown-only change runs neither (`worklog-check` still runs); one `ci result` job aggregates the jobs, for M4-07.7 | `ci.yml`, `scripts/ci_scope.py` + tests | none | done 2026-11-20: verified offline (tests, actionlint, the decision on real PRs and `main` merges) ([`docs/worklog/juyuanjuyuan/1120.md`](../../worklog/juyuanjuyuan/1120.md), PR #194); seen on GitHub 2026-11-24/25 on PR #230: a draft with a Markdown-only change ran `scope` and `ci result` only (run 45487664343, 17 s); a draft with other files ran `lint (ruff)` only (45531278428, then cancelled by the concurrency group when the PR was marked ready); ready for review ran all 18 jobs (45531322722, 5 min 26 s); the merge into `main` ran all 18 (45532074296) ([`docs/worklog/juyuanjuyuan/1125.md`](../../worklog/juyuanjuyuan/1125.md)); 2026-11-27 fix after PR #235 merged with ruff only (its one run's payload still said draft, no `ready_for_review` run followed): `scope` reads the PR's draft state through the API when it runs (the payload is the fallback), and a draft that held the full run back makes `ci result` red, so only a full run satisfies M4-07.7; a ready PR that still shows the draft message is re-run ([`docs/worklog/juyuanjuyuan/1127.md`](../../worklog/juyuanjuyuan/1127.md), PR #237) |

M4-07.3 uses versioned cached extraction/ordinary-LLM baseline responses and a tiny trained outcome predictor for offline integration. Test the structured-claim -> numerical prediction -> separate XBRL scoring flow, unit/target validation and absence of future outcome fields in inputs. CI uses deterministic fixtures and cache replay, with no paid provider calls.

## Acceptance

- A green CI run on the submitted commit; the run link is in `docs/evidence/ms4/`; the same commands pass locally (`docs/testing.md`).
- A deliberately failing test or lint error turns the run red (shown once on a throwaway branch and recorded). Shown 2026-11-14: a lint error and a failing test on a throwaway commit turned the run red, then reverted ([`docs/worklog/juyuanjuyuan/1114.md`](../../worklog/juyuanjuyuan/1114.md), PR #156).
- Coverage table per module; the gated set is >= 50%; skipped counts are shown, not hidden.
- Nothing in CI reads the bucket or needs a secret: `grep -rn "GOOGLE_APPLICATION_CREDENTIALS\|secrets\." .github/workflows` shows only what is intended. Checked 2026-11-25 at d8c647f: the grep finds nothing, and `ci.yml` and `worklog-check.yml` read no bucket. Two M5-03 workflows added on 2026-11-23 do read it, without a secret, through keyless workload identity federation with least-privilege service accounts (`ml-workflow.yml`, `gcp-credentials.yml`; `docs/ci-credentials.md`), which the grep cannot see; `grep -rn "id-token" .github/workflows` lists them.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | GitHub Actions minutes suffice (the repo is public or on a plan with minutes) | Failed 2026-11-20 on GitHub Free (about 2,023 of 2,000 monthly minutes used); M4-07.10 cuts the use. Resolved 2026-11-23: the owner's GitHub Pro (3,000 a month) is active and runs start again (for example 45538807745 on 2026-11-25). Recheck the month's use before the MS4 and MS5 submissions |
| 2 | The compose stack with the sample profile starts inside a GitHub runner within a few minutes | Confirmed: the `system` job starts the stack and passes (first run 44666406121, 2026-11-19, 4 passed; on `main` run 46031295979, 2026-11-27, the whole job took 2 min 49 s) |
| 3 | `src/process` tests that need a local run do not block CI | they skip; the skipped count in the summary makes that visible |
| 4 | The owner can enable required checks | Confirmed 2026-11-23 once GitHub Pro was active (refused with HTTP 403 on GitHub Free); M4-07.7 |
| 5 | The sample fixture is in the repo (M2-01.4) | Confirmed 2026-11-27: `ls data/sample` lists `SAMPLE.json`, `extractions/`, `processed/` |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Linter | ruff; flake8 | ruff configured with the same rules, and flake8 named in the docs only if the TF insists | the course lists Flake8 as an example, any linter is accepted |
| Gated set | API + resolve + predict + selection; API only; everything | the first, plus `src/eval` (M4-02; it computes reported numbers); per stage, so each gated stage is >= 50% on its own (decided 2026-11-18 by the owner, M4-07.2) | defines what 50% (and later 70%) means |
| System-test tool | Playwright; Cypress; Selenium | Playwright | one dependency, runs headless in CI |
| Fail on skipped budget | yes; report only | report only | the counts are still printed |

## Risks and fallbacks

- Flaky system tests waste days: keep them to the single primary flow and make them deterministic with the sample data.
- Coverage below 50% in the last week: the cheapest gains are contract and error-path tests in `src/api` and table-driven resolver tests.
- Lowering a threshold to merge is not allowed (`skills/4`). If a module cannot be tested, it is listed in `docs/testing.md` with the reason.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to juyuanjuyuan by the team's MS4 split of 2026-11-12 (was TBD). |
| 2026-11-14 | juyuanjuyuan (owner; agent session) | modify | M4-07.1 lint configuration is one root `ruff.toml` instead of a section in each `pyproject.toml` (that would not cover `tests/` or `scripts/`); ESLint runs once the M4-06 frontend package exists. M4-07.1, .4, .5 and .6 done (.6 without the evidence link, added in M4-09.4); status `in-progress`; Current state updated. Owner, dates and dependencies unchanged. |
| 2026-11-18 | juyuanjuyuan (owner; agent session) | modify | M4-07.2: `src/eval` (M4-02) added to the gated set, and the gate applies per gated stage (each >= 50%, hence the set too); decision "Gated set" recorded. M4-07.2, .8 and .9 done (PR #169). Current state updated. Owner, dates and dependencies unchanged. |
| 2026-11-19 | juyuanjuyuan (owner; agent session) | modify | M4-07.3 `in-progress`: the CI `system` job and `tests/system/` (the primary flow over HTTP through the frontend's proxy and directly against the API) built before the frontend exists; the Playwright half waits for M4-06 (PR #180). Owner, dates and dependencies unchanged. |
| 2026-11-20 | juyuanjuyuan (owner; agent session) | modify | M4-07.10 added after the Actions minutes ran out (assumption 1 failed): a draft PR is linted only, a Markdown-only change runs no `ci` job, and the Goal says so. M4-07.7 now requires `ci result` instead of the per-job checks. Owner, status, dates and dependencies unchanged. |
| 2026-11-23 | juyuanjuyuan (owner; agent session) | modify | M4-07.7 done: branch protection on `main` with `ci result` and `worklog-check` required (owner-approved; possible since the owner's GitHub Pro). Assumption 4 confirmed. Current state updated. Owner, status, dates and dependencies unchanged. |
| 2026-11-25 | juyuanjuyuan (owner; agent session) | modify | Current state, M4-07.9 and .10 rows, assumption 1 and the acceptance notes brought up to the GitHub runs since Pro (2026-11-23): job selection seen on GitHub, coverage refreshed (`docs/testing.md` section 4), the red run of 2026-11-14 and the secrets grep recorded (the M5-03 workflows that read the bucket through workload identity are named); stacked PRs get no check. Owner, status, dates and dependencies unchanged. |
| 2026-11-27 | juyuanjuyuan (owner; agent session) | modify | M4-07.10 fixed after PR #235 merged with ruff only: `scope` reads the live draft state, a draft's `ci result` is red (PR #237). Assumptions 2 and 5 confirmed. Current state updated. Owner, status, dates and dependencies unchanged. |
| 2026-11-27 | juyuanjuyuan (owner; agent session) | modify | M4-07.9: `serve.py`, the one gated module under 50%, is covered (99%) by `tests/predict/test_serve_run.py` (PR #238). Owner, status, dates and dependencies unchanged. |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | modify | M4-07.3 `done`: the Playwright browser test of the primary flow in the `system` job; Vitest in the frontend job (M4-07.1 row). Every task is `done` (M4-07.6's evidence link to the submitted commit's run stays with M4-09.4), so the plan is `done`; MS4 index and roadmap rows synced. Owner, dates and dependencies unchanged. |
