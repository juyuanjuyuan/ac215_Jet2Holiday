# ac215_Jet2Holiday

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings, turn each into a machine-resolvable claim,
resolve it against later-reported XBRL facts, and predict open claims with calibrated uncertainty.

**Not investment advice. A missed claim is not an accusation of bad faith.** The track records count resolved claims per company,
metric family and horizon, next to a peer rate; there is never a single company-level score.

Live API (Milestone 3): https://claimledger-api-y4o5dixf6a-uc.a.run.app/docs (the root `/` is not a route).

## Architecture

![Claim Ledger architecture: data, models, product and operations layers](docs/design/architecture.png)

Four layers: **data** (ingest SEC filings into the write-once `raw/` layer, process them into `processed/<run id>`), **models**
(LLM few-shot extractor -> resolver against first-reported XBRL -> label store -> outcome predictor, with the baselines used for evaluation only),
**product** (API and web app, track records, selection correction, explanation; trading test and recommendation are research-only extensions),
and **operations** (incremental updates, retraining on Vertex AI, a promotion gate, serving on Cloud Run and later GKE, CI/CD).
Source: [`docs/design/architecture.pdf`](docs/design/architecture.pdf). The status dots are a snapshot taken when the diagram was added
(2026-10-28); the current state of each stage is in [`docs/STATUS.md`](docs/STATUS.md), and the stage contracts are in
[`docs/architecture.md`](docs/architecture.md).

## What changed since Milestone 2

| Area | Milestone 2 (2026-10-20) | Milestone 3 (2026-11-12) | Where |
|---|---|---|---|
| Companies | the 50 largest Nasdaq companies of 2015 | **350**: the 50 plus 300 drawn by a fixed rule (D25, keyed by CIK, delisted companies kept); all 350 in the current processed run `proc_20261122_r1` (none held; 7 periods quarantined, ADR-0046) | [ADR-0020](docs/decisions/ADR-0020-d25-add-300-companies.md), [STATUS](docs/STATUS.md) |
| Extraction | `ext_doc_v1` over the 50 | the same frozen extractor over the new companies: `ext_doc_v1_d25` (5 shards) and `ext_doc_v1_d25b` (41 companies a later processed run brought back); since 2026-11-12 it also runs in a container (`src/extract/Dockerfile.run`) with each operator's own Claude credential | [`src/extract/`](src/extract/README.md), [M3-02 plan](docs/plans/milestone3/02-llm-batch-extraction.md) |
| Labels | resolver v0 verdicts (`labels/resolve_v0`) | a **label store** `labels_20261106_r1` over all three extraction runs: one shared issue-date split with the purge and a held-out guard, claim lineage, tiers | [`src/resolve/`](src/resolve/README.md), [label coverage](docs/experiments/ms3-label-coverage.md) |
| Outcome model | baselines only (M2-09) | **predictor v0**: one LightGBM quantile model per level 0.05 ... 0.95 on the surprise against the guidance midpoint, split-conformal (CQR) 80% intervals per claim kind | [ADR-0028](docs/decisions/ADR-0028-outcome-predictor-target-and-architecture.md), [results](docs/experiments/ms3-predictor.md) |
| Training | local only | **Vertex AI** custom job and a four-step pipeline (leakage gate, train, quality gate, export), tracked in **W&B**, reproduced within 1e-6 | [`deploy/vertex/`](deploy/vertex/README.md) |
| Serving | API and page in the local Docker stack | API contract v1 (OpenAPI, 1.1.0) on **Cloud Run**, public read-only, serving the label store and the v0 predictions; Cloud Logging; scripted redeploy and rollback, run once by a second person | [`deploy/cloudrun/`](deploy/cloudrun/README.md), [ADR-0021](docs/decisions/ADR-0021-api-contract-v1.md), [ADR-0024](docs/decisions/ADR-0024-d11-public-read-only-api-ms3.md) |

Results in one line (development, rolling folds 2019-2024, 2,501 test claims at 131 companies): the forecast's median absolute error
is 4.38 against 4.63 for the guidance midpoint (-0.26 [-0.46, -0.08]) with 80% intervals covering 0.80; its probability of the claim
being met is **no better than the base rate** (Brier 0.159 against 0.163, interval spanning zero), so the API shows the base rate as the
probability. Details and caveats: [`docs/experiments/ms3-predictor.md`](docs/experiments/ms3-predictor.md).

