# ADR-0048: Freeze the API contract additions in two steps; step 1 is the fields whose producers exist

- Status: proposed
- Date: 2026-11-24; versions revised 2026-11-27 (PR #232 takes 1.3.0)
- Raised by: ewu18 (M4-05 owner), in `docs/worklog/ewu18/1124.md` "M4-05.2: ADR proposing to freeze the API contract in two steps";
  plan `docs/plans/milestone4/05-api-v2-and-contract.md` (M4-05.2)
- Decided by: pending. The consumers named by AGENTS.md section 3 decide: emilyyyliuu (frontend, M4-06) and juyuanjuyuan (API stage
  owner, M3-05). The M4-05 owner proposes.

## Context

- The served contract is `docs/api/openapi.yaml` 1.2.0. It is 1.1.0 (ADR-0021) plus `dynamic` and `family_probability`, added by
  longtimenos on 2026-11-23 (PRs #210, #217). Everything else the five MS4 screens need is in the draft
  `docs/api/openapi_1.3_draft.yaml`, with the review note `docs/api/contract-1.3-draft.md` (PR #176, first drafted 2026-11-19,
  merged 2026-11-24).
- PR #232 (longtimenos, M4-11.6, a draft on 2026-11-27) makes the served contract **1.3.0** by adding `analyst_probability` and
  `combined_probability` (in the shape of `dynamic`) to claim items and `POST /v1/predict`. Its code already runs on revision
  `claimledger-api-00017-cel`. This ADR assumes #232 merges first and keeps 1.3.0. The draft file keeps its name until the freeze.
- M4-05.2 planned the freeze for 2026-11-17. On 2026-11-24 it has not happened: the draft's questions to the owners (calibration,
  ladder, explanation, the structured predict input) have no answer on PR #176.
- The React frontend (M4-06) has not started, and the course's MS4 submission is due 2026-12-01. A frontend built against an unfrozen
  contract may have to be changed again.
- The draft's blocks fall into two groups by whether their producer exists for the served label run `labels_20261124_r1` (schema
  `label_store_v5`):
  - **Producer exists.** These columns are in the label store (`src/resolve/README.md`), and the bundle already holds the companies
    table:
    - the resolvability tier: `extractor_tier`;
    - the verdict's source and date: `verdict_source`, `resolved_at` (ADR-0032, ADR-0042);
    - its evidence: `fact_accession` for XBRL; `evidence_accession`, `evidence_url`, `evidence_quote` for the earnings release and
      M4-13; `withdrawal_accession`, `withdrawal_sent_id`, `withdrawal_quote` for withdrawals;
    - the directional verdict: `dir_verdict`, `dir_reason`, `dir_direction` (ADR-0027).
  - **Producer missing:**
    - calibration tables for the served models: the development and held-out results exist (M4-01; M4-02, run 2026-11-26), but
      no table export into the bundle does;
    - ladder selection rows: M4-03, `proposed`;
    - explanations: M4-10, `proposed`, and its schema does not exist yet;
    - the structured predict input: question 3, unanswered.
- AGENTS.md section 5 asks for every verdict linked to its source text, and ADR-0032 for every verdict to carry `verdict_source` and its
  evidence. Contract 1.2.0 carries neither. The verdicts from earnings releases, later filings and the web are served today without
  saying where they come from.

## Options

1. **Freeze the whole draft now.** Blocks without a producer answer `unavailable`. One freeze and one implementation. But it fixes
   schemas nobody has checked against a producer, above all `Explanation` (M4-10 has not started). If those producers need another
   shape, the change after the freeze removes or renames fields, and ADR-0021 decision 7 then needs contract version 2.
2. **Wait for every answer, then freeze once.** No guessed schema. The frontend stays blocked for an unknown time, and MS4 is a week
   away.
3. **Two steps (proposed).** Freeze now what the served data can fill. Add the rest later as an additive minor version, when its
   producer and question are settled. The frontend can build screens 1, 2 and the claim list now. Calibration, ladder, explanation and
   the typed claim come later; until then those screens say "not yet available". Two freezes cost two contract reviews.
