# api

Read-only FastAPI service over the published results: contract v1 under `/v1` (M3-05, owner juyuanjuyuan,
`docs/plans/milestone3/05-api-cloud-run-monitoring.md`), built on the M2-07 sample API (emilyyyliuu, `docs/plans/milestone2/07-app-skeleton.md`).
The contract is `docs/api/openapi.yaml` (ADR-0021); the service serves it at `/openapi.json` and `/docs`. It serves companies,
claims, their verdicts (resolver, M2-06), the M2-09 baselines, a per-company ledger and `POST /v1/predict`. `/v1/predict` returns the
development base rate of the claim's metric family as the probability, labelled as such. When the serving bundle carries the M3-04
predictions (`bundle.py --predictions`, contract 1.1.0), `model_version` is their artifact version and the claim item (`prediction.model`)
and `/v1/predict` (`prediction.outcome`) add the predictor's estimate of the realized value with its 80% interval; otherwise
`model_version` is `baseline`. Deployed on Cloud Run with the commands in `deploy/cloudrun/` (runbook: `deploy/cloudrun/README.md`).

Two data modes:
- **Label-store mode** (`BUNDLE_DIR` set; the Cloud Run image, M3-05.2): the API serves a published label store (ADR-0023) through a
  serving bundle that `src/api/bundle.py` builds offline. Since 2026-11-08 it also holds the held-out claims (ADR-0025): they are
  shown with their verdicts, predictions for them are `withheld`, and AGENTS.md section 5 forbids using them for model work.
  See "Label-store mode" below.
- **Sample mode** (`BUNDLE_DIR` unset; `make run`): the 5-company sample, the sample stack's resolver output, the extraction records
  and the M2-09 baselines, joined at request time.

## Endpoints (contract v1)

| Endpoint | Returns |
|---|---|
| `GET /v1/health` | `{"status": "ok", "data_version", "model_version"}`: the process is up |
| `GET /v1/ready` | which inputs are loaded (`available`, `required`, `rows`); 503 while a required one (companies, filings, resolver output) is missing |
| `GET /v1/version` | API and contract version, code commit, `data_version`, `model_version`, `processed_run`, which files exist, the batch stages' `stage_status.json` |
| `GET /v1/companies` | the companies with `n_filings` and `n_claims` |
| `GET /v1/companies/{cik}/claims?metric=&horizon=&scored=&limit=&offset=` | the company's claims, paged (`limit` 1-500, default 100); `counts` before the `scored` filter and the page, `total` after the filters |
| `GET /v1/companies/{cik}/ledger` | one row per metric family x horizon: counts, fulfilled rate with a 95% Wilson interval, and the peer rate (all other served companies, unweighted; no industry peers in MS3). Never a company-level score |
| `GET /v1/claims/{claim_id}` | one claim, in the same shape as a list item. `claim_id` is the resolver's `proposition_id` and contains `#`: percent-encode it (`%23`) |
| `POST /v1/predict` `{"claim_id": ...}` | `status` `available` (a probability, its interval, `n`, `method`, `as_of` = t0), `insufficient_support` (fewer than 20 development outcomes before t0, or the claim is not scorable) or `withheld` (a held-out claim, issued from 2025, that already has a verdict; scored once in M4-02). The claim's guidance is returned as `threshold`; the actual never is |

