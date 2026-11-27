# API contract 1.3.0 — draft for review (M4-05.1)

Status: **draft, not frozen, not served.** Author ewu18 (M4-05 owner). First draft 2026-11-19 as 1.2.0; rebased on 2026-11-24 onto
`main`'s served contract [`openapi.yaml`](openapi.yaml) 1.2.0, which already holds two of the first draft's blocks (`dynamic`, PRs #210
and #217; `family_probability`, M4-15.8). The draft contract is [`openapi_1.3_draft.yaml`](openapi_1.3_draft.yaml): 1.2.0 plus the
remaining additions. Everything here is the M4-05 owner's proposal unless it cites an ADR or a plan.

## How to review

- Frontend (M4-06): build the typed client from `openapi_1.3_draft.yaml` now. Every addition is marked `x-draft: true`; the fields the
  screens read are marked `x-frontend: true` as in 1.2.0.
- Producers: check the `x-producer` note on the block you produce, and answer the open questions for you below on PR #176.
- `uv run --project src/api python docs/api/check_draft.py` checks that the draft is valid and additive over `openapi.yaml` (1.2.0).

## Principles (proposal)

1. **Additive under `/v1`, version 1.3.0.** No 1.2.0 path, field or enum value is removed, renamed or changed, so ADR-0021 decision 7
   (contract version 2 and a new ADR for a change to an `x-frontend` field) is not triggered. The one widening: `POST /v1/predict` also
   accepts a structured claim; a 1.2.0 body is still valid.
2. **Every new block has a `status`.** A block whose producer has not run for the served data is `unavailable` (or `not_available`)
   with a reason naming the plan. The frontend shows the reason, never a placeholder number. This lets the routes ship before the
   upstream tables exist.
3. **The API computes no statistic.** Calibration, ladder and per-source rates are precomputed into the serving bundle (M4-05.4).
4. **One claim shape.** The claim item gains the same blocks in every response that returns claims. The full explanation is a separate
   call, so lists stay small; the claim item only says whether one exists (`explanation.status`, `kind`, `href`).
5. **The contract does not decide which probability the app shows.** `dynamic.display` and `family_probability.display` (`shown` or
   `reported_only`) come from the serving bundle (1.2.0, unchanged here).

## Screens to endpoints

| Screen (M4-06) | Endpoints | In 1.2.0 (`main`) | New in the 1.3.0 draft |
|---|---|---|---|
| 1 Company ledger | `GET /v1/companies`, `GET /v1/companies/{cik}/ledger`, `GET /v1/companies/{cik}/claims`, `GET /v1/companies/{cik}/peers` | the first three | `LedgerRow.by_source`; the peers endpoint |
| 2 Claim detail | `GET /v1/claims/{claim_id}`, `GET /v1/claims/{claim_id}/explanation` | `dynamic`, `family_probability` | `claim.resolvability_tier`; `verdict.source`, `.evidence`, `.resolved_at`, `.directional`; `explanation` |
| 3 Live claim | `GET /v1/claims?state=open`, `POST /v1/predict` (by id or structured input), `GET /v1/calibration?metric=` | `dynamic` on the predict response | the search endpoint; `PredictClaimInput`; `explanation` on the predict response |
| 4 Calibration | `GET /v1/calibration?metric=&set=` | - | the endpoint |
| 5 Resolvability ladder | `GET /v1/ladder?metric=` | - | the endpoint |

## New blocks, their producers, and what exists for the served data (2026-11-24)

The served label run is `labels_20261124_r1` (schema `label_store_v5`): revision `claimledger-api-00009-84g`, deployed from PR #224's branch (PR still open on 2026-11-24).

| Block | Producer | Exists for `labels_20261124_r1`? |
|---|---|---|
| `claim.resolvability_tier` | label store `extractor_tier` | yes |
| `verdict.source`, `verdict.resolved_at` | label store `verdict_source`, `resolved_at` (ADR-0032, ADR-0042) | yes: `xbrl`, `company_release` (M4-12), `sec_filing_text` and `web` (M4-13, withdrawals) |
| `verdict.evidence` | label store `fact_accession`; `evidence_accession`, `evidence_url`, `evidence_quote` (v5) | yes, except a web page's `retrieved_at` and content hash, which stay in M4-13's committed evidence file (`verdicts.csv.gz`, decided by longtimenos 2026-11-19); the bundle would join them from there. A release verdict is a `sec_sentence` with its quote and no `sent_id` |
| `verdict.directional` | label store `dir_verdict`, `dir_reason`, `dir_direction` (ADR-0027) | yes |
| `LedgerRow.by_source` | label store `verdict_source` | yes |
| `explanation`, `GET .../explanation` | M4-10 cached explanations; template fallback (D19 deferred) | no (M4-10 `proposed`); `unavailable` until then |
| `GET /v1/claims` | serving bundle `claims.parquet` | yes |
| `GET /v1/companies/{cik}/peers` | serving bundle `companies.parquet` (`ff12` already a column) | yes for `all_other_served` (ADR-0021 decision 4) |
| `GET /v1/calibration` development | M4-01 tables (`docs/experiments/ms4-predictor.md`, `m4-11-dynamic-probability.md`) | partly: needs a table export into the bundle |
| `GET /v1/calibration` held-out | M4-02, after the one evaluation | no (M4-02 `in-progress`); `unavailable` until it has run |
| `GET /v1/ladder` tiers | label store `dir_verdict` by tier, development rows | yes (needs the export) |
| `GET /v1/ladder` not falsifiable, selection | M4-03 | no (M4-03 `proposed`); `unavailable` until then |
| `PredictClaimInput` | base rate of the family (as 1.2.0) | yes; the predictor's value, `dynamic` and `family_probability` are `not_available` for it (question 3) |

## Questions for owners

Answered since 2026-11-19 (by what was merged, not on this PR):
- **Question 2 (longtimenos, the `dynamic` fields):** settled by contract 1.2.0 on `main` (#210, #217), which follows the M4-11.5 table
  with `previous` grouped and a `display` flag; `changes[].filing_url` is filled by the bundle, and `B2` / `B2p` and the four
  horizons are the final enums. The M4-05 owner agreed to these fields and to `family_probability` (M4-15.8) on 2026-11-24
  ([comment on PR #176](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/176#issuecomment-7143945190)), which closes M4-11.5 from
  the M4-05 side (`docs/worklog/longtimenos/1124.md`).
- **Question 6 (juyuanjuyuan, the served label run):** the deployed API serves `labels_20261124_r1` (revision `00009-84g`, PR #224), which has every column above.

Open:
1. **emilyyyliuu (M4-06):** do the five screens need anything not listed above? Is one call per screen acceptable (the ledger screen
   makes three)? Are the two `display` flags enough to render the probability the team chose?
3. **longtimenos and the team (M4-01 / M4-11):** for a claim the user types in, should the API try the predictor? It would need t0
   features at request time from `processed/`, which the read-only API does not hold today. The draft's default is base rate only,
   labelled.
4. **paranxia919 (M4-10):** the `Explanation` schema is provisional, built from M4-10.1's list. When
   `src/explain/schema/explanation.schema.json` exists, the draft will `$ref` it. (The M4-12 half of this question is answered by the
   v5 columns above: a quote, no sentence id.)
5. **emilyyyliuu (M4-03):** the ladder's `selection` rows are naive, ladder-extrapolated, IPW, worst-case and monotone bounds, each
   with `assumption` text. Does that match M4-03's tables?

## Freeze (M4-05.2)

An ADR records the agreed contract. In the same PR the draft replaces `openapi.yaml` (version 1.3.0) and the new routes go in
(M4-05.3), answering `unavailable` / `not_available` where the producer has not run, so `tests/api/test_contract.py` keeps holding.
`check_draft.py` and this note are then deleted. After the freeze, changes are additive and announced to the frontend owner.

Owner's proposal (2026-11-24, not a team decision; written up as [ADR-0048](../decisions/ADR-0048-api-contract-freeze-in-two-steps.md), `proposed`): freeze in two steps, so the frontend is not blocked by the blocks whose producers
have not run. Step 1 freezes and serves what exists for `labels_20261124_r1`: `resolvability_tier`, `verdict.source`, `.evidence`,
`.resolved_at`, `.directional`, `LedgerRow.by_source`, `GET /v1/claims` and the peers endpoint. (Versions as revised on 2026-11-27: PR #232 takes 1.3.0 for the analyst and combined probabilities, so step 1 is 1.4.0 and the draft is rebased on it before the freeze.) Step 2 adds calibration, ladder,
explanation and `PredictClaimInput` when their producers and questions 3 to 5 are settled.
