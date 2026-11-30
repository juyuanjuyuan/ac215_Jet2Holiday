# Claim Ledger: application design document (MS4, course item C4.1)

Plan M4-08 (`docs/plans/milestone4/08-design-document.md`). **Status: second draft (2026-11-24; first draft 2026-11-19).** Parts 2,
3, 4, 6 and 7 describe the code and data versions on `main` at `bba1dea`. Parts 1 and 5 wait on the React frontend (M4-06, not started
on `main`). Nobody other than the author has verified this document yet (M4-08.8).

How this document stays true to the code:
- The two tables between `BEGIN GENERATED` / `END GENERATED` markers are written by `scripts/design_doc.py write` from
  `docs/api/openapi.yaml`, the `pyproject.toml` / `uv.lock` files and the Dockerfiles. Do not edit them by hand.
- `python3 scripts/design_doc.py check` fails when a generated table is stale, or when a compose service (`compose:<name>`), a stage
  directory or a repository path named here does not exist.
- Decisions are not argued here; each part links the ADR that made them.

What the system does: it extracts forward-looking revenue (and gross-margin, capex) guidance from SEC filings, resolves each claim
against what the company later reported, predicts open claims with calibrated uncertainty, and shows company x metric family x horizon
track records next to the peer base rate (AGENTS.md section 1). Outcome prediction is the only learned task
([ADR-0005](../decisions/ADR-0005-single-outcome-task.md)). It is served by three frozen model bundles:
- A0, a quantile LightGBM with split-conformal intervals for revenue claims at t0
  ([ADR-0028](../decisions/ADR-0028-outcome-predictor-target-and-architecture.md));
- B2p, a TabPFN v2 model per horizon, giving the dynamic probability of an open claim as new filings arrive
  ([ADR-0041](../decisions/ADR-0041-analyst-consensus-benchmark.md));
- the M4-15 family models, TabPFN v2 or LightGBM with per-family Platt calibration, one per scored metric family
  ([ADR-0043](../decisions/ADR-0043-multi-family-outcome-predictor.md)).

Extraction is offline pretrained-LLM inference, and resolution is rules.

## 1. User interface: wireframes, screenshots and primary flows

_Waits on M4-06 (React frontend, five screens) for the final screenshots._ Available today:
- the wireframes of the five screens and the demo flow, `docs/design/wireframes/` (drawn 2026-10-15, M2-07.1; the MS1 proposal had
  none), indexed in `docs/design/README.md`;
- the MS2 page (`src/frontend/index.html`, served by nginx) that calls the API through `/api/`.

The primary flow to document (from `docs/design/wireframes/00-demo-flow.svg`): company ledger, then a claim that was not fulfilled
(claim detail), then an open claim (live claim), then calibration, then the resolvability ladder.

## 2. Solution architecture: components and how they interact