The M2-07 paths without `/v1` (`/health`, `/companies`, ...) still answer, for the MS2 page, and are not in the contract.
Every response carries `data_version`, `model_version` and (where it lists data) a `notice`: a data-scope sentence (the bundle's
notice in label-store mode, "Sample data." in sample mode), then "Not investment advice. A miss is not an accusation of bad faith.". Errors have one shape: `{"error": {"status", "code", "message", "request_id"},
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
- `prediction`: the M2-09 baseline estimates, or `not_available` with a reason; and `model` (contract 1.1.0): the M3-04 predictor's
  median and interval of the realized value, its unit, which fit made it (`final` or `fold_<Y>`), `as_of` (the first issue's t0), or
  `not_available` / `withheld` with a reason. They are never mixed with the actual.

## Configuration (environment variables only)

| Variable | Default | Meaning |
|---|---|---|
| `BUNDLE_DIR` | unset | the serving bundle (`claims.parquet`, `companies.parquet`, `filings.parquet`, `bundle.json`); set = label-store mode, and the four sample-mode inputs below are not read |
| `SAMPLE_DIR` | `data/sample/processed` | sample `dim_company`, `filings`, `sentences` parquet |
| `RESOLVED_PATH` | `out/resolve/resolved_v0.parquet` | resolver output (M2-06); absent = no claims |
| `EXTRACTIONS_PATH` | `data/sample/extractions/ext_doc_v1.records.jsonl` | the extraction records the resolver ran on; claim fields and source sentence; absent = verdicts without claim text |
| `PREDICTIONS_PATH` | `out/predict/baselines_dev.parquet` | M2-09 numeric baselines on development claims (`src/predict`); absent = no estimates, with the reason |
| `DATA_VERSION_API` | the bundle's line, else `unknown` | the start-up line from `data_versions.yaml`, passed by compose; `deploy.sh build` passes the bundle's line |
| `GIT_COMMIT` | `unknown` | build argument |
| `STAGE_STATUS_DIR` | `out` | where the batch stages write `stage_status.json` |
| `MODEL_VERSION` | the bundle's M3-04 model version, else `baseline` | overrides the reported model version (the Cloud Run deploy no longer sets it) |
| `DATA_NOTICE` | the bundle's notice, else `Sample data.` | the data-scope sentence that starts every `notice` |
| `CORS_ALLOW_ORIGINS` | empty | comma-separated browser origins allowed to call the API directly; empty = no CORS headers (the MS2 page goes through its nginx proxy and needs none) |
| `GOOGLE_CLOUD_PROJECT` | unset | only to link log lines to Cloud Trace (set by `deploy/cloudrun/deploy.sh`) |
| `OPENAPI_PATH` | `docs/api/openapi.yaml` | the contract served at `/openapi.json` |

## Label-store mode (M3-05.2)

Build the bundle from the published label store (read-only on GCS, about 380 MB of extraction records; files already fetched are
kept), then the image:

```bash
deploy/cloudrun/deploy.sh bundle          # LABEL_RUN=labels_20261106_r1 by default; writes out/api_bundle/
deploy/cloudrun/deploy.sh build
```

`deploy.sh bundle` runs `uv run --project src/api python -m src.api.bundle --labels ... --label-manifest ... --processed ... --records
... --out out/api_bundle` (pandas is a dev dependency of `src/api` for this; the runtime image does not have it). The builder:
- reads rows only through `src.resolve.split.read_split`. The default is `"development" | "purged" | "live"`: the parquet reader filters
  on t0, so no held-out row is loaded, and `ingest_outputs/heldout_access.jsonl` gets no line.
  - With `--include-heldout` (passed by `deploy.sh bundle` while `INCLUDE_HELDOUT=1`, the default under ADR-0025) it also reads
    `"heldout"`, with `final_evaluation=True` and the purpose "M3-05 API serving, not an evaluation". That read is logged as one line
    per build.
  - It checks once more that every row from 2025 is a held-out row or a `live` row with reason `not_yet_reported`;
- checks every input's sha256 (labels.parquet, the processed run's `dim_company` and `filings`, each records shard) and the rows per
  split against the label store's `manifest.json`, and stops on a mismatch, a missing record or a duplicate id;
- joins each row with its extraction record by `rows.flat_row`, the join sample mode runs per request, so a claim item is the same in
  both modes except the source text (here the record's `raw_span`) and the baseline block's reason (tested);
- writes `claims.parquet` (rows.FLAT_COLUMNS plus `split`, `extraction_run`), `companies.parquet` (the API's `dim_company` columns
  plus `ff12`, `inclusion_prob`), `filings.parquet` (the cited filings) and `bundle.json`. `bundle.json` holds the input and output
  sha256s, rows and scored rows by split, the data version line, the notice and the code commit. Same inputs and code give
  byte-identical files.

`labels_20261106_r1` gives 181,548 rows: development 180,356, purged 657, live 535 (the label store's counts). Scored rows: 6,757
and 597. 339 companies, 18,484 filings. `claims.parquet` is 10.6 MB, sha256 `6b0f9c36154f...` (2026-11-07). The rows are held as
compact tuples (`rows.FlatRow`) with shared repeated values: 145 MB of Python objects instead of 331 MB as dicts. The `linux/amd64`
container used 446 MiB of its 1 GiB after start and 349 MiB after the smoke test. The bundle is loaded and indexed at start-up.
No M2-09 baselines exist for a label store (M2-09 ran on `resolve_v0`), so each claim's `prediction` block says so.
`POST /v1/predict` computes the development base rate from the served rows.

### M3-04 predictions in the bundle (ADR-0021 decision 7)

`PREDICT_RUN=<run> deploy/cloudrun/deploy.sh bundle` also reads `gs://claimledger/models/<run>/predictions.parquet` and `run.json`
(read-only) and passes `--predictions <file> --model-version m3-04-v0:<run> --predictions-sha256 $PREDICTIONS_SHA256`. The sha256 is
required: the hash the predictor's owner published (the run's `manifest.json`). Without it, `deploy.sh` and the CLI stop, so the
image always holds exactly the published object. The table is one row per mention keyed by `claim_id` (= `proposition_id`), with the
columns of `src/predict/README.md`. The builder stops unless:
- every `claim_id` is a served development or live claim: never a held-out, purged or unknown one (the predictor reads only those two
  splits; held-out predictions stay `withheld`, ADR-0025);
