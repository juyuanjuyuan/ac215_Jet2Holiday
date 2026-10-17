---
title: Outcome prediction baseline with a pretrained LLM
plan_id: M2-09
milestone: 2
stage: predict
status: in-progress
owner: ewu18
reviewers: [ewu18]
internal_due: 2026-10-16
depends_on: [M2-05, M2-06]
course_reqs: [C2.5]
proposal_refs: ["ADR-0005: single outcome prediction task"]
created: 2026-10-09
updated: 2026-10-17
---

# M2-09 Outcome prediction baseline with a pretrained LLM

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Measure an ordinary pretrained LLM's ability to predict later financial results from structured claims, without weight training. Its outputs are predictions, not training labels. Compare them against first-reported XBRL realized values produced by resolver v0. This is the initial baseline for the project's only learned task.

## Requirement trace

- C2.5 early baseline experiments, datasets, settings/model versions and a documented next iteration.
- [MS2 course page](https://harvard-iacs.github.io/2026-AC215/milestone2/), checked 2026-10-09, asks for training/adaptation scripts. Whether prompt/few-shot adaptation meets that requirement is not defined on the page. M2-08.1 must obtain and record a TF answer; this inference baseline alone is not declared course-approved.
- The project baseline uses pretrained LLM inference/evaluation; tracked outcome training is planned in MS3. M2-09.6 covers a TF-required fitted baseline.

## Current state (as of 2026-10-17)

- Inputs exist: `ext_doc_v1` structured claims (M2-05, 43,236 records) and resolver v0 verdicts with realized values (M2-06, `gs://claimledger/labels/resolve_v0/`). On development rows (t0 before 2025-01-01) the resolver scores 1,998 rows, which are 1,192 distinct claims (1,066 fulfilled, 126 not fulfilled); duplicates are not merged (ADR-0006).
- No outcome baseline code or scores exist; `src/predict/` holds a `pyproject.toml` only.
- Release-date check (assumption 1): the team's current model `claude-sonnet-5-5` has a June 2026 knowledge cutoff and was released after the last fact in `proc_20261002_r2` (2026-09-24), so no development claim is eligible for its evaluation. The model for M2-09.3 is open (D5).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-09.1 | Write protocol before runs: input is claim fields plus only historical context available at t0; primary output is a realized value/change in a declared unit, optionally lower/median/upper quantiles and a fulfillment probability. Labels are actual first-reported XBRL results, never LLM responses | `docs/experiments/ms2-outcome-baseline.md` | none | todo |
| M2-09.2 | Build a development-only evaluation dataset from resolver v0; issue-date split, purge by resolved_at, reject missing/indeterminate outcomes from numeric scoring with reason counts. No held-out labels loaded | `src/predict/data.py` + offline leakage tests | none | todo |
| M2-09.3 | LLM inference script consumes structured claims, outputs validated numeric predictions, caches full request/response and records model/release date, prompt hash, inputs, settings, tokens, cost and commit. Compare zero-shot with a small few-shot variant only if its examples come from an earlier development block and each example outcome was already reported before the evaluated claim's t0 | `src/predict/baselines/llm.py` + config | **[SIDE EFFECT]** API calls under D5; 20-claim dry run first | todo |
| M2-09.4 | Score numerical predictions against XBRL realized labels: MAE and, if quantiles exist, pinball loss, coverage and width; probability Brier/reliability only if probabilities are emitted. Compare with guidance midpoint, prior historical surprise and development base rate. Report n, errors, failed calls and intervals; no silent dropping | same-split baseline table | none | todo |
| M2-09.5 | Container/reproduction recipe; offline fixture and cached outputs for the no-network sample profile; planned MS3 iteration is fitting the outcome predictor and calibrating uncertainty | Dockerfile + run/evidence | none | todo |
| M2-09.6 | Record TF answer about D1/C2.5. If weight fitting is required, implement a minimal outcome regression baseline on the same development labels and document it before submission. Activate only in response to the recorded requirement | TF answer; conditional outcome fit/evaluation script | none locally | todo |

## Acceptance

- End-to-end trace shows a structured claim, a prediction made without its outcome, and the later XBRL realized label used solely by the scorer.
- All baselines use the same declared evaluation set. LLM results are scored only on claims resolved after the chosen model's release; report excluded counts, and no score if none are eligible. This release filter supplements rather than replaces the project time split.
- Cache/model/prompt/input versions reproduce scoring; live provider determinism is not assumed.
- D1 answer or explicitly unverified compliance is shown in the submission evidence. No inaccurate claim that inference-only scripts necessarily satisfy the course requirement.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Enough development outcomes postdate the selected model release | count before choosing model or launching evaluation |
| 2 | The LLM can produce numeric predictions with consistent units | 20-claim dry run and schema/unit checks |
| 3 | Prompt adaptation is acceptable under C2.5 | TF answer in M2-08 audit log |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Initial baseline | ordinary LLM on claims; fitted regression | ordinary LLM as requested by the team | fitted predictor remains MS3, subject to TF contingency |
| D5 prediction calls | provider/model/release date and capped calls | fixed model, small dry run first | predictions must remain separate from extraction prompts and XBRL labels |

## Risks and fallbacks

- A recent model may have no eligible pre-2025 resolved outcomes. Choose an appropriate earlier model where available; otherwise report the limitation and use eligible numeric baselines. Do not relax the release-date rule.
- Numeric output is not a calibrated probability. Evaluate each output type on its own terms.
- Delayed resolver data blocks scoring, not inference smoke tests; label the unscored result clearly.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | ewu18 (owner) | follow | Took ownership; status `in-progress`. Assumption 1 checked: 0 development claims are resolved after the release of `claude-sonnet-5-5`, so the M2-09.3 model is open (D5). Numeric baselines of M2-09.4 proceed on the development set. |