## Reproduce a training run

Full runbook: [`deploy/vertex/README.md`](deploy/vertex/README.md). Prerequisites: Docker, `uv`, the Google Cloud CLI logged in to
project `ac215-508218` (`gcloud auth login --update-adc`), and for tracking `wandb login`.

Local, from a clean checkout of the recorded run's commit (downloads the label store, about 12 MB):

```bash
git checkout 616523332004
gcloud storage cp -r gs://claimledger/labels/labels_20261106_r1 ingest_outputs/labels_cache/
WANDB_MODE=disabled uv run --project src/predict python -m src.predict.train \
  --labels ingest_outputs/labels_cache/labels_20261106_r1/labels.parquet --out out/repro_1 --seed 20261017
```

Compare `out/repro_1/metrics.json` with `gs://claimledger/models/pipe_20261109_044759_616523332004/metrics.json` (tolerance 1e-6 on
every metric). The M3-04 predictor itself (with the processed run and the extraction records as inputs) is run with
`python -m src.predict.predictor`; the command and its inputs are in [`src/predict/README.md`](src/predict/README.md).

On Vertex AI (one custom job; image tag = the last commit that changed `src/predict`, `src/resolve` or `src/process`):

```bash
deploy/vertex/train.sh check     # read-only: login, API, repository, label store, models/
make train-vertex                # [SIDE EFFECT] build, push the training image, submit one custom job (CPU, 30-minute limit)
deploy/vertex/train.sh status <job>
deploy/vertex/train.sh sync <RUN_ID>   # download models/<RUN_ID>/ and upload its W&B run
```

Every run records its config, seed, label store, processed run, code commit and metrics (`run_record.json`, W&B project `claimledger`).
Budget: USD 10 for all Vertex jobs in MS3, every submission confirmed by the M3-03 owner ([ADR-0026](docs/decisions/ADR-0026-tracker-and-vertex-training-budget-ms3.md)).

## Reproduce the extraction

The LLM extraction runs in `src/extract/Dockerfile.run`. The image contains the Claude Code CLI (2.1.321, pinned), the runner, and the
frozen prompts and examples. It contains no credential and needs no bucket access. Use your own Claude credential: an Anthropic API key
or a token from `claude setup-token`. Set it in your shell and never commit it. The config `extraction_sample.yaml` is `ext_doc_v1`'s
extractor (the same model `claude-sonnet-5-5`, effort, flags, prompts and examples). It runs on three filings of the committed sample,
whose `ext_doc_v1` records are in `data/sample/extractions/`.
```bash
docker build --platform linux/amd64 -f src/extract/Dockerfile.run --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t claimledger-extract-run .
export ANTHROPIC_API_KEY=...        # or: export CLAUDE_CODE_OAUTH_TOKEN=... (from `claude setup-token`)
docker run --rm --platform linux/amd64 -e ANTHROPIC_API_KEY -e CLAUDE_CODE_OAUTH_TOKEN \
  -v "$PWD/out/extract_repro:/app/ingest_outputs/extractions" \
  claimledger-extract-run --config src/extract/config/extraction_sample.yaml run --shard 1 --pilot --limit 1   # about USD 0.3
docker run --rm --platform linux/amd64 -v "$PWD/out/extract_repro:/app/ingest_outputs/extractions:ro" --entrypoint uv \
  claimledger-extract-run run --project src/extract --no-sync python -m src.extract.repro_compare
```
`repro_compare` makes three checks:
- the run used `ext_doc_v1`'s exact prompts (by sha256);
- every record passes schema v0;
- the propositions equal `ext_doc_v1`'s on metric, period, comparison, direction and magnitude.

An LLM run is not byte-identical, so ids, order and wording are not compared.

Recorded on 2026-11-12: Apple's 8-K of 2016-01-26 gave 5 records, and all 5 matched `ext_doc_v1`. The run took 11 s and cost USD 0.28
([evidence](docs/evidence/ms3/extract_container_repro.txt)). Full batches run the same way, with the processed-run cache mounted at the
config's `cache_dir` ([`src/extract/README.md`](src/extract/README.md)).

