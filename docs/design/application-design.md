# Claim Ledger: application design document (MS4, course item C4.1)

Plan M4-08 (`docs/plans/milestone4/08-design-document.md`). **Status: MS4 draft (2026-12-01; earlier drafts 2026-11-19, 2026-11-24 and
2026-11-30).** It describes `main` at `77bdcf5` (2026-12-01; API contract 1.4.0; the React frontend with screens 1 and 2 (PR #247)
and its visual design (PR #248); M4-05.9's cached LLM explanations in the API (PR #263); the ladder reading M4-03's committed estimates
once they are on `main` (PR #267)). The deployed service is Cloud Run revision `claimledger-api-00021-zif` with contract
1.4.0, released on 2026-11-30 by the weekly run's rerun `refresh_20261130_r2` (code `a7875290`, before PRs #263 and #267, so it
serves the template explanation only and no M4-03 ladder rows); the revision before it was `00019-baz`. Screens 3 to 5 merged on
2026-12-03 (PR #266, M4-06.4 to .6) and M4-03's selection stage on the same day (PR #249); part 1 shows their screenshots and parts 2
and 7 name their directories (updated 2026-12-03 for the MS4 submission, M4-09). Nobody other than the author has verified this
document yet (M4-08.8).

How this document stays true to the code:
- The two tables between `BEGIN GENERATED` / `END GENERATED` markers are written by `scripts/design_doc.py write` from
  `docs/api/openapi.yaml`, the `pyproject.toml` / `uv.lock` files and the Dockerfiles. Do not edit them by hand.
- `python3 scripts/design_doc.py check` fails when a generated table is stale, or when a compose service (`compose:<name>`), a stage
  directory or a repository path named here does not exist.
- Decisions are not argued here; each part links the ADR that made them.

What the system does: it extracts forward-looking revenue (and gross-margin, capex) guidance from SEC filings, resolves each claim
against what the company later reported, predicts open claims with calibrated uncertainty, and shows company x metric family x horizon
track records next to the peer base rate (AGENTS.md section 1). Outcome prediction is the only learned task
([ADR-0005](../decisions/ADR-0005-single-outcome-task.md)). Frozen models serve it, each fitted on development claims only:
- A0, a quantile LightGBM with split-conformal intervals for revenue claims at t0
  ([ADR-0028](../decisions/ADR-0028-outcome-predictor-target-and-architecture.md));
- B2p, a TabPFN v2 model per horizon, giving the dynamic probability of an open revenue claim as new filings arrive, from public
  company data only ([ADR-0041](../decisions/ADR-0041-analyst-consensus-benchmark.md));
- next to B2p, the consensus-only model (the analysts' implied view) and the combined model, fitted on the licensed I/B/E/S consensus and
  Compustat prices (ADR-0041, addendum of 2026-11-24); the app shows their probabilities, never a consensus or price value;
- the M4-15 family model, one TabPFN 3.5 bundle for every scored metric family
  ([ADR-0043](../decisions/ADR-0043-multi-family-outcome-predictor.md), amendment of 2026-11-24).

Extraction is offline pretrained-LLM inference, and resolution is rules.

## 1. User interface: wireframes, screenshots and primary flows

Where the UI stands:
- **Wireframes** of the five screens and the demo flow: `docs/design/wireframes/` (drawn 2026-10-15, M2-07.1; the MS1 proposal had
  none), indexed in `docs/design/README.md`.
- **MS2 page:** a static page on nginx that called the API through `/api/`; the React app replaced it on `main` (PR #247, merged
  2026-11-30).
- **React app (M4-06):** React, TypeScript and Vite (`src/frontend/`), served by nginx, which proxies `/api` to the API, so the page needs
  no CORS. Screens 1 and 2 are on `main` (PR #247) with the visual design of PR #248 (merged 2026-12-01: company search, track-record
  cards with a rate chart against the peer base rate, the guidance-versus-outcome chart, a layout that reflows on narrow screens).
  Screens 3 to 5 (live claim with the explanation panel, calibration, resolvability ladder) merged on 2026-12-03 (PR #266, M4-06.4
  to .6).

Screenshots of `main` on the sample stack (`make run`; the "Sample data" badge), taken for PRs #247 and #248 (entries
`docs/worklog/emilyyyliuu/1129.md` and `1130.md`):

| Screen 1, company ledger | Screen 2, claim detail |
|---|---|
| ![Company ledger: AAPL, revenue x quarter 88% (n = 17, interval 66%-97%) next to the peer base rate 100% (n = 187)](../evidence/ms4/m4-06_ledger.png) | ![Claim detail: AAPL revenue FY2019Q1, guided $89-93 billion, reported $84.31 billion, not fulfilled](../evidence/ms4/m4-06_claim_detail.png) |

| Screen 1 on a narrow (phone-width) screen | Error state, API unreachable |
|---|---|
| ![Company ledger on a narrow screen](../evidence/ms4/m4-06_narrow.png) | ![API unreachable: error states with retry and request id](../evidence/ms4/m4-06_error_api_down.png) |

Screens 3 to 5, taken for PR #266 (entry `docs/worklog/emilyyyliuu/1201.md`) with the frontend image run locally against the deployed
Cloud Run API (`API_UPSTREAM`, read-only GETs), because the sample stack has no serving bundle: there the calibration and ladder tables
are `unavailable` with their reason, and the live claim shows the base rate only (last image):

| Screen 3, live claim: the probability and why | Screen 4, calibration |
|---|---|
| ![Live claim on the deployed API: an open ANF revenue claim, 92% from model B2p, the base rate next to it, the template explanation with its source](../evidence/ms4/m4-06_live_claim_deployed.png) | ![Calibration on the deployed API: A0's error by fold year against the guidance midpoint and prior surprise, 80% interval coverage, the reliability diagram and Brier scores against the base rate](../evidence/ms4/m4-06_calibration.png) |

| Screen 5, resolvability ladder | Screen 3 typed-claim form, and screen 4 on the sample stack (empty state) |
|---|---|
| ![Resolvability ladder on the deployed API: the fulfilled rate by tier, the share that cannot be falsified, the naive rate next to the corrected methods, rates by verdict source](../evidence/ms4/m4-06_ladder.png) | ![Live claim, typed-claim form](../evidence/ms4/m4-06_live_claim_form.png) ![Calibration on the sample stack: tables unavailable with the reason](../evidence/ms4/m4-06_calibration_sample_unavailable.png) |

The ladder screenshot predates PR #249: its corrected rows say M4-03 has not published its estimates. The API reads them at the next
bundle build (M4-05, PR #267).

**Primary flow** (the demo script, from `docs/design/wireframes/00-demo-flow.svg`); each step names the screen and the API call behind
it (contract 1.4.0, part 6):
1. **Company ledger** (screen 1). Pick a company (`GET /v1/companies`). Its ledger shows, for each metric family x horizon, how many
   claims it made, how many were checked, the fulfilled rate with its 95% interval, and the peer rate next to it
   (`GET /v1/companies/{cik}/ledger`); never one company score. The claims below the ledger are paged
   (`GET /v1/companies/{cik}/claims`).
2. **Claim detail** (screen 2). Open a claim that was not fulfilled (`GET /v1/claims/{claim_id}`): the guidance sentence with a link to
   the SEC filing, the target period, the verdict with its source and evidence, the reported figure, and the model's estimate made at
   t0 in a separate box.
3. **Live claim** (screen 3). Find an open claim (`GET /v1/claims?state=open`) or type one: the probability that the guidance is met
   (`POST /v1/predict`), the dynamic, analyst and combined probabilities with what changed since the last snapshot, and the
   explanation (`GET /v1/claims/{claim_id}/explanation`).
4. **Calibration** (screen 4). How often the shown probabilities and intervals were right, on development folds and on the held-out
   test (`GET /v1/calibration?set=development|heldout`).
5. **Resolvability ladder** (screen 5). Which claims can be checked at all, the fulfilled rate by tier, and the naive rate next to the
   selection-corrected ones (`GET /v1/ladder`).

Every screen shows "Not investment advice. A miss is not an accusation of bad faith." (AGENTS.md section 5).

## 2. Solution architecture: components and how they interact

Overview picture: `docs/design/architecture.png` (rendered from `architecture.html`, redrawn on 2026-12-14). Where the picture and this diagram differ, this
diagram is the reference. For example, the picture still has a "human verify" box, which was cut ([ADR-0010](../decisions/ADR-0010-human-verification-of-llm-extraction.md) rejected); `scripts/design_doc.py check` cannot check a picture.

```mermaid
flowchart LR
  subgraph EXT["External sources"]
    SEC["SEC EDGAR<br/>filings + XBRL<br/>at most 10 req/s"]
    MKT["Ken French, CRSP, macro agencies"]
    LLM["Claude through the Claude Code CLI<br/>(extraction, verification)"]
    IBES["WRDS: I/B/E/S consensus, Compustat prices<br/>(licensed: private bucket only)"]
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
    WK["weekly cloud run, Mondays<br/>Cloud Scheduler, VM, deploy/refresh/"]
  end
  subgraph SERVE["Serving"]
    BUN["API bundle<br/>src/api/bundle.py"]
    API["API, FastAPI<br/>compose:api :9000, Cloud Run"]
    WEB["frontend, nginx<br/>compose:frontend :3000<br/>(React app, M4-06)"]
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
  IBES --> RAW
  IBES -. "consensus-only and combined models" .-> PRE
  PRE --> MOD
  MLW --> VTX --> MOD
  WK -. "new filings to a new serving run and Cloud Run revision" .-> ING
  LAB --> BUN
  MOD --> BUN
  BUN --> API --> WEB
  LAB --> EVA
  MOD --> EVA
```

| Component | What it does | Where | Contract it publishes |
|---|---|---|---|
| ingest | downloads filings, XBRL and market data, create-only into `raw/`; the incremental path adds only new filings (M5-04); the licensed WRDS pulls (I/B/E/S, Compustat) go to `gs://claimledger/raw/ibes/` and `gs://claimledger/raw/compustat/`, the private bucket | `src/ingest/`, `deploy/refresh/` | `src/ingest/README.md` |
| audit | recounts the raw layer independently and writes the expected counts `process` gates on ([ADR-0017](../decisions/ADR-0017-automated-pipeline-standing-rules.md), [ADR-0019](../decisions/ADR-0019-process-inputs-acceptance-time-and-audit-run.md)) | `src/audit/` | `docs/architecture.md`, "Contracts" |
| process | builds the processed tables (filings with t0, sentences, first-reported XBRL periods with revenue, gross profit and capex, filing context, companies) under a new run id | `src/process/` | `src/process/README.md` |
| extract | document-level few-shot LLM extraction with a verifier call; offline preprocessing, no learned weights ([ADR-0006](../decisions/ADR-0006-document-context-extraction-rules.md)) | `src/extract/` | `src/extract/schema/proposition.schema.json` |
| resolve | rules that turn a claim and later reported facts into a verdict with its source: XBRL for revenue, gross margin and capex; the company's release for non-GAAP; later filing text for non-numeric claims ([ADR-0032](../decisions/ADR-0032-d26-verify-every-verifiable-claim.md)); builds the label store and the shared split | `src/resolve/` | `src/resolve/README.md` |
| predict | fits and freezes the models on development claims, then writes the serving tables for live claims: t0 predictions (`serve.py t0`), the dynamic, consensus-only and combined probabilities (`serve.py dynamic` and the analyst serving of M4-11.6) and the family probabilities (`families.py`). The licensed data feed the consensus-only and combined models; the API shows only their probabilities ([ADR-0041](../decisions/ADR-0041-analyst-consensus-benchmark.md), addendum of 2026-11-24) | `src/predict/` | `src/predict/README.md` |
| eval | the one held-out evaluation (M4-02, protocol `ms4_heldout_v1`): the frozen extraction's checks, then the frozen candidates and baselines scored once on the held-out claims; M4-04's event table and the two trading tests of the held-out probabilities | `src/eval/` | `src/eval/README.md` |
| weekly cloud run | every Monday 08:00 UTC Cloud Scheduler starts a VM that runs the refresh image as the service account `claimledger-refresh`: new filings, audit, processed run, extraction of the new filings, label run, rescoring, a create-only serving run, a Cloud Run candidate with no traffic, a smoke test, then traffic only if every check passes (M5-04.9) | `deploy/refresh/`, `scripts/weekly_refresh.py` | `docs/runbooks/incremental-update.md` |
| ml-workflow and Vertex pipeline | on a pull request, evaluates a retrained candidate against the current model behind a promotion gate; on `main` and weekly, retrains on Vertex AI and promotes it only if it passes ([ADR-0047](../decisions/ADR-0047-promotion-gate-retrained-predictor.md)) | `.github/workflows/ml-workflow.yml`, `deploy/vertex/` | `deploy/vertex/README.md` |
| api | read-only API over a bundle built offline from the label store and the serving tables; on Cloud Run with the bundle baked into the image | `src/api/`, `deploy/cloudrun/` | `docs/api/openapi.yaml` ([ADR-0021](../decisions/ADR-0021-api-contract-v1.md)) |
| frontend | the React app (M4-06) on nginx: the five screens (PRs #247, #248, #266); typed from the contract (`src/frontend/src/api/types.ts`) | `src/frontend/` | reads the API contract |
| explain | LLM + RAG explanation of each served probability (M4-10, PR #255); the API serves its cached explanation while the probability shown is the one explained, else a labelled template from served values (contract 1.4.0, M4-05.9) | `src/explain/` | `src/explain/schema/explanation.schema.json` |
| selection | ladder, IPW and bounds on development claims (M4-03, PR #249) | `src/selection/` | `src/selection/README.md` |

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
| `src/frontend` (npm, no uv project) | - | node:22-alpine, nginx:1.27-alpine | node >=22, react 18.3.1, react-router-dom 6.30.1, vite 5.4.21, typescript 5.6.3, vitest 2.1.9, eslint 9.39.1 (`package.json`; locked in `package-lock.json`) |
<!-- END GENERATED: stack-table -->

Around the code:
- Docker Compose for the local stack (`docker-compose.yml`; `Makefile`: `make run` for the sample profile, `make run-full`), and uv for
  every Python environment (`uv sync --frozen` in each image).
- GitHub Actions:
  - `ci.yml`: ruff, pytest per stage in its locked environment, image builds, a system test of the compose stack (with the primary
    flow in headless Chromium driven by Playwright, `tests/system/test_browser.py`, M4-07.3), and a coverage gate.
    A scope job runs only lint on drafts and no ci job on Markdown-only changes (M4-07.10). `main` is branch-protected.
  - `worklog-check.yml`: AGENTS.md section 2.
  - `ml-workflow.yml`: the promotion gate (M5-03).
- Google Cloud Storage for every data layer; Vertex AI pipelines for retraining on CPU; GCP VMs for the large one-off builds (processed
  runs, TabPFN fits) and for the weekly cloud run (Cloud Scheduler, Mondays 08:00 UTC, starts a VM from a template, `deploy/refresh/`; the SEC
  user agent and the Claude Code token come from Secret Manager, never from an image). The run never logs in to WRDS, which asks for a
  Duo approval per IP: a member pulls I/B/E/S and Compustat on their own machine (`deploy/refresh/wrds_pull_local.sh`) into the
  private bucket, and the run uses the newest pull or skips the analyst models; Cloud Run for the API; Weights & Biases for run tracking
  ([ADR-0026](../decisions/ADR-0026-tracker-and-vertex-training-budget-ms3.md)).
- The React frontend (PR #247): Node 22, Vite, TypeScript, Vitest, ESLint, built into an nginx image; the stack table's last row reads
  its versions from `src/frontend/package.json`.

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
| Licensed data never served | I/B/E/S, Compustat, CRSP and the models fitted on them live only in the private bucket and the weekly run, never in git, an image, the API or the frontend; the API shows only a model's probability, never a consensus or price value | AGENTS.md section 5, [ADR-0041](../decisions/ADR-0041-analyst-consensus-benchmark.md) (addendum of 2026-11-24), [ADR-0003](../decisions/ADR-0003-market-and-industry-data-sources.md) |
| Release only after checks | the weekly run deploys a Cloud Run candidate with no traffic, smoke-tests it, and moves traffic only if every check passes; a failed run releases nothing | `deploy/refresh/refresh.sh`, `scripts/weekly_refresh.py` |

## 4. Data flow: from ingestion to the frontend

Solid arrows are batch jobs; the dotted arrows at the end are the online request path. The ids are those of the deployed service
(revision `claimledger-api-00021-zif`, contract 1.4.0, since 2026-11-30): the weekly cloud run's rerun `refresh_20261130_r2`
(`docs/worklog/longtimenos/1130.md`) built the boxes marked "weekly run", extracting the 10 new filings as `ext_doc_v1_vx20261130_r1`;
the models were fitted earlier on development claims and are only rescored there. The weekly run's ids are in
`docs/STATUS.md` and its work log entry; `data_versions.yaml`'s `serving` entry still names `serving_20261126_r2` (the rerun did not
update it).

```mermaid
flowchart TB
  A["SEC EDGAR filings and XBRL"] -->|"batch: ingest, create-only; new filings only"| B["raw/ edgar-v0.5<br/>audited by the weekly run's audit stage"]
  W["WRDS: I/B/E/S, Compustat (licensed)"] -->|"batch: a member's local pull, private bucket"| WB["raw/ibes/2026-11-25, raw/compustat/2026-11-25"]
  B -->|"batch: process; t0 = EDGAR acceptance time enters here"| C["processed/proc_20261130_r2 (weekly run)<br/>filings (t0), sentences, first-reported XBRL periods<br/>(revenue, gross profit, capex)"]
  C -->|"batch: LLM few-shot extraction + verifier, new filings only"| D["extractions/ ext_doc_v1, ext_doc_v1_d25, ext_doc_v1_d25b,<br/>and the increments: claims with metric, period, guidance, tier"]
  D --> E{"resolve (rules; release and filing text for non-GAAP and non-numeric)"}
  C -->|"facts first reported AFTER t0"| E
  E -->|"batch: create-only, label gate"| F["labels/labels_20261130_r1 (weekly run)<br/>verdict, verdict_source, evidence, realized value, split"]
  T["labels_20261123_r2, development rows only"] -->|"fit and freeze once (M4-01, M4-11.6, M4-15)"| H["models/ m401_A0_frozen_20261123_r1, m401_B2p_frozen_20261123_r1,<br/>consensus-only and combined models, m415_bundle_20261124_r1"]
  F -->|"live claims, rescored weekly"| S["serving tables: models/serving_20261130_r1<br/>A0 at t0, B2p, consensus-only, combined, families"]
  H --> S
  WB -->|"consensus and prices known at the snapshot"| S
  F --> I["API bundle (offline, src/api/bundle.py)"]
  S --> I
  I -->|"baked into the API image; candidate, smoke test, traffic"| J["API /v1 on Cloud Run, contract 1.4.0"]
  J -.->|"online: HTTP JSON"| K["frontend (nginx, /api proxy)"]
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
- **Outcome prediction is the only learned task** ([ADR-0005](../decisions/ADR-0005-single-outcome-task.md)): the frozen models
  above, fitted on development claims of `labels_20261123_r2` only; the weekly run rescores live claims with them and never refits.
  Extraction and resolution have no learned weights.
- **Licensed inputs** (I/B/E/S, Compustat) enter only the consensus-only and combined models' features at each snapshot, and leave the
  serving run only as probabilities; the consensus-only probability is `not_available` when the consensus is older than the freshness
  gate (ADR-0041, addendum of 2026-11-24).
- **The held-out set** (claims issued from 2025-01-01) is shown in the app with its verdicts ([ADR-0025](../decisions/ADR-0025-heldout-claims-shown-in-the-api.md)). It is used for no model work, and its predictions are `withheld` until the one
  evaluation. That evaluation (M4-02, protocol `ms4_heldout_v1`) has run once; its aggregate results are in
  `docs/experiments/ms4-heldout.md`, and contract 1.4.0 serves them as the held-out calibration tables. The M4-15 family bundle has
  its own one-time held-out result (M4-15.11, protocol `m415_heldout_v1`, `docs/evidence/ms4/heldout_m415/README.md`).

## 5. Sequence diagrams

Both flows run against precomputed tables: the API reads the claims, the serving probabilities and the calibration and ladder tables
from the bundle baked into its image, and calls no model and no LLM at request time. The page calls the API on its own origin: nginx in
the frontend container proxies `/api/` to the API (`src/frontend/nginx.conf.template`, `src/frontend/src/api/client.ts`), so there is no CORS. Every error
has one body with a `request_id`, which the page shows (`ApiError` in `client.ts`).

**Ledger flow** (screens 1 and 2; the page routes `companies/:cik` and `claims/:id`, `src/frontend/src/App.tsx`):

```mermaid
sequenceDiagram
  actor U as User
  participant W as React page (nginx)
  participant A as API /v1 (Cloud Run)
  participant B as bundle in the image
  U->>W: open the site
  W->>A: GET /api/v1/companies
  A->>B: companies table
  A-->>W: 200 CompanyList
  U->>W: pick a company (companies/:cik)
  par ledger and claims
    W->>A: GET /v1/companies/{cik}/ledger
    A-->>W: 200 Ledger (metric family x horizon, peer rate, interval, n, by source)
  and
    W->>A: GET /v1/companies/{cik}/claims?metric&horizon&scored
    A-->>W: 200 ClaimList
  end
  alt unknown CIK
    A-->>W: 404 Error {request_id}
    W-->>U: "not found" state with the request id
  else bad filter value
    A-->>W: 422 Error {request_id}
  end
  U->>W: open a claim (claims/:id, id percent-encoded)
  W->>A: GET /v1/claims/{claim_id}
  A-->>W: 200 ClaimDetail (quote, verdict, verdict_source, evidence link, notice)
  W-->>U: claim card with the source sentence and the not-investment-advice notice
  opt API down
    W-->>U: "the API is not reachable" (nginx 502, not JSON)
  end
```

What the user sees at the two ends of this flow (sample stack; the screenshots of part 1): the ledger after "pick a company", and the
claim card after "open a claim", with the guided range, the first-reported figure and the model's estimate in its own box.

| After `GET /v1/companies/{cik}/ledger` and `/claims` | After `GET /v1/claims/{claim_id}` |
|---|---|
| ![Company ledger](../evidence/ms4/m4-06_ledger.png) | ![Claim detail](../evidence/ms4/m4-06_claim_detail.png) |

**Live-claim flow** (screens 3 to 5; contract 1.4.0; the frontend screens are M4-06.4 to M4-06.6):

```mermaid
sequenceDiagram
  actor U as User
  participant W as React page (nginx)
  participant A as API /v1 (Cloud Run)
  participant B as bundle in the image
  U->>W: open "Live claims", type a ticker
  W->>A: GET /v1/claims?state=open&q=...
  A->>B: claims where no verdict yet
  A-->>W: 200 ClaimSearch
  U->>W: pick a claim, or type one (metric, period, guidance)
  W->>A: POST /v1/predict {claim_id} or {cik, metric, period, guidance}
  A->>B: serving tables (A0 at t0, B2p, consensus-only, combined)
  alt available
    A-->>W: 200 probability, interval, family probability, analyst and combined probabilities
  else insufficient_support
    A-->>W: 200 no probability, with the reason
  else withheld
    A-->>W: 200 held-out claim with a verdict: shown, not predicted (ADR-0025)
  else typed claim
    A-->>W: 200 the base rate of its family and horizon, input id "input:..."
  else unknown claim or invalid body
    A-->>W: 404 or 422 Error {request_id}
  end
  W->>A: GET /v1/claims/{claim_id}/explanation
  A-->>W: 200 cached or template explanation, or unavailable with the reason
  U->>W: "how good are these numbers?"
  W->>A: GET /v1/calibration?metric=revenue&set=development
  A-->>W: 200 tables, each with status (unavailable until produced)
  W-->>U: probability with its interval, calibration, and the notice
```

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
  template explanation, or M4-10's cached one while it explains the probability shown (M4-05.9); a typed claim for `POST /v1/predict`, answered with the base rate. Request and response examples
  of every route, generated by the tests: [`docs/api/README.md`](../api/README.md).

## 7. Code organization

```
src/<stage>/       one directory per stage, each its own uv project (pyproject.toml, uv.lock), Dockerfile and README
  ingest/ audit/ process/          data
  extract/ resolve/ predict/ eval/ data science (predict holds every trained model and writes the serving tables)
  explain/ selection/              data science: M4-10 explanations, M4-03 selection correction
  api/                             backend
  frontend/                        frontend (the React app, Vite and TypeScript behind nginx; PRs #247, #248, #266); its Vitest
                                   tests sit next to the pages (src/frontend/src/**/*.test.tsx)
tests/<stage>/     pytest per stage, offline (no GCS, no gitignored inputs); run in CI in the stage's own environment;
                   tests/system/ = the primary flow against the running sample stack (HTTP and Playwright)
deploy/            Cloud Run (deploy/cloudrun/), Vertex AI (deploy/vertex/), the weekly cloud run's VM script (deploy/refresh/),
                   the container entrypoint
.github/workflows/ ci, worklog-check, ml-workflow (retraining behind the promotion gate), gcp-credentials
scripts/           repository tooling: the work log check, data version lines, the CI report, the weekly run's driver
                   (weekly_refresh.py), this document's generator
data/              small versioned inputs: the universe, the sample slice, annotation examples
docs/              plans, work log, ADRs, STATUS, contracts, this document
```

Separation rule: frontend, backend and data-science code do not import each other. They meet only through files and documented
contracts (AGENTS.md section 3). The frontend talks to the API over HTTP only. The cross-stage Python imports on `main` (`grep` at
`7770df77`) go from later stages to earlier ones, never back:

| Importer | Imports | Why |
|---|---|---|
| `src/resolve` | `src.process.fiscal`, `src.process.xbrl` | fiscal periods and first-reported facts as of a date |
| `src/predict` | `src.process.fiscal`, `src.process.xbrl`; `src.resolve.split`, `src.resolve.rule` | point-in-time history; the shared split; the same predicate and tolerance as the resolver |
| `src/eval` | `src.process.xbrl`; `src.resolve.split`, `src.resolve.rule`; `src.predict` (baselines, consensus, data, dataset, dynamic, families, features, freeze, groupb, models, points, predictor, price, xguide); `src.extract.schema`, `src.extract.run` | first-reported actuals for the M4-04 trading tests; the guarded read of the held-out set; scoring the frozen candidates with their own code; checking the frozen extraction against its schema |
| `src/api` | `src.resolve.split` (in `bundle.py`, offline) | reading the label store's splits when the bundle is built; the running service imports no other stage |

No stage imports `src.api` or the frontend, and the API imports no model code.
