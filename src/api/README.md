# api

Read-only FastAPI service over the sample data (M2-07.2, owner emilyyyliuu, `docs/plans/milestone2/07-app-skeleton.md`). It serves companies and claims; verdicts and actuals come from the resolver (M2-06) and predictions from the outcome baseline (M2-09). **Neither file exists yet**, so the claim lists are empty and every response says why. Nothing is fabricated.

## Endpoints

| Endpoint | Returns |
|---|---|
| `GET /health` | `{"status": "ok", "data_version": ...}`; the container's health check |
| `GET /version` | code commit, `data_version`, `processed_run` (from `SAMPLE.json`), whether the resolver and predictions files exist, the batch stages' `stage_status.json` |
| `GET /companies` | the sample companies with `n_filings` and `n_claims` |
| `GET /companies/{cik}/claims?metric=&horizon=` | the company's claims; `metric` in revenue, gross_margin, capex, other, none; `horizon` in quarter, half, year (from the target period) |
| `GET /claims/{claim_id}` | one claim, in the same shape as a list item; `claim_id` is the resolver's `proposition_id` |

Every response carries `data_version` and a `notice` ("Sample data. Not investment advice. A miss is not an accusation of bad faith."). Errors have one shape: `{"error": {"status", "code", "message"}, "data_version"}` (`not_found` 404, `invalid_parameter` 422). Dynamic responses are `Cache-Control: no-store`. One JSON log line per request (method, path, status, ms), never filing text or query values.

A claim item keeps four things apart:
- `claim`: the structured proposition (metric, basis, target period, comparison, guidance range or value, unit, conditionality);
- `source`: the filing, its t0, the source sentence and a sec.gov link;
- `verdict` and `actual`: from the resolver. Status `fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate` (the project's verdict set), or `not_scored` (unscorable, with the reason) or `not_resolved` (no verdict in the file). The actual is the first-reported XBRL value with the accession that reported it, or `not_available` with a reason;
- `prediction`: from the cached M2-09 file, or `not_available` with a reason. It is never mixed with the actual.

## Configuration (environment variables only)

| Variable | Default | Meaning |
|---|---|---|
| `SAMPLE_DIR` | `data/sample/processed` | sample `dim_company`, `filings`, `sentences` parquet |
| `RESOLVED_PATH` | `out/resolve/resolved_v0.parquet` | resolver output (M2-06); absent = no claims |
| `EXTRACTIONS_PATH` | `data/sample/extractions/ext_doc_v1.records.jsonl` | the extraction records the resolver ran on; claim fields and source sentence; absent = verdicts without claim text |
| `PREDICTIONS_PATH` | `out/predict/predictions_v0.parquet` | cached outcome predictions (M2-09); absent = no predictions |
| `DATA_VERSION_API` | `unknown` | the start-up line from `data_versions.yaml`, passed by compose |
| `GIT_COMMIT` | `unknown` | build argument |
| `STAGE_STATUS_DIR` | `out` | where the batch stages write `stage_status.json` |

## Inputs: what is read from where

- `resolved_v0.parquet` (M2-06, real columns, `src/resolve/README.md`): `proposition_id`, `cik`, `accession`, `t0_date`, `comparison_type`, `unit`, `op`, `conditionality`, `verdict`, `reason`, `quantity`, `guided_low`, `guided_high`, `realized`, `base_revenue`, `fact_accession`, `resolved_at`, `rule_version`. These give the verdict, the reason and the realized number. The unit of `realized` follows `quantity` (`level`, `yoy_usd` in usd; `yoy_pct`, `qoq_pct` in percent).
- `ext_doc_v1.records.jsonl` (schema v0), joined to the resolver rows by `proposition_id`: `source.sent_id`, `raw_span`, `metric.{family,concept,basis}`, `target_period.{label,kind}`, `comparison.{type,base_period}`, `magnitude.{op,value,low,high,unit}`, `conditionality`, `unscorable_reason`. These give the claim as extracted and the source sentence. The API does not ask M2-06 to change its output; it joins the two files itself.
- Claim status shown: `not_scored` when the extractor marked the proposition unscorable; otherwise the resolver's verdict; `not_resolved` if the row has none. Counted as **scored**: `fulfilled`, `not_fulfilled`, `withdrawn` (not `indeterminate`, not `not_scored`). `GET /companies/{cik}/claims` returns `counts` (propositions, scored, by status) before the `scored` filter, so the sample size is always visible, and accepts `scored=true|false`.

`predictions_v0.parquet` (M2-09), one row per proposition, is still a **DRAFT contract**: `proposition_id`, `model_id`, `predicted_value`, `q10`, `q50`, `q90`, `p_fulfilled`, `unit`, `created_at`. Not agreed yet: whoever owns M2-09 must confirm or change these columns (a stage contract, AGENTS.md section 3). Missing columns read as null, so a partial file degrades to "not available".

## Run and test

- Run: `SAMPLE_DIR=data/sample/processed uv run --project src/api uvicorn src.api.main:app --port 9000` from the repo root, or `make run` for the whole sample stack (api on `localhost:9000`).
- Test: `uv run --project src/api pytest tests/api -q` (offline, 16 tests on 2026-10-18). `tests/api/test_claims.py` uses a **synthetic** fixture with the real resolver column names, written to a temp directory; it is for tests only, never for the demo.
- Container: `src/api/Dockerfile`, built from the repo root. The skeleton image was built and run in the sample stack on 2026-10-10 (`docs/pipeline.md`); **the M2-07 version (with `pyarrow`) has not been built yet**.