Overview picture: `docs/design/architecture.png` (from the author's PDF of 2026-10-28). Where the picture and this diagram differ, this
diagram is the reference. For example, the picture still has a "human verify" box, which was cut ([ADR-0010](../decisions/ADR-0010-human-verification-of-llm-extraction.md) rejected); `scripts/design_doc.py check` cannot check a picture.

```mermaid
flowchart LR
  subgraph EXT["External sources"]
    SEC["SEC EDGAR<br/>filings + XBRL<br/>at most 10 req/s"]
    MKT["Ken French, CRSP, macro agencies"]
    LLM["Claude through the Claude Code CLI<br/>(extraction, verification; each member's login)"]
    IBES["I/B/E/S consensus<br/>(licensed: members' machines only)"]
  end
  subgraph BATCH["Batch pipeline (one container and uv project per stage)"]
    ING["ingest<br/>compose:ingest-edgar, compose:ingest-market<br/>(also incremental, M5-04)"]
    AUD["audit<br/>src/audit"]
    PRO["process<br/>compose:process"]
    EXR["extract<br/>compose:extract (sample replay)<br/>src/extract/Dockerfile.run (full run)"]
    RES["resolve<br/>compose:resolve"]
    PRE["predict: fit, freeze, serve<br/>compose:predict<br/>A0, B2p, family models"]
    EVA["held-out evaluation<br/>src/eval (M4-02)"]
  end
  subgraph GCS["gs://claimledger (create-only layers)"]
    RAW["raw/"]
    PROC["processed/run_id/"]
    EXT2["extractions/run_id/"]
    LAB["labels/run_id/"]
    MOD["models/run_id/<br/>frozen bundles, serving tables"]
  end
  subgraph AUTO["Automation"]
    CI["GitHub Actions: ci, worklog-check<br/>.github/workflows/ci.yml"]
    MLW["ml-workflow: evaluate, gate, retrain<br/>.github/workflows/ml-workflow.yml"]
    VTX["Vertex AI pipeline<br/>deploy/vertex/pipeline/"]
  end
  subgraph SERVE["Serving"]
    BUN["API bundle<br/>src/api/bundle.py"]
    API["API, FastAPI<br/>compose:api :9000, Cloud Run"]
    WEB["web page, nginx<br/>compose:frontend :3000"]
  end
  SEC --> ING
  MKT --> ING
  ING --> RAW
  RAW --> AUD
  AUD -. expected counts .-> PRO
  RAW --> PRO --> PROC
  PROC --> EXR
  LLM --> EXR
  LLM -. non-numeric verdicts .-> RES
  EXR --> EXT2
  PROC --> RES
  EXT2 --> RES --> LAB
  LAB --> PRE
  PROC --> PRE
  IBES -. benchmark only .-> PRE
  PRE --> MOD
  MLW --> VTX --> MOD
  LAB --> BUN
  MOD --> BUN
  BUN --> API --> WEB
  LAB --> EVA
  MOD --> EVA
```

| Component | What it does | Where | Contract it publishes |
|---|---|---|---|
| ingest | downloads filings, XBRL and market data, create-only into `raw/`; the incremental path adds only new filings (M5-04) | `src/ingest/` | `src/ingest/README.md` |
| audit | recounts the raw layer independently and writes the expected counts `process` gates on ([ADR-0017](../decisions/ADR-0017-automated-pipeline-standing-rules.md), [ADR-0019](../decisions/ADR-0019-process-inputs-acceptance-time-and-audit-run.md)) | `src/audit/` | `docs/architecture.md`, "Contracts" |
| process | builds the processed tables (filings with t0, sentences, first-reported XBRL periods with revenue, gross profit and capex, filing context, companies) under a new run id | `src/process/` | `src/process/README.md` |
| extract | document-level few-shot LLM extraction with a verifier call; offline preprocessing, no learned weights ([ADR-0006](../decisions/ADR-0006-document-context-extraction-rules.md)) | `src/extract/` | `src/extract/schema/proposition.schema.json` |
| resolve | rules that turn a claim and later reported facts into a verdict with its source: XBRL for revenue, gross margin and capex; the company's release for non-GAAP; later filing text for non-numeric claims ([ADR-0032](../decisions/ADR-0032-d26-verify-every-verifiable-claim.md)); builds the label store and the shared split | `src/resolve/` | `src/resolve/README.md` |
| predict | fits and freezes the three model bundles on development claims, then writes the serving tables for live claims: t0 predictions (`serve.py t0`), dynamic probabilities (`serve.py dynamic`) and family probabilities (`families.py`). I/B/E/S and CRSP feed only the analyst benchmark, never a served model ([ADR-0041](../decisions/ADR-0041-analyst-consensus-benchmark.md)) | `src/predict/` | `src/predict/README.md` |
| eval | the one held-out evaluation (M4-02): checks of the frozen extraction, then the frozen candidates and baselines scored on the held-out claims | `src/eval/` | `src/eval/README.md` |
| ml-workflow and Vertex pipeline | on a pull request, evaluates a retrained candidate against the current model behind a promotion gate; on `main` and weekly, retrains on Vertex AI and promotes it only if it passes ([ADR-0047](../decisions/ADR-0047-promotion-gate-retrained-predictor.md)) | `.github/workflows/ml-workflow.yml`, `deploy/vertex/` | `deploy/vertex/README.md` |
| api | read-only API over a bundle built offline from the label store and the serving tables; on Cloud Run with the bundle baked into the image | `src/api/`, `deploy/cloudrun/` | `docs/api/openapi.yaml` ([ADR-0021](../decisions/ADR-0021-api-contract-v1.md)) |
| frontend | today the MS2 page on nginx; the React app of the five screens is M4-06 (planned) | `src/frontend/` | reads the API contract |
| explain | LLM + RAG explanation of each served probability (M4-10, planned; the template explanation is the MS4 fallback) | `src/explain` (planned) | `src/explain/schema/explanation.schema.json` (planned) |
| selection | ladder, IPW and bounds (M4-03, planned) | `src/selection` (planned) | `src/selection/README.md` (planned) |

The stages talk only through files under the GCS prefixes (or their local copies) and the documented contracts. No stage calls
another stage's service. The one online call is browser -> frontend -> API.

## 3. Technical architecture: technologies, frameworks, patterns

### Stack

Generated from the repository (`python3 scripts/design_doc.py write`):

<!-- BEGIN GENERATED: stack-table -->
| uv project | Python | Docker base image | Main libraries (locked in `uv.lock`) |
|---|---|---|---|
| `src/ingest` | >=3.12 | python:3.13-slim | google-cloud-storage 3.15.0 |
| `src/audit` | >=3.12 | python:3.13-slim | google-cloud-storage 3.17.1 |
| `src/process` | >=3.12 | python:3.13-slim | pandas 3.0.6, pyarrow 25.0.1, numpy 2.5.3, lxml 6.1.3, google-cloud-storage 3.16.0 |
| `src/extract` | >=3.12 | python:3.13-slim | pandas 3.0.6, pyarrow 26.0.0, numpy 2.5.4, jsonschema 4.26.0 |
| `src/resolve` | >=3.12 | python:3.13-slim | pandas 3.0.6, pyarrow 26.0.0, numpy 2.5.4 |
| `src/predict` | >=3.12 | python:3.13-slim | pydantic 2.14.3, pandas 3.0.6, pyarrow 26.0.0, numpy 2.5.4, lightgbm 4.7.0, tabpfn 10.2.0, torch 2.15.0, scikit-learn 1.9.1, wandb 0.31.0 |
| `src/eval` | >=3.12 | - | pandas 3.0.6, pyarrow 26.0.0, numpy 2.5.4, lightgbm 4.7.0, scikit-learn 1.9.1, jsonschema 4.26.0 |
| `src/api` | >=3.12 | python:3.13-slim | fastapi 0.143.0, uvicorn 0.54.0, pydantic 2.14.0, pandas 3.1.1, pyarrow 26.0.0, numpy 2.5.4, jsonschema 4.26.0 |
| `deploy/vertex/pipeline` | >=3.12 | - | pydantic 2.14.3, google-cloud-storage 3.17.1, kfp 2.18.0, google-cloud-aiplatform 2.7.0 |
| `src/frontend` (no uv project) | - | nginx:1.27-alpine | static page, no build step |
<!-- END GENERATED: stack-table -->

Around the code:
- Docker Compose for the local stack (`docker-compose.yml`; `Makefile`: `make run` for the sample profile, `make run-full`), and uv for
  every Python environment (`uv sync --frozen` in each image).
- GitHub Actions:
  - `ci.yml`: ruff, pytest per stage in its locked environment, image builds, a system test of the compose stack, and a coverage gate.
    A scope job runs only lint on drafts and no ci job on Markdown-only changes (M4-07.10). `main` is branch-protected.
  - `worklog-check.yml`: AGENTS.md section 2.
  - `ml-workflow.yml`: the promotion gate (M5-03).
- Google Cloud Storage for every data layer; Vertex AI pipelines for retraining on CPU; GCP VMs for the large one-off builds (processed
  runs, TabPFN fits); Cloud Run for the API; Weights & Biases for run tracking
  ([ADR-0026](../decisions/ADR-0026-tracker-and-vertex-training-budget-ms3.md)).

### Storage layout

`gs://claimledger/` has one top-level prefix per layer: `raw/`, `processed/`, `annotations/`, `extractions/`, `labels/`, `audit/`,
`runs/`, `models/` ([ADR-0017](../decisions/ADR-0017-automated-pipeline-standing-rules.md) C2). The table of prefixes, producers and
write rules is in `docs/architecture.md`, "GCS layout". The versions each container reads are in `data_versions.yaml` and
`docs/pipeline.md`.

### Design patterns

| Pattern | What it means here | Where it is enforced |
|---|---|---|
| Immutable, versioned layers | `raw/` is write-once; every derived layer is published create-only under a new run id, with a manifest of sha256 hashes; nothing is edited by hand | `src/process/README.md`, `src/resolve/label_store.py`, AGENTS.md section 5 |
| Data version in every output | each container prints a `DATA_VERSION` line at start-up; every API response carries `data_version` and `model_version` | `deploy/entrypoint.sh`, `scripts/data_version_line.py`, `docs/data-versioning.md` |
| Point in time | t0 is the EDGAR acceptance time; a feature may use only what was public at t0; `xbrl.as_of` never returns a later number, and `dataset.assert_point_in_time` checks every dated feature | `src/process/xbrl.py`, `src/predict/dataset.py` |
| One split, one guarded door to the held-out set | development before 2025-01-01, held-out from then, purged across the boundary; held-out rows are read only through `split.read_split(..., final_evaluation=True)`, and every such read is logged | `src/resolve/split.py` |
| Contracts between stages | each stage's README documents what it reads and writes; a change a consumer sees needs an ADR | AGENTS.md section 3, `docs/architecture.md` "Contracts" |
| Read-only, precomputed serving | the API computes no statistic at request time; it serves a bundle built offline | `src/api/bundle.py`, `docs/api/openapi.yaml` |
| Configuration by environment | every service reads its settings from environment variables with defaults; credentials are mounted at run time, never in an image | `src/api/README.md` "Configuration" |
| Prediction kept apart from the actual | the claim item has separate `prediction` and `actual` blocks; the actual is never a model input | `docs/api/openapi.yaml`, `src/api/main.py` |
| Frozen models, gated promotion | the served bundles are frozen with their data version, seed and code commit; a retrained model replaces the current one only through the promotion gate, on development folds | `src/predict/freeze.py`, `.github/workflows/ml-workflow.yml`, [ADR-0047](../decisions/ADR-0047-promotion-gate-retrained-predictor.md) |
| Licensed data never served | I/B/E/S stays on members' machines; the API and the frontend show only a model's probability, never a consensus or price value | AGENTS.md section 5, [ADR-0041](../decisions/ADR-0041-analyst-consensus-benchmark.md) |

## 4. Data flow: from ingestion to the frontend

Solid arrows are batch jobs; the dotted arrows at the end are the online request path. Each box names the data version on `main` at
`bba1dea` (2026-11-24; every id is in `data_versions.yaml`).

```mermaid
flowchart TB
  A["SEC EDGAR filings and XBRL"] -->|"batch: ingest, create-only; new filings only (M5-04)"| B["raw/ edgar-v0.5<br/>audited by audit_20261123_r1"]
  B -->|"batch: process; t0 = EDGAR acceptance time enters here"| C["processed/proc_20261123_r1<br/>filings (t0), sentences, first-reported XBRL periods<br/>(revenue, gross profit, capex)"]
  C -->|"batch: LLM few-shot extraction + verifier (offline inference)"| D["extractions/ ext_doc_v1, ext_doc_v1_d25, ext_doc_v1_d25b,<br/>ext_doc_v1_inc20261123: claims with metric, period, guidance, tier"]
  D --> E{"resolve (rules; release and filing text for non-GAAP and non-numeric)"}
  C -->|"facts first reported AFTER t0"| E
  E -->|"batch: create-only"| F["labels/labels_20261124_r1 (served)<br/>labels_20261123_r2 (the models' training run)<br/>verdict, verdict_source, evidence, realized value, split"]
  F -->|"development rows only"| G["fit and freeze (M4-01, M4-15)"]
  C -->|"features known at t0 only"| G
  G --> H["models/ m401_A0_frozen_20261123_r1, m401_B2p_frozen_20261123_r1,<br/>m415_bundle_20261123_r1"]
  F -->|"live claims"| S["serving tables: models/serving_20261124_r1<br/>t0 predictions, dynamic probability, family probabilities"]
  H --> S
  F --> I["API bundle (offline, deploy.sh)"]
  S --> I
  I -->|"baked into the API image"| J["API /v1, contract 1.4.0 (Cloud Run, compose)"]
  J -.->|"online: HTTP JSON"| K["frontend"]
  K -.->|"online"| L["browser"]
```

Where information enters, and why the prediction cannot see the answer:
- **t0** is set in `process` from the EDGAR acceptance time of the filing that states the claim (AGENTS.md section 5).
- **Inference inputs** are the claim's own fields plus history known at t0: first-reported XBRL rows with a known date on or before t0
  (`xbrl.as_of`), the company's earlier claims resolved strictly before t0, and the sentence's wording (`src/predict/features.py`).
  `dataset.assert_point_in_time` fails the build if any dated feature is later than t0. The dynamic probability is computed per weekly
  snapshot from what was public at the snapshot date; the API bundle rejects a snapshot dated before the claim's t0.
- **Labels** come from facts first reported after t0. They are written by the resolver into the label store and are used only as
  training targets and for evaluation. They never feed inference for the same claim.
- **Outcome prediction is the only learned task** ([ADR-0005](../decisions/ADR-0005-single-outcome-task.md)): the three frozen bundles
  above, fitted on development claims of `labels_20261123_r2` only. Extraction and resolution have no learned weights.
- **The held-out set** (claims issued from 2025-01-01) is shown in the app with its verdicts ([ADR-0025](../decisions/ADR-0025-heldout-claims-shown-in-the-api.md)). It is used for no model work, and its predictions are `withheld` until the one
  evaluation (M4-02).

## 5. Sequence diagrams

_Waits on the React frontend (M4-06) for the browser side of both flows._ The API side is fixed by contract 1.4.0 (the claim
item, search, `POST /v1/predict` with a claim id or a typed claim, the explanation). The ledger flow and the live-claim flow will be drawn,
each with its error and "insufficient support" branches.

## 6. API contract summary

The contract is `docs/api/openapi.yaml` (OpenAPI 3.1, [ADR-0021](../decisions/ADR-0021-api-contract-v1.md)); the service also
serves it at `/openapi.json` and `/docs`. Every response carries `data_version` and `model_version`; errors share one body with a
`request_id`. The table below is generated from the contract (`python3 scripts/design_doc.py write`):

<!-- BEGIN GENERATED: api-table -->
| Method | Path | Summary | Request (body or query) | Responses |
|---|---|---|---|---|
| GET | `/v1/health` | The process is up | - | 200 Health |
| GET | `/v1/ready` | The inputs are loaded (503 when a required input is missing) | - | 200 Ready; 503 Ready |
| GET | `/v1/version` | Code commit, data version, model version and which inputs exist | - | 200 Version |
| GET | `/v1/companies` | The companies served, with filing and claim counts | - | 200 CompanyList |
| GET | `/v1/companies/{cik}/claims` | The claims of one company (one shape for list and detail) | query: metric, horizon, scored, limit, offset | 200 ClaimList; 404 Error; 422 Error |
| GET | `/v1/companies/{cik}/ledger` | The company's track record by metric family x horizon, next to the peer base rate (never one company-level score) | - | 200 Ledger; 404 Error |
| GET | `/v1/claims/{claim_id}` | One claim, in the same shape as a list item | - | 200 ClaimDetail; 404 Error |
| POST | `/v1/predict` | The probability that a claim's guidance is met, from information available at the claim's t0 | oneOf [PredictRequest, PredictClaimInput] | 200 PredictResponse; 404 Error; 422 Error |
| GET | `/v1/claims` | Search claims across companies (Live claim picker, filters); the same claim item as every other claim response | query: q, cik, metric, horizon, state, status, source, issued_from, issued_to, sort, limit, offset | 200 ClaimSearch; 422 Error |
| GET | `/v1/claims/{claim_id}/explanation` | The explanation of the probability shown for one claim (M4-10), cached, template or unavailable with the reason | - | 200 ExplanationResponse; 404 Error |
| GET | `/v1/companies/{cik}/peers` | Who the company is compared with (the peer group behind the ledger's peer rate), and the rule that picked them | - | 200 Peers; 404 Error |
| GET | `/v1/calibration` | How accurate the served predictions and their uncertainty are, by evaluation set, model, year and horizon (precomputed) | query: metric, set | 200 Calibration; 422 Error |
| GET | `/v1/ladder` | What can and cannot be checked, fulfilment by resolvability tier, and the selection-corrected rates (precomputed) | query: metric | 200 Ladder; 422 Error |
<!-- END GENERATED: api-table -->

Every version after 1.1.0 is additive, so `/v1` stays (ADR-0021 decision 7):
- **1.2.0** (PRs #210, #217): `dynamic`, B2p's probability at the latest snapshot with its horizon and history (`display` says whether
  the app shows it), and `family_probability`, the M4-15 family model next to its base rate.
- **1.3.0** (PR #232, M4-11.6): `analyst_probability` (ADR-0041's consensus-only model) and `combined_probability`, in the shape of
  `dynamic`; probabilities only, never a consensus or price value.
- **1.4.0** (M4-05, [ADR-0048](../decisions/ADR-0048-api-contract-1-4-freeze.md)): what the five screens need. On the claim item: the
  verdict's `source` and `evidence` (an XBRL fact, a quoted SEC sentence, or a web page with retrieval time and hash), `resolved_at`,
  the `directional` verdict (ADR-0027), the `resolvability_tier`, an `explanation` pointer; `by_source` on ledger rows; search across
  companies; peers; calibration and ladder tables precomputed in the bundle (`src/api/tables.py`), each with a `TableStatus`; the
  template explanation until M4-10; a typed claim for `POST /v1/predict`, answered with the base rate. Request and response examples
  of every route, generated by the tests: [`docs/api/README.md`](../api/README.md).

## 7. Code organization

```
src/<stage>/       one directory per stage, each its own uv project (pyproject.toml, uv.lock), Dockerfile and README
  ingest/ audit/ process/          data
  extract/ resolve/ predict/ eval/ data science (predict holds every trained model and writes the serving tables)
  api/                             backend
  frontend/                        frontend (the MS2 nginx page; the React app is M4-06, planned)
tests/<stage>/     pytest per stage, offline (no GCS, no gitignored inputs); run in CI in the stage's own environment
deploy/            Cloud Run (deploy/cloudrun/), Vertex AI (deploy/vertex/), the container entrypoint
.github/workflows/ ci, worklog-check, ml-workflow (retraining behind the promotion gate), gcp-credentials
scripts/           repository tooling: the work log check, data version lines, the CI report, this document's generator
data/              small versioned inputs: the universe, the sample slice, annotation examples
docs/              plans, work log, ADRs, STATUS, contracts, this document
```

Separation rule: frontend, backend and data-science code do not import each other. They meet only through files and documented
contracts (AGENTS.md section 3). The frontend talks to the API over HTTP only. The cross-stage Python imports on `main` (`grep` at
`bba1dea`) go from later stages to earlier ones, never back:

| Importer | Imports | Why |
|---|---|---|
| `src/resolve` | `src.process.fiscal`, `src.process.xbrl` | fiscal periods and first-reported facts as of a date |
| `src/predict` | `src.process.fiscal`, `src.process.xbrl`; `src.resolve.split`, `src.resolve.rule` | point-in-time history; the shared split; the same predicate and tolerance as the resolver |
| `src/eval` | `src.resolve.split`, `src.resolve.rule`; `src.predict` (models, features, the frozen candidates' code); `src.extract.schema`, `src.extract.run` | the guarded read of the held-out set; scoring the frozen candidates with their own code; checking the frozen extraction against its schema |
| `src/api` | `src.resolve.split` (in `bundle.py`, offline) | reading the label store's splits when the bundle is built; the running service imports no other stage |

No stage imports `src.api` or the frontend, and the API imports no model code.
