---
title: Ultimate goal (stretch) - an LLM fine-tuned to turn the predicted probability, point-in-time stock data and macro data into an investment recommendation
plan_id: M5-09
milestone: 5
stage: predict
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-12-13
depends_on: [M3-04, M4-02]
course_reqs: []
proposal_refs: ["owner request 2026-10-15: ultimate goal, not required by the project deadline (ADR-0008)", "team proposal: Extension Goals (trading-strategy backtest; fine-tune an open-weight model on our labels) and Interpretation (give no investment advice)", "detailed proposal: Trading-strategy test"]
created: 2026-10-15
updated: 2026-12-06
---

# M5-09 Ultimate goal (stretch): investment-recommendation LLM

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0008](../../decisions/ADR-0008-explanation-and-recommendation-goals.md) (proposed). **Stretch: not required by the project deadline; it never takes time from a course-minimum task.**

## Goal

An LLM is fine-tuned to produce an investment recommendation for a claim. It takes three inputs, all available at the claim's `t0`:
- the frozen predictor's probability and interval for the claim;
- the company's own stock data up to `t0`;
- macro data as published by `t0` (22 original-source raw histories now in the bucket; D23 decided, ADR-0038: the vintage known at t0, with the Philadelphia Fed real-time data set as an approved source).

It outputs a recommendation for the company's stock over a declared horizon relative to the market (for example overweight / neutral / underweight), with a confidence and a short rationale. Training labels come from the company's and the market's returns **after the target period**. The model must beat cheaper baselines on development folds before anyone calls it useful; a null result is a result.

**By 2026-12-13** this plan delivers the label and input protocol and, if time allows, baselines on development folds (D20, D21, D22 and the macro data are decided: ADR-0037, ADR-0009, ADR-0040, ADR-0038). There is no fine-tuning for now (D22). The held-out and prospective evaluation may continue after 2026-12-15. They are not part of any course deliverable.

**D20 is decided (a) (ADR-0037): the output is a research signal reported as statistics. It is never shown to users as advice** (AGENTS.md section 5).

## Requirement trace

- Owner request of 2026-10-15 (ADR-0008): the "ultimate goal", allowed to finish after the project deadline.
- Team proposal, Extension Goals: "Trading-strategy backtest based on our predictions", "Fine-tune an open-weight ... model on our labels". Team proposal, Interpretation: "give no investment advice". This **conflicted** with the request and is settled by D20 (a), ADR-0037.
- AGENTS.md section 5: not investment advice (conflict, D20); `t0` = acceptance time and point-in-time inputs; split by issue date with purge; held-out once per frozen candidate; pretrained LLMs evaluated only on outcomes after their documented pretraining cutoff (ADR-0013; release date when none is published); report every variant. Section 6 items 1 (new data source: macro) and 5 (held-out) are ask-first.
- `skills/3-model-experiment.md` 3.2, 3.5, 3.6 (trading-test rules: entry no earlier than the trading day after acceptance; every variant; net of costs; factor-adjusted alpha; intervals).

## Current state (as of 2026-10-15)