- its `split` equals the label store's;
- `model_source` is `final` for live rows and `fold_<Y>` for development rows, with Y the year of `as_of`;
- `as_of` is not after the claim's t0;
- `value_q10 <= value_q50 <= value_q90`, `0 < interval_level < 1`, the unit is `usd` or `percent` (served as `pct`);
- `first_issue_id`, when set, has its own row; ids are unique;
- the table's own `model_version` and `label_run_id` columns, when present, name the `--model-version` given and the label store being
  served (so a wrong `PREDICT_RUN` or `LABEL_RUN` stops the build).

It keeps `claim_id`, `first_issue_id`, `split`, `model_source`, `as_of`, `unit`, the three quantiles and `interval_level` in
`predictions.parquet`. It drops `p_fulfilled`: the API keeps the development base rate as the probability (the D8 proposal of
2026-11-08, because the model's Brier score was not better). `bundle.json` gets `predictions` (model version, input sha256, rows by
split, first fold year), and the data version line names the table's hash. Without `--predictions` the bundle still has an empty
`predictions.parquet`, so the image always copies the same files.

A claim without a row says why in `prediction.model.reason`: held-out with a verdict (`withheld`, the same rule as `POST /v1/predict`),
purged, not scored or indeterminate (held-out ones too), issued
before the first fold year, or not covered by this model version. v0 covers level and year-over-year percent claims first issued
from 2019; it leaves out quarter-over-quarter and dollar-growth claims, later mentions of a claim first issued before 2019, and 5
claims it judged implausible (its `run.json` counts them). In `m304_v0_base_20261108_r1` that reason applies to 62 scored development
mentions issued from 2019 and the 4 open quarter-over-quarter mentions.

