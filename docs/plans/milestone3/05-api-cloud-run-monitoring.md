---
title: Prediction API v1 on Cloud Run with Cloud Logging, tests and documented redeploy
plan_id: M3-05
milestone: 3
stage: api/mlops
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-06
depends_on: [M2-07, M3-04]
course_reqs: [C3.4, C3.6, C3.7]
proposal_refs: ["team proposal MS3: prediction API on Cloud Run with logging", "skills/4-service-and-deploy.md 4.1 API rules"]
created: 2026-10-08
updated: 2026-10-09
---

# M3-05 API, Cloud Run deployment and monitoring

> Part of Milestone 3 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

A read-only FastAPI service, deployed on Cloud Run and reachable by the teaching staff, that serves the ledger (claims, verdicts, links to sources) and the predictor's output for open and past claims. It logs structured JSON to Cloud Logging with documented queries, has unit and integration tests, and can be redeployed and rolled back from documented commands.

## Requirement trace

- C3.4 serverless deployment (public or staff-accessible; document configuration and redeploy); C3.6 logging at minimum, documented access, what is monitored; C3.7 functional API with documented endpoints, formats, examples, and unit or integration tests.
- `skills/4-service-and-deploy.md` 4.1: read-only over published results; every response carries data version and model version; verdicts link to the source filing and sentence; never a single company-level score (company x metric family x horizon with the peer base rate, sample size and uncertainty); open claims return the interval, the threshold, the implied probability or "insufficient support"; unscorable claims returned with the reason; one response shape for list and detail; uniform errors; no secrets or full filing text in logs; `/health`.

## Current state (as of 2026-10-08)

- No API yet; M2-07 creates the skeleton over sample data (health, version, companies, claims). No Cloud Run service, no Artifact Registry, no logging conventions exist.
- The Cloud Run vs GKE and public vs authenticated questions are open (D11). The course says the service must be publicly reachable or reachable by staff and to discuss authentication with the TF.
- Peer base rates need a defined peer group (same industry, same period): the universe has no industry column in `dim_company` as documented; check before promising it (assumption 3).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-05.1 | API contract v1 as an OpenAPI file plus an ADR: resources `companies`, `claims`, `ledger` (company x metric family x horizon with peer base rate, n, interval), `predictions` (`POST /predict` for an open claim), `version`; versioned path prefix `/v1`; error body `{error:{code,message,request_id}}`; pagination; every response has `data_version` and `model_version`. Mark which fields the frontend (M4-06) depends on | `docs/api/openapi.yaml`, `docs/decisions/ADR-NNNN-api-contract-v1.md` | none; the contract has consumers (frontend), so tag the owner | todo |
| M3-05.2 | Implement the endpoints over the label store and the predictor artifact (loaded at start from the immutable image for MS3; GCS loading is M5-03); config by environment variables; `/health` (process up) and `/ready` (artifacts loaded) | `src/api/` | none | todo |
| M3-05.3 | Container and Cloud Run service: image to Artifact Registry tagged with the commit; `gcloud run deploy` flags committed in `deploy/cloudrun/deploy.sh` or a service YAML (region, memory, CPU, concurrency, min instances 0, max instances small, service account, env, timeout); auth per D11; documented redeploy (`make deploy-cloudrun`) and rollback (route traffic to the previous revision) | `deploy/cloudrun/`, README "Deploy" | **[SIDE EFFECT]** creates and updates a Cloud Run service; spend; approval D10 | todo |
| M3-05.4 | Logging: JSON logs to stdout (severity, request id, route, status, latency, data and model versions; no secrets, no filing text); documented `gcloud logging read` queries and console steps; a short table "what is monitored, where to look" (Cloud Logging, and the built-in Cloud Run metrics page) | README "Monitoring" | none (Cloud Run sends stdout to Cloud Logging by itself) | todo |
| M3-05.5 | Tests: unit (models, serialization, error shape, predicate logic), integration (test client against a small real parquet fixture and a tiny trained model), contract test (responses validate against `openapi.yaml`), and a smoke script against the deployed URL; coverage report in CI-ready form (`pytest --cov`), aim at 50% or more already, because MS4 requires it | `tests/api/`, `scripts/smoke_cloudrun.sh` | none | todo |
| M3-05.7 | Point the MS2 static frontend at the Cloud Run URL via a config value (CORS allow-list); keep the compose profile on localhost | config + test | none | todo |
| M3-05.8 | Evidence: `curl` of `/health`, a ledger request and a prediction request against the public URL; screenshot of Cloud Logging | `docs/evidence/ms3/` | none | todo |

## Acceptance

- `curl -s https://<service-url>/v1/health` returns OK from a machine outside the team's network (or from the TF's account if IAM-protected); a prediction request returns the interval, threshold, probability or "insufficient support", plus model and data versions.
- The OpenAPI file validates; the contract test passes.
- M3-05.1/.2 specify numerical prediction target/transform, unit, target period and point/quantile outputs from the trained outcome predictor, alongside its interval/probability where supported. Claim-detail XBRL actuals remain separate from open-claim predictions; model/data/extraction versions and t0 context are traceable. M3-05.5 tests field roles and units. Extraction runs offline as preprocessing, with no mandatory live LLM call on an API request (ADR-0005).
- `uv run --project src/api pytest tests/api -q --cov=src/api` passes with the coverage number quoted; skipped count quoted.
- The README commands for deploy, redeploy and rollback were executed once by a second person.
- Logs: the documented query returns the last requests with request ids; a deliberately malformed request produces one ERROR log line and one error response in the uniform shape.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Cloud Run is enabled in the project and the region matches the bucket | `gcloud run services list --region <region>` |
| 2 | The TF accepts public read-only access or an IAM invoker grant for staff | M3-06.1 |
| 3 | A peer base rate by industry is computable | `dim_company` columns in `src/process/README.md`; if no industry field exists, define peers as "all other universe companies in the same metric family and period" and say so (ADR) |
| 4 | The model artifact and parquet fixtures fit in the image (tens of MB) | measure |
| 5 | Request logs do not leak filing text | log schema test: assert the log record has no `text` field |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D11 auth | public unauthenticated read-only; IAM invoker for staff only; API key | public read-only (no personal data), rate-limited by max instances | needs the TF's agreement; IAM-only blocks the showcase later |
| Data loading | baked into the image; load from GCS at start | baked in for MS3 | each data / model bump needs an image build (fine until M5-03) |
| Peer group | industry (if available); all universe companies | as assumption 3 decides | affects the base rate shown on every ledger row |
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
| 2026-10-09 | juyuanjuyuan (Codex; owner-directed follow-up) | modify | Specify numerical target/unit/period and separate actual-versus-prediction roles for M3-05 API/contract tests; no online extraction prerequisite. |
| 2026-10-09 | longtimenos | follow | Input for assumption 3: industry is available without `dim_company`. SEC SIC (current code) + Ken French FF12/FF49 maps in `raw/kenfrench/siccodes/2026-10-09/` cover 49 of 50 companies (YHOO/Altaba has no SIC). CRSP's historical SIC will follow (ADR-0003). The peer-group decision itself is still open. |
| | | | |
| 2026-10-09 | juyuanjuyuan (Codex; team decision reported by owner) | modify | ADR-0005: outcome prediction is the only learned task; extraction uses LLM few-shot inference. Preserve existing implementation and evaluate preprocessing quality separately. |
