# ac215_Jet2Holiday

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings, turn each into a machine-resolvable claim,
resolve it against what the company later reported, predict open claims with calibrated uncertainty, and show per-company track
records next to a peer base rate.

**Not investment advice. A missed claim is not an accusation of bad faith.** The track records count resolved claims per company,
metric family and horizon, next to a peer rate; there is never a single company-level score.

Licence: MIT ([`LICENSE`](LICENSE)); third-party models, libraries and data keep their own terms ([`docs/licences.md`](docs/licences.md)). **Built with PriorLabs-TabPFN:** the served dynamic and metric-family probabilities come from TabPFN models (Prior Labs License).

Live API: https://claimledger-api-y4o5dixf6a-uc.a.run.app/docs (contract 1.4.0; the root `/` is not a route).

## The application (Milestone 4)

A React web app over a read-only FastAPI service. The API serves a bundle built offline from the label store (the verdicts) and the
serving tables of the frozen models; the app never calls a model or an LLM at request time. Design document (wireframes,
architecture, data flow, sequence diagrams, API contract, code organization): [`docs/design/application-design.md`](docs/design/application-design.md).

| Component | What it does | Where |
|---|---|---|
| frontend | React 18 + TypeScript + Vite, served by nginx on port 3000; nginx proxies `/api/` to the API, so the browser needs no CORS | [`src/frontend/`](src/frontend/README.md) |
| api | FastAPI, contract 1.4.0 ([ADR-0048](docs/decisions/ADR-0048-api-contract-1-4-freeze.md)), port 9000; companies, claims, ledgers, predictions, explanations, calibration, ladder | [`src/api/`](src/api/README.md), [`docs/api/openapi.yaml`](docs/api/openapi.yaml) |
| batch pipeline | ingest -> process -> extract -> resolve -> predict, one container and one uv project per stage; locally the committed five-company sample runs extract (replay) -> resolve -> predict before the API starts | `src/<stage>/`, [`docs/pipeline.md`](docs/pipeline.md) |
| data science | trained models and their evaluation: outcome predictor, held-out evaluation, selection correction, explanations, trading test | `src/predict/`, `src/eval/`, `src/selection/`, `src/explain/` |

### Run it locally (one command)

Needs only Docker (with Compose v2) and `make`. No credentials, no environment variable, no file to edit.

```bash
make run
```

| What | URL |
|---|---|
| Web app | http://localhost:3000 |
| API (health) | http://localhost:9000/health |
| API through the web app's proxy | http://localhost:3000/api/v1/companies |

`make run` builds the images, runs the sample pipeline, waits for the API and frontend health checks and prints both URLs. Stop it with
`make down`; `make clean` also deletes `out/`. Ports 3000 and 9000 must be free. Transcript of a clean-clone run (2026-12-03):
[`docs/evidence/ms4/cold_run.md`](docs/evidence/ms4/cold_run.md).

### Use it

| Screen | Route | What it shows | API calls |
|---|---|---|---|
| 1 Company ledger | `/companies/:cik` (the start page) | pick a company; its track record per metric family x horizon, with n and a 95% interval, next to the peer base rate; its claims by verdict | `GET /v1/companies`, `/v1/companies/{cik}/ledger`, `/v1/companies/{cik}/claims` |
| 2 Claim detail | `/claims/:id` | the guidance sentence with a link to the SEC filing, the verdict with its source and evidence, the reported figure, the model's estimate made at t0 | `GET /v1/claims/{claim_id}` |
| 3 Live claim | `/live` | pick an open claim or type one; the probability that the guidance is met with its interval, what changed since the last snapshot, and why (the explanation with its sources) | `GET /v1/claims?state=open`, `POST /v1/predict`, `GET /v1/claims/{claim_id}/explanation` |
| 4 Calibration | `/calibration` | how far the predicted values were from what was reported, how often the 80% intervals held, and a reliability diagram of the probabilities | `GET /v1/calibration` |
| 5 Resolvability ladder | `/ladder` | the fulfilled rate by tier, the share of statements no outcome can prove wrong, the naive rate next to the selection-corrected ones | `GET /v1/ladder` |

