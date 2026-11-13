---
title: Resolver v1 - tiers, claim lineage, withdrawn detection, label store and splits
plan_id: M3-01
milestone: 3
stage: resolve
status: done
owner: ewu18
reviewers: []
internal_due: 2026-11-03
depends_on: [M2-06, M3-02]
course_reqs: []
proposal_refs: ["detailed proposal MS3: resolver with point-in-time facts and tiered verdicts; first labeled history", "team proposal MS3: check the remaining metrics", "detailed proposal: resolvability ladder, common directional predicate, purging"]
created: 2026-10-08
updated: 2026-11-12
---

# M3-01 Resolver v1 and label store

> Part of Milestone 3 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

Outcome targets are actual first-reported XBRL realized values (or a declared numerical transformation); verdicts are derived diagnostics and probability-scoring labels. Neither extracted claim values nor LLM outcome predictions substitute for actuals. Initial schema/split work can start on resolver v0 while M3-02 completes batch inference.

A published, versioned **label store**: one row per claim with tier, metric family, horizon, verdict, reason, realized and threshold values, `t0`, `resolved_at`, links to the source sentence and the XBRL fact, and the data versions used. Alongside it, the single shared implementation of the development / held-out split and purge, tested. Agreement with a stratified human audit is reported by tier.

## Requirement trace

- Project (no course item): Layer 1 of the architecture (`docs/architecture.md`); detailed proposal MS3. Feeds M3-04 (labels), M4-02 (held-out), M4-03 (selection correction: needs the tier ladder).
- Scope: team extension. The course-minimum tasks M3-03.5, M3-04.2 and M3-05.2 read a label store; the least they need is the split (M3-01.6) and the schema (M3-01.7) over the resolver v0 output.
- AGENTS.md section 5: split by claim issue date (development before 2025-01-01, held-out from 2025-01-01); purge any development claim whose outcome was reported on or after the first test issue date; verdicts `fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`.

## Current state (as of 2026-11-12)

- **Delivered in MS3:** the shared split and purge (`src/resolve/split.py`, M3-01.6); the label store `label_store_v1` (ADR-0023,
  accepted 2026-11-12) published as `labels_20261106_r1` (210,835 rows, 339 of 350 companies; the 11 companies held for D7 have none),
  read by the M3-04 predictor and served by the M3-05 API; its coverage tables (M3-01.8); claim lineage with ADR-0006's merge step and
  reaffirmation linker (`src/resolve/lineage.py`, M3-01.2); the directional predicate across tiers (`src/resolve/tiers.py`, M3-01.3,
  ADR-0027 accepted 2026-11-12, also as training data); the D6 count study (M3-01.10, counts done).
- **`label_store_v2` published 2026-11-12 as `labels_20261112_r1`** (ADR-0034, rule `resolve_v1`): gross margin is the second scored family
  (805 scored rows outside held-out), with `verdict_source` and the lineage columns; revenue verdicts equal v1's. The predictor and the API
  keep reading `labels_20261106_r1` until their owners switch.
- **`label_store_v3` published 2026-11-12 as `labels_20261112_r2`** (ADR-0022, rule `resolve_v2`): `withdrawn` from a phrase-list scan
  and an LLM classifier over `proc_20261104_r1`; 214 rows withdrawn outside held-out (revenue 194, gross margin 20). Downstream a
  withdrawn claim counts as `not_fulfilled` (ADR-0035).
- **`label_store_v4` published 2026-11-12 as `labels_20261112_r3`** (ADR-0027 amendment): the directional verdict of every tier with its own
  split (`dir_split`), withdrawals applied to it too.
- **Closed 2026-11-12 (`done`):** the remaining capex work (M3-01.1 and the capex half of M3-01.4) moved to M4-14 (owner ewu18).
- **D6 decided 2026-11-12 (team, ADR-0029):** gross margin is the second scored family, built in M3-01.4; capex the third, with
  the next processed run (M4-14).
