---
title: Outcome prediction baselines - numeric baselines on development, a pretrained LLM on the held-out test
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

# M2-09 Outcome prediction baselines - numeric baselines on development, a pretrained LLM on the held-out test

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Give the project's only learned task (outcome prediction, ADR-0005) the baselines it is compared against, scored against first-reported XBRL realized values from resolver v0:

- **On development** (claims issued before 2025-01-01): four numeric baselines that need no LLM, built and scored now. They are the comparison set while the trained predictor is developed (M3-04, M4-01).
- **On the held-out test** (claims issued from 2025-01-01): two pretrained LLMs on structured claims, gpt-oss-120b and gpt-oss-20b, frozen now and scored once in M4-02 together with the frozen predictor and the numeric baselines (ADR-0013, proposed: eligibility by documented pretraining cutoff, June 2024 for both).

The LLM is not scored on development (team decision of 2026-10-17; see Current state).

## Requirement trace

- C2.5 early baseline experiments, datasets, settings/model versions and a documented next iteration.
- [MS2 course page](https://harvard-iacs.github.io/2026-AC215/milestone2/), checked 2026-10-09, asks for training/adaptation scripts. Whether numeric baselines plus a frozen, unscored LLM pipeline meet that requirement is not defined on the page. M2-08.1 must obtain and record a TF answer (D1); compliance is not assumed.
- AGENTS.md section 5 required baselines for the outcome predictor: the base rate per metric family (here), the zero-shot pretrained-LLM outcome prediction (here, scored in M4-02), the structured-feature predictor (M3-04).

## Current state (as of 2026-10-17)

- Inputs exist: `ext_doc_v1` structured claims (M2-05) and resolver v0 verdicts with realized values (M2-06, `gs://claimledger/labels/resolve_v0/`). Development scored rows after the purge (`resolved_at` before 2025-01-01): 1,877 (1,665 fulfilled, 212 not fulfilled); 121 more are purged. Duplicates are not merged upstream (ADR-0006), so the claim identity is defined in the protocol.
- Release-date check (assumption 1): `claude-sonnet-5-5` (knowledge cutoff June 2026) was released after the last fact in `proc_20261002_r2` (2026-09-24), so 0 development claims are eligible for it. Earlier open-weights models leave 21-199 distinct eligible development claims with 0-11 misses (`docs/worklog/ewu18/1017.md`). Every held-out outcome is reported from 2025 on, so any model released before 2025-01-01 is eligible on the whole held-out test without changing the rule.
- Team decision 2026-10-17: development uses the numeric baselines only; the LLM baseline is scored only on the held-out test in M4-02.
- Model choice (2026-10-17, team discussion; ADR-0013 proposed): eligibility by the provider's documented pretraining cutoff instead of the release date, with fixed weights, a knowledge probe and disclosure; gpt-oss-120b and gpt-oss-20b (official cutoff June 2024, released 2025-08-05, Apache 2.0) are both predeclared and both reported.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-09.1 | Protocol written before any scoring: claim identity and de-duplication, development set and purge, time-ordered folds, targets per `quantity` and their units, the four numeric baselines, metrics and intervals, and the frozen LLM baseline (models and eligibility per ADR-0013, prompt, inputs known at t0, output schema, decoding) | `docs/experiments/ms2-outcome-baseline.md` | none | done 2026-10-17: `docs/experiments/ms2-outcome-baseline.md` (`docs/worklog/ewu18/1017.md`, PR #51) |
| M2-09.2 | Development-only evaluation set from resolver v0: t0 before 2025-01-01 applied when reading, purge by `resolved_at`, one row per claim, exclusion counts by reason. No held-out row is loaded. Offline leakage tests | `src/predict/data.py` + `tests/predict/` | none | done 2026-10-17: `src/predict/data.py`, 19 offline tests incl. leakage (`docs/worklog/ewu18/1017.md`, PR #51) |
| M2-09.3 | LLM baseline inference script on structured claims for gpt-oss-120b and gpt-oss-20b (harmony format, `Reasoning: medium`, `Current date` = t0, no tools): validated numeric output, cached request/response, model revision and documented cutoff, serving stack, prompt hash, inputs, settings, tokens and commit recorded. On development only a format and unit smoke test on at most 20 claims, never compared with realized values; scores are produced once in M4-02 (M4-02.8) | `src/predict/llm.py` + config | **[SIDE EFFECT]** smoke-test calls (Vertex AI managed API or a GPU) under D5 | todo |
| M2-09.4 | Numeric baselines on development, scored on the same claims: always fulfilled, development base rate per metric family (fit on earlier folds), guidance midpoint, prior surprise (company history resolved before t0). Numeric error per `quantity`, Brier, accuracy, recall on not fulfilled, n and company-clustered bootstrap intervals; every exclusion counted | `src/predict/baselines.py`, `src/predict/run.py`, baseline table | none | done 2026-10-17: 1,128 development claims, 864 evaluated, rerun byte-identical; `docs/evidence/ms2/outcome_baselines_dev.md` (`docs/worklog/ewu18/1017.md`, PR #51) |
| M2-09.5 | Container and compose service for the no-network sample profile; `data_versions.yaml` and `docs/pipeline.md` rows; planned MS3 iteration is the trained predictor (M3-04) | Dockerfile + run evidence | none | done 2026-10-17: Dockerfile, compose service, `data_versions.yaml` (`baselines`, `predict`) and `docs/pipeline.md` rows written 2026-10-17; image built and run in `make run` on ewu18's host 2026-10-17 15:40 EDT (commit `b3c321d`, linux/amd64, 970 MB / 231 MB, predict exit 0, api and frontend healthy); `docs/worklog/ewu18/1017.md`, PR #51 |
| M2-09.6 | Record the TF answer about D1/C2.5. If weight fitting is required, add a minimal fitted outcome regression on the same development folds before submission; activate only in response to the recorded requirement | TF answer; conditional fit | none locally | todo |
| M2-09.7 | Knowledge probe (protocol section 5.1): one dated multiple-choice question per series and public month from 2023-07 to 2026-06 (six unrevised or near-unrevised macro series of `macro_20261015_r1`, about 216), never about the 50 universe companies; question-set gate before any call; run on both gpt-oss models and on Llama 3.3 70B as a control; pass rule fixed in the protocol. A model that fails is dropped before held-out access | probe set, script, results in `docs/evidence/` | **[SIDE EFFECT]** a few hundred short model calls under D5 | in progress: code in `src/predict/probe.py` (PR #53, draft); probe_v1 (214 questions) failed its question-set gate on 2026-10-17 (persistence 43.0 %, drift 34.5 % at the June 2024 cutoff; `docs/evidence/ms2/knowledge_probe/probe_v1/`), no model called; v2 design awaits the decision below; model runs await the D5 serving approval |

## Acceptance

- The four numeric baselines are scored on one declared development set with n, intervals and exclusion counts; a rerun with the same input and seed reproduces the table exactly.
- Leakage tests pass: no row with t0 from 2025-01-01 is read; every scored claim has `resolved_at` before 2025-01-01; prior-surprise history uses only claims resolved before each claim's t0; fold training sets are purged at the fold start.
- The LLM baselines (gpt-oss-120b and gpt-oss-20b: weights revision, documented cutoff, serving, prompt, inputs, output schema, decoding) are written in the protocol, pass the knowledge probe and are smoke-tested for format; no development LLM score exists. Their scores appear only in M4-02, on claims whose outcome became public after the documented cutoff, with exclusions counted and the ADR-0013 disclosure.
- The D1 answer, or explicitly unverified compliance, is shown in the submission evidence.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Held-out outcomes postdate the chosen LLMs' documented pretraining cutoff | gpt-oss model card (June 2024) vs the first held-out outcome date; knowledge probe (M2-09.7); checked again in M4-02.1 |
| 2 | The LLM produces numeric predictions with consistent units | 20-claim smoke test, schema and unit checks, no scoring |
| 3 | Numeric baselines plus a frozen LLM pipeline are acceptable under C2.5 | TF answer in the M2-08 audit log |
| 4 | The claim identity of the protocol collapses repeated rows without merging different claims | counts in `data.py` output vs `resolved_v0.summary.json` |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Baselines on development | numeric baselines only; numeric plus an LLM on release-eligible subsets; numeric plus a time-sliced LLM (would need an AGENTS.md section 5 change) | numeric only (team decision 2026-10-17) | the trained predictor is compared with the LLM only in M4-02 (M3-04.3, M4-01.3 updated) |
| Knowledge probe v2 design (probe_v1 failed its gate) | (1) same questions, but the after-cutoff test compares the model with the no-knowledge forecasters on the same questions (paired exact test) instead of 25 %, Llama 3.3 70B reported as an empirical control; (2) new question types that extrapolation cannot answer (for example "which of these four months had the highest value", or noisy month-over-month changes), gated again against 25 %; (3) both | none until the team decides; proposal by ewu18: (1), or (1) with part of (2) | decided and written into protocol 5.1 before any model call; probe_v1 stays reported |
| Knowledge probe verdict `not_informative` (no knowledge detected even before the cutoff) | dropped like a failure; kept with disclosure | dropped unless the team decides otherwise before held-out access (protocol 5.1) | if both gpt-oss models are dropped, Llama 3.3 70B is the fallback (ADR-0013 rollback) |
| D5 LLM for M4-02 | release-date rule (Llama 3.3 70B, GPT-4o-2024-11-20); documented-cutoff rule (gpt-oss-120b/20b, Llama 4) | gpt-oss-120b and gpt-oss-20b under the documented-cutoff rule (ADR-0013, proposed) | AGENTS.md section 5 reworded; both models reported; serving (Vertex AI managed API or GPU) approved separately |

## Risks and fallbacks

- The predictor is first compared with the LLM in M4-02, when it can no longer be changed. The numeric baselines (guidance midpoint especially) are the bar during development.
- About 89 % of development claims are fulfilled: report Brier and recall on not fulfilled next to accuracy; always-fulfilled sets the accuracy bar.
- Numeric output is not a calibrated probability; each output type is scored on its own terms.
- gpt-oss post-training data dates are not published; the knowledge probe lowers but cannot remove that risk. Fallback: if a model fails the probe, it is dropped before held-out access; Llama 3.3 70B (release-date eligible) is the replacement.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | ewu18 (owner) | follow | Took ownership; status `in-progress`. Assumption 1 checked: 0 development claims are resolved after the release of `claude-sonnet-5-5`. |
| 2026-10-17 | ewu18 (owner; team decision in the group chat) | modify | Development uses numeric baselines only; the LLM baseline is frozen now and scored once on the held-out test in M4-02 with a model released before 2025-01-01. Always-fulfilled added as a fourth numeric baseline (proposed by a teammate). Title, goal, tasks, acceptance and assumptions replaced; M3-04.3 and M4-01.3 updated to match. |
| 2026-10-17 | ewu18 (owner; team discussion) | modify | LLM eligibility by documented pretraining cutoff (ADR-0013, proposed; AGENTS.md section 5 reworded in the same PR); gpt-oss-120b and gpt-oss-20b predeclared for M4-02; M2-09.3 settings fixed; M2-09.7 knowledge probe added; assumption 1, acceptance, D5 row and risks updated. |
| 2026-10-17 | ewu18 (owner) | modify | M2-09.7 made concrete: questions only from the approved macro snapshot (six series, fixed steps, public month), question-set gate, verdict `not_informative` and its default added to the decisions; code in PR #53. No question generated and no model called yet. |
| 2026-10-17 | ewu18 (owner) | modify | probe_v1 built and failed its question-set gate (every series above 25 % under persistence); kept as a reported version; v2 design added to the decisions. No model called. |