Every screen shows a loading indicator while a call runs and an error state with a retry and the request id when it fails; lists
show an empty state, and a table the API cannot serve shows its reason. Every screen carries the notice "Not investment advice. A miss
is not an accusation of bad faith." Screenshots of all five screens and the error state: part 1 of the design document
and `docs/evidence/ms4/m4-06_*.png`.

**The local stack serves sample data** (badge "Sample data"): five companies (AAPL, GOOG, MSFT, AMZN, FB) and the M2-09 baselines. Its
calibration and ladder tables are `unavailable` with the reason (no serving bundle), and the live claim shows the development base rate
with a template explanation. The full data (350 companies, the frozen models, the tables) are on the deployed API. To see them in the
local web app, run the frontend image against it (read-only GETs and `POST /v1/predict`):

```bash
make down
docker run --rm -e API_UPSTREAM=https://claimledger-api-y4o5dixf6a-uc.a.run.app -p 3000:3000 claimledger-frontend:dev
```

## Architecture

![Claim Ledger architecture: data, models, product and operations layers](docs/design/architecture.png)

Four layers: **data** (ingest SEC filings into the write-once `raw/` layer, process them into `processed/<run id>`), **models**
(LLM few-shot extractor -> resolver against first-reported XBRL, the company's own filings and public sources -> label store ->
outcome predictors, with the baselines used for evaluation only), **product** (API and web app, track records, selection correction,
explanation; the trading test is a research extension), and **operations** (weekly incremental updates, retraining on Vertex AI behind
a promotion gate, serving on Cloud Run, CI). Source: [`docs/design/architecture.pdf`](docs/design/architecture.pdf). The status dots
are a snapshot of 2026-10-28; where the picture and the design document differ, the design document is the reference. Current state of
each stage: [`docs/STATUS.md`](docs/STATUS.md); stage contracts: [`docs/architecture.md`](docs/architecture.md).

## What changed since Milestone 3

| Area | Milestone 3 (2026-11-12) | Milestone 4 | Where |
|---|---|---|---|
| Web app | the MS2 static page behind nginx | **React app with five screens** (ledger, claim detail, live claim with explanation, calibration, resolvability ladder), loading / empty / error states, 43 Vitest tests | [`src/frontend/`](src/frontend/README.md), PRs #247, #248, #266 |
| API | contract 1.1.0 | **contract 1.4.0**: claim search, peers, calibration, ladder, explanations, typed claims in `POST /v1/predict`; the dynamic, analyst-implied and combined probabilities next to the base rate; verdict source and evidence on every claim | [ADR-0048](docs/decisions/ADR-0048-api-contract-1-4-freeze.md), [`docs/api/openapi.yaml`](docs/api/openapi.yaml) |
| CI and tests | the first CI jobs | **GitHub Actions on every pull request and push to `main`**: ruff and ESLint, the pytest suite of 12 stages, Vitest, no-push image builds, the system test (sample stack, HTTP and headless Chromium), coverage per stage with a 70% gate on the API and backend set (untested code listed in [`docs/testing-gaps.md`](docs/testing-gaps.md)); branch protection requires it | [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`docs/testing.md`](docs/testing.md) |
| Verdicts | XBRL revenue | also capex (M4-14), non-GAAP claims from the company's earnings release (M4-12) and non-numeric claims from later SEC filings and public web sources (M4-13); every verdict carries its source | [ADR-0032](docs/decisions/ADR-0032-d26-verify-every-verifiable-claim.md) |
| Models | predictor v0 (A0) | A0 frozen after predeclared experiments (M4-01); **B2p**, a dynamic probability that updates as new filings arrive (M4-11); the consensus-only and combined models (ADR-0041); one model for every scored metric family (M4-15) | [`docs/experiments/ms4-predictor.md`](docs/experiments/ms4-predictor.md), [ADR-0041](docs/decisions/ADR-0041-analyst-consensus-benchmark.md), [ADR-0043](docs/decisions/ADR-0043-multi-family-outcome-predictor.md) |
| Evaluation | development folds only | the **held-out evaluation, run once** on claims issued from 2025 with the frozen candidates (M4-02); the selection correction (M4-03); the trading test (M4-04) | [`ms4-heldout.md`](docs/experiments/ms4-heldout.md), [`ms4-selection.md`](docs/experiments/ms4-selection.md), [`ms4-trading.md`](docs/experiments/ms4-trading.md) |
| Explanations | none | an LLM + RAG explanation of every served probability, grounded in point-in-time sources; the number shown is always the model's (M4-10) | [`docs/experiments/ms4-explanations.md`](docs/experiments/ms4-explanations.md), [ADR-0049](docs/decisions/ADR-0049-d19-explanation-stack.md) |