- **D7 decided 2026-11-12 (process owner, ADR-0030):** the R2 revenue guard, first used by the M4-14.1 run after its two gates.
- **No human checks (team decision 2026-11-12):** the verdict audit (M3-01.9) is cut, the gross-margin basis check of M3-01.10 is not
  done, and withdrawn detection (M3-01.5, ADR-0022) has no blind check.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-01.1 | Bundle the pending `processed/` decisions (D7 = the R2 revenue guard of ADR-0030, `level_guidance_flag`, the first-reported capex column of ADR-0029 item c, STATUS decisions 2, 4, 5) into **one** new run after the M3-02.7 run (PR #97's fixes, which does not wait for these decisions), so downstream is built once more on one data version: decide each in an ADR, change `src/process` and its tests, `--compare-with` the previous run for the unchanged tables, publish create-only. Capex makes this run necessary (ADR-0029); its concept list, columns and gates are the `src/process` owner's, in a `processed/` contract ADR | ADRs; a new `processed/` run id or an explicit "the M3-02.7 run stays" note in `data_versions.yaml` | **[SIDE EFFECT]** bucket write under `processed/`; owner of `src/process` approves | cut 2026-11-12: moved to M4-14.1 (capex and the bundled processed run), the M3-01 owner's decision when M3-01 closed |
| M3-01.2 | Claim identity and lineage: `claim_id` = hash of (cik, accession, character span, canonical proposition); `lineage_id` groups repeated guidance for the same cik + metric + target period (initial, raised, lowered, reiterated); each claim is resolved on its own `t0`; the label store keeps all of them | `src/resolve/lineage.py` + tests | none | done 2026-11-10: `src/resolve/lineage.py` + tests (`claim_id`, `duplicate_of` = ADR-0006 rule 2, `lineage_id`, point-in-time events, reaffirmation linker = ADR-0006 rule 1); over `labels_20261106_r1`: 8,414 lineages, 55,888 in-filing duplicates, 944 of 1,014 reaffirmation shells linked (`docs/evidence/ms3/lineage/summary.md`); joins the label store with resolver v1 (`docs/worklog/ewu18/1110.md`) |
| M3-01.3 | Tiers on the **common directional predicate**: tier 3 (direction + magnitude + explicit horizon) is also scored on the directional predicate so tiers are comparable (detailed proposal); tier 2 (direction only) and tier 1 (vague horizon, scored over a declared window, suggested 4 quarters, stated in the ADR); tier 0 is never scored, only counted | `src/resolve/tiers.py` + tests | none | done 2026-11-10: `src/resolve/tiers.py` + tests, rule `direction_v1`, ADR-0027 accepted 2026-11-12, also as training data (window 4 quarters, flat band 2 points, second-order claims excluded); development directional fulfilment tier 3 90.4 % (n 6,213), tier 2 75.3 % (497), tier 1 74.4 % (180), `docs/experiments/ms3-tier-ladder.md` (`docs/worklog/ewu18/1110.md`); in the label store from schema `label_store_v4` (`labels_20261112_r3`, 2026-11-12: `dir_verdict`, withdrawals on it, `dir_split`) |
| M3-01.4 | Metric families per D6 (ADR-0029): revenue (done in v0); **gross margin** now from the current `processed/` (tier 3 on a magnitude rule, tiers 2-3 on the directional predicate once ADR-0027 is accepted; basis `GAAP` or `unclear`); **capex** after M3-01.1 adds its column. Order: a rule spec reviewed before code; offline tests; development only; new `quantity` values so the predictor counts, not models, them (ADR-0028). Non-GAAP and operational claims are logged with `unscorable_reason`, not scored | rule spec, resolver update + tests; verdicts in `label_store_v2` | none (the label run is M3-01.7's next run) | done 2026-11-12 (ewu18): gross-margin rule ADR-0033 accepted; `src/resolve/rule_gm.py` + `tests/resolve/test_rule_gm.py` (`run.resolve_all(..., rule_version="resolve_v1")`; `docs/worklog/ewu18/1112.md`); schema `label_store_v2` (ADR-0034: gross margin, `verdict_source`, lineage columns) built and tested; first v2 run `labels_20261112_r1` published 2026-11-12 (gross margin 805 scored rows outside held-out, revenue 7,354 as v1; `docs/evidence/ms3/labels_20261112_r1/`). Done for gross margin; capex moved to M4-14.2 and M4-14.3 (2026-11-12, the M3-01 owner's decision) |
| M3-01.5 | `withdrawn` detection (ADR-0022): a versioned phrase list finds candidate sentences in the processed run's 8-K / 10-Q / 10-K text, an LLM classifies each (a grounded quote required), and confirmed withdrawals of issued guidance withdraw the company's claims that are open at that date, by metric and period scope (ADR-0035 item 5). An update ("now expects") is a new claim in the lineage, not a withdrawal | `withdrawal_scan.py`, `withdrawal_classify.py`, `withdrawn.py` + tests; schema `label_store_v3` | **[SIDE EFFECT]** LLM calls on ewu18's Claude account; label run under `labels/` (ADR-0017) | done 2026-11-12 (ewu18): `labels_20261112_r2`, 338 candidates, 277 grounded `yes`, 214 rows withdrawn outside held-out (`docs/worklog/ewu18/1112.md`, PR link in the entry) |
| M3-01.6 | Split and purge in one place: `src/resolve/split.py` returns `development` / `heldout` / `live` per claim by issue date (live = issued in 2026 with the horizon not yet passed), applies the purge using `resolved_at`, and refuses to return held-out rows unless called with an explicit `final_evaluation=True` that logs the call. Tests: boundary dates, purge case (2024 claim resolving in late 2025), live claims excluded, attempted access raises | `split.py` + `tests/resolve/test_split.py` | none | done 2026-11-05: `src/resolve/split.py` (`assign_split`, `read_split` with the held-out guard and access log, `split_counts`), `tests/resolve/test_split.py` 23 offline tests (`docs/worklog/ewu18/1105.md`) |
| M3-01.7 | Label store schema (frozen by ADR): claim_id, lineage_id, cik, form, accession, sent_id, char offsets, t0_date, metric_family, tier, horizon_quarters, direction, threshold, comparison, verdict, reason, realized, resolved_at, fact accession and filed date, split, processed run id, annotation export id, resolver code commit. Publish create-only to the prefix chosen in D17, e.g. `gs://claimledger/labels/<run_id>/` | `labels.parquet`, `manifest.json`, README | **[SIDE EFFECT]** bucket write; approval = bucket owner | done 2026-11-12: ADR-0023 accepted; `label_store_v1` built by `src/resolve/label_store.py`, published as `labels_20261106_r1` (M3-01.11), read by M3-04 and served by M3-05 (`/v1/version`); the plan's fields from M3-01.2-.4 and .8/.9 go into `label_store_v2` with resolver v1 (`docs/worklog/ewu18/1112.md`) |
| M3-01.8 | Coverage tables for the ladder screen: claims by metric x year x tier; verdict by reason; share of guidance that cannot be falsified (tier 0 and unscorable) per company | `docs/experiments/ms3-label-coverage.md` | none | done 2026-11-06: `docs/experiments/ms3-label-coverage.md`, tables in `docs/evidence/ms3/labels_20261106_r1/coverage/` from `src/resolve/coverage.py` over `labels_20261106_r1`; tier is the extractor's until M3-01.3; held-out verdicts not counted (`docs/worklog/ewu18/1106.md`) |
| M3-01.9 | Stratified human audit, 100 verdicts, 25 per stratum (tier 3 fulfilled, tier 3 not fulfilled, tier 2, indeterminate), two independent checkers on 20 of them to estimate checker agreement; report agreement by tier with Wilson intervals and a failure taxonomy | `docs/evidence/ms3/resolver_audit.md` | none | cut 2026-11-12: no human audit of verdicts (team decision; `docs/worklog/ewu18/1112.md`) |
| M3-01.10 | Count study for D6: de-duplicate tier-3 sentences into claims (same cik + accession + metric + target period + magnitude); count claims per company-year for revenue and gross margin; hand-classify the GAAP vs non-GAAP basis for the 80 gross-margin sentences of tiers 2-3; count capex candidates with a quick lexicon pass (a read-only script; adding capex to `processed/` is a later contract change with a new run id). Ends with a written D6 recommendation backed by numbers, before 2026-10-27 | `docs/experiments/ms3-resolver-counts.md`; recommendation for D6 | none | done 2026-11-12: counts (`docs/experiments/ms3-resolver-counts.md`, `docs/evidence/ms3/d6_counts/`) and D6 decided (ADR-0029); the blind check of the extractor's gross-margin basis is not done (team decision; `docs/worklog/ewu18/1112.md`) |
| M3-01.11 | **Labels for the 41 companies PR #97 brings back** (ewu18; needs M3-02.9): the label store run (M3-01.7) reads `fin_periods` from the M3-02.7 processed run (339 companies; the 298 equal `proc_20261030_r2`, M3-02.7 checks it) and the records of `ext_doc_v1`, `ext_doc_v1_d25` and `ext_doc_v1_d25b`. Rows with `period_status = sum_check_failed` (8 fiscal years of 8 of the 41) are unusable like any `period_status != "ok"`. Acceptance: every one of the 41 CIKs has rows or a stated reason; the 11 `still_held` CIKs are counted as missing in the coverage table (M3-01.8) and the three ADR-0020 columns. If the label store must be published before M3-02.9 is uploaded, publish it without the 41 and once more with them, each under its own `labels/<run_id>/` | `labels/<run_id>/` including the 41 | **[SIDE EFFECT]** create-only bucket write (ADR-0017 C1, approved in advance); no API spend | done 2026-11-06: `labels_20261106_r1` published to `gs://claimledger/labels/labels_20261106_r1/` (210,835 rows, 339 of 350 companies; all 41 have rows, 14 with a scored row; the 11 `still_held` listed as missing; counts by split and company group in `docs/evidence/ms3/labels_20261106_r1/`), registered in `data_versions.yaml` (`docs/worklog/ewu18/1106.md`) |

## Acceptance

- `uv run --project src/resolve pytest tests/resolve -q` passes offline; quote counts and skips.
- Label store published; `gcloud storage ls gs://claimledger/<prefix>/<run_id>/` listing recorded; reading it back reproduces the row count and a content hash.
- Split tests pass; `grep -rn "final_evaluation" src/` shows only the evaluation entry points (M4-02, M5-05).
- Table of claim counts by split: development, held-out (issued 2025-01-01 to the data cut-off), live.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Repeated guidance for the same period is common enough that lineage matters | group tier-3 revenue claims by (cik, target period) in M3-01.10 |
| 2 | A wide-window rule for tier 1 does not collapse into "everything is fulfilled" | compute the tier-1 verdict rate under 2 window lengths |
| 3 | Withdrawals are rare and lexically detectable | grep the cleaned 8-K text for "withdraw", "suspend", "no longer provide" near "guidance" and count (read-only) |
| 4 | Adding capex requires a lexicon and `in_scope_metric` change in `processed/` | `src/process/lexicons/`, `features.py` |
| 5 | A new run id r3 can be built and compared in an afternoon | the r2 run took about 100 s plus upload (`docs/worklog/juyuan/1002.md#build-and-publish-processed-run-proc_20261002_r2`) |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| What the course-minimum chain needs from this plan | the whole plan; only the split and schema (M3-01.6, .7) over resolver v0 output | the split and the schema first; the rest (tiers, lineage, withdrawn detection, processed r3, audit) is extension | M3-03.5, M3-04.2 and M3-05.2 can start on resolver v0 output; richer labels replace it when ready |
| D17 prefix for derived layers | `labels/`, `models/`, `predictions/` as new top-level prefixes; one `derived/` prefix; keep inside `processed/` | decided 2026-10-27: separate top-level prefixes, as used now (`labels/`; later `models/`), each create-only and code-generated (ADR-0017 C2) | layout recorded in `docs/architecture.md`; create-only writes by the pipeline under `labels/<version>/` are approved in advance (ADR-0017 C1) |
| One bundled processed r3 vs several | bundle; piecemeal | the M3-02.7 run (PR #97, the 41 companies) first, because D7 is still open and the code freeze is 2026-11-09; the decisions of M3-01.1 bundle into the run after it (moved to M4-14.1 on 2026-11-12) | two data versions after `proc_20261030_r2` instead of one; the process owner (juyuanjuyuan) decides |
| When the label store includes the 41 (M3-01.11) | one label run after M3-02.9; one now and one after | decided 2026-11-06: one run after M3-02.9 (`labels_20261106_r1`; M3-02.9 was uploaded 2026-11-05) | M3-04 trains on the label run id it reads; a second label run means retraining on it |
| Tier-1 window | 2, 4 or 8 quarters | 4, ADR-0027 (accepted 2026-11-12; M3-01.3; tier 1 scored 180 development rows at 74.4 %) | changes tier-1 rates; the ladder screen shows the window |
| Count lineage revisions as separate claims in track records | yes; latest only | yes, all, shown with their `t0` | track record counts depend on it; state in the UI |
| Dedup press-release vs 10-Q repetition | keep first by `t0`; keep all | built 2026-11-10 (M3-01.2): in-filing repeats get `duplicate_of`; restatements in later filings stay as lineage events | avoids double counting |

## Risks and fallbacks

- Few claims in development per family: pool across companies (declared), report sample sizes always.
- Any claim with a `resolved_at` after the data cut-off must be `open`/live, never forced into a verdict.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-27 | juyuanjuyuan (team decision; agent session) | modify | D17 row: decided, separate top-level prefixes (ADR-0017 C2, accepted 2026-10-27). Tasks unchanged. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | follow | Owner assigned by the team: ewu18. Tasks, dates and dependencies unchanged; status stays `proposed` until the plan is audited. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | modify | D25 decided (ADR-0020): current state notes the 350-company label store, the reporting columns and the financials' revenue concepts. Tasks and dates unchanged. |
| 2026-11-04 | juyuanjuyuan (agent session, PR #100) | modify | Current state: the 52 held companies and PR #97. Added M3-01.11 (labels for the 41 companies PR #97 brings back, after M3-02.9). M3-01.1 now follows the M3-02.7 processed run instead of replacing r2; the bundling decision row says so, and a row on when the label store includes the 41. Header fields other than `updated` unchanged. Needs the owner's (ewu18) audit. |
| 2026-11-05 | ewu18 (owner; agent session) | follow | Owner starts the plan: status `in-progress`; M3-01.6 `done`. Live = t0 on or after 2025-01-01 with the outcome not public yet (the plan's "issued in 2026" read as "open at the data cut-off", which also covers 2025 claims still open); open development-period claims are purged. Other tasks and dates unchanged. |
| 2026-11-05 | ewu18 (owner; agent session) | modify | M3-01.7 and M3-01.11 `in-progress`. M3-01.7 is built in two steps: `label_store_v1` now (resolver v0 columns plus provenance, split and ADR-0020 weights, ADR-0023 proposed), the fields from M3-01.2-.4 and .8/.9 added with resolver v1 under a new schema version. Published counts show held-out totals only. |
| 2026-11-06 | ewu18 (owner; agent session) | follow | M3-01.11 `done`: one label run after M3-02.9, `labels_20261106_r1`, as the decision row recommended. M3-01.7 stays `in-progress` until ADR-0023 is accepted. |
| 2026-11-10 | ewu18 (owner; agent session) | modify | M3-01.10: the 80-sentence hand classification becomes a blind check of the extractor's `metric.basis` on 80 gross-margin claims (tiers 2-3, before 2025), since the field now exists and tiers 2-3 hold 2,143 gross-margin rows; capex comes from the extractor's metric family, not a lexicon pass; claims are de-duplicated across filings as well as within one. |
| 2026-11-10 | ewu18 (owner; agent session) | modify | M3-01.2: lineages only for revenue, gross margin and capex, since `other` and `none` hold many metrics under one family with `metric.concept` null; events add `narrowed`, `widened`, `not_comparable` and `alternative_in_filing` to initial / raised / lowered / reiterated; the lineage columns join the label store with resolver v1 (`label_store_v2`), not before. |
| 2026-11-10 | ewu18 (owner; agent session) | modify | M3-01.3: revenue only for now (the scored family); tier-3 level guidance gets a direction implied from the same period a year earlier as public at t0; second-order claims (growth rate decelerates) are excluded, found in the sample before coding; the extractor's `unscorable_reason` that names what a tier lacks is kept. Parameters in ADR-0027 (proposed). |
| 2026-11-12 | ewu18 (owner; agent session) | modify | ADR-0023 accepted and M3-01.7 `done` (with .6, the course-minimum part of M3-01 is complete). The other open tasks (.1, .4, .5, .9 and the basis check of .10) stay open in MS3, not deferred (owner's decision). Current state replaced; the tier-1 window and dedup decisions point to what was built. |
| 2026-11-12 | ewu18 (owner; agent session) | modify | D6 decided by the team (ADR-0029). M3-01.4 now names gross margin (now) and capex (after M3-01.1), with the order of work and the quality gates; M3-01.1 carries the capex column and no longer has a "no change" exit. Current state updated. Status, owner, dates and dependencies unchanged. |
| 2026-11-12 | ewu18 (owner; agent session) | modify | D7 decided by the `src/process` owner (ADR-0030, the R2 guard). M3-01.1 names it; Current state updated. Status, owner, dates and dependencies unchanged. |
| 2026-11-12 | ewu18 (agent session) | follow | D26 decided by the team (ADR-0032): claims beyond GAAP/XBRL revenue are verified with sources beyond XBRL, each verdict with `verdict_source`. No task, owner, date or dependency changed here; the work is planned in its own tasks. |
| 2026-11-12 | ewu18 (owner; agent session) | modify | No human checks (team decision): M3-01.9 `cut`, M3-01.10 `done` without the basis check, M3-01.4 and M3-01.5 no longer wait for a blind check; the audit acceptance line and risk removed; title drops "and a larger audit" (index and roadmap rows synced). Status, owner, dates and dependencies unchanged. |
| 2026-11-12 | ewu18 (owner; agent session) | modify | M3-01.5 done (ADR-0022 accepted): the task text now names the method that was built (phrase list, LLM classifier with grounded quotes, scope rule of ADR-0035 item 5) instead of a lexicon alone; ADR-0027 accepted (PR #150), Current state updated. Status, owner, dates and dependencies unchanged. |
| 2026-11-12 | ewu18 (owner; agent session) | modify | M3-01.3: the directional columns joined the label store as `label_store_v4` (not with resolver v1 as the row said), with `dir_split` and withdrawals on `dir_verdict` (ADR-0027 amendment). Current state updated. Status, owner, dates and dependencies unchanged. |
| 2026-11-12 | ewu18 (owner; agent session) | modify | Plan closed (`done`): M3-01.1 `cut` (moved to M4-14.1), M3-01.4 `done` for gross margin with capex moved to M4-14.2/.3; Current state, D6/D7 lines and Risks point to M4-14. MS3 index, MS4 index and roadmap rows synced. Owner, dates and dependencies unchanged. |
| | | | |
