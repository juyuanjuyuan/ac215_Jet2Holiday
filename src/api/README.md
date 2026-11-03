# api

Read-only FastAPI service over the published results: contract v1 under `/v1` (M3-05, owner juyuanjuyuan,
`docs/plans/milestone3/05-api-cloud-run-monitoring.md`), built on the M2-07 sample API (emilyyyliuu, `docs/plans/milestone2/07-app-skeleton.md`).
The contract is `docs/api/openapi.yaml` (ADR-0021); the service serves it at `/openapi.json` and `/docs`. It serves companies,
claims, their verdicts (resolver, M2-06), the M2-09 baselines, a per-company ledger and `POST /v1/predict`. Until the M3-04
predictor is deployed, `model_version` is `baseline` and `/v1/predict` returns the development base rate of the claim's metric family,
labelled as such. Deployed on Cloud Run with the commands in `deploy/cloudrun/` (runbook: `deploy/cloudrun/README.md`).

## Endpoints (contract v1)

| Endpoint | Returns |
|---|---|
| `GET /v1/health` | `{"status": "ok", "data_version", "model_version"}`: the process is up |
| `GET /v1/ready` | which inputs are loaded (`available`, `required`, `rows`); 503 while a required one (companies, filings, resolver output) is missing |
| `GET /v1/version` | API and contract version, code commit, `data_version`, `model_version`, `processed_run`, which files exist, the batch stages' `stage_status.json` |
| `GET /v1/companies` | the companies with `n_filings` and `n_claims` |
| `GET /v1/companies/{cik}/claims?metric=&horizon=&scored=&limit=&offset=` | the company's claims, paged (`limit` 1-500, default 100); `counts` before the `scored` filter and the page, `total` after the filters |
| `GET /v1/companies/{cik}/ledger` | one row per metric family x horizon: counts, fulfilled rate with a 95% Wilson interval, and the peer rate (all other served companies; no industry column yet). Never a company-level score |
| `GET /v1/claims/{claim_id}` | one claim, in the same shape as a list item. `claim_id` is the resolver's `proposition_id` and contains `#`: percent-encode it (`%23`) |
| `POST /v1/predict` `{"claim_id": ...}` | `status` `available` (a probability, its interval, `n`, `method`, `as_of` = t0), `insufficient_support` (fewer than 20 development outcomes before t0, or the claim is not scorable) or `withheld` (a held-out claim, issued from 2025, that already has a verdict; scored once in M4-02). The claim's guidance is returned as `threshold`; the actual never is |