4. **No more contract work in MS4; the frontend uses 1.2.0.** Least work. Verdicts keep being served without source or evidence,
   against AGENTS.md section 5 and ADR-0032. There is no search across companies.

## Decision

Proposed: option 3.

1. **Step 1 is the next minor version after the served contract: 1.4.0** if #232's 1.3.0 is merged first, otherwise 1.3.0. It is
   the served contract plus the following, with the schemas exactly as they are in `docs/api/openapi_1.3_draft.yaml` today:
   - `claim.resolvability_tier`;
   - `verdict.source`, `verdict.evidence`, `verdict.resolved_at`, `verdict.directional`;
   - `LedgerRow.by_source`;
   - `GET /v1/claims` (search and filters across companies);
   - `GET /v1/companies/{cik}/peers` (rule `all_other_served`, ADR-0021 decision 4).

   It is additive (`docs/api/check_draft.py`), so `/v1` stays and ADR-0021 decision 7 is not triggered. Before the freeze, the draft
   is rebased on the served contract, so that `check_draft.py` compares with it (after #232: 1.3.0, with the analyst and combined
   blocks added to the draft's `Claim` and `PredictResponse`).
2. **Mapping from the label store**, done in `src/api/bundle.py` (no statistic at request time):
   - `source` is `verdict_source`, and `resolved_at` is the row's `resolved_at`. Both are null without a verdict.
   - `evidence` has one entry per document:
     - XBRL: kind `xbrl_fact`, with `fact_accession`.
     - Earnings release and later SEC filings: kind `sec_sentence`, with `evidence_accession` and `evidence_quote`. The `sent_id` is
       null for a release verdict, which stores none.
     - Withdrawal: kind `sec_sentence`, with `withdrawal_accession`, `withdrawal_sent_id` and `withdrawal_quote`.
     - Web: kind `web_page`, with `evidence_url` and `evidence_quote`. `retrieved_at` and the content hash come from M4-13's committed
       evidence file, joined by `source_run` and `proposition_id`. They are null where it has no row.
   - `directional` is `dir_verdict`, `dir_reason` and `dir_direction`.
   - Held-out claims show these blocks like their verdicts (ADR-0025). None of them is a prediction.
3. **Step 2** is calibration, ladder, explanation, the claim item's `explanation` pointer and `PredictClaimInput`. It stays a draft and
   becomes the next additive minor version (1.5.0 after #232 and step 1) when its producer exists and its question is answered. Each block keeps the draft's `status` /
   `unavailable` design. It needs its own ADR, or an addendum to this one.
4. After this ADR is accepted, the step 1 version changes only additively. Every change is announced to the frontend owner in its PR.

## Consequences

- **M4-05.3 for step 1:**
  - routes, bundle columns and mapping in `src/api/`;
  - `openapi.yaml` takes the step 1 version, and the step 1 parts leave the draft file;
  - contract tests (`tests/api/test_contract.py` covers every new route) and one example per new route
    (`tests/api/test_examples.py` fails without one, M4-05.8, PR #228).
- **The serving bundle** reads more label store columns and M4-13's evidence file. A rebuild of the bundle is needed for every
  deployment after this. The bundle's own checks gain a rule: a scored row without evidence stops the build. That is the API side of
  `check.py`'s `scored_has_evidence`.
- **The frontend** (M4-06) builds screens 1 and 2 and the claim list against the step 1 version. Screens 4 and 5 show "not yet available" until
  step 2.
- **Records to update** when this is accepted:
  - `docs/api/contract-1.3-draft.md` and the M4-05 plan;
  - the roadmap's decision register, if the team adds a D-item for it;
  - `docs/architecture.md` (contract row);
  - the design document part 6 (M4-08.6, regenerated).

## Rollback plan

Before step 1 is implemented: reject this ADR; the draft stays as it is and option 2 or 1 applies. After step 1 is deployed: redeploy
the previous revision (`deploy/cloudrun/README.md`); step 1's fields are additive, so a client of the version before is not affected
either way. Removing a step 1 field the frontend reads would need contract version 2 and a new ADR (ADR-0021 decision 7).