- Market data: CRSP daily, security info and delistings for all 50 companies in `raw/crsp/`, daily to 2026-06-30 (vintage `crsp_q_stock`). Ken French daily factors to 2026-08-31 are in `raw/kenfrench/` (ADR-0003, proposed). CRSP is licensed: no rows in git, images, the app or requests to a third-party API.
- Macro acquisition: owner approved the 22-indicator original-provider table (D21, ADR-0009), with M5-09.2 completion evidence linked below. Latest revised raw histories and limited GDP vintage evidence are stored; full historical vintages/as-of features remain incomplete (D23).
- Predictor: none yet (M3-04). Probabilities for development claims must be out-of-fold so this model never learns from in-sample probabilities.
- Sample size: 879 tier-3 revenue sentences before 2025 and 186 from 2025, before de-duplication and resolution (`docs/STATUS.md`). That gives at most a few hundred labelled claims, far fewer than usual for fine-tuning, so only large effects are detectable.
- Labels need prices after the target period. Claims whose window ends after 2026-06-30 have no label until a CRSP refresh (WRDS vintage), and most 2026 claims fall in the prospective set (D13).
- M4-04 (D12 go/no-go on 2026-11-17) would build an event table and abnormal returns. This plan reuses that code if it exists and does not depend on M4-04 being a go.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-09.1 | D20 framing decision. Options: (a) research-only signal (default); (b) labelled app output after an AGENTS.md section 5 change in its own PR; (c) drop. Ask the course staff whether publishing model recommendations raises any issue | ADR + roadmap register row | none | done: (a), ADR-0037 (team, 2026-11-12); nothing is published as advice, so the course staff need not be asked |
| M5-09.2 | Acquire the owner-selected 22 original-provider first-tier indicators under ADR-0009/D21. Preserve latest revised histories and available revision evidence, distinguish publication from observation dates; complete historical vintages are a declared gap. Other 5 first-tier indicators deferred. D23 feature policy remains TBD before training | ADR + collector + create-only source snapshot/manifest and derived Treasury 5Y spread; [work log](../../worklog/juyuanjuyuan/1015.md), [PR #37](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/37) | **[SIDE EFFECT]** original-source acquisition and bucket addition explicitly approved by owner | done |
| M5-09.3 | Label protocol, committed before any label is joined to an input: (1) entry on the first trading day after `t0`; (2) exit h trading days after the release that first reports the target period, with h declared; (3) primary label = company return minus market return over the window (CRSP, with delisting returns), second declared label = factor-adjusted abnormal return; (4) recommendation class from declared thresholds (terciles of development labels); (5) claims without a complete window get no label | `docs/experiments/m5-09-protocol.md` | none | todo |
| M5-09.4 | Point-in-time input builder. **Inputs:** the frozen predictor's probability and interval (out-of-fold for development claims); stock features from CRSP up to the last close known at `t0`, so "around `t0`" means up to `t0` and never after (pre-`t0` returns over declared windows, volatility, size, volume); macro vintages published by `t0`; claim fields. **Option:** mask company name, ticker and calendar dates to reduce recall of memorized prices. **Leakage tests:** no input timestamp after `t0`; entry strictly after acceptance; purge as in AGENTS.md section 5 | `src/recommend/` (proposed) + `tests/recommend/` | none | todo |
| M5-09.5 | Baselines on development folds before any fine-tuning: (1) always neutral; (2) a probability-only rule (tercile sort, as in M4-04); (3) logistic regression or gradient boosting on the same inputs; (4) a zero-shot LLM with the same output schema, counting only windows after its release. If no baseline beats always-neutral, record that and decide with D22 whether fine-tuning is still worth its cost | tracked runs + note | API calls under the D5 cap | todo |
| M5-09.6 | Fine-tune, only after D22: LoRA on an open-weights instruction model in our GCP project. The prompt holds the structured inputs; the target is the class plus a short templated rationale built from the inputs, never from the outcome. Chronological folds. Every run logs config, seed, data versions, code commit and metrics | adapter + tracked runs | **[SIDE EFFECT]** GPU/Vertex spend under D10/D22 | not now: D22 decided no fine-tuning for now (ADR-0040) |
| M5-09.7 | Evaluation. **Selection:** development folds only. **Held-out** (claims issued from 2025): once per frozen candidate through the M4-02.3 harness, with its own access-log entry. **Prospective claims** (D13): as their windows close. **Metrics:** class accuracy and Brier vs always-neutral; rank correlation of the score with the realized label; tercile long-short return net of a stated cost, with intervals; factor-adjusted alpha. Every variant is reported, and windows after the base model's training cutoff are shown separately | `docs/experiments/m5-09-results.md` | none | todo |
| M5-09.8 | Write-up: what ran and what did not by 2026-12-15, the null-result interpretation, the D20 framing and the disclaimer. The final report (M5-05.9) carries one paragraph | section | none | todo |

## Acceptance

- By 2026-12-13: D20, D21 and D22 are recorded (decided, or deferred with a reason); the protocol file is committed; and either development-fold baseline results exist or a written reason says why they were not run.
- When finished (possibly after the course): every variant is reported with n and intervals; leakage tests pass offline; no CRSP rows are in git, images, the app or third-party requests; held-out is accessed once per frozen candidate.
- Nothing is shown in the app as investment advice (D20 (a), ADR-0037).

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Enough claims have both a frozen probability and a complete return window | counts by issue year after M3-01, against CRSP coverage (to 2026-06-30) |
| 2 | The CRSP licence allows CRSP-derived features and labels to train a model kept in our private project | ask the library (ADR-0003: the library's answer overrides) |
| 3 | Release/revision evidence is sufficient for historical model rows | D21 original-source path is approved for 22 indicators; inspect coverage/gaps and complete as-of evidence before D23 feature joins |
| 4 | The base model's training cutoff is known | model card |
| 5 | Out-of-fold probabilities exist for development claims | M3-04 / M4-01 outputs |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D20 framing | research signal; labelled app output after an AGENTS.md change; drop | decided 2026-11-12 (team): research signal, ADR-0037 | the app and the showcase show no recommendation |
| D21 macro source | selected original providers for 22 indicators; other 5 first-tier indicators deferred | approved by owner (ADR-0009), acquisition task M5-09.2 | no FRED use; latest histories do not prove complete historical PIT coverage |
| D23 revised macro predictors | vintages available at prediction time; first-release comparison; declared dynamic prediction time | decided 2026-11-12 (team): the vintage available at t0; Philadelphia Fed real-time data approved, ADR-0038 | preserve revisions now; align by release date; no later releases backfilled to t0 |
| D22 fine-tuning | LoRA on open weights in our project; hosted fine-tuning API; prompted baseline only | decided 2026-11-12 (team): no fine-tuning for now, baselines only, ADR-0040 | a hosted API would send CRSP-derived rows to a third party (licence) |
| Horizon h and class thresholds | declared in M5-09.3 | h = 2 trading days after the resolving release; development terciles | changing them after seeing results is a new variant, reported |
| Entity and date masking | off; on; both | both, reported side by side | measures how much comes from memorized prices |

## Risks and fallbacks

- **Tiny n.** Overfitting and wide intervals; a null is the most likely outcome. Report it plainly.
- **Memorized prices.** A pretrained base model may know the realized returns. Use masking, windows after the training cutoff, and report the eligible subset separately.
- **Licence and regulation.** CRSP terms and the presentation of recommendations are checked before anything is trained or shown (D20, D22).
- **Schedule.** This competes with the MS5 course minimum (M5-01/02/03/06/07/08). It is cut first, and its work continues after the course if the team wants.
- **Relation to M4-04.** M4-04 tests whether the probability alone carries information beyond prices. If it finds nothing, the prior for this plan is weak; say so before spending on fine-tuning.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, agent session) | modify (new plan) | Plan created for the ultimate goal (ADR-0008, proposed). Status `proposed`, owner TBD; nothing runs before D20-D22. Conflict with AGENTS.md section 5 ("not investment advice") recorded, not resolved. |
| 2026-10-15 | juyuanjuyuan (owner request, Codex) | modify | D21 scope/bucket approval now also covers future outcome predictors (M3-04); 27 indicators in docs/macro-data.md. Source clearance pending after concrete FRED ML/archive restriction. D23 defers revised-value feature policy; no later revision becomes available at earlier t0. No data acquired or model run by this documentation update. |
| 2026-10-15 | juyuanjuyuan (owner approval, Codex) | follow | Owner selected the original-source table and approved acquisition/upload of those 22 indicators. M5-09.2 narrowed accordingly and linked to work-log/PR evidence; other 5 indicators deferred. D23 remains TBD. This does not authorize training, held-out access or M5-09 fine-tuning. |
| 2026-10-17 | ewu18 (M2-09 owner; team discussion) | modify | Section 5 summary follows ADR-0013 (proposed): LLM eligibility by documented pretraining cutoff. |
| 2026-11-12 | longtimenos (team decisions; agent session) | modify | D20 decided (a) (ADR-0037): M5-09.1 done; Goal and Acceptance say the output is never shown as advice. D23 decided (ADR-0038). D22 decided (ADR-0040): no fine-tuning for now, M5-09.6 not done. Section 6 item numbers follow AGENTS.md since PR #145. Owner, status, dates and dependencies unchanged. |
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: due Tue 2026-12-15, so the dates move by four days (internal due 2026-12-13). Not staffed in the MS5 split of 2026-12-06: it is cut first by the index's cut order, and its state is written by M5-05.9. Owner TBD, status unchanged. Index and roadmap rows synced. |