The M2-07 paths without `/v1` (`/health`, `/companies`, ...) still answer, for the MS2 page, and are not in the contract.
Every response carries `data_version`, `model_version` and (where it lists data) a `notice` ("Sample data. Not investment advice.
A miss is not an accusation of bad faith."). Errors have one shape: `{"error": {"status", "code", "message", "request_id"},
"data_version", "model_version"}` (`not_found` 404, `invalid_parameter` 422, `internal_error` 500). Dynamic responses are
`Cache-Control: no-store` and carry `X-Request-ID` (a caller's safe `X-Request-ID` header is kept, otherwise a new id).

## Request logs (M3-05.4)

One JSON line per request on stdout, in the shape Cloud Logging parses: `severity` (INFO; WARNING for 4xx; ERROR for 5xx), `message:
"request"`, `request_id`, `method`, `route` (path template), `path`, `status`, `latency_ms`, `data_version`, `model_version`, and
`logging.googleapis.com/trace` when Cloud Run sends a trace header and `GOOGLE_CLOUD_PROJECT` is set. A 5xx line adds `error_type` and
`stack_trace` (file, line, code; no values). Never the filing text, query values or a request body (tested). Queries and "what is
monitored, where to look": `deploy/cloudrun/README.md`.

A claim item keeps four things apart:
- `claim`: the structured proposition (metric, basis, target period, comparison, guidance range or value, unit, conditionality);
- `source`: the filing, its t0, the source sentence and a sec.gov link;
- `verdict` and `actual`: from the resolver. Status `fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate` (the project's verdict set), or `not_scored` (unscorable, with the reason) or `not_resolved` (no verdict in the file). The actual is the first-reported XBRL value with the accession that reported it, or `not_available` with a reason;
- `prediction`: the M2-09 baseline estimates, or `not_available` with a reason. They are never mixed with the actual.

## Configuration (environment variables only)

| Variable | Default | Meaning |
|---|---|---|
| `SAMPLE_DIR` | `data/sample/processed` | sample `dim_company`, `filings`, `sentences` parquet |
| `RESOLVED_PATH` | `out/resolve/resolved_v0.parquet` | resolver output (M2-06); absent = no claims |
| `EXTRACTIONS_PATH` | `data/sample/extractions/ext_doc_v1.records.jsonl` | the extraction records the resolver ran on; claim fields and source sentence; absent = verdicts without claim text |
| `PREDICTIONS_PATH` | `out/predict/baselines_dev.parquet` | M2-09 numeric baselines on development claims (`src/predict`); absent = no estimates, with the reason |
| `DATA_VERSION_API` | `unknown` | the start-up line from `data_versions.yaml`, passed by compose |
| `GIT_COMMIT` | `unknown` | build argument |
| `STAGE_STATUS_DIR` | `out` | where the batch stages write `stage_status.json` |
| `MODEL_VERSION` | `baseline` | the served model's version; `baseline` until the M3-04 predictor is deployed |
| `DATA_NOTICE` | `Sample data.` | the data-scope sentence that starts every `notice` |
| `CORS_ALLOW_ORIGINS` | empty | comma-separated browser origins allowed to call the API directly; empty = no CORS headers (the MS2 page goes through its nginx proxy and needs none) |
| `GOOGLE_CLOUD_PROJECT` | unset | only to link log lines to Cloud Trace (set by `deploy/cloudrun/deploy.sh`) |
| `OPENAPI_PATH` | `docs/api/openapi.yaml` | the contract served at `/openapi.json` |

## Inputs: what is read from where

- `resolved_v0.parquet` (M2-06, real columns, `src/resolve/README.md`): `proposition_id`, `cik`, `accession`, `t0_date`, `comparison_type`, `unit`, `op`, `conditionality`, `verdict`, `reason`, `quantity`, `guided_low`, `guided_high`, `realized`, `base_revenue`, `fact_accession`, `resolved_at`, `rule_version`. These give the verdict, the reason and the realized number. The unit of `realized` follows `quantity` (`level`, `yoy_usd` in usd; `yoy_pct`, `qoq_pct` in percent).
- `ext_doc_v1.records.jsonl` (schema v0), joined to the resolver rows by `proposition_id`: `source.sent_id`, `raw_span`, `metric.{family,concept,basis}`, `target_period.{label,kind}`, `comparison.{type,base_period}`, `magnitude.{op,value,low,high,unit}`, `conditionality`, `unscorable_reason`. These give the claim as extracted and the source sentence. The API does not ask M2-06 to change its output; it joins the two files itself.
- Claim status shown: `not_scored` when the extractor marked the proposition unscorable; otherwise the resolver's verdict; `not_resolved` if the row has none. Counted as **scored**: `fulfilled`, `not_fulfilled`, `withdrawn` (not `indeterminate`, not `not_scored`). `GET /companies/{cik}/claims` returns `counts` (propositions, scored, by status) before the `scored` filter, so the sample size is always visible, and accepts `scored=true|false`.

`baselines_dev.parquet` (M2-09, `src/predict/README.md`), keyed by `proposition_id`: `b1_p`, `b2_p` (probability the guidance is met: always fulfilled, development base rate), `b3_pred` (guidance midpoint) and `b4_pred` (prior surprise: company history resolved before t0), each on the scale of the realized number, plus the implied outcome `b*_label`, `b2_n_train`, `b4_n_history`, `b4_fallback`. One row per evaluation claim at its first issue, t0 2018-2024; the held-out test is never in it. The claim's `prediction` block lists the four baselines (`id`, `name`, `kind` probability or number, `value` or `p_fulfilled`, `implied_fulfilled`, `note`) and the unit (from the resolver's `quantity`); it never contains the actual. A claim without a row has `status: not_available` and one of these reasons: no file; held-out period (t0 from 2025); not scored (no fulfilled / not fulfilled verdict, so no outcome to build baselines on); before 2018; or a repeated mention of the same guidance (M2-09 keeps one row per claim, on its first mention). In the sample, 2019 has no scored claim at all for GOOG, MSFT and FB, so every claim of theirs in that year shows the "not scored" reason. These are baselines, not a trained model; the LLM outcome baseline is scored only in M4-02.

## Run and test

- Run: `SAMPLE_DIR=data/sample/processed uv run --project src/api uvicorn src.api.main:app --port 9000` from the repo root, or `make run` for the whole sample stack (api on `localhost:9000`, `/docs` shows the contract).
- Test: `uv run --project src/api python -m pytest tests/api -q -rs --cov=src/api --cov-report=term-missing` (offline; 2026-11-03: 65 passed, 0 skipped, coverage of `src/api` 98%).
  `tests/api/test_claims.py` (M2-07) and `tests/api/conftest.py` (M3-05) use **synthetic** fixtures with the real resolver column names, written to a temp directory; they are for tests only, never for the demo.
  `tests/api/test_contract.py` checks that the app's `/v1` routes equal the contract's paths and that every `/v1` response validates against its schema; `tests/api/test_v1.py` covers ready, paging, the ledger, predict, the log lines and CORS.
- Smoke test of a running service: `python3 scripts/smoke_cloudrun.py <base url>` (standard library only; `make smoke URL=...`).
- Containers: `src/api/Dockerfile` for the compose stack (port 9000; built and run in `make run` on 2026-11-03 at this branch, owner's Mac, arm64), and `deploy/cloudrun/Dockerfile` for Cloud Run (port 8080, `linux/amd64`, the sample data and the sample stack's outputs baked in; built and smoke-tested locally on 2026-11-03, `docs/evidence/ms3/smoke_local_amd64.txt`).