## Run the ML pipeline

Vertex AI Pipeline (KFP), four steps in the training image: **prepare** (leakage gate: no claim issued or outcome reported on or after
2025-01-01, development rows only), **train**, **evaluate** (quality gate against the baselines), **export** (create-only to
`gs://claimledger/models/<RUN_ID>/`).

```bash
deploy/vertex/train.sh pipeline-compile   # offline: out/vertex/pipeline.json
deploy/vertex/train.sh pipeline-submit    # [SIDE EFFECT] one pipeline run
```

Recorded runs, with their W&B ids, and the pipeline graph: [`deploy/vertex/README.md`](deploy/vertex/README.md) and
`docs/evidence/ms3/m3-04_vertex_pipeline_graph.png`.

The data pipeline before training (ingest -> process -> extract -> resolve -> label store) runs stage by stage from each stage's
README; locally, the committed five-company sample runs end to end in containers:

```bash
make run     # needs only Docker and make: extract (replay) -> resolve -> predict -> api :9000 -> frontend :3000
make down
```

What each container reads and writes: [`docs/pipeline.md`](docs/pipeline.md). Setting up a machine: [`docs/setup.md`](docs/setup.md).

## Deploy the service

Full runbook, including costs, prerequisites and troubleshooting: [`deploy/cloudrun/README.md`](deploy/cloudrun/README.md).
Prerequisites: `gcloud` logged in to `ac215-508218`, Docker with `buildx` for `linux/amd64`, `make`, `uv`, `python3`.

```bash
deploy/cloudrun/deploy.sh check      # read-only: login, project, APIs, repository, service account, service
deploy/cloudrun/deploy.sh setup      # [SIDE EFFECT] only what is missing; always: docker login to the repository
deploy/cloudrun/deploy.sh bundle     # read-only on GCS: the label store and its inputs -> out/api_bundle (baked into the image)
make deploy-cloudrun                 # [SIDE EFFECT] build, push, deploy a new revision, smoke test that waits for its commit
```

**Redeploy** after a code or data change: commit, `deploy/cloudrun/deploy.sh bundle` if the data changed, then `make deploy-cloudrun`.
Each deploy is a new revision tagged with the commit; the previous revisions stay.

**Rollback** and forward again:

```bash
deploy/cloudrun/deploy.sh revisions                  # revision names, commits, traffic
deploy/cloudrun/deploy.sh rollback <revision-name>   # [SIDE EFFECT] 100% of traffic to that revision
python3 scripts/smoke_cloudrun.py "$(deploy/cloudrun/deploy.sh url)" --expect-commit <its commit>
deploy/cloudrun/deploy.sh latest                     # [SIDE EFFECT] back to the newest revision
```

Transcripts of a redeploy and rollback by the owner and by a second person: `docs/evidence/ms3/redeploy_rollback.txt`,
`docs/evidence/ms3/second_run_paranxia919.txt`.

## Use the API

Contract: [`docs/api/openapi.yaml`](docs/api/openapi.yaml) (version 1.1.0, [ADR-0021](docs/decisions/ADR-0021-api-contract-v1.md));
the service renders it at `/docs`. Every response carries `data_version` and `model_version`; errors have one shape with a `request_id`.
Endpoint reference: [`src/api/README.md`](src/api/README.md).

```bash
URL=https://claimledger-api-y4o5dixf6a-uc.a.run.app
curl -s "$URL/v1/health"
curl -s "$URL/v1/version"                                            # code commit, data and model versions
curl -s "$URL/v1/companies"                                          # 339 companies with filing and claim counts
curl -s "$URL/v1/companies/0000320193/claims?scored=true&limit=5"    # Apple's scored claims (CIK, not ticker)
curl -s "$URL/v1/companies/0000320193/ledger"                        # per metric family x horizon, with the peer rate
curl -s "$URL/v1/claims/aa92b2ea71eaa78b0f5d%231"                    # one claim (Apple FY2020Q2, not met); '#' is sent as %23
curl -s -X POST "$URL/v1/predict" -H 'Content-Type: application/json' \
  -d '{"claim_id": "aa92b2ea71eaa78b0f5d#1"}'                        # base-rate probability + the model's value and 80% interval
python3 scripts/smoke_cloudrun.py "$URL"                             # 11 requests over every endpoint, checks each answer
```

