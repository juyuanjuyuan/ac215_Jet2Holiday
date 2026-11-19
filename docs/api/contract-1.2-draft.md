# API contract 1.2.0 — draft for review (M4-05.1)

Status: **draft, not frozen, not served.** Author ewu18 (M4-05 owner), 2026-11-19. The draft contract is
[`openapi_1.2_draft.yaml`](openapi_1.2_draft.yaml); the served contract is still [`openapi.yaml`](openapi.yaml) (1.1.0).
Everything here is the M4-05 owner's proposal unless it cites an ADR or a plan.

## How to review

- Frontend (M4-06): build the typed client from `openapi_1.2_draft.yaml` now. Every addition is marked `x-draft: true`; the fields the
  screens read are marked `x-frontend: true` as in 1.1.0.
- Producers: check the `x-producer` note on the block you produce, and answer the questions for you below on PR #176.
- `python3 docs/api/check_draft.py` (in the API environment: `uv run --project src/api python docs/api/check_draft.py`) checks that the
  draft is valid and additive over 1.1.0.

## Principles (proposal)

1. **Additive under `/v1`, version 1.2.0.** No 1.1.0 path, field or enum value is removed, renamed or changed, so ADR-0021 decision 7
   (contract version 2 and a new ADR for a change to an `x-frontend` field) is not triggered. The one widening: `POST /v1/predict` also
   accepts a structured claim; a 1.1.0 body is still valid.
2. **Every new block has a `status`.** A block whose producer has not run for the served data is `unavailable` (or `not_available`)
   with a reason naming the plan. The frontend shows the reason, never a placeholder number. This lets the routes ship before the
   upstream tables exist.
3. **The API computes no statistic.** Calibration, ladder and per-source rates are precomputed into the serving bundle (M4-05.4).
4. **One claim shape.** The claim item gains the same blocks in every response that returns claims. The full explanation is a separate
   call, so lists stay small; the claim item only says whether one exists (`explanation.status`, `kind`, `href`).
5. **The contract does not decide which probability the app shows.** `dynamic.display` (`shown` or `reported_only`) comes from the
   serving bundle. The team's decision on ADR-0028 (the base rate is shown) against protocol D-4 / ADR-0041 (the dynamic probability is
   shown at every horizon) changes a bundle setting, not the contract.

## Screens to endpoints

| Screen (M4-06) | Endpoints | New in 1.2.0 |
|---|---|---|
| 1 Company ledger | `GET /v1/companies`, `GET /v1/companies/{cik}/ledger`, `GET /v1/companies/{cik}/claims`, `GET /v1/companies/{cik}/peers` | `LedgerRow.by_source`; the peers endpoint |
| 2 Claim detail | `GET /v1/claims/{claim_id}`, `GET /v1/claims/{claim_id}/explanation` | `claim.resolvability_tier`; `verdict.source`, `.evidence`, `.resolved_at`, `.directional`; `dynamic`; `explanation` |
| 3 Live claim | `GET /v1/claims?state=open`, `POST /v1/predict` (by id or structured input), `GET /v1/calibration?metric=` | the search endpoint; `PredictClaimInput`; `dynamic` and `explanation` on the predict response |
| 4 Calibration | `GET /v1/calibration?metric=&set=` | the endpoint |
| 5 Resolvability ladder | `GET /v1/ladder?metric=` | the endpoint |

## New blocks, their producers, and what exists today

| Block | Producer | Exists for the served data? |
|---|---|---|
| `claim.resolvability_tier` | label store `extractor_tier` | yes |
| `verdict.source`, `verdict.evidence`, `verdict.resolved_at` | label store `verdict_source` and evidence columns (ADR-0032) | `xbrl` and withdrawals (`sec_filing_text`) yes; `company_release` (M4-12) and the non-numeric `sec_filing_text` / `web` verdicts (M4-13) after their label run |
| `verdict.directional` | label store `dir_verdict`, `dir_reason`, `dir_direction` (ADR-0027) | yes since `labels_20261112_r3`; the API serves `labels_20261106_r1` today, so it needs a bundle on r3 or later |
| `LedgerRow.by_source` | label store `verdict_source` | yes (same note on the label run) |
| `dynamic` | M4-11 live table of the frozen B2 / B2p (fields from M4-11.5, PR #171) | no: not built; `not_available` until then |
| `explanation`, `GET .../explanation` | M4-10 cached explanations; template fallback (D19 deferred) | no; `unavailable` until then |
| `GET /v1/claims` | serving bundle `claims.parquet` | yes |
| `GET /v1/companies/{cik}/peers` | serving bundle `companies.parquet` (`ff12` already a column) | yes for `all_other_served` (ADR-0021 decision 4) |
| `GET /v1/calibration` development | M4-01.4 tables; M3-04.6 tables exist for the served M3-04 model | partly: needs a table export into the bundle |
| `GET /v1/calibration` held-out | M4-02, after the one evaluation | no; `unavailable` until M4-02 has run |
| `GET /v1/ladder` tiers | label store `dir_verdict` by tier, development rows | yes (needs the export) |
| `GET /v1/ladder` not falsifiable, selection | M4-03 | no; `unavailable` until M4-03 |
| `PredictClaimInput` | base rate of the family (as 1.1.0) | yes; the predictor's value and `dynamic` are `not_available` for it (question 3) |

## Questions for owners

1. **emilyyyliuu (M4-06):** do the five screens need anything not listed above? Is one call per screen acceptable (the ledger screen
   makes three)? Is the `display` flag enough to render either probability rule?
2. **longtimenos (M4-11):** the `DynamicProbability` schema follows your M4-11.5 table, with `previous_*` grouped into `previous` and
   a `display` flag added in place of the flag your draft dropped. Can the live table give `changes[].filing_url`? Are `B2` / `B2p` and
   the four horizons the final enums?
3. **longtimenos and the team (M4-01 / M4-11):** for a claim the user types in, should the API try the predictor? It would need t0
   features at request time from `processed/`, which the read-only API does not hold today. The draft's default is base rate only,
   labelled.
4. **paranxia919 (M4-10, M4-12):** the `Explanation` schema is provisional, built from M4-10.1's list. When
   `src/explain/schema/explanation.schema.json` exists, the draft will `$ref` it. Does M4-12 store a quote and sentence id for each
   release-based verdict (`Evidence.quote`, `sent_id`)?
5. **emilyyyliuu (M4-03):** the ladder's `selection` rows are naive, ladder-extrapolated, IPW, worst-case and monotone bounds, each
   with `assumption` text. Does that match M4-03's tables?
6. **juyuanjuyuan (M3-05 API owner):** the bundle grows calibration and ladder tables and needs a label run of r3 or later for the
   directional and source fields. Any objection to moving the served label run when the API changes ship?

## Freeze (M4-05.2, after the answers)

An ADR records the agreed contract. In the same PR the draft replaces `openapi.yaml` (version 1.2.0) and the new routes go in
(M4-05.3), answering `unavailable` / `not_available` where the producer has not run, so `tests/api/test_contract.py` keeps holding.
`check_draft.py` and this note are then deleted. After the freeze, changes are additive and announced to the frontend owner.
