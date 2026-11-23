---
title: Outcome predictor for every scored metric family (gross margin, capex, non-GAAP, non-numeric, directional)
plan_id: M4-15
milestone: 4
stage: predict
status: in-progress
owner: longtimenos
reviewers: []
internal_due: 2026-11-27
depends_on: [M4-11, M4-12, M4-13, M4-14]
course_reqs: []
proposal_refs: ["detailed proposal: predict open claims with calibrated uncertainty", "ADR-0032 (D26): every verifiable claim may be used"]
created: 2026-11-20
updated: 2026-11-21
---

# M4-15 Outcome predictor for every scored metric family

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
P(fulfilled) at t0 for the claims of every scored family, not only revenue. Each family is evaluated on development against its own base
rate, and per-family models are compared with one pooled model (ADR-0043, accepted 2026-11-23). This work is outside the 2026-11-23 freeze, which
covers revenue only.

## Requirement trace
- **ADR-0043 (accepted 2026-11-23):** target, data, features, models, the pooled-or-per-family rule, evaluation and display.
- **AGENTS.md section 5:** point in time, the split and purge rules, the base rate per metric family as the required baseline, every
  variant reported, and the held-out set not read.

## Current state (as of 2026-11-21)
The v5 label run `labels_20261120_r7` (M4-14.5, PR #195) holds the verdicts of every family, capex included. Its capex verdicts are
two-sided (ADR-0045, rule `resolve_v5`). It supersedes `labels_20261120_r6`, which differs only in the capex verdicts. Decided
development claims, one row per claim (run `m415_families_20261121_r3`):
- revenue with a magnitude: 4,022;
- revenue directional (tiers 1-2; a tier-3 claim counts in revenue): 507;
- gross margin: 463;
- capex: 1,821;
- non-GAAP (M4-12): 6,732;
- non-numeric (M4-13): 15,597.

Every M4-12 and M4-13 verdict matches a label-store row by `proposition_id`.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-15.1 | ADR-0043: scope, target, features, models, the pooled-or-per-family rule, evaluation, display | ADR (accepted 2026-11-23) | none | done: accepted 2026-11-23 by longtimenos after asking the team. [Entry](../../worklog/longtimenos/1123.md) "ADR-0043 accepted"; PR pending |
| M4-15.2 | Multi-family development table: label-store rows with their verdicts (label store for revenue, directional and gross margin; M4-12 and M4-13 evidence until the v5 label run), one row per claim, the purge rule, counts per family | code + tests | none | done: `src/predict/families.py` (`build_table`), 27,294 claims. [Entry](../../worklog/longtimenos/1120.md) "M4-15.2-15.5"; PR not opened yet |
| M4-15.3 | Features known at t0 (claim fields, company, track record over earlier resolved claims), with point-in-time tests | code + tests | none | in-progress: done are the claim fields, SIC2, the fiscal horizon and the track record, with point-in-time tests. Not yet: company size and the measure's XBRL history. [Entry](../../worklog/longtimenos/1120.md) "M4-15.2-15.5" |
| M4-15.4 | Per-family and pooled models on the rolling folds 2019-2024. The comparison rule is written in the work log before any result | runs, aggregates in `docs/evidence/m4/multi_family/` | **[SIDE EFFECT]** GCP VM for large runs (licensed data only by `scp`) | in-progress: LightGBM, raw and Platt, per family and pooled; run `m415_families_20261120_r1` on local CPU (no VM). Not yet: TabPFN. [Entry](../../worklog/longtimenos/1120.md) "M4-15.2-15.5" |
| M4-15.5 | Results: per family against its base rate (Brier, Murphy decomposition, ECE, intervals), pooled against per family, every variant | `docs/experiments/m4-15-multi-family.md` | none | in-progress: the first version's results are written (the rule picks the pooled model). They are updated when M4-15.3 and M4-15.4 are complete. [Entry](../../worklog/longtimenos/1120.md) "M4-15.2-15.5" |
| M4-15.6 | Capex, once the M4-14.3 label run is published | runs + results | none | done: capex is the sixth family (1,821 claims, 1,090 evaluated), first in run `m415_families_20261120_r2`; its labels became two-sided in M4-15.9. [Entry](../../worklog/longtimenos/1120.md) "M4-15.7"; PR pending |
| M4-15.7 | Rerun on the label run of M4-12.6 and M4-13.6 (schema v5) | runs + results | none | done: run `m415_families_20261120_r2` on `labels_20261120_r6`, 29,142 claims; superseded by M4-15.9, because r6's capex verdicts are one-sided. Results in `docs/experiments/m4-15-multi-family.md`. [Entry](../../worklog/longtimenos/1120.md) "M4-15.7"; PR pending |
| M4-15.8 | Bundles for serving; the fields for M4-05 | bundles + README | none | todo |
| M4-15.9 | Rerun on the label run with two-sided capex verdicts (`labels_20261120_r7`, ADR-0045 revised; M4-14.5) | runs + results | none | done: run `m415_families_20261121_r3`. Only capex's labels change (481 of its 1,821 claims). ADR-0043's rule now keeps the per-family models: pooled is lower overall, but capex is worse under it with an interval above 0. Results in `docs/experiments/m4-15-multi-family.md`. [Entry](../../worklog/longtimenos/1121.md) "M4-15.9"; PR pending |

## Acceptance
- Offline tests for the table, the features (no feature dated after t0) and the models; skipped count stated.
- For each family: Brier against its base rate with a company-clustered interval, and its n.
- Pooled against per family, decided by the rule of ADR-0043. Every variant is reported.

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
- **Capex labels:** they follow ADR-0045, which is proposed. Its predicate became two-sided on 2026-11-20, and M4-15.9 reran on it.
  The pooled-or-per-family decision now turns on capex. If the team changes the predicate or its 5 % band again, capex and the
  decision are rerun.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-20 | longtimenos (owner; agent session) | follow | Plan created (`docs/worklog/longtimenos/1120.md`): longtimenos asked for prediction models for non-GAAP, non-numeric, capex and gross margin outside the freeze. ADR-0043 is proposed. |
| 2026-11-20 | longtimenos (owner; agent session) | follow | M4-15.2 is done; M4-15.3-15.5 are in progress (`docs/worklog/longtimenos/1120.md`, entry "M4-15.2-15.5"). First version: run `m415_families_20261120_r1`, results in `docs/experiments/m4-15-multi-family.md`. The selection rule was written before the run. It picks the pooled model: on the Platt pair, pooled minus per-family is -0.0054 [-0.0078, -0.0028]. Not in this version: TabPFN, company size and the measure's XBRL history. |
| 2026-11-20 | longtimenos (owner; agent session) | follow | M4-15.6 and M4-15.7 are done (`docs/worklog/longtimenos/1120.md`, entry "M4-15.7"; PR pending). Run `m415_families_20261120_r2` reads every family from the v5 label run `labels_20261120_r6`, with capex as a sixth family. The rule again picks the pooled model: on the Platt pair, pooled minus per-family is -0.0056 [-0.0081, -0.0032]. Assumption 2 holds except for withdrawals: 168 claims are `withdrawn` in the label run. The serving bundles and the M4-05 fields move from M4-15.7 to a new task, M4-15.8, so that M4-15.7 is the rerun only. Current state and Risks now describe the v5 label run. |
| 2026-11-21 | longtimenos (owner; agent session) | follow | M4-15.9 added and done (`docs/worklog/longtimenos/1121.md`, entry "M4-15.9"; PR pending): run `m415_families_20261121_r3` on `labels_20261120_r7` (two-sided capex verdicts, ADR-0045 revised, PR #195). Only capex's labels change. The rule now keeps the per-family models: on the Platt pair, pooled minus per-family is -0.0046 [-0.0074, -0.0017] overall, but +0.0244 [+0.0128, +0.0357] in capex. The M4-15.6 and M4-15.7 rows, Current state and Risks now describe r7. |
| 2026-11-23 | longtimenos (owner; agent session) | follow | ADR-0043 accepted by longtimenos after asking the team; M4-15.1 done; the summary and requirement trace say so. Plan status (`in-progress`), dates and dependencies unchanged. |
