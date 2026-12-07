# Testing

How Claim Ledger is tested, how to run every test locally, what CI enforces, and what is not tested. Plan: M4-07
([`plans/milestone4/07-ci-and-testing.md`](plans/milestone4/07-ci-and-testing.md)); CI: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
Coverage numbers in section 4 are as of 2026-12-06 (M5-02.2, PR #276); the CI run summary of any later commit is the current source, and
the `testing-gaps` artifact of that run is the current list of untested code. Other numbers in this file are as of 2026-11-18 (PR #169) unless dated.

## 1. What runs where

| Workflow | Trigger | Jobs |
|---|---|---|
| `ci` (`ci.yml`) | every pull request to `main` (opened, pushed, reopened, marked ready for review), every push to `main`, manual; which jobs run depends on the change (below) | `scope`; `lint (ruff)`; `frontend (eslint, vitest)`; `test (<stage>)` x 10; `build image (api\|frontend)`; `system (sample stack, primary flow)`; `report`; `ci result` |
| `worklog-check` (`worklog-check.yml`) | every pull request to `main` | `scripts/check_worklog.py` on the PR's work log entries, then `pytest tests/scripts` |

- One `test` job per stage, each in that stage's own locked uv environment: `api`, `audit`, `eval`, `extract`, `ingest`, `predict`, `process`, `resolve`,
  `vertex` (`tests/vertex` in `deploy/vertex/pipeline`) and `scripts` (repo tooling, no stage environment).
- The `system` job starts the sample stack as `make run` does (extract replay -> resolve -> predict -> api -> frontend, built from the
  checkout, no credentials), waits for the api and frontend health checks, runs `tests/system/` with `SYSTEM_STACK=1`, prints the
  container logs if anything failed, and stops the stack (M4-07.3). Like the other heavy jobs it runs only when `scope` runs the full
  set (M4-07.10), and `ci result` judges it.
- The `report` job writes one table to the run's summary page: passed / failed / errors / skipped and line coverage per stage, the skip
  reasons, and the coverage gate of section 4. The JUnit and coverage XML of every stage are kept as run artifacts (`reports-<stage>`).
- **Which jobs run (M4-07.10, `scripts/ci_scope.py`).** The `scope` job reads the event and the changed files: a PR's changes against its
  base branch, or a push's range.
  - **Markdown only** (every changed path ends in `.md`): no other `ci` job runs, and `worklog-check` still does. Files under `docs/` that
    are not Markdown run everything: `tests/api` reads `docs/api/openapi.yaml`, which both API images copy, and `tests/resolve` reads
    `docs/evidence/m4/`.
  - **A draft PR** runs `lint (ruff)` only, and its `ci result` is red ("draft pull request: only ruff ran"), so a run that only linted
    can never satisfy branch protection. Marking it ready for review starts the full run, and every later push runs it again.
    Whether the PR is a draft is read through the API when `scope` runs; the event's own `draft` flag is used only if that read fails.
    The flag can be stale: PR #235 (2026-11-27) was pushed and marked ready seconds apart, its one run had `draft: true`, no
    `ready_for_review` run followed, and it merged with ruff only (fixed in PR #237). **A ready PR whose `ci result` still shows the
    draft message:** re-run the `ci` workflow (Actions tab, "Re-run all jobs"); the re-run reads the draft state again.
  - **Anything else**, including a change whose files cannot be determined, runs every job.
  - **`ci result`** is red when a job failed, was cancelled, or was skipped although `scope` ran it, and when a draft held the full run
    back. Branch protection on `main` (M4-07.7,
    since 2026-11-23) requires `ci result` and `worklog-check`, not the individual job checks: a skipped matrix job never reports its per-stage names, so requiring
    `test (api)` would block every Markdown-only PR.
  - Why: each push ran about 16 jobs, each billed at least a minute, and the account's Actions minutes ran out on 2026-11-20 (2,000 a
    month on GitHub Free, 3,000 on Pro).
- **What blocks a merge (M5-02.8, checked 2026-12-07).** Branch protection on `main` requires `ci result` and `worklog-check`
  (enforcement `non_admins`: a repository admin can still merge past them). `ci result` needs every job of `ci`, so a failing ESLint
  (`--max-warnings 0`), Vitest, Playwright browser test (`system`, headless Chromium), stage test, coverage gate or image build stops the
  merge. Example: CI run 47730766499 (PR #277): ESLint clean, Vitest 4 files / 43 tests passed, `system` 10 passed and 0 skipped.
- **A pull request into another branch** (a stacked PR) starts neither workflow, so it shows no check at all. Once its base branch is
  merged, change the base to `main` and push a commit (changing the base alone starts nothing); only then do `ci result` and
  `worklog-check` report, and branch protection lets it merge.
- **When CI cannot start** (minutes used up, or GitHub down), run the jobs' commands of section 5 on the PR's head commit. Write the
  commands, the commit and the passed and skipped counts in the PR's Verification, and re-run the jobs once CI is back.
- No job of `ci` or `worklog-check` reads the bucket, calls a paid API or uses a secret (`grep -rn "GOOGLE_APPLICATION_CREDENTIALS\|secrets\." .github/workflows`
  finds nothing). Images are built, never pushed. There is no deployment from CI before MS5.
- Two more workflows belong to the ML workflow (M5-03), not to testing: `ml-workflow.yml` (evaluate-only on pull requests that change
  `src/predict` or `deploy/vertex`, retraining on `main` and weekly) and `gcp-credentials.yml` (a read-only check of the identity). They
  read the bucket without a secret, through keyless workload identity federation with least-privilege service accounts
  (`docs/ci-credentials.md`); the grep above cannot see that, `grep -rn "id-token" .github/workflows` lists them.

### Containers and the jobs that test them (M5-02.1)

Course requirement C5.2 asks for unit tests across every container and integration tests against the exposed API on every pull request.
`scripts/check_containers_tested.py` finds every Dockerfile and every `docker-compose.yml` service that builds one and checks each
against its map: the CI job that tests the code the image runs must be in `ci.yml`, and its tests must exist.
`tests/scripts/test_containers_tested.py` runs it on the repository, so `test (scripts)` fails when an image is added without a test
job, and it checks that the table below is the script's output (`python3 scripts/check_containers_tested.py --markdown`).

<!-- containers:start -->
| Container (Dockerfile) | CI job that tests it | Tests | What it is |
|---|---|---|---|
| `deploy/cloudrun/Dockerfile` | `test (api)` | `tests/api` | API with the serving bundle baked in, for Cloud Run; same code as `src/api` |
| `deploy/gke/bundle.Dockerfile` | `test (api)` | `tests/api/test_bundle.py` | serving bundle only (no code), copied by the GKE api pod's init container (M5-01); the GKE api image is `deploy/cloudrun/Dockerfile --target code` |
| `deploy/refresh/Dockerfile` | `test (scripts)` | `tests/scripts/test_weekly_refresh.py` | weekly refresh (M5-04.9): the decisions of `scripts/weekly_refresh.py`; it runs the stages, whose jobs test their code; `refresh.sh` and `label_gate.py` themselves have no test |
| `deploy/versions.Dockerfile` | `test (scripts)` | `tests/scripts/test_data_versions.py` | `make versions` helper: runs `scripts/data_version_line.py` (compose `versions`) |
| `src/api/Dockerfile` | `test (api)` | `tests/api` | API (compose `api`); also built in CI and run by the `system` job |
| `src/audit/Dockerfile` | `test (audit)` | `tests/audit` | raw-layer audit |
| `src/extract/Dockerfile` | `test (extract)` | `tests/extract` | extraction sample replay (compose `extract`) |
| `src/extract/Dockerfile.run` | `test (extract)` | `tests/extract` | LLM extraction run with the Claude Code CLI |
| `src/frontend/Dockerfile` | `frontend (eslint, vitest)` | `src/frontend/src` | React frontend (compose `frontend`); also built in CI and run by `system` |
| `src/ingest/Dockerfile` | `test (ingest)` | `tests/ingest` | ingest (compose `ingest-edgar`, `ingest-market`) |
| `src/predict/Dockerfile` | `test (predict)` | `tests/predict` | predictor (compose `predict`) |
| `src/predict/Dockerfile.train` | `test (predict)` | `tests/predict` | training image of the Vertex AI pipeline (`steps.py`) |
| `src/process/Dockerfile` | `test (process)` | `tests/process` | processed layer (compose `process`) |
| `src/resolve/Dockerfile` | `test (resolve)` | `tests/resolve` | resolver (compose `resolve`) |
<!-- containers:end -->

**Integration tests against the exposed API:** the `system` job (above) starts the sample stack, which publishes the API on
`http://localhost:9000` and the frontend on `http://localhost:3000`, and `tests/system/test_stack.py` runs the checks of
`scripts/smoke_cloudrun.py` against both: every path of `docs/api/openapi.yaml` (`/v1/health`, `ready`, `version`, `companies`, a
company's `claims`, `ledger` and `peers`, `/v1/claims`, a claim and its `explanation`, `/v1/predict` by claim id and as a typed claim,
`calibration`, `ladder`), plus a malformed request (422) and an unknown claim (404) in the uniform error shape; `test_browser.py` repeats
the primary flow in headless Chromium. It runs on every pull request that is not a draft, and on every push to `main`.

## 2. Strategy

A test pyramid: many fast offline unit tests, fewer integration tests on committed fixtures, one system test of the primary user flow.

| Layer | What it means here | What exists today |
|---|---|---|
| **Unit** | Pure logic on inline or `tmp_path` fixtures: rules, parsers, feature builders, metrics, schema checks. Most tests. | Every stage. Examples: resolver predicates and period mapping (`tests/resolve/test_rule.py`), XBRL periods and Q4 = FY - 9M (`tests/process/test_xbrl.py`), point-in-time feature builders (`tests/predict/test_features.py`), SGML and t0 parsing (`tests/process/test_sgml.py`, `test_t0.py`). |
| **Integration** | Several modules together on a committed sample or a synthetic store: a CLI end to end, the API over a bundle, a pipeline chain. | API over a synthetic label store through FastAPI's `TestClient` and the OpenAPI contract test (`tests/api/`); label store build and publish on `data/sample/` with a fake `gcloud` (`tests/resolve/test_label_store*.py`); predictor chain prepare -> train -> evaluate -> export (`tests/predict/test_steps.py`); audit end to end on a synthetic raw state (`tests/audit/test_run.py`); the held-out entry point's guards in a temporary git repository with a synthetic label store and a fake `gcloud`, and a candidate written by the real `src/predict/predictor.py` scored end to end through it (`tests/eval/`); extraction replay of the committed sample (`tests/extract/test_replay.py`); Vertex pipeline compiles to the expected DAG (`tests/vertex/`). |
| **System** | The compose stack started in CI: wait for `/health`, run the primary user flow against the frontend, plus a direct API smoke test. | `tests/system/test_stack.py` in the CI `system` job (M4-07.3, first part): the primary flow (companies -> a company's claims -> its ledger -> one claim -> a prediction, and two bad requests) through the frontend's same-origin `/api` proxy and directly against the API, with the checks of `scripts/smoke_cloudrun.py`; the page and its client-route fallback; the proxy reaches this stack's API. `tests/system/test_browser.py` (M4-07.3, second part): the same flow in headless Chromium driven by Playwright: `/` opens a company's ledger (track record next to the peer base rate), the company picker and the metric filter, one claim and its detail page and back, the footer's disclaimer and versions, the error state and "Try again" while the API answers 502 (intercepted in the browser), an unknown claim and an unknown page; what the page shows is compared with the API's answer. Selectors are the frontend's stable hooks (headings, the claim links' accessible names, `role="alert"`, `data-testid="versions"`), so the test also passes on the redesign of PR #248. A failing browser test saves a screenshot to `reports/` (a CI artifact). |
| **Data-level** | Checks on a real local run (a finished `processed/` run, the raw cache). Not part of the pyramid and not coverage evidence. | `tests/process/test_run_outputs.py`, the raw-cache checks in `tests/process/test_revenue_rules.py`, two seed / manifest checks. They skip when the local data is absent, which is always the case in CI. |

Rules every test follows (AGENTS.md section 4, `skills/5-verify.md`):
- **Offline.** No GCS, no network, no LLM, no gitignored input. Outside services are replaced by fakes: an in-memory bucket or fake `gcloud`
  for publishing, fake SEC / WRDS clients in `tests/ingest` and `tests/audit`, a fake model runner for the extractor and the withdrawal
  classifier, synthetic XBRL periods for the LLM baseline.
- **A skipped test is not a passed test.** A test that needs local data skips with a reason; the reason is printed (`-rs`) and counted in the
  CI summary. Report the skipped count with every result.
- **The held-out set is never read by a test.** Fixtures that contain held-out rows put sentinel values in them (for example a realized value of
  `1e12`) and assert they are never used (`tests/predict/test_data.py`, `test_predictor.py`, `test_train.py`); `src.resolve.split.read_split`
  refuses held-out rows without `final_evaluation=True`.
- **Point in time.** Feature and label code is tested for leakage: nothing known after `t0` enters a feature (`tests/predict/test_features.py`,
  `test_baselines.py`, `test_train.py`), and resolution uses first-reported values (`tests/process/test_xbrl.py`, `tests/resolve/test_rule.py`).

## 3. Tools

| Tool | Version | Used for |
|---|---|---|
| Python | 3.13 (as in the images) | every stage |
| uv | 0.12.5 | one locked environment per stage (`src/<stage>/uv.lock`); `--frozen` in CI |
| pytest | from each stage's lockfile | all Python tests |
| pytest-cov / coverage.py | 7.1.0 / 7.17.1 | line coverage; overlaid with `--with` so no stage lockfile changes |
| FastAPI `TestClient` (httpx) | from `src/api/uv.lock` | API unit and integration tests |
| ruff | 0.17.5 | Python lint; rules in the root `ruff.toml` (pyflakes `F` plus pycodestyle `E4`, `E7`, `E9`, minus four style rules). It covers what Flake8 would check with those rules; Flake8 itself is not used. |
| Docker | runner default | builds the API and frontend images (no push) |
| ESLint 9, Vitest 2 | in `src/frontend/package.json` (M4-06, since 2026-11-29) | the React frontend's lint (`npm run lint`) and component tests (`npm test`, Testing Library + jsdom), both in the CI job `frontend (eslint, vitest)`; Vitest's JUnit is the `frontend` row of the summary table |
| Playwright (Python) | 1.65.2, headless Chromium (`PLAYWRIGHT_VERSION` in `ci.yml`, `PLAYWRIGHT` in the `Makefile`) | the browser part of the system test (`tests/system/test_browser.py`) |

**Lint rules** (`ruff.toml`): ruff's default set written out, `E4`, `E7`, `E9` (imports, statements, syntax) and `F` (pyflakes: unused
imports and variables, undefined names, f-strings without placeholders), so a ruff upgrade cannot change it silently. Ignored, because the
code base uses them on purpose and they have no correctness value: `E701`/`E702` (several statements on one line), `E731` (lambda
assignment), `E741` (the variable name `l`). Linted: `src/`, `tests/`, `scripts/`, `deploy/`. Excluded: `ingest_outputs/`, `docs/`, `out/`,
`data/` (one-off report scripts and evidence, not application code). Line length is not checked.

## 4. Coverage gate

**Gated set ("API and backend code"; the course asks for 50% in MS4 and 70% in MS5, C5.2):** `src/api`, `src/resolve`, `src/predict`, `src/eval` (M4-02), and
`src/selection` (M4-03, since 2026-11-29). These are the code that serves results and computes every verdict, prediction and
reported number. Measured but not gated: `src/ingest`, `src/process`, `src/extract` (inference-only preprocessing; its checks cover schema,
cache and parser behaviour), `src/audit`, `deploy/vertex/pipeline`, `scripts/`. MS5 decides whether they join (M5-02).

**Rule:** each gated stage's own tests (`tests/<stage>`) must reach **70% line coverage of `src/<stage>`**. pytest-cov enforces it with
`--cov-fail-under=70` in that stage's test job, so a stage under the gate fails CI. The total is rounded to a whole percent before the comparison
(coverage.py's rule), so 69.5% passes and 69.4% fails. Raised from 50% to 70% on 2026-12-06 (M5-02.2). A gate is never lowered to merge
(`skills/4-service-and-deploy.md` 4.3); a module that cannot be tested is listed in [`testing-gaps.md`](testing-gaps.md) with the reason.

**Adding a gated stage:** add its row to the `test` matrix in `ci.yml` with `gate: 70`, and add the stage to `--expect` and `--gated` in both
steps of the `report` job (`ci_report.py` and `testing_gaps.py`).

Current numbers (2026-12-06, M5-02.2, PR #276): the `ci.yml` test commands run locally (Linux, Python 3.13.18, pytest-cov 7.1.0) on
`main` at `c00a8a7` plus PR #276, not read from a CI run; the PR's own CI run confirms them at the 70% gate.

| Stage | Line coverage | Tests |
|---|---:|---:|
| api | 96.7% (1399/1446) | 371 passed |
| eval | 88.5% (3010/3403) | 311 passed, 1 skipped (the licensed trading cache) |
| predict | 84.4% (4792/5677) | 285 passed |
| resolve | 87.6% (3598/4106) | 615 passed |
| selection | 97.1% (300/309) | 21 passed |
| **gated set together** | **87.7% (13099/14941)** | |

Every gated stage is over 70%; the lowest is predict at 84.4%. The gate is per stage, not per module: the modules under 70% and the
functions no test reaches are listed, each with its reason, in [`testing-gaps.md`](testing-gaps.md) (generated by
`scripts/testing_gaps.py`, M5-02.3).

Reported only (same run): audit 88.3%, explain 58.1%, extract 71.1% (1 skipped), ingest 63.6%, process 60.5% (13 skipped), vertex 94.7%,
scripts 61.7% (1 skipped).

**`serve.py`, 2026-11-27 (PR #238):** 99% (270 of 271 statements), up from 39% after PR #232 added the consensus and price paths.
- The line left is the `if __name__ == "__main__"` call, which only the consensus child process runs.
- `tests/predict/test_serve_run.py` runs `t0_main` end to end, against a frozen A0 run that `predictor.main` makes on the synthetic
  label store of `test_m401.py`. The development rows must equal the frozen run's, and a tampered frozen prediction is refused.
- It runs `dynamic_main` on synthetic tables with a stub classifier (B2p, B2px) and patched consensus inputs (consensus-only
  model), and it tests the consensus child process and the CLI.
- Measured locally in a fresh environment with only the default dependency group, as CI installs it (no torch, no TabPFN):
  predict 84.6% (4788/5663), 285 passed, 0 skipped.

**`src/eval`, 2026-11-28 (PR #241, M4-04.4):** `sessions.py` (100%) and `trading_events.py` (99%) added with their tests (`tests/eval/test_sessions.py`,
`tests/eval/test_trading_events.py`); the stage is at 89.5% (1425/1593), 138 passed, measured locally with the CI command, not read from a CI run.
**2026-11-28 (PR #242, M4-04.9):** `trading_events.py` builds the rows of every scored family (99%, 436/441); the stage is at 90.0%
(1538/1709), 166 passed, 0 skipped, measured locally in the same way.
**2026-11-29 (M4-04.9, the calibration of `p_families`):** one test added (the constant `FAMILY_MODEL` against M4-15's selection and
bundle records); 167 passed, 0 skipped; coverage unchanged (no change under `src/eval/*.py`).
**2026-11-29 (PR #246, M4-04.5, .6, .7):** `trading_tests.py` (99%, 362/363) with `tests/eval/test_trading_tests.py` and
`tests/eval/test_trading_timing.py`; the stage is at 91.7% (1900/2072), 213 passed, 0 skipped, measured locally in the same way.
**2026-11-29 (PR #250, M4-04.8):** `tests/eval/test_trading_report.py` (5 tests) holds the report `docs/experiments/ms4-trading.md` to the
committed result files; no code under `src/eval` changed, so the stage stays at 91.7% (1900/2072), 218 passed, 0 skipped.
**2026-11-29 (PR #252, M4-04.9, variant V6):** `trading_tests.py` gains the pooled variant (99%, 382/383) with three tests; the stage is at
91.8% (1920/2092), 221 passed, 0 skipped, measured locally in the same way.
**2026-11-30 (branch `juyuanjuyuan/eval-m4-04-explore`, M4-04.10, PR #269):** `trading_lab.py` (94%, 933/997) with
`tests/eval/test_trading_lab.py` (64 tests, synthetic data); the stage is at 92.4% (2853/3089), 285 passed, 0 skipped, measured
locally in the same way after the confirmation batch. The data-level test compares the lab's full local cache with the committed
V6b numbers; that cache holds licensed returns and outcomes of 2023 and 2024, was deliberately not on disk while the search ran
(the test then skips), and was rebuilt for the batch. On a machine without it the count is 284 passed, 1 skipped.
**2026-11-30 (branch `juyuanjuyuan/eval-m4-04-heldout-families`, M4-04.9 (c), PR #269):** `trading_events.py` builds the held-out rows of
M4-15's bundle (99%, 516/523) and `trading_tests.py` gains `--families-only` (99%, 386/387), with tests on synthetic data (the one
held-out read of the predicates, A0's rows unchanged, the inputs that stop the build, the run-once guard) and a data-level test of the
committed `families_heldout/` table; `tests/resolve/test_split.py` allows the module's read under ADR-0043. With main's PR #261 merged
in (`family_scorers.py`), the stage is at 89.2% (3034/3403), 312 passed, 0 skipped, measured locally in the same way.

## 5. Run the tests locally

Prerequisites: `uv` 0.12.5 (it installs Python 3.13 when needed) and Docker for the image builds. Run everything from the repository root.

Everything at once (each stage in its environment, no coverage):

```bash
make test
```

One stage exactly as CI runs it (replace `api` by `audit`, `eval`, `extract`, `ingest`, `predict`, `process` or `resolve`; drop `--cov-fail-under`
for a stage outside the gated set):

```bash
uv run --project src/api --frozen --with pytest-cov==7.1.0 python -m pytest tests/api -q -rs --cov=src/api --cov-report=term-missing --cov-fail-under=50
```

The system test (Docker running): start the sample stack, run `tests/system/` against it, stop it. Without `SYSTEM_STACK=1` the ten
tests skip with that reason. The browser part needs Playwright's Chromium once:

```bash
uv run --no-project --with playwright==1.65.2 python -m playwright install chromium
```

```bash
make run
```

```bash
make system-test
```

```bash
make down
```

The Vertex pipeline definition and the repo tooling:

```bash
uv run --project deploy/vertex/pipeline --frozen --with pytest-cov==7.1.0 python -m pytest tests/vertex -q -rs --cov=deploy/vertex/pipeline
```

```bash
uv run --no-project --with pytest --with pyyaml --with pytest-cov==7.1.0 python -m pytest tests/scripts -q -rs --cov=scripts
```

Lint with the CI rules:

```bash
uvx ruff@0.17.5 check
```

Which `ci` jobs would run for your branch (what the `scope` job decides; `--live-draft true` for a draft PR; in CI that value is the
PR's `draft` field read through the API, and `--draft` is the event's flag, used only when the live value is empty):

```bash
python3 scripts/ci_scope.py scope --event pull_request --live-draft false --base origin/main
```

The work log check CI runs on a pull request:

```bash
python3 scripts/check_worklog.py --base origin/main
```

The two images (no push):

```bash
docker build -f src/api/Dockerfile -t claimledger-api:local .
```

```bash
docker build -f src/frontend/Dockerfile -t claimledger-frontend:local .
```

The CI summary table from local reports (write `--junitxml=reports/junit-<stage>.xml --cov-report=xml:reports/coverage-<stage>.xml` in the
pytest commands above first):

```bash
python3 scripts/ci_report.py reports --expect api,eval,predict,resolve --gated api,eval,predict,resolve --gate 50
```

Two cautions:
- Coverage data goes to `.coverage` in the current directory. Do not run two stages with `--cov` in parallel from the same directory (their
  data mixes and the percentages are wrong); run them one after another, or give each its own `COVERAGE_FILE=.coverage.<stage>`.
- Data-level tests run on your machine when you have the local data (a finished processed run in `ingest_outputs/processed_local/`, the raw
  cache), so your passed and skipped counts can differ from CI's. That is expected; CI's counts are the ones that hold on a clean checkout.

## 6. Reproduce a CI failure

1. Open the failed job on the PR's Checks tab. The `report` job's summary names the stage; the job log has the pytest or ruff output.
   The `reports-<stage>` artifact holds that stage's JUnit and coverage XML.
2. Run that job's command from section 5 on the same commit. `--frozen` uses exactly the lockfile CI used; if `uv` says the lockfile is out of
   date, the PR changed `pyproject.toml` without `uv lock`.
3. If it passes locally but fails in CI, the test probably reads a file that exists only on your machine. Reproduce on a clean checkout, which
   has no gitignored inputs, as on a runner:

   ```bash
   git clone --quiet . "$(mktemp -d)/claimledger" && cd "$_" && make test
   ```

4. A coverage-gate failure prints `FAIL Required test coverage of 70% not reached`. Add tests for the modules the `--cov-report=term-missing`
   output shows; do not lower the gate.
5. `worklog-check` failures are about the work log entry (`docs/worklog/README.md`): run `scripts/check_worklog.py` as above. It also runs
   `tests/scripts`, which checks every committed work log file, so a `refs:` path that does not exist on `main` fails it.

## 7. Fixtures policy

- Prefer inline fixtures or files written to `tmp_path` inside the test. Shared builders go in that stage's `tests/<stage>/conftest.py`.
- Larger committed inputs, each small and documented:
  - `data/sample/`: five companies' processed tables and extraction records (`SAMPLE.json` says what they cover and what they do not); the
    API sample stack, the resolver and the label-store tests read it.
  - `tests/process/fixtures/`, `tests/extract/fixtures/`: hand-made documents and adjudicated regression cases.
  - `tests/resolve/snapshots/sample_labels.csv`: the expected verdicts on the sample; regenerate only on purpose and say why in the work log.
- No real secrets, no `.env`, no bucket paths that a test would write to. Publishing code is tested against a fake bucket.
- Held-out rows in a fixture carry sentinel values and the test asserts they are never read (section 2).
- A test that needs local data must skip with a reason that says what is missing and how to produce it.

**Test data policy (M5-02.7, checked 2026-12-07).**
- The `ci` and `worklog-check` workflows read only what is in the checkout: the fixtures above, `data/sample/` and the committed evidence.
  None of their jobs reads the bucket, calls a paid API or holds a credential: `grep -rn "id-token\|credentials_json\|gcloud\|gsutil\|gs://"
  .github/workflows/ci.yml .github/workflows/worklog-check.yml` finds nothing. These two are the checks that branch protection requires.
- Two other workflows read the bucket, through keyless workload identity federation (`docs/ci-credentials.md`), and neither is required
  for a merge: `ml-workflow.yml` (M5-03; on a pull request that changes `src/predict` or `deploy/vertex` it evaluates the candidate as
  `gha-eval`, which holds only `roles/storage.objectViewer`; on `main` and weekly it starts the Vertex AI pipeline as `gha-retrain`) and
  `gcp-credentials.yml` (it checks that `gha-eval` can read and fails if it could write).

## 8. What is not tested

Honest list. The modules and functions without tests, per stage and each with its reason, are generated from the coverage data into
[`testing-gaps.md`](testing-gaps.md) (M5-02.3, 2026-12-06; reasons in `testing-gaps-reasons.toml`); the CI `report` job writes the same list
for every full run (artifact `testing-gaps`). The rest of this section is what line coverage does not measure.

- **Frontend:** the React app (M4-06, 2026-11-29) has 16 Vitest component tests (`cd src/frontend && npm test`: ledger with peer rate,
  filters, empty / error / retry, claim detail, withheld estimate, 404); ESLint and Vitest run in CI (2026-11-30). No coverage is measured
  for the frontend, and no test checks layout, contrast or keyboard use.
- **System test in a browser:** the CI `system` job runs the primary flow over HTTP and in headless Chromium (`tests/system/`, since
  2026-11-30), on one browser and one desktop viewport; the API's failure is simulated in the browser, not by stopping the container. Only the sample profile
  runs; the label-store bundle the deployed API serves is tested in `tests/api`, not as a running stack. The cold run on a clean machine is M4-09.
- **Skipped in CI (16):** 8 process data-level checks (no finished processed run), 5 revenue-selection checks (no raw cache), 1 extract check
  (no `proc_20261002_r2` seed file), 1 scripts check (no `proc_20261123_r1/manifest.json`), 1 eval check (no full cache of the trading lab,
  licensed rows). They run only on a machine with that local data (counts of 2026-12-06).
- **Live services:** no test calls GCS, SEC, WRDS, the Claude CLI, Vertex AI or a deployed Cloud Run service; fakes stand in for them.
  `scripts/smoke_cloudrun.py`'s checks run in CI against the sample stack (`tests/system/`), not against a deployment.
- **Modules and functions without tests:** [`testing-gaps.md`](testing-gaps.md) (replaces the per-module lists of 2026-11-18).
- **Vertex AI pipeline:** compiled and its DAG checked; never executed in CI.