In the `POST /v1/predict` answer, `prediction.p_fulfilled` is the development base rate of the metric family (with its Wilson interval
and `n`), and `prediction.outcome` is the M3-04 model's forecast of the reported value with its 80% interval and the fold that made it
(`not_available`, with a reason, for claims issued before 2019).

Held-out claims (issued from 2025-01-01) are served with their verdicts, and their predictions are `withheld`
([ADR-0025](docs/decisions/ADR-0025-heldout-claims-shown-in-the-api.md)). The MS2 web page can be run against the live API:
`src/frontend/README.md`, "Run against Cloud Run".

## Monitoring

Every request writes one JSON log line (severity, route, status, latency, request id, data and model versions; never filing text,
query values or a request body) to Cloud Logging.

```bash
deploy/cloudrun/deploy.sh logs 20     # the last requests: revision, status, route, latency, request id
deploy/cloudrun/deploy.sh errors 20   # warnings and errors only
```

What is monitored and where to look (Logs Explorer query, Cloud Run metrics, start-up failures):
[`deploy/cloudrun/README.md`](deploy/cloudrun/README.md), "Monitoring". Training jobs log to Cloud Logging under `workerpool0-0`
([`deploy/vertex/README.md`](deploy/vertex/README.md), "Logs").

## Tests

```bash
make test     # the pytest suites of ingest, process, resolve, predict, api, extract, audit and scripts, offline
uv run --project src/api python -m pytest tests/api -q -rs --cov=src/api --cov-report=term-missing   # one stage, with coverage
uvx ruff@0.17.5 check   # lint with the CI rules (ruff.toml)
```

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml), M4-07) runs on every pull request to `main` and every push to `main`: ruff,
the tests of every stage in its locked uv environment (`tests/vertex` included), and no-push builds of the API and frontend images. The
run's summary page shows passed / failed / errors / skipped and line coverage per stage. The API and backend set (`src/api`, `src/resolve`,
`src/predict`, `src/eval`) fails CI under 50% line coverage. Strategy, every local command and what is not tested: [`docs/testing.md`](docs/testing.md).

Unit tests run offline with no GCS and no gitignored inputs. Data-level tests that need a local run skip when it is absent: a skipped
test is not a passed test, so report the skipped count.

## Known gaps (as of 2026-11-12)

- **The probability has no skill beyond the base rate** at t0, on development and on the held-out research evaluation; the API shows the
  base rate as the probability. The forecast and its interval are the model's contribution. Only numeric GAAP revenue claims (level and
  growth) are predicted; gross margin and capex are extracted and counted, not predicted.
- **No accuracy figure for extraction or verdicts:** the `ext_doc_v1` output was reviewed by team members, but the review is not yet
  documented ([ADR-0016](docs/decisions/ADR-0016-extraction-output-reviewed-by-people.md)), so the figures reported are automated checks
  (schema validity, quote grounding, verifier-call counts). The human audit of verdicts (M3-01.9) is not done.
- **Interval coverage** holds pooled (0.80) but not in every year (about 0.5 in 2020): the intervals assume the calibration year
  resembles the next one.
