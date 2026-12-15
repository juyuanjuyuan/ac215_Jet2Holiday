<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/design/logo/claimledger-lockup-dark.png">
  <img src="docs/design/logo/claimledger-lockup-light.png" alt="Claim Ledger logo: three bars of rising height, each with a mark above it, beside the name Claim Ledger" width="360">
</picture>

# ac215_Jet2Holiday

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings, turn each into a machine-resolvable claim,
resolve it against what the company later reported, predict open claims with calibrated uncertainty, and show per-company track
records next to a peer base rate.

**Not investment advice. A missed claim is not an accusation of bad faith.** The track records count resolved claims per company,
metric family and horizon, next to a peer rate; there is never a single company-level score.

Licence: MIT ([`LICENSE`](LICENSE)); third-party models, libraries and data keep their own terms ([`docs/licences.md`](docs/licences.md)). **Built with PriorLabs-TabPFN:** the served dynamic and metric-family probabilities come from TabPFN models (Prior Labs License).

**Live app: https://8-233-109-244.sslip.io** (GKE; the API at `/v1`, its contract at `/docs`; until the teardown after the course grades are final).
Fallback API on Cloud Run: https://claimledger-api-y4o5dixf6a-uc.a.run.app/docs (contract 1.5.0; the root `/` is not a route).

Documents: [final report](docs/report/final-report.md) (with [`numbers.md`](docs/report/numbers.md), every quoted number and its
source, and the [model cards](docs/report/model_cards/)), [design document](docs/design/application-design.md),
[deployment runbook](docs/deployment.md), [testing](docs/testing.md), [decisions (ADRs)](docs/decisions/),
[project status](docs/STATUS.md), [roadmap](docs/plans/README.md), [release gate](docs/release/release-gate-20261210.md),
[licences](docs/licences.md).

## The application

A React web app over a read-only FastAPI service. The API serves a bundle built offline from the label store (the verdicts) and the
serving tables of the frozen models; the app never calls a model or an LLM at request time. Design document (wireframes,
architecture, data flow, sequence diagrams, API contract, code organization): [`docs/design/application-design.md`](docs/design/application-design.md).

| Component | What it does | Where |
|---|---|---|
| frontend | React 18 + TypeScript + Vite, served by nginx on port 3000; nginx proxies `/api/` to the API, so the browser needs no CORS | [`src/frontend/`](src/frontend/README.md) |
| api | FastAPI, contract 1.5.0 ([ADR-0048](docs/decisions/ADR-0048-api-contract-1-4-freeze.md), [ADR-0051](docs/decisions/ADR-0051-published-probability-history.md)), port 9000; companies, claims, ledgers, predictions, explanations, calibration, ladder | [`src/api/`](src/api/README.md), [`docs/api/openapi.yaml`](docs/api/openapi.yaml) |
| batch pipeline | ingest -> process -> extract -> resolve -> predict, one container and one uv project per stage; locally the committed five-company sample runs extract (replay) -> resolve -> predict before the API starts | `src/<stage>/`, [`docs/pipeline.md`](docs/pipeline.md) |
| data science | trained models and their evaluation: outcome predictor, held-out evaluation, selection correction, explanations, trading test | `src/predict/`, `src/eval/`, `src/selection/`, `src/explain/` |

### Prerequisites

| To | You need |
|---|---|
| run the app locally | Docker with Compose v2, `make`; nothing else (no credentials, no environment variable) |
| run the tests | `uv` (Python 3.13, as in CI), Node 22 and npm for the frontend |
| run pipeline stages, training or the report scripts | `uv`; for the bucket, the Google Cloud CLI logged in to project `ac215-508218` (access is granted per Google account) |
| deploy | `gcloud` with `gke-gcloud-auth-plugin`, `kubectl` 1.30 or newer, Docker `buildx` (section Deploy the service) |

