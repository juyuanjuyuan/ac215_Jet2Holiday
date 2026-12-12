---
title: Selection-bias correction - resolvability ladder, inverse probability weighting and assumption-free bounds
plan_id: M4-03
milestone: 4
stage: selection
status: in-progress
owner: emilyyyliuu
reviewers: []
internal_due: 2026-11-27
depends_on: [M3-01, M3-02, M4-12, M4-13]
course_reqs: []
proposal_refs: ["detailed proposal: The resolvable subset is not a random sample (Paths 1-3)", "team proposal MS4: correct for selection bias, inverse probability weighting plus the range that holds"]
created: 2026-10-08
updated: 2026-12-02
---

# M4-03 Selection correction

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

For each metric family, a table puts three numbers side by side: the naive fulfillment rate among resolvable claims, a selection-corrected estimate (IPW, with its assumption), and assumption-free bounds, plus the tier gradient and the share of guidance that can never be falsified. The results feed the ladder screen and the track-record wording.

## Requirement trace

- Project (no course item): team extension. AGENTS.md section 5: "Selection bias is a first-class result: report the naive fulfillment rate next to IPW estimates and assumption-free bounds."
- Detailed proposal paths: (1) resolvability ladder on a common directional predicate; (2) IPW with missing-at-random given X, stated as untestable; (3) Manski bounds, a monotonicity tightening, and a sensitivity analysis (the smallest odds ratio at which a conclusion is overturned).

## Current state (as of 2026-10-08)

- Nothing implemented. Inputs will exist after M3-01 (label store with tier, verdict, reasons) and M3-02 (inference-only LLM extractions for tier 1-2 claims that cannot be resolved precisely).
- The estimand: claims that have a truth condition (a direction on a mappable metric, tier >= 1) but cannot be checked precisely; boilerplate (tier 0) has no truth condition, so its share is reported instead of an imputed outcome.
- Covariates available at `t0`: metric family, hedge proxy and cues, section / form, year, company, `pre_tier` features (`processed/`), industry if available (M3-05 assumption 3).
- Candidate counts (sentences): tiers 1 / 2 / 3 among candidates: 13,602 / 2,072 / 2,210 over all metrics, so the unscored tail is large relative to the resolved part.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-03.1 | Define the population and the indicators in a short spec: N = claims with tier >= 1 in scope, R = resolved with a scored verdict, Y = fulfilled; which verdicts count as missing (`indeterminate`, unscorable); how `withdrawn` is treated | `src/selection/README.md` + ADR | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #249): `src/selection/README.md` and ADR-0050 (proposed): revenue, tier >= 1, directional verdict from any source; R = 0 split into "cannot be verified by this method" and "checkable, not observed" |
| M4-03.2 | Path 1, the ladder: fulfillment rate by tier on the **same directional predicate** with intervals; a trend test and a monotonic fit (isotonic) across tiers; the implied extrapolation toward the unscored tail with its assumption written next to it; coverage (share of claims with a verdict) before and after | table + figure | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #249): `src/selection/ladder.py`; tiers 1 / 2 / 3: 73.1% / 74.6% / 88.8%, z = 10.9; extrapolation 87.0% |
| M4-03.3 | Path 2, IPW: model the resolvability probability from X with cross-fitting (logistic regression and a gradient-boosted model); show the propensity distribution and overlap; trim / clip sensitivity; IPW estimate with a company-level bootstrap interval; the missing-at-random assumption stated in the table header | `src/selection/ipw.py` + tests | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #249): `src/selection/ipw.py`, checkable claims only; logistic 87.1% (85.1-88.9%), boosting 87.0% (85.0-88.9%); overlap in `diagnostics.json` |
| M4-03.4 | Path 3, bounds: worst-case Manski interval for the family rate; the tightened interval under the monotonicity assumption (non-resolvable claims are fulfilled no more often than resolvable ones); sensitivity: the smallest odds ratio between resolvable and non-resolvable claims, given X, at which a company's gap to its peers disappears | `src/selection/bounds.py` + tests | none | doing ([entry](../../worklog/emilyyyliuu/1129.md), PR #249): `src/selection/bounds.py`: worst case 54.5-92.0%, monotone 54.5-87.2%, Gamma table; not yet the company-gap sensitivity |
| M4-03.5 | Unit tests on synthetic data with a known selection mechanism: IPW recovers the truth under MAR, fails visibly when MAR is violated; bounds contain the truth; the ladder trend test has the right sign | `tests/selection/` | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #249): `tests/selection/` 21 passed, 0 skipped, coverage 97% |
| M4-03.6 | Apply to development claims first. Replicate on the claims issued from 2025 only after M4-02 has been executed (this is a descriptive estimate, not model selection, but the order keeps the held-out clean) | tables by family and year | none | done: development in PR #249 (`docs/worklog/emilyyyliuu/1129.md`); the held-out replication ran as M5-05.4 (longtimenos, protocol `ms5_selection_v1`, `docs/evidence/ms5/selection/heldout/run.json`): 2,071 claims, 53.5% scored, naive 0.892, IPW 0.892, worst-case bounds [0.478, 0.942] (`docs/report/numbers.md` S9-S14) |
| M4-03.7 | Product text: the wording for the ladder screen and for track records: "checked claims overstate how often claims in general come true"; the share of a company's guidance that cannot be falsified; not investment advice | `docs/design/wording.md` (feeds M4-06) | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #249): `docs/design/wording.md` section "Selection" (feeds M4-06.5 and M4-06.9) |

