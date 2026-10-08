---
title: Outcome predictor v0 - quantile model with split conformal intervals, evaluated on development folds only
plan_id: M3-04
milestone: 3
stage: predict
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-05
depends_on: [M3-01]
course_reqs: [C3.7]
proposal_refs: ["team proposal MS3: first prediction model with uncertainty intervals", "detailed proposal MS3: predictor v0 with conformal; trainable component 3 variant (a)", "detailed proposal: Uncertainty - conformal intervals, Mondrian by family, shift-aware"]
created: 2026-10-08
updated: 2026-10-08
---

# M3-04 Predictor v0 with conformal intervals

> Part of Milestone 3 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
For an open or past claim, using only information available at its `t0`, the predictor returns the realized-change distribution as a conformal interval, the claim's asserted threshold, the implied probability that the claim holds, or an explicit "insufficient support". It is trained and scored on **development** data only (issued before 2025-01-01, purged), and beats or honestly fails to beat the base-rate and naive baselines.

## Requirement trace
- C3.7: the API must expose "the model's predictions"; this is the model it serves (C3.2: trained on Vertex in M3-03.5).
- AGENTS.md section 5 modelling rules: splits by issue date; purge; point-in-time features; baselines (base rate per metric family; structured-feature model for the text-aware one in MS4); held-out not used for selection; log every variant; calibration and coverage reported by family and year.
- `skills/3-model-experiment.md` 3.1-3.6.

## Current state (as of 2026-10-08)
- No predictor code. Point-in-time inputs exist: `filing_context` (rolling mean over 4 and std over 8 quarters of revenue growth, built only through `as_of`) and `fin_periods`.
- Labels come from M3-01 (not yet). Expected size: tier-3 revenue sentences before 2025: 879 (fewer claims after de-duplication; fewer resolved). So the training set is hundreds of rows, not thousands. Intervals will be wide; that is a finding to report, not hide.
- The text-aware variant (b) (LoRA backbone + quantile head) is MS4; macro features would be a new data source (ask first) and are out of MS3.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-04.1 | Spec before code (ADR-sized note): the target (realized value minus threshold, or realized growth, per metric family, stated), the feature list with the timestamp of each (all `<= t0`), the interval levels, the implied-probability definition, the "insufficient support" rule, the metrics and the baselines. Hypothesis and deciding metric written first | `src/predict/README.md` + ADR | none | todo |
| M3-04.2 | Dataset builder from the label store through `split.py` (M3-01.6): development only; time-ordered folds (expanding window by year); calibration block = the latest development block; purge by `resolved_at`; track-record features count only claims resolved before `t0`. Leakage tests: no feature timestamp after `t0`; no `*_latest`; calibration block strictly after the training block; no held-out row loaded | `src/predict/data.py` + `tests/predict/` | none | todo |
| M3-04.3 | Baselines: base rate per metric family; "guidance taken at face value" (realized = guided midpoint); company's own historical surprise (mean of prior resolved claims' realized minus guided, with a minimum count). Variant (a): quantile gradient boosting at the lower, median and upper levels; seeds fixed; hyperparameters chosen by time-ordered CV on the development block | `src/predict/models.py`; runs in W&B | none | todo |
| M3-04.4 | Split conformalized quantile regression on the calibration block; the guarantee is stated with its exchangeability assumption; sweep alpha to read the implied probability that the predicate holds (conformal predictive distribution) | `src/predict/conformal.py` + tests (coverage on synthetic exchangeable data) | none | todo |
| M3-04.5 | Mondrian grouping by metric family (coverage within each family), and a time-weighted or adaptive variant for shift; report coverage by year and show degradation in shift periods (2020, 2022). If a family has too few calibration rows, return "insufficient support" instead of an interval | extension + tests | none | todo |
| M3-04.6 | Evaluation on the **development** test block (the last block that was not used for training or calibration): Brier score with Murphy decomposition, reliability diagram, ECE, empirical coverage and width, overall / by family / by year, with sample sizes and intervals; against each baseline; every variant tried is listed | `docs/experiments/ms3-predictor.md` | none | todo |
| M3-04.7 | Export the model artifact and a model card (data versions, features, training period, calibration block, limitations, "not investment advice") to the models prefix; version string used by the API; register in W&B | artifact + `model_card.md` | **[SIDE EFFECT]** write to the models prefix (D17) | todo |

## Acceptance
- `uv run --project src/predict pytest tests/predict -q` passes; quote counts and skips. Leakage tests pass.
- Evaluation table with n, intervals and the baselines on the same split; reliability diagram; coverage by family and year. A model that only matches the base rate is reported as such.
- Held-out untouched: a test asserts the loader never returns a row issued from 2025-01-01 unless `final_evaluation=True`, and the pipeline run log shows it was not set.
- API call (M3-05) with a past claim returns interval, threshold, probability, model version and data versions.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | Enough resolved development claims exist for revenue (target: at least a few hundred) | label-store counts (M3-01.8) |
| 2 | `filing_context` has the features needed and is built through `as_of` | `src/process/README.md` XBRL section; spot check 10 rows against `fin_periods` |
| 3 | Time-ordered CV is feasible with this few rows (folds by year with at least about 30 claims per fold) | count claims per year in the label store |
| 4 | Exchangeability within a Mondrian group is plausible after adding year-aware weighting | coverage-by-year table; if it fails, say so |
| 5 | A conformal predictive distribution from a grid of alphas gives a usable probability | check monotonicity and reliability on the development test block |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Target definition | realized minus threshold; realized growth; binary fulfilled | realized minus threshold for tier 3; direction-only claims use the sign of realized growth | the proposal says predict the realized change, not a binary label |
| Calibration block | last 1 year of development; last 2 | last 2 years if rows allow, else 1 | fewer training rows vs better calibration |
| Minimum rows per Mondrian group | 30; 50 | 30, else "insufficient support" | the share of "insufficient support" is itself reported |
| Macro features | none; add a public macro series | none in MS3 | a new data source is an ask-first item |
| Model family | quantile GBM; linear quantile; both | both (a linear baseline is cheap and honest at n in the hundreds) | more rows in the report |

## Risks and fallbacks
- Too few labelled claims: pool across companies within a family (declared); fall back to base-rate intervals with explicit "low support" labels; report interval widths honestly.
- Overfitting the development block through repeated looks: freeze the protocol in M3-04.1; list every variant; use nested time-ordered CV for the hyperparameters.
- Probability shown without calibration evidence is an anti-pattern (`skills/3` 3.7): the API response links the model card and the family's coverage.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
