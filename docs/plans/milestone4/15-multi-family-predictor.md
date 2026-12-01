---
title: Outcome predictor for every scored metric family (gross margin, capex, non-GAAP, non-numeric, directional)
plan_id: M4-15
milestone: 4
stage: predict
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-11-27
depends_on: [M4-11, M4-12, M4-13, M4-14]
course_reqs: []
proposal_refs: ["detailed proposal: predict open claims with calibrated uncertainty", "ADR-0032 (D26): every verifiable claim may be used"]
created: 2026-11-20
updated: 2026-11-30
---

# M4-15 Outcome predictor for every scored metric family

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
P(fulfilled) at t0 for the claims of every scored family, not only revenue. Each family is evaluated on development against its own base
rate. Per-family models are compared with one pooled model (ADR-0043, accepted 2026-11-23) and, since M4-15.10, with unified models
for all families; the served variant has the lowest claim-weighted Brier (ADR-0043 amendment of 2026-11-24). This work is outside the
2026-11-23 freeze, which covers revenue only.

## Requirement trace
- **ADR-0043 (accepted 2026-11-23; amended 2026-11-24):** target, data, features, models, evaluation and display; the amendment adds
  the unified models and replaces the pooled-or-per-family rule with the lowest claim-weighted Brier over all families.
- **AGENTS.md section 5:** point in time, the split and purge rules, the base rate per metric family as the required baseline, every
  variant reported, and the held-out set not read.

## Current state (as of 2026-11-24)
Every task is done. The final label run `labels_20261123_r2` holds all 350 companies, the 11 returned ones included (PRs #202-#205;
rule `resolve_v5`, processed run `proc_20261122_r1`). Decided development claims, one row per claim (run `m415_families_20261123_r4`):
- revenue with a magnitude: 4,128;
- revenue directional (tiers 1-2; a tier-3 claim counts in revenue): 523;
- gross margin: 465;
- capex: 1,841;
- non-GAAP (M4-12): 7,159;
- non-numeric (M4-13): 16,208.

