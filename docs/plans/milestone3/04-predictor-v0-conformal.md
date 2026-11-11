---
title: Outcome predictor v0 with numerical targets and conformal intervals
plan_id: M3-04
milestone: 3
stage: predict
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-11-05
depends_on: [M3-01, M2-09]
course_reqs: [C3.1, C3.2, C3.7]
proposal_refs: ["team proposal MS3: first prediction model with uncertainty intervals", "detailed proposal MS3: predictor v0 with conformal; trainable component 3 variant (a)", "detailed proposal: Uncertainty - conformal intervals, Mondrian by family, shift-aware"]
created: 2026-10-08
updated: 2026-11-11
---

# M3-04 Outcome predictor v0 with numerical targets and conformal intervals

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Train the project's only learned task: predict the later realized financial outcome of a structured claim using information available at t0. Return a numerical prediction/distribution, conformal interval, asserted threshold and implied fulfillment probability, or insufficient support. Compare against the ordinary LLM outcome baseline and simple numerical baselines on development data only.

## Requirement trace

- C3.1/C3.2 tracked training through M3-03; C3.7 API predictions through M3-05. Training evidence belongs to the outcome model.
- Issue-date split, purge, t0 features, numerical labels and calibrated uncertainty remain required. LLM outputs are predictions, not gold labels.

## Current state (as of 2026-10-09)