- **Not built yet:** withdrawn detection (ADR-0022, draft PR #98), tiers beyond the proposed rule (ADR-0027), the 11 held companies (D7),
  selection-bias correction, explanations; the web page is still the MS2 page and runs locally, not on Cloud Run.
- **Not run:** a cold run of these recipes on a clean machine by someone who did not write them (M3-06.5). Vertex costs are estimates
  until the billed amount appears (`docs/experiments/ms3-costs.md`).
- **Serving data is baked into the image** (a data change needs a new revision); loading from GCS is planned for MS5.
- **Extraction batches were run on hosts:** `ext_doc_v1`, `_d25` and `_d25b` were made on the team's hosts through the Claude Code CLI,
  before the extraction image existed. Since 2026-11-12 the same extraction runs in a container ("Reproduce the extraction"), checked on
  one filing; it needs each operator's own Claude credential and is not a scheduled or hosted service.

## Layout

```
AGENTS.md            rules for every agent and teammate (CLAUDE.md imports it)
skills/              task playbooks: log-first (plan-first), data stage, model experiment, service/deploy, verify, handoff
docs/                shared project memory
  STATUS.md          stage board, data-layer state, known data caveats, open decisions
  architecture.md    pipeline map and stage contracts
  api/openapi.yaml   the API contract
  plans/             only plans: README.md = roadmap for course milestones MS2-MS5; milestone2/ ... milestone5/ = detailed plans
  worklog/           what was done: <handle>/MMDD.md = one directory per person, one file per day, one entry per task
  decisions/         ADRs
  experiments/       experiment write-ups and cost tables
  evidence/          course evidence per milestone (ms2/, ms3/)
  requirements/      the project proposals
src/                 code, one directory per pipeline stage
  ingest/            SEC EDGAR, market and macro data -> GCS raw layer
  audit/             independent audit of a raw state (expected counts for process)
  process/           raw -> cleaned text, sentence features, XBRL periods (the processed/ layer)
  extract/           LLM few-shot extraction with a verifier call -> proposition records (shard runner, runbooks)
  resolve/           verdicts from first-reported XBRL, split and purge, lineage, tiers, the label store
  predict/           M2-09 baselines, the M3-04 predictor, the Vertex training entry point and pipeline steps
  api/               FastAPI service, contract v1 (sample mode and label-store mode)
  frontend/          the MS2 static page behind nginx
deploy/              cloudrun/ (API image and deploy.sh), vertex/ (training image runbook, train.sh, KFP pipeline), container entrypoint
tests/               pytest tests, one directory per stage (tests/scripts/ covers the work log check)
scripts/             repo tooling (check_worklog.py, smoke_cloudrun.py, data_version_line.py, make_sample.py)
docker-compose.yml   the sample pipeline as containers; Makefile = run, test, deploy-cloudrun, train-vertex, smoke
ingest_outputs/      reports, their scripts and the audit inputs src/process reads (selectively tracked, see .gitignore);
                     raw_cache/ and processed_local/ are large, local and rebuilt by code
data/                small versioned data files only, no code: universe/, sample/, extraction/
.github/             PR template, the worklog-check workflow and ci.yml (lint, tests per stage, image builds; M4-07)
```

Filings themselves live in GCS (`claimledger` bucket), not in this repo; see `src/ingest/README.md`.

## The sample stack (Milestone 2)

As of 2026-10-18 all eight images are built and `make run` ran green from a fresh local clone after a no-cache rebuild on the owner's
Mac (`docs/evidence/ms2/run.log`), and on teammates' Macs and one real `linux/amd64` host; one claim is traced from its sentence to the
API response in `docs/evidence/ms2/sample_trace.md`. `make run-full` (owner's Mac, needs credentials, `SEC_USER_AGENT` and the raw
cache) ran once, on 2026-10-10: ingest as `--dry-run`, `process` reproduced `proc_20261002_r2` (`docs/evidence/ms2/run_full_check.md`).
The committed sample `data/sample/` is the first five companies of `proc_20261002_r2` (7.5 MB) and their `ext_doc_v1` extraction records.

## Working on this repo (people and agents)

Several people work on different stages from different machines, each with their own AI agent. The repo is the only shared memory.
Read `AGENTS.md` first. In short: read `docs/STATUS.md` and the roadmap `docs/plans/README.md`, add an entry to your own day file `docs/worklog/<handle>/MMDD.md`
(Goal, Plan, Verification) **before** changing anything outside `docs/`, work on a branch `<handle>/<stage>-<slug>`, verify, finish the entry with its Outcome and Handoff,
and open a PR. One person, one directory, one file per day; same-day updates go in the same file (`docs/worklog/README.md`).
The `worklog-check` workflow fails a PR that changes code, config or data without a valid entry in the author's own directory. Run it locally with
`python scripts/check_worklog.py --base origin/main --branch <your-branch>`.