### Dynamic and family probabilities in the bundle (contract 1.2.0)
`bundle.py --dynamic <predictions_dynamic.parquet> --dynamic-sha256 <hex>` (from `src/predict/serve.py dynamic`, M4-11.5) and
`--families <predictions_families.parquet> --families-sha256 <hex>` (M4-15.8) add two blocks to every claim item, and `dynamic`
to `POST /v1/predict`: `dynamic` (the frozen B2p's probability at the claim's current horizon, the previous snapshot, what became
public since from SEC filings with each filing's URL, the weekly history) and `family_probability` (the probability from the
claim's metric-family model, with the family's development base rate, its 95% Wilson interval and n). Both cover live claims
only: the builder refuses any other row, another label run, two model versions, a probability outside [0, 1] or a snapshot
before the claim's t0. In the API a held-out claim with a verdict gets `withheld` (ADR-0025), any other claim `not_available` with
the reason. `dynamic.display` is `--dynamic-display` (default `shown`, ADR-0041's addendum, accepted 2026-11-23); a family's
`display` follows ADR-0043 item 7 (`shown` only where its model beats the family's base rate; where it is `reported_only`,
`p_fulfilled` is null and the base rate is the claim's probability). Tests:
`tests/api/test_dynamic_families.py`.

### Analyst and combined probabilities in the bundle (contract 1.3.0, M4-11.6)
`bundle.py --analyst <predictions_analyst.parquet> --analyst-sha256 <hex>` and `--combined <predictions_combined.parquet>
--combined-sha256 <hex>` (both from `src/predict/serve.py dynamic`, with exactly the dynamic table's columns) add
`analyst_probability` and `combined_probability` to every claim item and to `POST /v1/predict`, next to `dynamic` and in its shape.
`analyst_probability` comes from ADR-0041's consensus-only model (model `consensus`). `combined_probability` comes from the combined
model (`B2`, or `B2px` = B2 without the consensus block, or `B2p` as the fallback). Both models read licensed I/B/E/S data (the
combined one also daily prices); the API shows only the probability. The builder runs the same checks as for `--dynamic`, each table
with its own model names, and always writes `analyst.parquet` and `combined.parquet` (no rows without the flag). A row that the
consensus freshness gate stopped is `not_available`, and its reason (for example "analyst consensus older than 45 days (latest I/B/E/S
statistics 2026-08-20)") reaches the API unchanged. Held-out claims with a verdict get `withheld`, as for `dynamic`.

## Inputs in sample mode: what is read from where

- `resolved_v0.parquet` (M2-06, real columns, `src/resolve/README.md`): `proposition_id`, `cik`, `accession`, `t0_date`, `comparison_type`, `unit`, `op`, `conditionality`, `verdict`, `reason`, `quantity`, `guided_low`, `guided_high`, `realized`, `base_revenue`, `fact_accession`, `resolved_at`, `rule_version`. These give the verdict, the reason and the realized number. The unit of `realized` follows `quantity` (`level`, `yoy_usd` in usd; `yoy_pct`, `qoq_pct` in percent).
- `ext_doc_v1.records.jsonl` (schema v0), joined to the resolver rows by `proposition_id`: `source.sent_id`, `raw_span`, `metric.{family,concept,basis}`, `target_period.{label,kind}`, `comparison.{type,base_period}`, `magnitude.{op,value,low,high,unit}`, `conditionality`, `unscorable_reason`. These give the claim as extracted and the source sentence. The API does not ask M2-06 to change its output; it joins the two files itself.
- Claim status shown: `not_scored` when the extractor marked the proposition unscorable; otherwise the resolver's verdict; `not_resolved` if the row has none. Counted as **scored**: `fulfilled`, `not_fulfilled`, `withdrawn` (not `indeterminate`, not `not_scored`). `GET /companies/{cik}/claims` returns `counts` (propositions, scored, by status) before the `scored` filter, so the sample size is always visible, and accepts `scored=true|false`.

`baselines_dev.parquet` (M2-09, `src/predict/README.md`), keyed by `proposition_id`: `b1_p`, `b2_p` (probability the guidance is met: always fulfilled, development base rate), `b3_pred` (guidance midpoint) and `b4_pred` (prior surprise: company history resolved before t0), each on the scale of the realized number, plus the implied outcome `b*_label`, `b2_n_train`, `b4_n_history`, `b4_fallback`. One row per evaluation claim at its first issue, t0 2018-2024; the held-out test is never in it. The claim's `prediction` block lists the four baselines (`id`, `name`, `kind` probability or number, `value` or `p_fulfilled`, `implied_fulfilled`, `note`) and the unit (from the resolver's `quantity`); it never contains the actual. A claim without a row has `status: not_available` and one of these reasons: no file; held-out period (t0 from 2025); not scored (no fulfilled / not fulfilled verdict, so no outcome to build baselines on); before 2018; or a repeated mention of the same guidance (M2-09 keeps one row per claim, on its first mention). In the sample, 2019 has no scored claim at all for GOOG, MSFT and FB, so every claim of theirs in that year shows the "not scored" reason. These are baselines, not a trained model; the LLM outcome baseline is scored only in M4-02.

## Run and test

- Run: `SAMPLE_DIR=data/sample/processed uv run --project src/api uvicorn src.api.main:app --port 9000` from the repo root, or `make run` for the whole sample stack (api on `localhost:9000`, `/docs` shows the contract).
- Test: `uv run --project src/api python -m pytest tests/api -q -rs --cov=src/api --cov-report=term-missing` (offline; 2026-11-07: 108 passed, 0 skipped, coverage of `src/api` 97%).
  `tests/api/test_claims.py` (M2-07) and `tests/api/conftest.py` (M3-05) use **synthetic** fixtures with the real resolver column names, written to a temp directory; they are for tests only, never for the demo.
  `tests/api/test_contract.py` checks that the app's `/v1` routes equal the contract's paths and that every `/v1` response validates against its schema; `tests/api/test_v1.py` covers ready, paging, the ledger, predict, the log lines and CORS. `tests/api/test_bundle.py` builds a synthetic label store with held-out rows and checks that the builder never asks for or writes them, rebuilds byte-identical and stops on inputs that do not match the manifest. It also runs the API in label-store mode against the contract and against sample mode.
- Smoke test of a running service: `python3 scripts/smoke_cloudrun.py <base url>` (standard library only; `make smoke URL=...`).
- Containers: `src/api/Dockerfile` for the compose stack (port 9000; built and run in `make run` on 2026-11-03 at this branch, owner's Mac, arm64), and `deploy/cloudrun/Dockerfile` for Cloud Run (port 8080, `linux/amd64`, the serving bundle `out/api_bundle` baked in since M3-05.2; image 195 MB; built and smoke-tested locally on 2026-11-07: 11 requests, 0 failed, held-out ids 404). Until 2026-11-07 that image baked in the sample (`docs/evidence/ms3/smoke_local_amd64.txt`).
