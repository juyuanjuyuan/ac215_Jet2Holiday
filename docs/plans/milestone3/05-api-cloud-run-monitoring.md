---
title: Prediction API v1 on Cloud Run with Cloud Logging, tests and documented redeploy
plan_id: M3-05
milestone: 3
stage: api/mlops
status: done
owner: juyuanjuyuan
reviewers: []
internal_due: 2026-11-11
depends_on: [M2-07, M3-04]
course_reqs: [C3.4, C3.6, C3.7]
proposal_refs: ["team proposal MS3: prediction API on Cloud Run with logging", "skills/4-service-and-deploy.md 4.1 API rules"]
created: 2026-10-08
updated: 2026-11-09
---

# M3-05 API, Cloud Run deployment and monitoring

> Part of Milestone 3 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

A read-only FastAPI service, deployed on Cloud Run and reachable by the teaching staff, that serves the ledger (claims, verdicts, links to sources) and the predictor's output for open and past claims. It logs structured JSON to Cloud Logging with documented queries, has unit and integration tests, and can be redeployed and rolled back from documented commands.

## Requirement trace

- C3.4 serverless deployment (public or staff-accessible; document configuration and redeploy); C3.6 logging at minimum, documented access, what is monitored; C3.7 functional API with documented endpoints, formats, examples, and unit or integration tests.
- `skills/4-service-and-deploy.md` 4.1: read-only over published results; every response carries data version and model version; verdicts link to the source filing and sentence; never a single company-level score (company x metric family x horizon with the peer base rate, sample size and uncertainty); open claims return the interval, the threshold, the implied probability or "insufficient support"; unscorable claims returned with the reason; one response shape for list and detail; uniform errors; no secrets or full filing text in logs; `/health`.

## Current state (as of 2026-11-09)

- **M3-05 is done (2026-11-09).** All seven tasks are `done`. ADR-0021, the API contract (`docs/api/openapi.yaml` 1.1.0), was
  accepted on 2026-11-09 by its two reviewers: longtimenos (M3-04 owner) and emilyyyliuu (built the MS2 page; the M4-06 frontend
  owner is TBD). Their edits are in: the fold note's wording, the contract's description, and `x-frontend` marks on the fields the
  page reads (`docs/worklog/juyuanjuyuan/1109.md`). Since 2026-11-09 the live service is revision `claimledger-api-00007-p9p`
  (commit `86fd60e79b97`, the same bundle as `00006-wf9` below, with the reviewed fold note; smoke 11/11;
  `docs/evidence/ms3/cloudrun_m305_closed.txt`).

- Branch `juyuanjuyuan/api-m3-05-cloud-run` (PR #94, merged into `main` 2026-11-06;
  `docs/worklog/juyuanjuyuan/1103.md`, `1104.md`, `1106.md`): contract v1 (`docs/api/openapi.yaml`,
  ADR-0021), `/v1` routes with `/v1/ready`, the ledger and `POST /v1/predict` (labelled baseline), Cloud Logging JSON lines,
  CORS from an environment variable, 66 offline tests (98% coverage of `src/api`), and `deploy/cloudrun/` (Dockerfile, `deploy.sh`,
  runbook). **Deployed 2026-11-03 by the owner** with the runbook's defaults: service `claimledger-api` in `us-central1`, first revision
  `claimledger-api-00001-p7w` (commit `702b641abfc3`), public read-only, min 0 / max 2 instances,
  https://claimledger-api-y4o5dixf6a-uc.a.run.app. The smoke test against it passed and the documented Cloud Logging query returned its
  request lines (`docs/evidence/ms3/`). A redeploy (revision `claimledger-api-00002-mch`, commit `3d353436b200`) and a rollback
  to `00001-p7w` and forward again were run with the runbook's commands. On 2026-11-04 a second person (paranxia919, PR #95) ran the
  runbook from PR #94's code: revision `claimledger-api-00003-mj2` (commit `9c3d4912f99c`), a rollback to
  `00002-mch` and forward again, smoke 13/13 each time; the seven runbook notes of that run are fixed in `deploy.sh`, the smoke script
  (`--expect-commit`) and the runbook. Assumption 1 holds: Cloud Run is enabled and the bucket is in `US-CENTRAL1`, the service's region.
  D10 for Cloud Run decided 2026-11-06 by the owner: USD 10 until the end of the course for the service and its Artifact Registry images
  (expected about USD 0 a month at min 0 / max 2; above the cap, scale down or stop the service and ask; a GCP budget alert is not set up).
  D11 decided for MS3 2026-11-07 by the TF's answer (ADR-0024): public, unauthenticated, read-only; the live service is unchanged.
