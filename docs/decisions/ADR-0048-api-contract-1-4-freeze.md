# ADR-0048: Freeze the API contract's additions for the five screens as 1.4.0, with typed "unavailable" blocks

- Status: accepted 2026-11-30 (proposed 2026-11-24 by ewu18)
- Date: 2026-11-24; revised 2026-11-27 (PR #232 takes 1.3.0) and 2026-11-29 (one freeze instead of two steps: screens 3 to 5 are in
  MS4)
- Raised by: ewu18 (M4-05 owner), in `docs/worklog/ewu18/1124.md`, `1127.md` and `1129.md` (entries "M4-05.2: ..."); plan
  `docs/plans/milestone4/05-api-v2-and-contract.md` (M4-05.2)
- Decided by: emilyyyliuu (frontend, M4-06) and juyuanjuyuan (API stage owner, M3-05), the consumers named by AGENTS.md section 3, on
  2026-11-30: a team decision taken outside GitHub (PRs #229 and #251 carry no review from them), recorded by ewu18 (M4-05 owner) in
  `docs/worklog/ewu18/1130.md` (entry "M4-05.2: ADR-0048 accepted"). Contract 1.4.0 is tagged `api-contract-v2` at `7770df77` (merge of
  #251), served by Cloud Run revision `claimledger-api-00019-baz` since 2026-11-30.

## Context

- The served contract is `docs/api/openapi.yaml` **1.3.0**: 1.1.0 (ADR-0021), `dynamic` and `family_probability` (1.2.0, PRs #210,
  #217) and `analyst_probability` and `combined_probability` (1.3.0, PR #232, M4-11.6). Everything else the five MS4 screens need is in
  the draft `docs/api/openapi_1.3_draft.yaml` (PR #176, drafted 2026-11-19, merged 2026-11-24), based on 1.2.0, with the review note
  `docs/api/contract-1.3-draft.md`.
- The planned 2026-11-17 freeze did not happen; the draft's questions to the owners have no answer on PR #176.
- M4-06 started on 2026-11-29 (PR #247: screens 1 and 2). The team builds all five screens for MS4 (due 2026-12-01, 10 PM ET), so
  screens 3 (Live claim), 4 (Calibration) and 5 (Resolvability ladder) need their endpoints now, not after MS4.
- What exists for each addition, for the served label run `labels_20261124_r1` (schema `label_store_v5`):
  - **in the label store:** the resolvability tier (`extractor_tier`); the verdict's source and date (`verdict_source`, `resolved_at`,
    ADR-0032, ADR-0042); its evidence (`fact_accession`; `evidence_accession`, `evidence_url`, `evidence_quote`;
    `withdrawal_accession`, `withdrawal_sent_id`, `withdrawal_quote`); the directional verdict (`dir_verdict`, `dir_reason`,
    `dir_direction`, ADR-0027); the claims and companies tables for search and peers;
  - **in M4-02's committed outputs** (`docs/evidence/ms4/heldout/`): the held-out results of the frozen A0, B2 / B2p and analyst
    models per claim and evaluation point, from which held-out calibration tables follow without reading the held-out labels again;
  - **in GCS only:** the development out-of-fold predictions of the frozen candidates, from which development calibration tables
    follow;
  - **missing:** the selection-corrected rates of the ladder (M4-03, `proposed`) and the M4-10 explanations (`proposed`; its schema
    `src/explain/schema/explanation.schema.json` does not exist); question 3 (whether a typed claim gets the predictor) is unanswered.
- AGENTS.md section 5 asks for every verdict linked to its source text, and ADR-0032 for every verdict to carry `verdict_source` and its
  evidence. The served contract carries neither.

## Options

1. **Freeze the whole draft now as 1.4.0 (proposed).** Every route the screens need exists; a block whose producer has not run answers
   with the draft's typed `unavailable` status and a reason. One freeze. Risk: the `Explanation` schema was not checked against M4-10;
   if M4-10 needs another shape, a non-additive change needs contract version 2 (ADR-0021 decision 7).
2. **Wait for every answer, then freeze once.** No guessed schema; screens 3 to 5 have no API for MS4.
3. **Two steps** (this ADR's proposal of 2026-11-24): freeze what the label store fills now, the rest later. Screens 4 and 5 and the
   typed claim of screen 3 would have no endpoint in MS4. Superseded by the team's MS4 scope.
4. **No more contract work; the frontend uses 1.3.0.** Verdicts stay without source or evidence, and there is no search, calibration or
   ladder.

## Decision

Proposed: option 1.

1. **Contract 1.4.0** is 1.3.0 plus every addition of `docs/api/openapi_1.3_draft.yaml`, with the draft's schemas, rebased on 1.3.0
   (the analyst and combined blocks added to the draft's `Claim` and `PredictResponse`): `GET /v1/claims`, `GET
   /v1/companies/{cik}/peers`, `GET /v1/calibration`, `GET /v1/ladder`, `GET /v1/claims/{claim_id}/explanation`; on the claim item
   `claim.resolvability_tier`, `verdict.source`, `.evidence`, `.resolved_at`, `.directional` and the `explanation` pointer;
   `LedgerRow.by_source`; `PredictClaimInput` as an alternative body of `POST /v1/predict`. It is additive over 1.3.0, so `/v1` stays.
   One correction to the draft: `Peers.companies[].ff12` is the Fama-French 12 label as a string (e.g. `BusEq`, the D25 universe file
   and `dim_company`), not an integer.
2. **Mapping from the label store**, in `src/api/bundle.py`:
   - `source` is `verdict_source`, `resolved_at` the row's `resolved_at`; both null without a verdict.
   - `evidence`, one entry per document: XBRL `xbrl_fact` with `fact_accession`; earnings release and later SEC filings `sec_sentence`
     with `evidence_accession` and `evidence_quote` (`sent_id` null where none is stored); withdrawal `sec_sentence` with
     `withdrawal_accession`, `withdrawal_sent_id`, `withdrawal_quote`; web `web_page` with `evidence_url` and `evidence_quote`.
   - `directional` is `dir_verdict`, `dir_reason`, `dir_direction`.
   - Held-out claims show these blocks like their verdicts (ADR-0025); none of them is a prediction.
3. **Tables precomputed, never at request time** (M4-05.4): the serving bundle holds them and records their inputs' sha256.
   - Ladder tiers and "not falsifiable": from the label store's development rows at bundle build. Selection rows: `unavailable`
     ("M4-03 has not run") until M4-03 publishes them.
   - Calibration, held-out: from M4-02's committed outputs only; the API and the bundle never read held-out labels for it, and the table
     is a report of the one evaluation, not an input to any model (AGENTS.md section 5, ADR-0025).
   - Calibration, development: from the frozen candidates' out-of-fold predictions, exported on a member's machine (GCS); `unavailable`
     with the reason when a bundle is built without them.
4. **Explanation** (M4-05.9): until M4-10 publishes cached explanations, the API serves the labelled `template` explanation, written
   per request from served values only (the probability shown, the guidance, the company and peer rates of the ledger, the source
   sentence); `drivers` is empty and says so in `caveats`. A claim without a probability gets `unavailable` with the reason. No LLM call
   at request time.
5. **`PredictClaimInput`** (question 3's default): the base rate of the family for the target's horizon, labelled; the predictor's value,
   `dynamic`, analyst, combined and family blocks are `not_available` with the reason (the read-only API holds no t0 features). An
   answer to question 3 that adds the predictor is an additive change.
6. After acceptance, 1.4.0 changes only additively; each change is announced to the frontend owner in its PR. A change to
   `Explanation` that is not additive needs contract version 2 and an ADR.

## Consequences

- **M4-05.3:** routes, bundle tables and mapping in `src/api/`; `openapi.yaml` becomes 1.4.0; the draft file, its note and
  `check_draft.py` are deleted in the same PR.
- **Tests** (M4-05.5 to .7): every new route in `tests/api/test_contract.py`, one example per route in `tests/api/test_examples.py`
  (M4-05.8), log and error tests for the new routes.
- **The serving bundle** reads more label store columns and the calibration inputs; every deployment after this rebuilds it.
- **The frontend** builds all five screens against 1.4.0; the ladder's selection rows show their reason until M4-03.
- **Records to update** when accepted: the M4-05 plan, `docs/architecture.md` (contract row), the design document part 6
  (`scripts/design_doc.py write`), `src/api/README.md`, STATUS.

## Rollback plan

Before 1.4.0 is deployed: reject this ADR; 1.3.0 stays. After: redeploy the previous revision (`deploy/cloudrun/README.md`); 1.4.0's
fields are additive, so a 1.3.0 client is not affected. Removing a 1.4.0 field the frontend reads needs contract version 2 and a new ADR
(ADR-0021 decision 7).
