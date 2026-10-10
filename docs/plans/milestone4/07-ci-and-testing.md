---
title: GitHub Actions CI (build, lint, test, coverage) and the automated test suite with its documentation
plan_id: M4-07
milestone: 4
stage: mlops
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-27
depends_on: [M2-01]
course_reqs: [C4.3, C4.4, C4.5]
proposal_refs: ["team proposal MS4: CI on GitHub Actions; >= 50% test coverage", "skills/4-service-and-deploy.md 4.3"]
created: 2026-10-08
updated: 2026-10-09
---

# M4-07 CI and automated testing

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
Every push and pull request builds the images, lints the code, runs unit, integration and system tests, and reports results and coverage; coverage on the API and backend code is at least 50% and enforced; the test strategy and the local commands are documented. CI needs no GCS or cloud credentials.

## Requirement trace
- C4.3: build, lint and test on every commit or PR with GitHub Actions or similar; CD excluded. C4.4: unit, integration and system tests for APIs and frontend, run in CI, **coverage >= 50%** for API and backend code, reported in CI. C4.5: testing strategy, tools, how to run locally.
- `skills/4-service-and-deploy.md` 4.3: add test, lint and image-build jobs per stage; no GCS in jobs unless a least-privilege identity exists (ask before creating it); never lower a threshold to merge. `skills/5-verify.md` 5.2: unit tests run offline.

## Current state (as of 2026-10-08)
- One workflow: `.github/workflows/worklog-check.yml` (work log check + its own tests). `tests/process/` has 68+ tests with data-level tests that skip when no local processed run exists; `tests/scripts/` tests the checker. No lint configuration, no coverage configuration, no image build in CI.
- `src/process` and `src/ingest` use `uv`; the others will by MS2/MS3. `gh` is not installed on the owner's machine.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-07.1 | CI skeleton by **Mon 2026-11-16**: `ci.yml` on `pull_request` and `push` to `main`: a matrix over stages doing `uv sync --frozen` and `pytest`; Python lint with ruff or flake8 (course examples: Flake8) configured in each `pyproject.toml`; ESLint for the frontend; keep `worklog-check` | `.github/workflows/ci.yml` | none until merged (workflows run on GitHub) | todo |
| M4-07.2 | Define "API and backend code" for the coverage gate in `docs/testing.md`: `src/api`, `src/resolve`, `src/predict`, `src/selection` (ingest / process / extraction inference are measured and reported but not gated until MS5 decides); gate = 50% line coverage on that set via `pytest --cov` and `--cov-fail-under`. Extraction checks cover schema/cache/parser behavior; no extract-training module is planned | `docs/testing.md`, config | none | todo |
| M4-07.3 | Test layers: **unit** (pure logic; inline fixtures), **integration** (API with the sample parquet and a tiny model; resolver on a fixture processed run), **system** (compose stack in CI: wait for health, run an end-to-end test of the primary user flow against the frontend with Playwright and a direct API smoke); all offline, no GCS | `tests/` per stage; `tests/system/` | none | todo |
| M4-07.4 | Skipped tests: the CI summary prints passed / failed / **skipped** counts per stage (reporting only; no budget that fails the run); data-level tests that need a local processed run are marked and listed (they do not count as coverage evidence) | CI summary step | none | todo |
| M4-07.5 | Build step in CI (no push): the images of the two deployables, the API and the frontend, build from a clean checkout (the page asks CI to automate "building"); no layer-cache tuning or size reporting required | job | none | todo |
| M4-07.6 | Results reported on each PR: job summary with test counts and coverage per stage and the coverage XML as an artifact (the page asks for coverage reports in CI); no comment bot or badge; link to the latest run in `docs/evidence/ms4/` | CI config | none | todo |
| M4-07.7 | Branch protection on `main` with the required checks (`worklog-check`, `ci`); this is a repository setting for the owner/admin. Ask first | setting | **[SIDE EFFECT]** repo settings change; owner approves | todo |
| M4-07.8 | `docs/testing.md`: strategy (pyramid), tools (pytest, pytest-cov, FastAPI test client, Vitest, Playwright, ruff / flake8, ESLint), how to run each layer locally with exact commands, how to reproduce a CI failure, fixtures policy, what is not tested (the honest list; M5-02 needs it) | doc | none | todo |
| M4-07.9 | Fill the gaps the coverage report shows in the gated set until >= 50% (raise toward 70% for MS5 as tests land in M4-05 and M4-06); record the number per module | tests | none | todo |

M4-07.3 uses versioned cached extraction/ordinary-LLM baseline responses and a tiny trained outcome predictor for offline integration. Test the structured-claim -> numerical prediction -> separate XBRL scoring flow, unit/target validation and absence of future outcome fields in inputs. No extractor training job or paid provider call runs in CI (ADR-0005).

## Acceptance
- A green CI run on the submitted commit; the run link is in `docs/evidence/ms4/`; the same commands pass locally (`docs/testing.md`).
- A deliberately failing test or lint error turns the run red (shown once on a throwaway branch and recorded).
- Coverage table per module; the gated set is >= 50%; skipped counts are shown, not hidden.
- Nothing in CI reads the bucket or needs a secret: `grep -rn "GOOGLE_APPLICATION_CREDENTIALS\|secrets\." .github/workflows` shows only what is intended.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | GitHub Actions minutes suffice (the repo is public or on a plan with minutes) | repository settings; first runs |
| 2 | The compose stack with the sample profile starts inside a GitHub runner within a few minutes | first system-test run; use a smaller sample if not |
| 3 | `src/process` tests that need a local run do not block CI | they skip; the skipped count in the summary makes that visible |
| 4 | The owner can enable required checks | M4-07.7 |
| 5 | The sample fixture is in the repo (M2-01.4) | `ls data/sample` |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Linter | ruff; flake8 | ruff configured with the same rules, and flake8 named in the docs only if the TF insists | the course lists Flake8 as an example, any linter is accepted |
| Gated set | API + resolve + predict + selection; API only; everything | the first | defines what 50% (and later 70%) means |
| System-test tool | Playwright; Cypress; Selenium | Playwright | one dependency, runs headless in CI |
| Fail on skipped budget | yes; report only | report only | the counts are still printed |

## Risks and fallbacks
- Flaky system tests waste days: keep them to the single primary flow and make them deterministic with the sample data.
- Coverage below 50% in the last week: the cheapest gains are contract and error-path tests in `src/api` and table-driven resolver tests.
- Lowering a threshold to merge is not allowed (`skills/4`). If a module cannot be tested, it is listed in `docs/testing.md` with the reason.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
| 2026-10-09 | juyuanjuyuan (Codex; owner-directed follow-up) | modify | Remove residual extract-training scope; offline CI exercises cached LLM preprocessing and the sole trained numerical outcome predictor without changing coverage thresholds. |