## Acceptance

- One table per metric family with naive, ladder-extrapolated, IPW and bounds, each with sample size and interval, and the assumption listed beside the method that needs it.
- Synthetic-data tests pass offline; quote counts and skips.
- Statement of what the correction cannot do: IPW cannot fix selection on unobservables; the bounds are wide by construction.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The naive rate really is higher for specific claims than for vaguer ones | the ladder table; if not, report it (the detailed proposal expects the opposite risk) |
| 2 | Overlap holds: every X has some chance of being resolvable | propensity histogram; fraction of weights above a threshold |
| 3 | Enough tier 1-2 claims were extracted to represent the tail | counts from M3-02.4 |
| 4 | The tail's outcome is observable for tier 2 (direction only) on the directional predicate | M3-01.3 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Estimand | tier >= 1 claims; tier >= 2 | tier >= 1 | changes the denominator of every share |
| Propensity learner | logistic; gradient boosting; both | both, reported | the difference is a diagnostic of model dependence |
| Interval unit | company bootstrap; claim bootstrap | company | claims within a firm are not independent |
| Cut order | drop IPW first if short of time | yes (keep ladder and bounds) | two of three paths are cheap and assumption-light |

## Risks and fallbacks

- Few claims per family make all three methods noisy: report anyway with the sample sizes; pool families only with a declared rule.
- Reading IPW as truth: the table header and the UI text say "under missing-at-random given X".
- If extraction of tier 1-2 claims is late, run the correction on `pre_tier` rule outputs as a stand-in and mark the table "rule-based tiers".

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to emilyyyliuu by the team's MS4 split of 2026-11-12 (was TBD). |
| 2026-11-12 | ewu18 (agent session) | follow | D26 decided by the team (ADR-0032): claims beyond GAAP/XBRL revenue are verified with sources beyond XBRL, each verdict with `verdict_source`. No task, owner, date or dependency changed here; the work is planned in its own tasks. |
| 2026-11-12 | paranxia919 (agent session) | follow | Depends on M4-12 and M4-13: coverage is reported per verdict source (ADR-0032). |
| 2026-11-29 | emilyyyliuu (owner; agent session) | modify | `in-progress`: .1, .2, .3, .5, .7 done; .4 (company-gap sensitivity) and .6 (held-out, after M4-02) doing (PR #249). Decisions: estimand tier >= 1 (default kept); both learners reported; company bootstrap; IPW restricted to claims the method can check (ADR-0050, proposed), because the unverifiable claims have propensity zero. Result: the selection is real (tier gradient) but reweighting moves the rate little; the unknown is the 36.7% that cannot be verified. |
| 2026-12-02 | juyuanjuyuan (agent session, PR #249) | follow | The selection ADR is renumbered ADR-0049 -> ADR-0050: ADR-0049 is D19's (M4-10), merged first. Every reference outside the work log updated (this plan, STATUS, roadmap Change log, `docs/experiments/ms4-selection.md`, the MS4 slides and Q&A, the reason text in `src/api/tables.py`). No content changed. |
| 2026-12-10 | longtimenos (M5-05 owner; agent session) | follow | M4-03.6 done: the held-out replication ran under M5-05.4 (protocol `ms5_selection_v1`). Plan status unchanged (M4-03.4 is still open; owner emilyyyliuu). |
| 2026-12-11 | emilyyyliuu (owner; agent session) | follow | M4-03.6 `done`: its held-out half was run by M5-05.4 (rows S9-S14 of `docs/report/numbers.md`). Plan stays `in-progress` for .4. |