Results in brief (details and caveats in the linked files):
- **Held-out test** (M4-02, 561 claims at 96 companies, issued from 2025): the frozen A0's forecast of the reported value beats both
  numeric baselines; its 80% interval covers 0.78 of the outcomes. Its probability that the claim is met is **worse than the base
  rate** (Brier 0.132 against 0.113), so the API keeps the base rate as `prediction.p_fulfilled`.
- **Development** (rolling folds 2019-2024): the dynamic probability B2p has a lower Brier score than the base rate (0.143 against
  0.170 on 2,603 claims; the calibration screen). It is shown on the live-claim screen as the model's probability.
- **Selection** (M4-03): the claims that can be checked are not a random sample: specific claims come true more often than vague ones
  (tier 3 88.8% against tier 1 73.1% on development revenue claims).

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
every metric). The predictor itself (with the processed run and the extraction records as inputs) is run with
`python -m src.predict.predictor`; the command, its inputs and the MS4 models are in [`src/predict/README.md`](src/predict/README.md).

On Vertex AI (one custom job; image tag = the last commit that changed `src/predict`, `src/resolve` or `src/process`):

```bash
deploy/vertex/train.sh check     # read-only: login, API, repository, label store, models/
make train-vertex                # [SIDE EFFECT] build, push the training image, submit one custom job (CPU, 30-minute limit)
deploy/vertex/train.sh status <job>
deploy/vertex/train.sh sync <RUN_ID>   # download models/<RUN_ID>/ and upload its W&B run
```

Every run records its config, seed, label store, processed run, code commit and metrics (`run_record.json`, W&B project `claimledger`).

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
`docs/evidence/ms3/m3-04_vertex_pipeline_graph.png`. The data pipeline before training (ingest -> process -> extract -> resolve ->
label store) runs stage by stage from each stage's README, and weekly in the cloud ([`docs/runbooks/incremental-update.md`](docs/runbooks/incremental-update.md)).
What each local container reads and writes: [`docs/pipeline.md`](docs/pipeline.md). Setting up a machine: [`docs/setup.md`](docs/setup.md).

## Deploy the service

The application runs on **Google Kubernetes Engine** at **https://8-233-109-244.sslip.io** (the web app at `/`, the API at `/v1`, its
contract at `/docs`). The Cloud Run service of Milestone 3 still serves the same API as a fallback (below). Runbook with every command,
the costs and troubleshooting: [`docs/deployment.md`](docs/deployment.md).