r4 added company size, the measure's XBRL history and TabPFN v2 for fits of at most 10,000 rows; ADR-0043's rule kept its per-family
models, which served from 2026-11-24 (bundle `m415_bundle_20261123_r1`, revision `claimledger-api-00009-84g`). M4-15.10 (run
`m415_unified_20261124_r1`) compared them with unified models for all families under the amended rule (lowest claim-weighted Brier).
The unified TabPFN 3.5 with one Platt map is kept: Brier 0.1722 against 0.1797 for the per-family Platt models (-0.0075 [-0.0103,
-0.0047]); capex is worse under it. Shown under item 7: revenue, gross margin, directional and non-numeric. Its bundle
`m415_bundle_20261124_r1` and the serving tables `models/serving_20261124_r2/` are published create-only and served by revision
`claimledger-api-00010-54l` since 2026-11-25 (longtimenos' yes).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-15.1 | ADR-0043: scope, target, features, models, the pooled-or-per-family rule, evaluation, display | ADR (accepted 2026-11-23) | none | done: accepted 2026-11-23 by longtimenos after asking the team. [Entry](../../worklog/longtimenos/1123.md) "ADR-0043 accepted"; PR #208 |
| M4-15.2 | Multi-family development table: label-store rows with their verdicts (label store for revenue, directional and gross margin; M4-12 and M4-13 evidence until the v5 label run), one row per claim, the purge rule, counts per family | code + tests | none | done: `src/predict/families.py` (`build_table`), 27,294 claims. [Entry](../../worklog/longtimenos/1120.md) "M4-15.2-15.5"; PR not opened yet |
| M4-15.3 | Features known at t0 (claim fields, company, track record over earlier resolved claims), with point-in-time tests | code + tests | none | done: claim fields, SIC2, the fiscal horizon and the track record ([entry](../../worklog/longtimenos/1120.md) "M4-15.2-15.5"); company size and the measure's XBRL history from first-reported `fin_periods` values known before t0 (`xbrl_block`), with point-in-time tests. [Entry](../../worklog/longtimenos/1123.md) "M4-15 completed"; PR to be opened by the main session |
| M4-15.4 | Per-family and pooled models on the rolling folds 2019-2024. The comparison rule is written in the work log before any result | runs, aggregates in `docs/evidence/m4/multi_family/` | **[SIDE EFFECT]** GCP VM for large runs (licensed data only by `scp`) | done: TabPFN v2 for fits of at most 10,000 rows, else LightGBM (ADR-0043 item 4), raw and Platt, per family and pooled; run `m415_families_20261123_r4` on GCP VM `claimledger-m415r4` (n2-standard-16, deleted after the run), aggregates in `docs/evidence/m4/multi_family/m415_families_20261123_r4/`. [Entry](../../worklog/longtimenos/1123.md) "M4-15 completed"; PR to be opened by the main session |
| M4-15.5 | Results: per family against its base rate (Brier, Murphy decomposition, ECE, intervals), pooled against per family, every variant | `docs/experiments/m4-15-multi-family.md` | none | done: r4's section in `docs/experiments/m4-15-multi-family.md`, every variant (per family TabPFN/LightGBM and LightGBM-only, pooled, raw and Platt). The rule keeps the per-family models; capex and non-numeric are shown (item 7). [Entry](../../worklog/longtimenos/1123.md) "M4-15 completed"; PR to be opened by the main session |
| M4-15.6 | Capex, once the M4-14.3 label run is published | runs + results | none | done: capex is the sixth family (1,821 claims, 1,090 evaluated), first in run `m415_families_20261120_r2`; its labels became two-sided in M4-15.9. [Entry](../../worklog/longtimenos/1120.md) "M4-15.7"; PR pending |
| M4-15.7 | Rerun on the label run of M4-12.6 and M4-13.6 (schema v5) | runs + results | none | done: run `m415_families_20261120_r2` on `labels_20261120_r6`, 29,142 claims; superseded by M4-15.9, because r6's capex verdicts are one-sided. Results in `docs/experiments/m4-15-multi-family.md`. [Entry](../../worklog/longtimenos/1120.md) "M4-15.7"; PR pending |
| M4-15.8 | Bundles for serving; the fields for M4-05 | bundles + README | none | done: bundle `m415_bundle_20261123_r1` (per-family Platt; trained on development claims resolved before 2024, calibrated on 2024) and `predict`, which writes the API's `predictions_families.parquet` (1,138 open mentions of `labels_20261123_r2`); fields in `src/predict/README.md`. Bundle published create-only on 2026-11-24 (`models/m415_bundle_20261123_r1/`, [entry](../../worklog/longtimenos/1124.md) "Serving predictions for live claims (continued)", PR #223). [Entry](../../worklog/longtimenos/1123.md) "M4-15 completed"; PR #216 |
| M4-15.9 | Rerun on the label run with two-sided capex verdicts (`labels_20261120_r7`, ADR-0045 revised; M4-14.5) | runs + results | none | done: run `m415_families_20261121_r3`. Only capex's labels change (481 of its 1,821 claims). ADR-0043's rule now keeps the per-family models: pooled is lower overall, but capex is worse under it with an interval above 0. Results in `docs/experiments/m4-15-multi-family.md`. [Entry](../../worklog/longtimenos/1121.md) "M4-15.9"; PR pending |
| M4-15.10 | One unified model for all families (LightGBM; TabPFN v2 on at most 10,000 rows; TabPFN 2.5 and 3.5 on all rows; four calibrations each) against the per-family and pooled models; the served variant has the lowest claim-weighted Brier over all families (longtimenos' decision of 2026-11-24, after r4; ADR-0043 amendment) | runs, results, bundle, serving tables | **[SIDE EFFECT]** GCP VM (the TabPFN 2.5 / 3.5 weight files by `scp`); the 3.5 file uploaded create-only to the bucket; create-only uploads | done: run `m415_unified_20261124_r1` on GCP VM `claimledger-m415u` (deleted after the run). Kept: unified TabPFN 3.5 with one Platt map, Brier - per-family Platt -0.0075 [-0.0103, -0.0047]; capex worse under it. Bundle `m415_bundle_20261124_r1` and `models/serving_20261124_r2/` published create-only; served by revision `claimledger-api-00010-54l` since 2026-11-25. Results in `docs/experiments/m4-15-multi-family.md`. [Entry](../../worklog/longtimenos/1124.md) "M4-15.10"; PR #226 |
| M4-15.11 | One-time held-out evaluation of the served bundle `m415_bundle_20261124_r1` at t0, every family, under its own frozen protocol (ADR-0043 item 8 as amended on 2026-11-30); its probabilities feed M4-04's variant V5 | `docs/evidence/ms4/heldout_m415/unified/` | one logged held-out read | done 2026-11-30: attempt 1 ok; capex beats its base rate, revenue, gross margin and directional do not (intervals contain 0); non-GAAP and non-numeric have no held-out verdict (`docs/evidence/ms4/heldout_m415/README.md`; [entry](../../worklog/longtimenos/1130.md) "M4-15.11") |

## Acceptance
- Offline tests for the table, the features (no feature dated after t0) and the models; skipped count stated.
- For each family: Brier against its base rate with a company-clustered interval, and its n.
- The served variant chosen by ADR-0043's rule as amended on 2026-11-24 (lowest claim-weighted Brier over all families), with each
  family's paired difference from the per-family Platt model. Every variant is reported.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Claim fields and track record predict fulfilment beyond the base rate in the families other than revenue | M4-15.5 |
| 2 | The evidence tables give the same verdicts as the v5 label run | M4-15.7 compares them claim by claim |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Held-out evaluation of these models | a separate freeze and one-time evaluation; development only in MS4 | development only in MS4; the team decides on a later freeze | the held-out set is not read (AGENTS.md section 5) |
| LLM zero-shot baseline for these families | run (D5 calls); skip | skip unless the team approves the calls | the base rate per family remains the required baseline |

## Risks and fallbacks
- **Evidence tables:** the label store has no measure, sentence or M4-12 bounds. The first issue of an M4-12 or M4-13 claim and some
  claim-side features therefore still come from the evidence tables. A label run that carried these fields would remove the dependency.
- **Capex:** its labels follow ADR-0045 (accepted 2026-11-23), whose predicate became two-sided on 2026-11-20 (M4-15.9). Capex is
  the one family that is worse under the kept unified model than under its per-family model, so it shows its base rate. If the team
  changes the predicate or its 5 % band again, capex, the selection and the bundle are rerun.
- **Calibration:** under the amended rule, raw and calibrated variants compete. For the kept TabPFN 3.5 model, one Platt map and raw
  probabilities differ by -0.0006 [-0.0021, +0.0009] in Brier.
- **TabPFN 3.5 weights:** they are under Prior Labs' evaluation license. On longtimenos' decision the file is in the shared bucket
  (`gs://claimledger/models/tabpfn_weights/tabpfn-v3.5-20260909.safetensors`), so refitting the bundle or scoring a new label run can run on a Linux x86-64 cloud machine; the per-family bundle
  `m415_bundle_20261123_r1` (TabPFN v2, public weights) is the fallback.
- **Live track record:** a live claim's track record counts development outcomes only, because held-out outcomes are not used for
  model work, while a development claim's counts every outcome before its t0.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-20 | longtimenos (owner; agent session) | follow | Plan created (`docs/worklog/longtimenos/1120.md`): longtimenos asked for prediction models for non-GAAP, non-numeric, capex and gross margin outside the freeze. ADR-0043 is proposed. |
| 2026-11-20 | longtimenos (owner; agent session) | follow | M4-15.2 is done; M4-15.3-15.5 are in progress (`docs/worklog/longtimenos/1120.md`, entry "M4-15.2-15.5"). First version: run `m415_families_20261120_r1`, results in `docs/experiments/m4-15-multi-family.md`. The selection rule was written before the run. It picks the pooled model: on the Platt pair, pooled minus per-family is -0.0054 [-0.0078, -0.0028]. Not in this version: TabPFN, company size and the measure's XBRL history. |
| 2026-11-20 | longtimenos (owner; agent session) | follow | M4-15.6 and M4-15.7 are done (`docs/worklog/longtimenos/1120.md`, entry "M4-15.7"; PR pending). Run `m415_families_20261120_r2` reads every family from the v5 label run `labels_20261120_r6`, with capex as a sixth family. The rule again picks the pooled model: on the Platt pair, pooled minus per-family is -0.0056 [-0.0081, -0.0032]. Assumption 2 holds except for withdrawals: 168 claims are `withdrawn` in the label run. The serving bundles and the M4-05 fields move from M4-15.7 to a new task, M4-15.8, so that M4-15.7 is the rerun only. Current state and Risks now describe the v5 label run. |
| 2026-11-21 | longtimenos (owner; agent session) | follow | M4-15.9 added and done (`docs/worklog/longtimenos/1121.md`, entry "M4-15.9"; PR pending): run `m415_families_20261121_r3` on `labels_20261120_r7` (two-sided capex verdicts, ADR-0045 revised, PR #195). Only capex's labels change. The rule now keeps the per-family models: on the Platt pair, pooled minus per-family is -0.0046 [-0.0074, -0.0017] overall, but +0.0244 [+0.0128, +0.0357] in capex. The M4-15.6 and M4-15.7 rows, Current state and Risks now describe r7. |
| 2026-11-23 | longtimenos (owner; agent session) | follow | ADR-0043 accepted by longtimenos after asking the team; M4-15.1 done; the summary and requirement trace say so. Plan status (`in-progress`), dates and dependencies unchanged. |
| 2026-11-23 | longtimenos (owner; agent session) | follow | M4-15.3, M4-15.4, M4-15.5 and M4-15.8 done; plan `done` (`docs/worklog/longtimenos/1123.md`, entry "M4-15 completed"). Run `m415_families_20261123_r4` on the final label run `labels_20261123_r2`, with company size, the measure's XBRL history and TabPFN (GCP VM). The rule keeps the per-family models (Platt pair: pooled minus per-family -0.0034 [-0.0057, -0.0009] overall, but capex +0.0178 [+0.0072, +0.0275]). Shown under item 7: capex and non-numeric. Bundle `m415_bundle_20261123_r1` and the live predictions built locally; the main session publishes them. Current state and Risks describe r4. |
| 2026-11-24 | longtimenos (owner; agent session) | follow | The bundle `m415_bundle_20261123_r1` is published create-only (`docs/worklog/longtimenos/1124.md`, entry "Serving predictions for live claims (continued)"); current state and the M4-15.8 row say so. Plan status, dates and dependencies unchanged. |
| 2026-11-24 | longtimenos (owner; agent session) | follow | M4-15.10 added and done (`docs/worklog/longtimenos/1124.md`, entry "M4-15.10"; PR #226): longtimenos chose, after r4, to serve the variant with the lowest claim-weighted Brier and to test unified models (ADR-0043 amendment). The unified TabPFN 3.5 with one Platt map is kept; its bundle and the serving tables `serving_20261124_r2` are published create-only. Goal, requirement trace, current state, acceptance and risks describe the amended rule. Plan status (`done`), dates and dependencies unchanged. |
| 2026-11-30 | longtimenos (owner; agent session) | modify | M4-15.11 added on the team's decision of 2026-11-30 (ADR-0043 item 8 amended): plan status back to `in-progress`; index and roadmap rows synced. |
| 2026-11-30 | longtimenos (owner; agent session) | follow | M4-15.11 done (attempt 1 of `m415_heldout_v1`); plan `done` again; index and roadmap rows synced. |
