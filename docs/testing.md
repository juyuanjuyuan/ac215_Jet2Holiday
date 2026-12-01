# Testing

How Claim Ledger is tested, how to run every test locally, what CI enforces, and what is not tested. Plan: M4-07
([`plans/milestone4/07-ci-and-testing.md`](plans/milestone4/07-ci-and-testing.md)); CI: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
Coverage numbers in section 4 are as of 2026-11-25 (`main` at d8c647f, CI run 45538807745); the CI run summary of any later commit is the
current source. Other numbers in this file are as of 2026-11-18 (PR #169) unless dated.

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

**Gated set ("API and backend code", the course's 50% requirement):** `src/api`, `src/resolve`, `src/predict`, `src/eval` (M4-02), and
`src/selection` (M4-03) as soon as its directory exists. These are the code that serves results and computes every verdict, prediction and
reported number. Measured but not gated: `src/ingest`, `src/process`, `src/extract` (inference-only preprocessing; its checks cover schema,
cache and parser behaviour), `src/audit`, `deploy/vertex/pipeline`, `scripts/`. MS5 decides whether they join (M5-02).

**Rule:** each gated stage's own tests (`tests/<stage>`) must reach **50% line coverage of `src/<stage>`**. pytest-cov enforces it with
`--cov-fail-under=50` in that stage's test job, so a stage under the gate fails CI. The total is rounded to a whole percent before the comparison
(coverage.py's rule), so 49.5% passes and 49.4% fails. The target rises toward 70% for MS5. A gate is never lowered to merge
(`skills/4-service-and-deploy.md` 4.3); a module that cannot be tested is listed in section 7 with the reason.

**Adding a gated stage:** add its row to the `test` matrix in `ci.yml` with `gate: 50`, and add the stage to `--expect` and `--gated` in the
`report` job.

Current numbers (CI run [45538807745](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/45538807745), the push of `main` at
d8c647f, 2026-11-25; read from each test job's `--cov-report=term` output, not rerun locally):

| Stage | Line coverage | Tests | Modules |
|---|---:|---:|---|
| api | 96.1% (878/914) | 242 passed | `bundle.py` 94%, `main.py` 97%, `rows.py` 100% |
| eval | 85.9% (1025/1193) | 62 passed | `candidates.py` 92%, `dynamic_scorers.py` 57%, `heldout.py` 95%, `preprocessing.py` 98%, `scoring.py` 97% |
| predict | 83.0% (4350/5240) | 253 passed | `b2select.py` 75%, `baselines.py` 98%, `between.py` 72%, `ci.py` 62%, `consensus.py` 62%, `data.py` 98%, `dataset.py` 94%, `dynamic.py` 77%, `families.py` 96%, `features.py` 100%, `freeze.py` 69%, `groupb.py` 94%, `llm.py` 82%, `metrics.py` 100%, `models.py` 99%, `points.py` 66%, `predictor.py` 97%, `price.py` 96%, `publish.py` 85%, `run.py` 96%, `seedcheck.py` 96%, **`serve.py` 40%**, `stacks.py` 65%, `steps.py` 88%, `train.py` 95%, `variants.py` 50%, `xguide.py` 84% |
| resolve | 87.7% (3601/4106) | 614 passed | `check.py` 92%, `coverage.py` 92%, `d6_counts.py` 85%, `label_store.py` 98%, `lineage.py` 80%, `non_numeric_pilot.py` 82%, `nongaap_feasibility.py` 86%, `nongaap_pilot.py` 83%, `other_counts.py` 87%, `rule.py` 98%, `rule_capex.py` 99%, `rule_gm.py` 88%, `run.py` 97%, `source_verdicts.py` 98%, `split.py` 97%, `tiers.py` 70%, `withdrawal_classify.py` 76%, `withdrawal_scan.py` 92%, `withdrawn.py` 100% |
| **gated set together** | **86.0% (9854/11453)** | | |

Every gated stage is over the gate. The gate is per stage, not per module. In this run one module was under 50%,
`src/predict/serve.py` at 40%; it has been covered since PR #238 (see below). `variants.py` (50%) and `eval/dynamic_scorers.py` (57%)
are close to the gate and are the next gaps for M5-02's 70% target. Since 2026-11-18
eval went from 94.8% to 85.9% (`dynamic_scorers.py`, PR #221) and predict from 85.9% to 83.0% as modules were added (1,755 to 5,240
statements). The held-out protocol's code freeze of `src/eval`, `src/predict` and `src/resolve/split.py` ended on 2026-11-26, when its
last candidate had run (M4-02); since then `tests/eval` checks the run records instead.

Reported only (same run): audit 88.3%, extract 71.1% (1 skipped), ingest 63.6%, process 60.5% (13 skipped), vertex 94.7%, scripts 54.0%
(1 skipped).

**`serve.py`, 2026-11-27 (PR #238):** 99% (270 of 271 statements), up from 39% after PR #232 added the consensus and price paths.
- The line left is the `if __name__ == "__main__"` call, which only the consensus child process runs.
- `tests/predict/test_serve_run.py` runs `t0_main` end to end, against a frozen A0 run that `predictor.main` makes on the synthetic
  label store of `test_m401.py`. The development rows must equal the frozen run's, and a tampered frozen prediction is refused.
- It runs `dynamic_main` on synthetic tables with a stub classifier (B2p, B2px) and patched consensus inputs (consensus-only
  model), and it tests the consensus child process and the CLI.
- Measured locally in a fresh environment with only the default dependency group, as CI installs it (no torch, no TabPFN):
  predict 84.6% (4788/5663), 285 passed, 0 skipped. The table above stays the 2026-11-25 CI run until the next refresh.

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
**2026-11-30 (branch `juyuanjuyuan/eval-m4-04-explore`, M4-04.10, no PR yet):** `trading_lab.py` (94%, 933/997) with
`tests/eval/test_trading_lab.py` (64 tests, synthetic data); the stage is at 92.4% (2853/3089), 285 passed, 0 skipped, measured
locally in the same way after the confirmation batch. The data-level test compares the lab's full local cache with the committed
V6b numbers; that cache holds licensed returns and outcomes of 2023 and 2024, was deliberately not on disk while the search ran
(the test then skips), and was rebuilt for the batch. On a machine without it the count is 284 passed, 1 skipped.
**2026-11-30 (branch `juyuanjuyuan/eval-m4-04-heldout-families`, M4-04.9 (c), no PR yet):** `trading_events.py` builds the held-out rows of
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

4. A coverage-gate failure prints `FAIL Required test coverage of 50% not reached`. Add tests for the modules the `--cov-report=term-missing`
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

## 8. What is not tested

Honest list as of 2026-11-18; M5-02 works from it.

- **Frontend:** the React app (M4-06, 2026-11-29) has 16 Vitest component tests (`cd src/frontend && npm test`: ledger with peer rate,
  filters, empty / error / retry, claim detail, withheld estimate, 404); ESLint and Vitest run in CI (2026-11-30). No coverage is measured
  for the frontend, and no test checks layout, contrast or keyboard use.
- **System test in a browser:** the CI `system` job runs the primary flow over HTTP and in headless Chromium (`tests/system/`, since
  2026-11-30), on one browser and one desktop viewport; the API's failure is simulated in the browser, not by stopping the container. Only the sample profile
  runs; the label-store bundle the deployed API serves is tested in `tests/api`, not as a running stack. The cold run on a clean machine is M4-09.
- **Skipped in CI (15):** 8 process data-level checks (no finished processed run), 5 revenue-selection checks (no raw cache), 1 extract check
  (no `proc_20261002_r2` seed file), 1 scripts check (no `proc_20261104_r1/manifest.json`). They run only on a machine with that local data.
- **Live services:** no test calls GCS, SEC, WRDS, the Claude CLI, Vertex AI or a deployed Cloud Run service; fakes stand in for them.
  `scripts/smoke_cloudrun.py`'s checks run in CI against the sample stack (`tests/system/`), not against a deployment.
- **Gated set, under 75% per module:** `src/predict/variants.py` 50% and `predictor.py` 60% (their CLI `main` functions, which run the whole
  research pipeline on real label stores; the functions they call are tested), `src/resolve/tiers.py` 70% and `nongaap_pilot.py` 72%.
- **Outside the gated set, under 50% per module:**
  - `src/process`: the stage drivers and I/O (`run.py`, `stage_text.py`, `stage_qc.py`, `sections.py`, `seed.py`, `coverage.py`,
    `fetch_raw.py` 0%; `stage_xbrl.py`, `stage_clean.py`, `filings.py`, `gcs.py`, `manifest.py`, `upload.py`, `qc_checks.py`,
    `qc_revenue_audit.py` 13-47%). Their logic is tested in the rule modules; the drivers are checked by the data-level tests on a real run.
  - `src/extract`: the few-shot example tools (`examples/check.py`, `review.py`, `select.py`, `show.py`) and `trial/doc_text.py`, 0%; one-off
    tools of M2-04 and the trial.
  - `src/ingest/rebuild_manifest.py`, 33%.
  - `scripts/`: `d25_check_2015_filers.py`, `extract_repro_cache.py`, `smoke_cloudrun.py` 0%, `d25_shards.py` 30%, `d25_draw.py` 40%.
    `make_sample.py` and `make_sample_extractions.py` show 0% in the scripts job but are tested in `tests/process` and `tests/resolve`, whose
    coverage counts only their own stage.
- **Vertex AI pipeline:** compiled and its DAG checked; never executed in CI.