- No predictor code. `filing_context` provides point-in-time financial history; labels will come from M3-01.
- Pre-2025 tier-3 revenue candidate sentences number 879 before deduplication/resolution, so the training set may contain hundreds of rows. D8 is decided by ADR-0028 (2026-11-11): quantile LightGBM on the surprise against the guidance midpoint, with split-conformal intervals per claim kind.
- D25 decided (ADR-0020, 2026-10-29): the 300 added companies are in MS3, so the training set grows from the 50 to 350 companies once their labels arrive (expected before the 2026-11-09 freeze). Each added company has an exact `inclusion_prob` (`data/universe/d25/added.csv`); how training uses it is a team decision of this plan. Evaluation reports three columns (the 50; the 300 weighted by `inclusion_prob`; the 350 unweighted for reference). CRSP for the 300 is fetched by longtimenos (ADR-0003).
- M2-09 supplies the numeric baselines on development and a frozen pretrained-LLM outcome baseline that is scored only on the held-out test in M4-02; it remains distinct from LLM extraction.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-04.1 | Fix D8 architecture and target before experiments: realized growth/level or realized minus a declared claim threshold, with unit per family. Input includes structured predicate/horizon/basis and t0 history; raw text features only if explicitly specified later. Define probability, interval levels, minimum support, numeric deciding metric and baselines | `src/predict/README.md` + target ADR | none | done: ADR-0028 (accepted 2026-11-11 by the team, relayed by longtimenos) records v0's target, inputs, model, 80% interval, minimum support of 30, probability rule, deciding metrics and baselines; `src/predict/README.md` (`docs/worklog/longtimenos/1111.md`) |
| M3-04.2 | Dataset builder from XBRL-derived label store: chronological expanding development folds, train/calibration/development-test separation, purge outcomes reported after the first test issue date, track-record features resolved before each t0. Exclude indeterminate/withdrawn from numeric fitting with explicit counts; never force them to zero | `src/predict/data.py` + leakage tests | none | done (`docs/worklog/longtimenos/1108.md`, PR #113) |
| M3-04.3 | Fit linear/quantile and quantile gradient boosting baselines on actual numerical targets. Compare against the M2-09 numeric baselines on the same development folds: always fulfilled, development base rate, guided midpoint and prior realized surprise. The LLM outcome baseline is not compared on development (team decision of 2026-10-17); it is compared once in M4-02 (ADR-0013). All comparisons declare identical claim/context availability; model choices use development CV only | `src/predict/models.py` + tracked runs | training spend only under D10 if cloud | done: quantile LightGBM on the label store against B1-B3 (`docs/worklog/longtimenos/1108.md`, PR #113) and B4 (M3-04.6, `docs/worklog/longtimenos/1110.md`, PR #120); the linear quantile model on the same folds, both feature variants (`src/predict/variants.py`; pooled MAE 5.797 against 4.377 for `base`), so LightGBM stays (ADR-0028) (`docs/worklog/longtimenos/1111.md`); tracked runs: one Vertex pipeline run of the predictor, `pipe_20261110_195722_011a05a5f686` (W&B `1nznf3x7`) (`docs/worklog/longtimenos/1109.md`, `docs/worklog/longtimenos/1110.md`, PR #116), and the variants' run records in `docs/evidence/ms3/predictor_v0/variants/` |
| M3-04.4 | Split conformalized quantile regression on a later calibration block. State exchangeability assumption; derive fulfillment probabilities only through the declared predictive distribution method | conformal code + meaningful coverage tests | none locally | done (`docs/worklog/longtimenos/1108.md`, PR #113) |
| M3-04.5 | Coverage by family/year; Mondrian or declared shift-aware calibration. Too few rows -> insufficient support, not fabricated precision | calibration evaluation | none | done: coverage by claim kind and year, per-kind (Mondrian) calibration with pooled fallback and `insufficient_support` below 30 (`docs/worklog/longtimenos/1108.md`, PR #113); adaptive conformal inference declared and evaluated (steps 0.005 and 0.02): it does not fix 2020 and widens the later years, so it is not adopted (`docs/experiments/ms3-predictor.md`, "Variants"; `docs/worklog/longtimenos/1111.md`) |
| M3-04.6 | Development evaluation: MAE/RMSE for point outcomes, pinball loss for quantiles, coverage/width; Brier/reliability/ECE where probabilities are available. Report n, intervals and all variants against the M2-09 numeric baselines; report unavailable metrics honestly | `docs/experiments/ms3-predictor.md` | inference API calls only under D5 | done: `docs/experiments/ms3-predictor.md` (`docs/worklog/longtimenos/1108.md`, PR #113; RMSE, reliability, ECE and B4: `docs/worklog/longtimenos/1110.md`, PR #120) |
| M3-04.7 | Export predictor and model card: target transformation/unit, input fields/timestamps, labels and source facts, train/calibration periods, extraction config and data versions, limitations, API version | artifact + model card | **[SIDE EFFECT]** publication under D17 | done: `gs://claimledger/models/m304_v0_base_20261108_r1/` (create-only), model card in `docs/evidence/ms3/predictor_v0/` (`docs/worklog/longtimenos/1108.md`, PR #113) |

## Acceptance

- A training row shows the contemporaneous claim/input separately from its later XBRL numerical label.
- Leakage tests pass and held-out is untouched; every feature timestamp <= t0, no `*_latest` data.
- Numerical scores and uncertainty evidence accompany probability metrics; success is not defined only as classifying fulfilled/not_fulfilled.
- Reproducible tracked training exists and API returns model/data/extraction versions. Baseline comparison follows the model-release rule without silently changing sample sets.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Enough resolved development rows | label-store counts by family/year |
| 2 | Chronological calibration/test blocks have support | counts before fitting; reduce complexity if needed |
| 3 | Actual XBRL target matches claim metric/period/comparison | resolver audit and target/unit checks |
| 4 | Conformal probability method behaves consistently | monotonicity and development reliability checks |

## Decisions for the auditor

**Who decides (team decision, 2026-10-29):** every decision in this plan is made by the whole team, not by the owner alone. That covers
the rows below (D8 included), the target, inputs, interval levels, minimum support, deciding metric and baselines of M3-04.1, the
variants and the model chosen in M3-04.3, and the calibration method of M3-04.4 and M3-04.5. The owner prepares the options with the
evidence; the team decides; the decision is recorded in an ADR or an Audit log row with its date.

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Target | realized growth/level; realized minus threshold | choose and document per family before fitting | no binary-label-only substitution. Decided 2026-11-11 (ADR-0028): the realized surprise against the guidance midpoint |
| D8 outcome architecture | quantile GBM/linear; numerical outcome LLM fine-tune | structured quantile models initially | freeze the specification, common target/evaluation and compute budget before experiments. Decided 2026-11-11 (ADR-0028): quantile LightGBM with split-conformal intervals per claim kind |
| Minimum family calibration rows | 30; 50 | 30 if supported | otherwise insufficient support. Decided 2026-11-11 (ADR-0028): 30 |
| Macro features (D21/D23) | 22 owner-selected original-source indicators; revised-vintage feature policy TBD | source path approved (ADR-0009); feature/transform choices deferred | Release-date alignment; no later releases backfilled to t0. Latest revised raw histories are stored but historical vintages incomplete; the other 5 first-tier indicators deferred. No FRED use |

## Risks and fallbacks

- Small n: simpler model/pooling declared in advance, honest intervals and insufficient-support results.
- Extraction errors propagate into labels. Freeze extraction version and audit resolver inputs; semantic correctness is not guaranteed by JSON validity.
- Pretrained LLM outcome knowledge requires eligible post-release evaluation; never use remembered outcomes to manufacture input features or labels.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, Codex) | modify | Team approved first-tier macro acquisition for future predictors alongside other columns (D21, ADR-0009). Revised macro feature policy is explicitly TBD (D23); prediction concerns target achievement, not announcement shock. Release-date alignment and existing t0 rules remain. Source clearance pending; no model/feature code or held-out access. |
| 2026-10-15 | juyuanjuyuan (owner approval, Codex) | follow | D21 source path approved for the selected 22 original-provider indicators; see ADR-0009 and M5-09.2 completion evidence. D23 revised-value feature policy stays TBD; macro inputs are not automatically joined to model rows. |
| 2026-10-17 | ewu18 (M2-09 owner; team decision) | modify | M3-04.3 and M3-04.6 compare with the M2-09 numeric baselines on development; the LLM outcome baseline is compared only in M4-02 because no development claim is eligible under the release-date rule. |
| 2026-10-17 | ewu18 (M2-09 owner) | modify | M3-04.3 wording: the LLM baseline stays off development by team decision; eligibility follows ADR-0013 (proposed). |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | modify | Owner assigned by the team: longtimenos. Team decision: every decision in this plan is made by the whole team, not by the owner alone (paragraph under "Decisions for the auditor"). Tasks, dates and dependencies unchanged; status stays `proposed` until the plan is audited. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | modify | D25 decided (ADR-0020): current state notes the 350-company training set, `inclusion_prob` and the three reporting columns; the use of the weights in training is a team decision of this plan. Tasks and dates unchanged. |
| 2026-11-08 | emilyyyliuu (team decision; agent session) | follow | D10's Vertex line item decided by the team (ADR-0026): M3-04.3's cloud training runs on CPU within USD 10 for all M3-03 jobs and pipeline runs in MS3; D4 decided (W&B, ADR-0026) for the M3-03.1 run record. Tasks unchanged. |
| 2026-11-08 | longtimenos (M3-04 owner; agent session) | modify | Status in-progress: M3-04.2 and .4 done; .3, .5, .6 and .7 in progress (`docs/worklog/longtimenos/1108.md`, `docs/experiments/ms3-predictor.md`). The v0 has two feature variants: `base+macro` uses Philadelphia Fed real-time data, outside the 22 indicators of ADR-0009, so the variant is a team decision (D23). D8 stays open. |
| 2026-11-08 | longtimenos (M3-04 owner; agent session) | modify | M3-04.7 done: the `base` run is published create-only at `gs://claimledger/models/m304_v0_base_20261108_r1/` (27 objects with a sha256 manifest), for the API of M3-05 (PR #112). |
| 2026-11-09 | longtimenos (M3-04 owner; agent session) | modify | M3-04.3: the M3-04 owner wires `predictor` into M3-03's Vertex job and pipeline (run record, W&B, a Vertex run) in a PR that M3-03 reviews, as M3-03's Handoff in PR #111 proposes (`docs/worklog/longtimenos/1109.md`). Task text and dates unchanged. |
| 2026-11-10 | longtimenos (M3-04 owner; agent session) | modify | M3-04.6 done: RMSE, reliability tables, ECE and B4 (M2-09's prior surprise) for both variants on the same 2,501 claims; the v0 predictions and model files are unchanged (`docs/worklog/longtimenos/1110.md`, PR #120). |
| 2026-11-10 | longtimenos (M3-04 owner; agent session) | modify | M3-04.3: one tracked Vertex pipeline run of the predictor (`pipe_20261110_195722_011a05a5f686`, W&B `1nznf3x7`); the task stays in progress (linear models only in the local exploration) (`docs/worklog/longtimenos/1110.md`, PR #116). |
| 2026-11-11 | longtimenos (M3-04 owner; agent session) | modify | Plan `done`: M3-04.1 (ADR-0028, D8 decided by the team), M3-04.3 (the linear quantile baseline on the same folds; LightGBM stays) and M3-04.5 (adaptive conformal inference evaluated, not adopted) done (`docs/worklog/longtimenos/1111.md`). The owner asked for .3 and .5 after the 11-09 code freeze; nothing served or published changes. |