Setting up a machine step by step: [`docs/setup.md`](docs/setup.md).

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
| Home | `/` (the start page) | a company search, the ledger's size (companies, claims, open claims) and a card for each screen below | `GET /v1/companies`, `GET /v1/claims?state=open` |
| 1 Company ledger | `/companies/:cik` (`/companies` opens AAPL's) | pick a company; its track record per metric family x horizon, with n and a 95% interval, next to the peer base rate; its claims by verdict | `GET /v1/companies`, `/v1/companies/{cik}/ledger`, `/v1/companies/{cik}/claims` |
| 2 Claim detail | `/claims/:id` | the guidance sentence with a link to the SEC filing, the claim's tier, the verdict with its source, evidence and the direction test, the reported figure against the guidance on a number line, the model's estimate made at t0, the published probability over time | `GET /v1/claims/{claim_id}`, `GET /v1/claims/{claim_id}/explanation` |
| 3 Live claim | `/live` | pick an open claim or type one; the probability that the guidance is met (the weekly model's when it is shown, with the base rate beside it; a typed claim gets the base rate, labelled), the model's value interval against the guidance, and why (the explanation with its sources) | `GET /v1/claims?state=open`, `POST /v1/predict`, `GET /v1/claims/{claim_id}/explanation` |
| 4 Calibration | `/calibration` | how far the predicted values were from what was reported, how often the 80% intervals held, and a reliability diagram of the probabilities | `GET /v1/calibration` |
| 5 Resolvability ladder | `/ladder` | the fulfilled rate by tier, the share of statements no outcome can prove wrong, the naive rate next to the selection-corrected ones | `GET /v1/ladder` |

Every screen shows a loading indicator while a call runs and an error state with a retry and the request id when it fails; lists
show an empty state, and a table the API cannot serve shows its reason. Every screen carries the notice "Not investment advice. A miss
is not an accusation of bad faith." Screenshots of the five screens and the error state as of Milestone 4: part 1 of the design document
and `docs/evidence/ms4/m4-06_*.png`; the Home page (added 2026-12-12, PR #317) in the local build:
[`docs/evidence/ms5/logo/app_header_desktop_dev_20261212.png`](docs/evidence/ms5/logo/app_header_desktop_dev_20261212.png). Every screen also fits a 375 px phone screen (M5-06.3); phone screenshots against the deployed
API: [`docs/evidence/ms5/showcase_phone/`](docs/evidence/ms5/showcase_phone/). The two-minute demo path: [`docs/showcase/demo.md`](docs/showcase/demo.md); the booth kit (URLs, QR code, roles, FAQ, fallbacks):
[`docs/showcase/booth.md`](docs/showcase/booth.md).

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
a promotion gate, serving on GKE with Cloud Run as a mirror, CI). Source: [`docs/design/architecture.html`](docs/design/architecture.html),
redrawn on 2026-12-14; box 9, the M5-09 investment-recommendation LLM (a stretch goal, research only), is future work. Where the
picture and the design document differ, the design document is the reference. Current
state of each stage: [`docs/STATUS.md`](docs/STATUS.md); stage contracts: [`docs/architecture.md`](docs/architecture.md).

## What changed in Milestone 5

| Area | Milestone 5 | Where |
|---|---|---|
| Deployment | the app on **GKE Autopilot** behind an HTTPS Ingress; **deploy on merge** to `main`; scaling from 1 to 4 replicas under load | Deploy the service (below), [`docs/deployment.md`](docs/deployment.md) |
| ML workflow | retraining on Vertex AI behind a promotion gate fixed in advance (ADR-0047); the served A0 is the promoted refit `m503_ci_20261209_48371207259` | [`deploy/vertex/README.md`](deploy/vertex/README.md), [`.github/workflows/ml-workflow.yml`](.github/workflows/ml-workflow.yml) |
| Data | the weekly cloud run adds new filings, labels and serving tables; GKE serves label run `labels_20261209_r1` | [`docs/runbooks/incremental-update.md`](docs/runbooks/incremental-update.md) |
| Evaluation | the **prospective set** (outcomes first reported after the held-out test), evaluated once under a frozen protocol; selection correction on held-out claims; the trading test | [`docs/report/final-report.md`](docs/report/final-report.md) |
| API and app | contract 1.5.0 (a probability's earlier published values, ADR-0051); phone layout, claim evidence and the demo path | [`docs/api/README.md`](docs/api/README.md), [`src/frontend/`](src/frontend/README.md) |
| Repository | MIT licence and third-party licences; structure pass; release gate | [`LICENSE`](LICENSE), [`docs/release/`](docs/release/) |

Milestone 4's changes (the React app, contract 1.4.0, CI, the held-out test): the `milestone4` branch's README.

**Results** (ids from [`numbers.md`](docs/report/numbers.md); not investment advice):

| Result | Value | Id |
|---|---|---|
| Held-out test (561 revenue claims, issued from 2025): A0's error minus the guidance midpoint's, percentage points | -0.34 [-0.58, -0.14] | H3 |
| Held-out test: share of outcomes inside A0's 80% interval | 0.78 [0.73, 0.84] | H5 |
| Held-out test: A0's Brier minus the base rate's at the claim date (positive = worse) | +0.019 [-0.000, +0.037] | H8 |
| Held-out test: B2p's Brier minus the base rate's, 30 days before the release | -0.048 [-0.068, -0.029] | H13 |
| Prospective set (44 claims): A0's error minus the guidance midpoint's | -0.62 [-1.00, -0.25] | P3 |
| Prospective set: share inside A0's 80% interval | 0.91 [0.83, 0.98] | P5 |

So the value forecast beats the company's own midpoint, and the probability at the claim date is not better than the base rate (the
API therefore serves the base rate as `prediction.p_fulfilled`). The dynamic probability beats the base rate from 90 days before the
release, but not the analysts' consensus `[H15]`. The trading test finds no effect either way `[T1]` `[T3]`.

## Reproduce the results

Every number in the report is regenerated from committed run records, and the check fails if one changed:

```bash
python3 docs/report/build_numbers.py --check    # numbers.md against the run records (held-out, prospective, selection, trading, costs)
uv run --no-project --with matplotlib==3.10.7 python docs/report/figures/make_figures.py   # the report's figures
```

The evaluations themselves ran once under frozen protocols and are not rerun: commands and run ids in
[`docs/experiments/ms4-heldout.md`](docs/experiments/ms4-heldout.md) section 12 (held-out test) and
[`docs/experiments/ms5-final-protocol.md`](docs/experiments/ms5-final-protocol.md) section 6 (prospective set, cut-off label run
`labels_20261207_r1`). The held-out set is read only through `src/resolve/split.py` with the logged flag.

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
| Cost, owner | D10: at most USD 50 in total; about USD 1.7 a day at one replica each (USD 4.1 without GKE's free-tier credit); juyuanjuyuan tears it down after the course grades are final, earlier if the spend nears the cap ([`docs/deployment.md`](docs/deployment.md) sections 2 and 11) |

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

Contract: [`docs/api/openapi.yaml`](docs/api/openapi.yaml) (version 1.5.0, [ADR-0048](docs/decisions/ADR-0048-api-contract-1-4-freeze.md), [ADR-0051](docs/decisions/ADR-0051-published-probability-history.md));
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

Release gate of 2026-12-10 on `main` at `71d94c78` ([record](docs/release/release-gate-20261210.md); each stage's suite in a fresh
locked environment, Python 3.14.7 locally, CI uses 3.13): **2,270 tests passed, 0 failed, 17 skipped** (they need local data that is
not in the repository: a processed run, the raw cache, the licensed trading rows); line coverage of the gated set: api 96.7%, eval
88.7%, predict 84.4%, resolve 87.6%, selection 97.1%; Vitest 54 passed; system test 10 passed. Frontend coverage is not measured. A
skipped test is not a passed test.

## Known issues and limitations (as of 2026-12-10)

- **The local stack shows sample data only** (five companies; above): calibration and ladder are `unavailable` there, and the live
  claim shows the base rate. The deployed app has the full data.
- **The probability at the claim date has no skill beyond the base rate** on held-out claims `[H8]` `[P6]`, so the API serves the base
  rate as `prediction.p_fulfilled`. The family bundle is not better than the base rate on held-out claims either `[F1]`.
- **Small and recent samples:** the prospective set has 44 revenue claims `[P2]` with 2 misses; the I/B/E/S pull ends on 2026-08-20,
  so the prospective set has no consensus comparison `[P12]`.
- **Interval coverage varies by year:** on development 0.49 in 2020 and 0.92 in 2022 (the calibration screen); held-out 2025 `[H5a]`,
  2026 `[H5b]`.
- **No human-audited accuracy for extraction or verdicts:** only automated checks (schema, quote grounding, verifier calls; report
  section 2) ([ADR-0016](docs/decisions/ADR-0016-extraction-output-reviewed-by-people.md)).
- **The Cloud Run fallback** bakes its data into the image (a data change needs a new revision) and has no LLM explanations; GKE
  serves the data from a separate bundle image.
- **TabPFN:** the B2p and family probabilities differ between macOS arm64 and Linux x86-64 (the served tables were computed on Linux),
  and the TabPFN 3.5 weights are under Prior Labs' evaluation licence ([`docs/licences.md`](docs/licences.md)).
- **GKE is torn down after the course grades are final** (D10 budget); after that only the Cloud Run API remains (no web app).

## Layout

```
AGENTS.md            rules for every agent and teammate (CLAUDE.md imports it)
skills/              task playbooks: log-first (plan-first), data stage, model experiment, service/deploy, verify, handoff
docs/                shared project memory
  STATUS.md          stage board, data-layer state, known data caveats, open decisions
  design/            the application design document (MS4), wireframes, the architecture picture and its HTML source, the logo
  report/            the final report, numbers.md and its builder, figures, model cards, the cost ledger
  release/           the release gate, the secrets scan and the structure pass
  showcase/          the demo path and the booth kit (URLs, QR code, roles, FAQ, fallbacks)
  blog/              the blog post's draft (M5-07)
  video/             drafts of the video's segments, one file per member's part (M5-07)
  api/openapi.yaml   the API contract
  testing.md         how everything is tested and how to run it
  plans/             only plans: README.md = roadmap for course milestones MS2-MS5; milestone2/ ... milestone5/ = detailed plans
  worklog/           what was done: <handle>/MMDD.md = one directory per person, one file per day, one entry per task
  decisions/         ADRs
  experiments/       experiment write-ups and cost tables
  evidence/          course evidence per milestone (ms2/ ... ms5/)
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
  api/               FastAPI service, contract 1.5.0 (sample mode and bundle mode)
  frontend/          the React app (Vite, TypeScript) behind nginx, with its Vitest tests
deploy/              gke/ (gke.sh), k8s/ (Kustomize manifests), cloudrun/ (API image and deploy.sh), vertex/ (training image,
                     train.sh, KFP pipeline), refresh/ (weekly run), loadtest/ (scaling demonstration), entrypoint
tests/               pytest tests, one directory per stage; tests/system/ = the primary flow against the running stack
scripts/             repo tooling (check_worklog.py, ci_report.py, design_doc.py, smoke_cloudrun.py, data_version_line.py, ...)
docker-compose.yml   the sample stack as containers; Makefile = run, test, system-test, deploy-cloudrun, train-vertex, smoke
ingest_outputs/      reports, their scripts and the audit inputs src/process reads (selectively tracked, see .gitignore);
                     raw_cache/ and processed_local/ are large, local and rebuilt by code
data/                small versioned data files only, no code: universe/, sample/, extraction/
.github/             PR template, ci.yml, deploy.yml, worklog-check.yml, ml-workflow.yml, gcp-credentials.yml
```

Filings themselves live in GCS (`claimledger` bucket), not in this repo; see `src/ingest/README.md`.

## Earlier milestones

- **MS4** (2026-12-03, branch `milestone4`, tag `ms4-submit`): the React app with five screens, API contract 1.4.0, CI on every pull
  request, the held-out test, the selection correction, the trading test and the LLM explanations.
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