| | |
|---|---|
| Cluster | GKE Autopilot `claimledger`, `us-central1`, project `ac215-508218`, namespace `claimledger`. Manifests: [`deploy/k8s/`](deploy/k8s/) (Kustomize `base`, `overlays/showcase`, `overlays/scratch`); commands: [`deploy/gke/gke.sh`](deploy/gke/gke.sh) |
| Traffic | a GKE Ingress (external Application Load Balancer) on the reserved IP `claimledger-ip` with a Google-managed certificate: `/` to the frontend (nginx and the React build), `/v1/*` and `/docs` to the API |
| Images | `api-code:<commit>` and `frontend:<commit>` are the code; `api-bundle:<label run>-<hash>` is the served data, copied in by an init container. A code deploy keeps the data, a data release replaces only the bundle |
| Health | readiness `/ready`, liveness `/health`; rolling updates with `maxUnavailable: 0`; a PodDisruptionBudget for each Deployment |
| Cost, owner | D10: at most USD 50 in total; about USD 1.7 a day at one replica each (USD 4.1 without GKE's free-tier credit); juyuanjuyuan tears it down on Wed 2026-12-16 ([`docs/deployment.md`](docs/deployment.md) sections 2 and 11) |

Prerequisites: `gcloud` with `gke-gcloud-auth-plugin`, `kubectl` 1.30 or newer, Docker with `buildx` for `linux/amd64`, `uv`,
`python3`, `make`; in `ac215-508218` the Kubernetes Engine Developer and Artifact Registry Writer roles (section 3 of the runbook).

**Deploy on merge (CI/CD).** A merge into `main` that changes the API, the frontend, the API contract, the images or the manifests
runs [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml). It signs in keylessly as `claimledger-deployer`; Workload Identity
Federation accepts only runs on `main`, so a pull request never gets a cloud credential. It then builds and pushes `api-code:<commit>`
and `frontend:<commit>` and runs `gke.sh apply`, which keeps the live bundle and the live replica counts and waits for both rollouts.
Last, it smoke-tests every `/v1` path, waiting until `/v1/version` names the merged commit. If the apply or the smoke test fails,
it rolls the changed Deployments back (`kubectl rollout undo`) and the run fails. Pull requests are tested by
[`ci.yml`](.github/workflows/ci.yml) (see Tests and CI). Runs:
[48444672243](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48444672243) (the first, merge of #288) and
[48499845440](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48499845440) (merge of #299).

```bash
curl -s https://8-233-109-244.sslip.io/v1/version   # code_commit = the last deployed merge; data and model versions
deploy/gke/gke.sh credentials                       # the kubectl context (once per machine)
deploy/gke/gke.sh status                            # read-only: Deployments, pods, images, Ingress, certificate
```

**By hand** (a first deploy, or when Actions is unavailable). Commit first: the image tag is the commit, and uncommitted changes under
`src/api`, `src/frontend`, `docs/api` or `deploy` are refused.

```bash
deploy/gke/gke.sh check     # read-only: login, project, APIs, cluster, static IP and hostname, images, identities
deploy/gke/gke.sh all       # [SIDE EFFECT] build, push, apply this commit (keeps the live bundle), then the smoke test
```

**Data release** (a new label or serving run, or new explanations), from a machine that can read the bucket:

```bash
LABEL_RUN=<label run> SERVING_RUN=<serving run> SERVING_MANIFEST_SHA256=<hash> \
  EXPLANATIONS=<explanations.jsonl> EXPLANATIONS_SHA256=<hash> deploy/cloudrun/deploy.sh bundle   # read-only on GCS -> out/api_bundle
deploy/gke/gke.sh build-bundle                       # prints api-bundle:<label run>-<hash>
deploy/gke/gke.sh push-bundle                        # [SIDE EFFECT]
BUNDLE_IMAGE=<the printed image> deploy/gke/gke.sh apply && deploy/gke/gke.sh smoke   # [SIDE EFFECT]
```

**Roll back, scale, look:**

```bash
deploy/gke/gke.sh rollback api   # [SIDE EFFECT] kubectl rollout undo, wait, print the image (or: frontend)
deploy/gke/gke.sh scale 4        # [SIDE EFFECT] api to 4 replicas (at most 6: the D10 plan); later deploys keep the count
deploy/gke/gke.sh scale 1        # [SIDE EFFECT] back to one
deploy/gke/gke.sh logs 20        # the last request lines from Cloud Logging; `errors 20`: warnings and errors only
deploy/gke/gke.sh cost           # the requests now billed and the estimate per day
```

Scaling demonstration (course requirement C5.1): [`deploy/loadtest/scaling_demo.sh`](deploy/loadtest/scaling_demo.sh) holds a steady
load of 24 workers over HTTPS while `api` goes from 1 to 4 to 1 replica. On 2026-12-08 that gave 24.3, 76.1 and 23.9 requests per
second, a p50 latency of 667, 161 and 493 ms, 6 errors in 24,265 requests, and 35 s from the scale command to 4 ready pods. A rollout,
an undo, a restart and a pod deletion under load gave 0 errors in 6,662 requests. Evidence:
[`docs/evidence/ms5/scaling/`](docs/evidence/ms5/scaling/README.md), [`docs/evidence/ms5/gke/`](docs/evidence/ms5/gke/).

**Cloud Run (the fallback).** The API alone, as deployed in Milestone 3: https://claimledger-api-y4o5dixf6a-uc.a.run.app/docs. The
weekly refresh releases new data to it ([`docs/runbooks/incremental-update.md`](docs/runbooks/incremental-update.md)); its bundle has
no LLM explanations. Runbook: [`deploy/cloudrun/README.md`](deploy/cloudrun/README.md).

```bash
deploy/cloudrun/deploy.sh check                      # read-only: login, project, APIs, repository, service account, service
make deploy-cloudrun                                 # [SIDE EFFECT] build, push, deploy a new revision, smoke test for its commit
deploy/cloudrun/deploy.sh rollback <revision-name>   # [SIDE EFFECT] all traffic to that revision (`revisions` lists them; `latest` goes back)
```

## Use the API

Contract: [`docs/api/openapi.yaml`](docs/api/openapi.yaml) (version 1.4.0, [ADR-0048](docs/decisions/ADR-0048-api-contract-1-4-freeze.md));
the service renders it at `/docs`. Every response carries `data_version` and `model_version`; errors have one shape with a `request_id`.
Endpoint reference and response examples: [`src/api/README.md`](src/api/README.md), [`docs/api/README.md`](docs/api/README.md). The
same paths work on the local stack at `http://localhost:9000/v1/...`.

```bash
URL=https://claimledger-api-y4o5dixf6a-uc.a.run.app
curl -s "$URL/v1/health"
curl -s "$URL/v1/version"                                            # code commit, data and model versions
curl -s "$URL/v1/companies"                                          # 350 companies with filing and claim counts
curl -s "$URL/v1/companies/0000320193/ledger"                        # Apple, per metric family x horizon, with the peer rate
curl -s "$URL/v1/claims/aa92b2ea71eaa78b0f5d%231"                    # one claim (Apple FY2020Q2, not met); '#' is sent as %23
curl -s "$URL/v1/claims?state=open&limit=5"                          # open claims, newest first
curl -s -X POST "$URL/v1/predict" -H 'Content-Type: application/json' \
  -d '{"claim_id": "aa92b2ea71eaa78b0f5d#1"}'                        # probability, value and 80% interval
curl -s "$URL/v1/calibration?metric=revenue&set=development"
python3 scripts/smoke_cloudrun.py "$URL"                             # every endpoint, checks each answer
```

In the `POST /v1/predict` answer, `prediction.p_fulfilled` is the development base rate of the metric family (with its interval and
`n`), `prediction.outcome` is A0's forecast of the reported value with its 80% interval, and `dynamic` is B2p's probability at the
claim's current horizon with its history; `analyst_probability` and `combined_probability` sit next to it (probabilities only, never
a consensus or price value, ADR-0041). Held-out claims (issued from 2025-01-01) are served with their verdicts, and their predictions
are `withheld` ([ADR-0025](docs/decisions/ADR-0025-heldout-claims-shown-in-the-api.md)).

## Monitoring

Every request writes one JSON log line (severity, route, status, latency, request id, data and model versions; never filing text,
query values or a request body) to Cloud Logging.

```bash
deploy/gke/gke.sh logs 20             # GKE: the last requests (status, route, latency, request id)
deploy/gke/gke.sh errors 20           # GKE: warnings and errors only
deploy/cloudrun/deploy.sh logs 20     # Cloud Run: the last requests: revision, status, route, latency, request id
deploy/cloudrun/deploy.sh errors 20   # Cloud Run: warnings and errors only
```

What is monitored and where to look: GKE, [`docs/deployment.md`](docs/deployment.md) section 10 (request lines, events, pod and
load balancer metrics, the certificate); Cloud Run, [`deploy/cloudrun/README.md`](deploy/cloudrun/README.md), "Monitoring".

## Tests and CI

Strategy (unit, integration, system), tools, every local command, the coverage gate and what is not tested:
[`docs/testing.md`](docs/testing.md).

```bash
make test                                    # pytest of ingest, process, resolve, predict, api, extract, audit, eval, scripts (needs uv)
uv run --project src/selection python -m pytest tests/selection -q -rs   # the same for explain; vertex: --project deploy/vertex/pipeline
cd src/frontend && npm ci && npm run lint && npm test && cd -   # ESLint and Vitest (Node 22)
make run && make system-test && make down    # the system test against the running stack (Playwright's Chromium once: see the Makefile)
uvx ruff@0.17.5 check                        # lint with the CI rules (ruff.toml)
```

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on every pull request to `main` and every push to `main`: ruff, ESLint,
the pytest suite of each stage in its locked uv environment with coverage, Vitest, no-push builds of the API and frontend images, and
the system test on the sample stack. The run's summary page has one table of passed / failed / errors / skipped and line coverage per
stage. The API and backend set (`src/api`, `src/resolve`, `src/predict`, `src/eval`, `src/selection`) fails CI under 70% line coverage (50% until 2026-12-06).
Branch protection on `main` requires the `ci result` and `worklog-check` checks.

On the submitted code (`main` at `d0c5b4d8`, CI run 47040147509, 2026-12-03): every job green; **2,250 tests passed, 0 failed, 16
skipped** (they need local data that is not in the repository: a processed run, the raw cache, the licensed trading rows); line
coverage of the gated set **87.7%** (api 96.7%, eval 88.5%, predict 84.4%, resolve 87.7%, selection 97.1%); Vitest 43 passed; system
test 10 passed. Frontend coverage is not measured. A skipped test is not a passed test.

## Known gaps (as of 2026-12-03)

- **The local stack shows sample data only** (above): calibration and ladder are `unavailable` there, and the live claim shows the base
  rate. The deployed API has the full data.
- **The deployed revision lags `main`**: `claimledger-api-00021-zif` (code `a7875290`, 2026-11-30) serves the template explanation, not
  M4-10's cached LLM explanations, and no M4-03 rows on the ladder. Both reach Cloud Run with the next bundle build (the weekly run, or
  `make deploy-cloudrun`).
- **The t0 probability has no skill beyond the base rate** on the held-out test, so the API keeps the base rate as
  `prediction.p_fulfilled`. B2p beats the base rate on development folds; see the held-out write-up for what was evaluated there.
- **No human-audited accuracy figure for extraction or verdicts**: the figures reported are automated checks (schema validity, quote
  grounding, verifier-call counts) ([ADR-0016](docs/decisions/ADR-0016-extraction-output-reviewed-by-people.md)).
- **Interval coverage** holds pooled but not in every year (0.49 in 2020, 0.92 in 2022; the calibration screen).
- **Not done for MS4:** a check of the design document by someone who did not write it (M4-08.8); a wording review of the app
  (M4-06.9); a demo recording (M4-06.8, the screenshots are the fallback); the cold run on a teammate's machine (the transcript is from
  the owner's Mac).
- **Serving data is baked into the image** (a data change needs a new revision); loading from GCS is planned for MS5.

## Layout

```
AGENTS.md            rules for every agent and teammate (CLAUDE.md imports it)
skills/              task playbooks: log-first (plan-first), data stage, model experiment, service/deploy, verify, handoff
docs/                shared project memory
  STATUS.md          stage board, data-layer state, known data caveats, open decisions
  design/            the application design document (MS4), wireframes, architecture picture
  api/openapi.yaml   the API contract
  testing.md         how everything is tested and how to run it
  plans/             only plans: README.md = roadmap for course milestones MS2-MS5; milestone2/ ... milestone5/ = detailed plans
  worklog/           what was done: <handle>/MMDD.md = one directory per person, one file per day, one entry per task
  decisions/         ADRs
  experiments/       experiment write-ups and cost tables
  evidence/          course evidence per milestone (ms2/, ms3/, ms4/)
  slides/            presentation outlines and the Q&A bank
  requirements/      the project proposals
src/                 code, one directory per pipeline stage, each its own uv (or npm) project with a README; the stages that run as
                     containers also have a Dockerfile
  ingest/            SEC EDGAR, market and macro data -> GCS raw layer
  audit/             independent audit of a raw state (expected counts for process)
  process/           raw -> cleaned text, sentence features, XBRL periods (the processed/ layer)
  extract/           LLM few-shot extraction with a verifier call -> proposition records (shard runner, runbooks)
  resolve/           verdicts (XBRL, company releases, later filings, web sources), split and purge, lineage, tiers, the label store
  predict/           baselines, the outcome predictors (A0, B2p, family model), serving tables, the Vertex training entry point
  eval/              the held-out evaluation and the trading test
  selection/         the resolvability ladder, IPW and bounds (M4-03)
  explain/           LLM + RAG explanations of the served probabilities (M4-10)
  api/               FastAPI service, contract 1.4.0 (sample mode and bundle mode)
  frontend/          the React app (Vite, TypeScript) behind nginx, with its Vitest tests
deploy/              cloudrun/ (API image and deploy.sh), vertex/ (training image, train.sh, KFP pipeline), refresh/ (weekly run), entrypoint
tests/               pytest tests, one directory per stage; tests/system/ = the primary flow against the running stack
scripts/             repo tooling (check_worklog.py, ci_report.py, design_doc.py, smoke_cloudrun.py, data_version_line.py, ...)
docker-compose.yml   the sample stack as containers; Makefile = run, test, system-test, deploy-cloudrun, train-vertex, smoke
ingest_outputs/      reports, their scripts and the audit inputs src/process reads (selectively tracked, see .gitignore);
                     raw_cache/ and processed_local/ are large, local and rebuilt by code
data/                small versioned data files only, no code: universe/, sample/, extraction/
.github/             PR template, ci.yml, worklog-check.yml, ml-workflow.yml, gcp-credentials.yml
```

Filings themselves live in GCS (`claimledger` bucket), not in this repo; see `src/ingest/README.md`.

## Earlier milestones

- **MS3** (2026-11-12, branch `milestone3`): 350 companies (D25), the label store, predictor v0 on Vertex AI with W&B, API contract
  1.1.0 on Cloud Run. Its README is the `milestone3` branch's.
- **MS2** (2026-10-20): the sample stack. `make run` ran green from a fresh clone on 2026-10-18 on the owner's Mac, teammates' Macs and
  one `linux/amd64` host (`docs/evidence/ms2/run.log`); one claim traced from its sentence to the API (`docs/evidence/ms2/sample_trace.md`).
  `make run-full` (needs credentials, `SEC_USER_AGENT` and the raw cache) ran once on 2026-10-10 (`docs/evidence/ms2/run_full_check.md`).
  The committed sample `data/sample/` is the first five companies of `proc_20261002_r2` (7.5 MB) and their `ext_doc_v1` records.

## Working on this repo (people and agents)

Several people work on different stages from different machines, each with their own AI agent. The repo is the only shared memory.
Read `AGENTS.md` first. In short: read `docs/STATUS.md` and the roadmap `docs/plans/README.md`, add an entry to your own day file `docs/worklog/<handle>/MMDD.md`
(Goal, Plan, Verification) **before** changing anything outside `docs/`, work on a branch `<handle>/<stage>-<slug>`, verify, finish the entry with its Outcome and Handoff,
and open a PR. One person, one directory, one file per day; same-day updates go in the same file (`docs/worklog/README.md`).
The `worklog-check` workflow fails a PR that changes code, config or data without a valid entry in the author's own directory. Run it locally with
`python scripts/check_worklog.py --base origin/main --branch <your-branch>`.