- **Since 2026-11-08 the service serves the whole label store `labels_20261106_r1`, held-out claims included** (ewu18, PR #106;
  `proc_20261104_r1`). Revision `claimledger-api-00005-n9c` (commit `d0949b47b8ed`, 100% of traffic) has served it since 06:22 UTC.
  - `src/api/bundle.py` builds a serving bundle from the label store, its processed run and its extraction records, through
    `split.read_split`. It is baked into the image (`deploy.sh bundle`).
  - Contents: 210,835 claims (development 180,356, purged 657, live 535, held-out 29,287), 339 companies, 21,141 filings. The
    source sentence is the record's `raw_span`.
  - **Held-out claims are shown with their verdicts.** That was the owner's decision on 2026-11-08 (ADR-0025, PR #110, team
    confirmation requested). `POST /v1/predict` answers `withheld` for them. The notice and the ledger note say they are not for
    model work, and AGENTS.md section 5 forbids using them for it.
  - The held-out read is logged with its purpose (`ingest_outputs/heldout_access.jsonl`, one line per build).
    `INCLUDE_HELDOUT=0 deploy.sh bundle` builds without them.
  - Revisions:
    - `00004-kqh` (commit `1e7e42d7addf`, PR #109): the same data without the held-out claims (404). Deployed 05:59 UTC with the
      owner's approval.
    - `00003-mj2`: the 5-company sample.
  - Container memory: 467 MiB of 1 GiB.
  - Smoke test on the public URL: 11 requests, 0 failed. A held-out claim with a verdict gets `withheld`
    (`docs/evidence/ms3/cloudrun_heldout_served.txt`; before: `cloudrun_label_store.txt`).
  - No M2-09 baselines exist for this label store.
  - Branches `juyuanjuyuan/api-m3-05-label-store` and `juyuanjuyuan/api-m3-05-heldout-served`; `docs/worklog/juyuanjuyuan/1107.md`
    and `1108.md`.
- **Since 2026-11-08 (04:51 UTC on 11-09) the service also serves the M3-04 v0 predictions** `m304_v0_base_20261108_r1`
  (longtimenos, PR #113). Revision `claimledger-api-00006-wf9` (commit `6c62a71f8c7c`, PR #112) serves them, with 100% of traffic.
  - The table is published create-only at `gs://claimledger/models/m304_v0_base_20261108_r1/`. Its sha256 is checked by the builder
    and baked into the image.
  - Rows: 4,737 (development 4,206 out of sample by rolling fold 2019-2024; live 531 by the final model).
  - `model_version` is `m3-04-v0:m304_v0_base_20261108_r1`.
  - Contract 1.1.0 (ADR-0021 decision 7):
    - the claim's `prediction.model` and `POST /v1/predict`'s `prediction.outcome` give the median of the realized value and its 80%
      interval;
    - the probability stays the development base rate (the D8 proposal);
    - held-out claims with a verdict stay `withheld`;
    - other claims say why they have no estimate.
  - Smoke 11/11 on the public URL; local container 391 MiB of 1 GiB (`docs/evidence/ms3/cloudrun_predictions_m304_v0.txt`).
  - The page (`src/frontend`, not deployed on its own; M3-05.6 runs it against the URL) shows a model estimate box. It was checked
    on the real bundle in a local container.
- Peers are all other served companies, unweighted (owner's decision 2026-11-07; ADR-0021 decision 4; assumption 3). The served
  companies have `ff12`, but only about 160 of them have scored claims, so industry cells would be too small. Industry peers are
  revisited in MS4.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-05.1 | API contract v1 as an OpenAPI file plus an ADR: resources `companies`, `claims`, `ledger` (company x metric family x horizon with peer base rate, n, interval), `predictions` (`POST /predict` for an open claim), `version`; versioned path prefix `/v1`; error body `{error:{code,message,request_id}}`; pagination; every response has `data_version` and `model_version`. Mark which fields the frontend (M4-06) depends on | `docs/api/openapi.yaml`, `docs/decisions/ADR-NNNN-api-contract-v1.md` | none; the contract has consumers (frontend), so tag the owner | done 2026-11-09: `docs/api/openapi.yaml` 1.1.0 (1.0.0 with PR #94; 1.1.0 adds the M3-04 estimate, ADR-0021 decision 7) and ADR-0021, accepted 2026-11-09 by longtimenos (M3-04 owner) and emilyyyliuu (built the MS2 page; M4-06 owner TBD). The fields the page reads are marked `x-frontend: true` and a test keeps them marked (`tests/api/test_contract.py`). `docs/worklog/juyuanjuyuan/1109.md` |
| M3-05.2 | Implement the endpoints over the label store and the predictor artifact (loaded at start from the immutable image for MS3; GCS loading is M5-03); config by environment variables; `/health` (process up) and `/ready` (artifacts loaded) | `src/api/` | none | done 2026-11-08: the label store `labels_20261106_r1` is served through the serving bundle `src/api/bundle.py` (held-out claims shown with predictions withheld, ADR-0025; `docs/worklog/juyuanjuyuan/1107.md`). The M3-04 v0 batch predictions `m304_v0_base_20261108_r1` (longtimenos, PR #113) are baked into the image, which loads them at start: `bundle.py --predictions` checks the published sha256 and the table; contract 1.1.0 adds `prediction.model` and `prediction.outcome` (ADR-0021 decision 7); `model_version` is `m3-04-v0:m304_v0_base_20261108_r1`. Revision `00006-wf9`, commit `6c62a71f8c7c` (`docs/worklog/juyuanjuyuan/1108.md`, PR #112) |
| M3-05.3 | Container and Cloud Run service: image to Artifact Registry tagged with the commit; `gcloud run deploy` flags committed in `deploy/cloudrun/deploy.sh` or a service YAML (region, memory, CPU, concurrency, min instances 0, max instances small, service account, env, timeout); auth per D11; documented redeploy (`make deploy-cloudrun`) and rollback (route traffic to the previous revision) | `deploy/cloudrun/`, README "Deploy" | **[SIDE EFFECT]** creates and updates a Cloud Run service; spend; approval D10 | done 2026-11-04: deployed 2026-11-03 by the owner (revision `00001-p7w`, commit `702b641abfc3`, public, min 0 / max 2); redeploy (`make deploy-cloudrun`, revision `00002-mch`, commit `3d353436b200`) and rollback to `00001-p7w` and forward again run the same day by the owner's agent, smoke 13/13 each time (`docs/evidence/ms3/redeploy_rollback.txt`); second person: paranxia919 on 2026-11-04 (revision `00003-mj2`, commit `9c3d4912f99c`, rollback to `00002-mch` and forward, smoke 13/13 each time; `docs/evidence/ms3/second_run_paranxia919.txt`, `docs/worklog/paranxia919/1104.md`, [PR #95](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/95)); its runbook notes fixed (`docs/worklog/juyuanjuyuan/1104.md`, PR #94). D10: USD 10 cap decided 2026-11-06; D11 decided for MS3 2026-11-07 (ADR-0024: public read-only, accepted by the TF). Redeploy 2026-11-08 with the label store (`deploy.sh bundle`, then `deploy.sh all`): revision `00004-kqh`, commit `1e7e42d7addf`, smoke 11/11 (`docs/evidence/ms3/cloudrun_label_store.txt`); with the held-out claims (ADR-0025): revision `00005-n9c`, commit `d0949b47b8ed`, smoke 11/11 (`cloudrun_heldout_served.txt`); with the M3-04 v0 predictions (`PREDICT_RUN=m304_v0_base_20261108_r1 deploy.sh bundle`, then `deploy.sh all`): revision `00006-wf9`, commit `6c62a71f8c7c`, smoke 11/11 (`cloudrun_predictions_m304_v0.txt`); with the reviewed fold note (ADR-0021 accepted): revision `00007-p9p`, commit `86fd60e79b97`, smoke 11/11 (`cloudrun_m305_closed.txt`) |
| M3-05.4 | Logging: JSON logs to stdout (severity, request id, route, status, latency, data and model versions; no secrets, no filing text); documented `gcloud logging read` queries and console steps; a short table "what is monitored, where to look" (Cloud Logging, and the built-in Cloud Run metrics page) | README "Monitoring" | none (Cloud Run sends stdout to Cloud Logging by itself) | done: the documented query returned all 13 smoke request lines with their request ids, and the malformed request gave one WARNING line with the 422 body's request id (`docs/evidence/ms3/cloud_logging_smoke.txt`, console screenshots `cloud_logging_console.png` and `cloud_logging_warning_422.png`); the fix that keeps a claim id's `#n` in the logged path is live since revision `00002-mch` (`docs/worklog/juyuanjuyuan/1103.md`, PR #94); `deploy.sh logs` also shows the revision that answered (2026-11-04) |
| M3-05.5 | Tests: unit (models, serialization, error shape, predicate logic), integration (test client against a small real parquet fixture and a tiny trained model), contract test (responses validate against `openapi.yaml`), and a smoke script against the deployed URL; coverage report in CI-ready form (`pytest --cov`), aim at 50% or more already, because MS4 requires it | `tests/api/`, `scripts/smoke_cloudrun.sh` | none | done 2026-11-08: 211 tests (unit, integration, contract), 97% coverage, 0 skipped. `tests/api/test_model_predictions.py` is the integration test with a small predictions fixture in the M3-04 table's shape: M3-04 serves batch predictions, so the API loads a table, not a model. It covers the builder's 16 refusals, the claim and predict fields, held-out claims with a verdict still `withheld`, and the contract. Run once on the published table: the real bundle's model block for all 210,835 claims matched the predictor's `run.json` counts. `scripts/smoke_cloudrun.py` passed against the local amd64 image and the deployed URL (11 requests, 0 failed). With `--expect-commit` it waits until that commit answers and fails otherwise (checked 2026-11-04 with the right and a wrong commit). `docs/worklog/juyuanjuyuan/1108.md`, PR #112 |
| M3-05.6 | Point the MS2 static frontend at the Cloud Run URL via a config value (CORS allow-list); keep the compose profile on localhost | config + test | none | done 2026-11-06: the MS2 page's nginx forwards `/api/` to `API_UPSTREAM` (default `http://api:9000`, the compose api; the Cloud Run URL by config); `CORS_ALLOW_ORIGINS` for direct browser calls. Checked with the frontend image built from this branch and `API_UPSTREAM` set to the Cloud Run URL: `scripts/smoke_cloudrun.py http://localhost:3000/api` 13 requests, 0 failed (commit `9c3d4912f99c` answered), and the page in a browser loaded the companies, the ledger, a claim detail and the footer versions from Cloud Run (`docs/evidence/ms3/frontend_cloudrun.txt`, `frontend_cloudrun_smoke.txt`; `docs/worklog/juyuanjuyuan/1106.md`, PR #94) |
| M3-05.7 | Evidence: `curl` of `/health`, a ledger request and a prediction request against the public URL; screenshot of Cloud Logging | `docs/evidence/ms3/` | none | done: in `docs/evidence/ms3/`: `smoke_cloudrun.txt` (curl transcript of health, ledger and predict against the public URL), `cloud_logging_smoke.txt`, the Logs Explorer screenshots `cloud_logging_console.png` (13 request lines) and `cloud_logging_warning_422.png` (the one WARNING line of the malformed request), `cloudrun_revisions.png`, `cloudrun_docs.png` (`docs/worklog/juyuanjuyuan/1103.md`, PR #94); `cloudrun_curl.png`, the owner's terminal with `POST /v1/predict` against the public URL and its response (added 2026-11-06, `docs/worklog/juyuanjuyuan/1106.md`); `cloudrun_label_store.txt` (2026-11-08: revisions, smoke, `/v1/version` and `/v1/ready`, held-out ids answering 404, the AAPL ledger, Cloud Logging lines of revision `00004-kqh`; `docs/worklog/juyuanjuyuan/1108.md`); `cloudrun_heldout_served.txt` (2026-11-08: revision `00005-n9c`, smoke, held-out ids answering 200, a held-out claim with a verdict answering `withheld`, the notice, Cloud Logging lines; no held-out verdict counts); `cloudrun_predictions_m304_v0.txt` (2026-11-08: revision `00006-wf9`, smoke, `/v1/version` and `/v1/ready` with 4,737 prediction rows, the model estimate for one claim of each case, `POST /v1/predict` with `outcome`, the service's environment, Cloud Logging lines, no error lines); `cloudrun_m305_closed.txt` (2026-11-09: revision `00007-p9p`, smoke, the reviewed fold and final notes live, held-out `withheld`, no error lines) |

## Acceptance

- `curl -s https://<service-url>/v1/health` returns OK from a machine outside the team's network (or from the TF's account if IAM-protected); a prediction request returns the interval, threshold, probability or "insufficient support", plus model and data versions.
- The OpenAPI file validates; the contract test passes.
- M3-05.1/.2 specify numerical prediction target/transform, unit, target period and point/quantile outputs from the trained outcome predictor, alongside its interval/probability where supported. Claim-detail XBRL actuals remain separate from open-claim predictions; model/data/extraction versions and t0 context are traceable. M3-05.5 tests field roles and units. Extraction runs offline as preprocessing, with no mandatory live LLM call on an API request (ADR-0005).
- `uv run --project src/api python -m pytest tests/api -q -rs --cov=src/api` passes with the coverage number quoted; skipped count quoted.
- The README commands for deploy, redeploy and rollback were executed once by a second person (met 2026-11-04, M3-05.3).
- Logs: the documented query returns the last requests with request ids; a deliberately malformed request produces one WARNING log line (4xx; ERROR is for 5xx) and one error response in the uniform shape, with the same request id.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Cloud Run is enabled in the project and the region matches the bucket | `gcloud run services list --region <region>` |
| 2 | The TF accepts public read-only access or an IAM invoker grant for staff | M3-06.1. Holds for MS3: the TF accepted public read-only access (ADR-0024, 2026-11-07) |
| 3 | A peer base rate by industry is computable | `dim_company` columns in `src/process/README.md`; if no industry field exists, define peers as "all other universe companies in the same metric family and period" and say so (ADR). Industry (`ff12`) is available, but cells are too small with about 160 companies with scored claims; MS3 uses all other served companies, unweighted (owner, 2026-11-07; ADR-0021 decision 4) |
| 4 | The model artifact and parquet fixtures fit in the image (tens of MB) | holds: M3-04 serves a batch predictions table, not a model, and it is 0.19 MB in the bundle. The serving bundle with the predictions is 12.7 MB, the image `api:6c62a71f8c7c` 197 MB, and the container uses 391 MiB of 1 GiB (2026-11-08, revision `00006-wf9`) |
| 5 | Request logs do not leak filing text | log schema test: assert the log record has no `text` field |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D11 auth | public unauthenticated read-only; IAM invoker for staff only; API key | public read-only (no personal data), rate-limited by max instances | decided for MS3 2026-11-07 (ADR-0024, the TF agreed); IAM-only would block the showcase later |
| Data loading | baked into the image; load from GCS at start | baked in for MS3 | each data / model bump needs an image build (fine until M5-03) |
| Peer group | industry (if available); all universe companies | decided for MS3 2026-11-07 by the owner: all other served companies, unweighted (ADR-0021 decision 4) | affects the base rate shown on every ledger row |
| API path style | `/v1/...` vs unversioned | `/v1` | cheap now, painful later |
| Live LLM `/extract` | optional provider call; no | no | extraction stays offline, versioned and cached |

## Risks and fallbacks

- First-time Cloud Run deployment problems (IAM, port, health checks): deploy a hello-world image on 10-28, not on 11-06.
- Cold starts with a loaded model: set min instances to 1 for the demo days only (cost noted) and back to 0 afterwards.
- A public URL is a public statement: wording rules (not investment advice, a miss is not bad faith) appear in the API's `/v1/version` and in every response's `notice` field.
- If the predictor is late: the API serves the ledger and baseline intervals with `model_version: baseline`, and says so.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-09 | longtimenos | follow | Input for assumption 3: industry is available without `dim_company`. SEC SIC (current code) + Ken French FF12/FF49 maps in `raw/kenfrench/siccodes/2026-10-09/` cover 49 of 50 companies (YHOO/Altaba has no SIC). CRSP's historical SIC will follow (ADR-0003). The peer-group decision itself is still open. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | follow | Owner assigned by the team: juyuanjuyuan. Tasks, dates and dependencies unchanged; status stays `proposed` until the plan is audited. |
| 2026-11-03 | juyuanjuyuan (owner; agent session) | modify | Started (`in-progress`). A malformed request logs WARNING, not ERROR: Cloud Run's own request log marks 4xx as WARNING, and ERROR stays meaningful for 5xx on a public URL (acceptance line replaced). The smoke test is `scripts/smoke_cloudrun.py` (standard library), not a shell script. The ledger is `GET /v1/companies/{cik}/ledger`. Until M3-04, `POST /v1/predict` returns the development base rate (ADR-0021, decision 5), and resolved held-out claims are `withheld`. The deploy and monitoring runbook is `deploy/cloudrun/README.md`, which the root README (M3-06) links. |
| 2026-11-06 | juyuanjuyuan (owner; agent session) | follow | M3-05.6 `done` (the page through its proxy against the Cloud Run URL); `cloudrun_curl.png` added to M3-05.7; PR #94 brought up to date with `main` and out of draft. Still `in-progress`: M3-05.1 waits for the ADR-0021 review, M3-05.2 and .5 for the label store (M3-01, not yet on `main`) and the predictor (M3-04), so `internal_due` moves from 2026-11-06 to 2026-11-11 (owner's decision; MS3 index and roadmap synced). D10 Cloud Run line item decided by the owner: USD 10 until the end of the course. D11: the owner keeps the service public and asks the TF. |
| 2026-11-07 | juyuanjuyuan (owner; agent session) | follow | D11 decided for MS3 by the TF's answer (ADR-0024): public, unauthenticated, read-only, no redeploy; assumption 2 holds for MS3; the MS5 (GKE) part is re-confirmed at the 11-17 MS5 audit. Current state brought up to date: PR #94 merged, the label store on `main` and `labels_20261106_r1` published, so M3-05.2 can serve it. Status, dates and dependencies unchanged. |
| 2026-11-08 | juyuanjuyuan (owner; agent session) | follow | M3-05.2: the service serves the label store `labels_20261106_r1` through a serving bundle that holds no held-out row, so held-out claims answer 404 (owner's decisions 2026-11-07: held-out rows not in the image, peers all other companies unweighted, text from the records' `raw_span`; ADR-0021 decisions 4 and 6). Redeployed as revision `00004-kqh` with the owner's approval. M3-05.2 stays `doing` until the M3-04 predictor exists. Status, dates and dependencies unchanged. |
| 2026-11-08 | juyuanjuyuan (owner; agent session) | modify | Held-out claims shown in the API with their verdicts, predictions withheld (ADR-0025, the owner's decision; team confirmation requested in PR #110). This supersedes the first M3-05.2 deploy, which did not serve them. AGENTS.md section 5 forbids using them for model work. Status, dates and dependencies unchanged. |
| 2026-11-08 | juyuanjuyuan (owner; agent session) | follow | M3-04 has a v0 batch predictions table (longtimenos, to be published at `models/m304_v0_base_20261108_r1/` after the group confirms). The API integration is built to it: the bundle bakes the table in, and contract 1.1.0 adds the predictor's value and interval as new fields (ADR-0021 decision 7). The probability stays the base rate, per the D8 proposal. So M3-05.2 and .5 can close in MS3: there is no move to M4-05. Status, dates and dependencies unchanged. |
| 2026-11-08 | juyuanjuyuan (owner; agent session) | follow | M3-05.2 and M3-05.5 `done`. The M3-04 v0 table `m304_v0_base_20261108_r1` was published by longtimenos (PR #113). It is served from revision `00006-wf9` with the owner's approval: `model_version` `m3-04-v0:m304_v0_base_20261108_r1`, 4,737 rows, smoke 11/11 (`docs/evidence/ms3/cloudrun_predictions_m304_v0.txt`). Checked on the real bundle: the model block is `withheld` only for held-out claims with a verdict, as `POST /v1/predict` is. The plan stays `in-progress` for M3-05.1 (the ADR-0021 review). Status, dates and dependencies unchanged. |
| 2026-11-09 | juyuanjuyuan (owner; agent session) | follow | M3-05.1 `done`: ADR-0021 accepted by longtimenos and emilyyyliuu, relayed by the owner in chat; their edits are in (the fold note, the contract description, `x-frontend` marks). longtimenos's PR #112 suggestion is in too: the published sha256 is now required with the predictions. All tasks are `done`, so the plan is `done` (MS3 index, roadmap and STATUS synced). Dates and dependencies unchanged. |
| | | | |
