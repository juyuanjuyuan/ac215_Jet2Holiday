# ADR-0021: API contract v1 (`/v1`), with a labelled baseline until the predictor is deployed

- Status: accepted (2026-11-09)
- Date: 2026-11-03 (proposed); 2026-11-09 (accepted)
- Raised by: juyuanjuyuan (M3-05 owner), in `docs/worklog/juyuanjuyuan/1103.md` (M3-05.1)
- Decided by: juyuanjuyuan (M3-05 owner), with the two reviewers this ADR named. Both agreed on 2026-11-09 (relayed by the owner in
  chat; `docs/worklog/juyuanjuyuan/1109.md`):
  - longtimenos (M3-04 owner) checked this ADR and `openapi.yaml` 1.1.0 against the live revision `claimledger-api-00006-wf9` and
    the published predictions. His earlier review of decision 7 is on PR #112.
  - emilyyyliuu (built the MS2 page; the M4-06 frontend owner is TBD) checked that every field the page reads is in the contract
    with the right type.
  - Their edits are in: the fit note's wording (decision 7), the contract's description, and the `x-frontend` marks.
- Related: ADR-0005 (outcome task), ADR-0013 and ADR-0015 (held-out use), D11 (auth), M3-04.1 and D8 (the predictor's target)

## Context

- M3-05 needs an API on Cloud Run that the teaching staff can call (C3.4, C3.7). The frontend (M4-06) and the API v2 freeze of
  2026-11-17 (M4-05) build on it. A contract the consumers can read keeps them from depending on whatever the code returns.
- The M2-07 API has no version prefix, no `model_version`, no request id in errors, no pagination and no ledger.
- The trained outcome predictor (M3-04) is not built, and D8 (its architecture and target) is still open. M3-05's own fallback is to
  serve the ledger and baseline numbers with `model_version: baseline` and say so.
- The held-out test (claims issued from 2025-01-01) may only be used for the final evaluation (AGENTS.md sections 5, 6.6). The M2-07 API
  already shows verdicts of 2025 claims and gives no baseline for them. The label store (ADR-0023) holds the held-out rows with their
  verdicts; `src/resolve/split.py` returns them only to a logged final-evaluation read.

## Options

1. Keep the unversioned M2-07 paths and grow them. Nothing to migrate now, but every later change is a breaking change for the frontend.
2. A hand-written OpenAPI file under `/v1`, served by the app and checked by tests (chosen). It costs one file to keep in step with the
   code, which the contract test enforces.
3. Pydantic response models with FastAPI's generated schema as the contract. Less duplication, but the contract is then whatever the code
   happens to be, and the generated error schema differs from the uniform error body.

## Decision

1. The contract is `docs/api/openapi.yaml` (OpenAPI 3.1), version `1.1.0` (`1.0.0` until decision 7 added the predictor's fields on
   2026-11-08). The app serves it at `/openapi.json` and `/docs`. All
   routes are under `/v1`. The M2-07 paths stay as hidden aliases until the MS2 page is replaced (M4-06), and are not in the contract.
2. Every response carries `data_version` and `model_version`. Errors have one body: `{error: {status, code, message, request_id},
   data_version, model_version}`. `request_id` is also the `X-Request-ID` response header and is in the request's log line.
3. `GET /v1/companies/{cik}/claims` is paged (`limit` 1-500, default 100; `offset`). `counts` are taken before the `scored` filter and
   the page, so the sample size is always visible.
4. `GET /v1/companies/{cik}/ledger` returns one row per metric family x horizon. Each row has the counts (scored = fulfilled +
   not_fulfilled + withdrawn), the fulfilled rate with a 95% Wilson interval, and the peer rate. Peers are all other served companies
   with the same metric family x horizon, unweighted: no industry peers and no `inclusion_prob` weights (M3-05 owner's decision,
   2026-11-07). The label store's companies have `ff12`, but only about 160 companies have scored claims, so industry x metric family x
   horizon cells would be too small; industry peers are revisited in MS4. The response's `peer_group` says this. There is no
   company-level score. Repeated mentions of the same guidance count once per mention until
   claim lineage exists (M3-01.2), and the response says so.
5. `POST /v1/predict {claim_id}` returns the **development base rate** of the claim's metric family as the probability. M3-04 is
   deployed since 2026-11-08 (decision 7), and the probability is still this base rate. The base rate is
   the share fulfilled among claims issued before 2025-01-01 whose outcome was reported before 2025-01-01 (the purge) and before the
   claim's t0, with fulfilled or not_fulfilled verdicts, as a probability with a Wilson interval and `n`. Fewer than 20 such claims
   gives `insufficient_support`. A claim issued from 2025-01-01 that already has a verdict is `withheld`, because its prediction is
   scored once in M4-02. Its `method` says it is a baseline. `model_version` is the deployed predictor's version, or `baseline` when
   the deployment carries no predictions. The claim's own guidance is returned as
   `threshold`, next to the probability. The actual is never in this response.
6. **Served data.** The deployed service serves a label store through a serving bundle that `src/api/bundle.py` builds offline
   (M3-05.2), reading rows with `split.read_split`. Since 2026-11-08 the bundle also holds the held-out claims, with their
   verdicts (ADR-0025, the M3-05 owner's decision):
   - they are shown in lists, details and the ledger counts;
   - `POST /v1/predict` answers `withheld` for those with a verdict (decision 5);
   - the `notice` and the ledger `note` say they are the held-out test set and not for model work.

   `bundle.py` without `--include-heldout` (`INCLUDE_HELDOUT=0`) builds a bundle with no held-out row. Held-out claims then answer
   404. That was the first deploy, revision `claimledger-api-00004-kqh`. The source sentence is the extraction record's `raw_span`.
7. When M3-04 is deployed, `model_version` becomes the artifact version. The `prediction` object of `/v1/predict` gets the predictor's
   numerical outcome, unit and interval as **added** fields, so v1 clients keep working. Removing or renaming a field marked
   `x-frontend: true` needs contract version 2 and a new ADR.

   Contract 1.1.0 (2026-11-08, M3-05.2) does this with one added schema, `ModelEstimate`:
   - it is in the claim item as `prediction.model` and in `/v1/predict` as `prediction.outcome`;
   - it holds the median of the realized value, the interval (`low`, `high`, `level`), the unit, the fit (`final` or `fold_<Y>`) and
     `as_of`, or `not_available` / `withheld` with a reason. It is `withheld` only for held-out claims with a verdict, the same rule as
     decision 5;
   - the fit's note says how it was fitted. A rolling fold Y is fitted on development claims whose outcome was reported before Y-1,
     and calibrated on those reported in Y-1, so every outcome it used was public before the claim was issued (the M3-04 folds
     split by the date the outcome was reported; longtimenos, 2026-11-09);
   - the predictions are a batch table baked into the serving bundle (`bundle.py --predictions`), not a model run per request.

   The probability stays the development base rate of decision 5, following the D8 proposal the M3-04 owner put to the team on
   2026-11-08: the predictor's fulfilment probability was not better than the base rate, so it is not served. D8 itself stays a
   whole-team decision (roadmap register). The API follows the proposal; changing it touches `_model_block` and `/v1/predict`.
   Deployed 2026-11-08 as revision `claimledger-api-00006-wf9`, with `model_version` `m3-04-v0:m304_v0_base_20261108_r1`
   (PR #114, `docs/evidence/ms3/cloudrun_predictions_m304_v0.txt`).

## Consequences

- The frontend, the smoke test and the TF read one documented contract. `tests/api/test_contract.py` fails when the code and the file
  disagree, in either direction: a response field the file does not allow, or a `/v1` route that the file does not list or the other
  way round.
- The baseline in `/v1/predict` is computed by the API from the served verdicts. It is the "base rate per metric family" baseline
  (AGENTS.md section 5) over development claims only, and is not an evaluation. No held-out outcome feeds it, and resolved held-out
  claims get no prediction. Their verdicts are shown since 2026-11-08 (decision 6, ADR-0025).
- `pyyaml` becomes a runtime dependency of `src/api`. `jsonschema` and `pytest-cov` are test dependencies.
- The MS2 page keeps calling the unversioned paths, which now also carry `model_version` and `request_id` (added fields only).

## Rollback plan

Revert to the M2-07 routes (the aliases are still there). Nothing outside `src/api`, `tests/api`, `docs/api` and `deploy/cloudrun` reads
the contract yet.
