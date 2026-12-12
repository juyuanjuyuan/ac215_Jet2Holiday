---
title: Outcome prediction baselines - numeric baselines on development, a pretrained LLM on the held-out test
plan_id: M2-09
milestone: 2
stage: predict
status: done
owner: ewu18
reviewers: [ewu18]
internal_due: 2026-10-16
depends_on: [M2-05, M2-06]
course_reqs: [C2.5]
proposal_refs: ["ADR-0005: single outcome prediction task"]
created: 2026-10-09
updated: 2026-12-11
---

# M2-09 Outcome prediction baselines - numeric baselines on development, a pretrained LLM on the held-out test

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Give the project's only learned task (outcome prediction, ADR-0005) the baselines it is compared against, scored against first-reported XBRL realized values from resolver v0:

- **On development** (claims issued before 2025-01-01): four numeric baselines that need no LLM, built and scored now. They are the comparison set while the trained predictor is developed (M3-04, M4-01).
- **On the held-out test** (claims issued from 2025-01-01): one pretrained LLM on structured claims, gpt-oss-120b (eligibility by documented pretraining cutoff, June 2024; ADR-0013), scored on the held-out test early by team decision (ADR-0015, M2-09.8) and compared with the frozen predictor in M4-02. gpt-oss-20b was withdrawn before any held-out run (ADR-0015 condition 2).

The LLM is not scored on development (team decision of 2026-10-17; see Current state).

## Requirement trace

- C2.5 early baseline experiments, datasets, settings/model versions and a documented next iteration.
- [MS2 course page](https://harvard-iacs.github.io/2026-AC215/milestone2/), checked 2026-10-09, asks for training/adaptation scripts. The page does not define whether rule-based baselines count; the TF confirmed on 2026-10-18 that rule-based baselines on development plus the LLM baseline on the held-out test meet it (D1, ADR-0014).
- AGENTS.md section 5 required baselines for the outcome predictor: the base rate per metric family (here), the zero-shot pretrained-LLM outcome prediction (here, scored in M4-02), the structured-feature predictor (M3-04).

## Current state (as of 2026-10-17)

- Inputs exist: `ext_doc_v1` structured claims (M2-05) and resolver v0 verdicts with realized values (M2-06, `gs://claimledger/labels/resolve_v0/`). Development scored rows after the purge (`resolved_at` before 2025-01-01): 1,877 (1,665 fulfilled, 212 not fulfilled); 121 more are purged. Duplicates are not merged upstream (ADR-0006), so the claim identity is defined in the protocol.
- Release-date check (assumption 1): `claude-sonnet-5-5` (knowledge cutoff June 2026) was released after the last fact in `proc_20261002_r2` (2026-09-24), so 0 development claims are eligible for it. Earlier open-weights models leave 21-199 distinct eligible development claims with 0-11 misses (`docs/worklog/ewu18/1017.md`). Every held-out outcome is reported from 2025 on, so any model released before 2025-01-01 is eligible on the whole held-out test without changing the rule.
- Team decision 2026-10-17: development uses the numeric baselines only; the LLM baseline is scored only on the held-out test in M4-02.
- Model choice (2026-10-17, team discussion; ADR-0013 proposed): eligibility by the provider's documented pretraining cutoff instead of the release date, with fixed weights and disclosure; gpt-oss-120b (official cutoff June 2024, released 2025-08-05, Apache 2.0) is the LLM outcome baseline; gpt-oss-20b, predeclared with it, was withdrawn on 2026-10-19 before any held-out run (ADR-0015).

- Finding (2026-10-19): almost all guidance in the current company set is met (88.8 % of development claims; 168 of 174 held-out claims), so always-fulfilled is a strong baseline and gpt-oss-120b does not beat it (accuracy 0.839 vs 0.966). Next iteration: more companies (D25, decided 2026-10-29 by ADR-0020: 300 companies added to the 50); gpt-oss-120b was rerun on the 350 companies in M4-02.8 (`docs/report/numbers.md` H9, H10). The macro-context variant (M2-09.9) was cut on 2026-12-11. The MS2 baseline numbers here are the 50-company run and stay labelled so; the added companies are scored in M4-02 (ADR-0020).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-09.1 | Protocol written before any scoring: claim identity and de-duplication, development set and purge, time-ordered folds, targets per `quantity` and their units, the four numeric baselines, metrics and intervals, and the frozen LLM baseline (models and eligibility per ADR-0013, prompt, inputs known at t0, output schema, decoding) | `docs/experiments/ms2-outcome-baseline.md` | none | done 2026-10-17: `docs/experiments/ms2-outcome-baseline.md` (`docs/worklog/ewu18/1017.md`, PR #51) |
| M2-09.2 | Development-only evaluation set from resolver v0: t0 before 2025-01-01 applied when reading, purge by `resolved_at`, one row per claim, exclusion counts by reason. No held-out row is loaded. Offline leakage tests | `src/predict/data.py` + `tests/predict/` | none | done 2026-10-17: `src/predict/data.py`, 19 offline tests incl. leakage (`docs/worklog/ewu18/1017.md`, PR #51) |
| M2-09.3 | LLM baseline inference script on structured claims for gpt-oss-120b and gpt-oss-20b (harmony format, `Reasoning: medium`, `Current date` = t0, no tools): validated numeric output, cached request/response, model revision and documented cutoff, serving stack, prompt hash, inputs, settings, tokens and commit recorded. On development only a format and unit smoke test on at most 20 claims, never compared with realized values; scores are produced once in M4-02 (M4-02.8) | `src/predict/llm.py` + config | **[SIDE EFFECT]** smoke-test calls (Vertex AI managed API or a GPU) under D5 | done 2026-10-19: `src/predict/llm.py`; smoke tests passed for gpt-oss-20b (local Ollama, 20/20) and gpt-oss-120b (Vertex AI, 20/20) (`docs/evidence/ms2/llm_smoke/`, `llm_smoke_120b/`; PR #60, PR #63) |
| M2-09.4 | Numeric baselines on development, scored on the same claims: always fulfilled, development base rate per metric family (fit on earlier folds), guidance midpoint, prior surprise (company history resolved before t0). Numeric error per `quantity`, Brier, accuracy, recall on not fulfilled, n and company-clustered bootstrap intervals; every exclusion counted | `src/predict/baselines.py`, `src/predict/run.py`, baseline table | none | done 2026-10-17: 1,128 development claims, 864 evaluated, rerun byte-identical; `docs/evidence/ms2/outcome_baselines_dev.md` (`docs/worklog/ewu18/1017.md`, PR #51) |
| M2-09.5 | Container and compose service for the no-network sample profile; `data_versions.yaml` and `docs/pipeline.md` rows; planned MS3 iteration is the trained predictor (M3-04) | Dockerfile + run evidence | none | done 2026-10-17: Dockerfile, compose service, `data_versions.yaml` (`baselines`, `predict`) and `docs/pipeline.md` rows written 2026-10-17; image built and run in `make run` on ewu18's host 2026-10-17 15:40 EDT (commit `b3c321d`, linux/amd64, 970 MB / 231 MB, predict exit 0, api and frontend healthy); `docs/worklog/ewu18/1017.md`, PR #51 |
| M2-09.6 | Record the TF answer about D1/C2.5. If weight fitting is required, add a minimal fitted outcome regression on the same development folds before submission; activate only in response to the recorded requirement | TF answer; conditional fit | none locally | done 2026-10-18: the TF confirmed the setup meets C2.5, no fitting needed (ADR-0014; `docs/worklog/ewu18/1018.md`) |
| M2-09.7 | Knowledge probe | none | none | cut 2026-10-18: team decision (ADR-0013 option 4 rejected); the first question set failed its own gate before any model call, and a valid probe needs a new design the team judged not worth the time before M4-02 |
| M2-09.8 | gpt-oss-120b on the held-out test now (team decision, ADR-0015): `llm.py heldout` (held-out rows read only with `--approval ADR-0015`) and `score`; gpt-oss-120b smoke test on 20 development claims first; Vertex AI in the team project, D5 cap $10 (juyuanjuyuan); gpt-oss-20b on the same claims later | scores and evidence in `docs/evidence/ms2/llm_heldout/` | **[SIDE EFFECT]** Vertex AI calls in `ac215-508218`, cap $10 (team decision and juyuanjuyuan, 2026-10-19) | done 2026-10-19: gpt-oss-120b on 174 held-out claims, accuracy 0.839 vs 0.966 always fulfilled, Brier 0.141 vs 0.034 (`docs/evidence/ms2/llm_heldout/`, `docs/worklog/ewu18/1019.md`, PR #63); gpt-oss-20b withdrawn, not run (ADR-0015 condition 2) |
| M2-09.9 | Next iteration of the LLM baseline: the prompt adds macro context public at each claim's t0 (indicators from `macro_20261015_r1` or later, aligned by release date; which values and transformations follow D23). Scored as a new variant (`prompt_version` llm_v2) on the same held-out claims and reported next to llm_v1 (ADR-0015 condition 1); if the company set grows (D25), both variants are rerun on the new held-out set | prompt v2, run and scores | **[SIDE EFFECT]** Vertex AI calls under D5 | cut 2026-12-11 (owner): never started. Its D25 part is covered: gpt-oss-120b was rerun on the 350-company held-out set in M4-02.8 and compared with A0 in the final report (`docs/report/numbers.md` H9, H10). The macro-context prompt is an extra variant that no course requirement or ADR asks for, and Vertex AI calls on the held-out set after the MS5 code freeze are not worth their cost |

## Acceptance

- The four numeric baselines are scored on one declared development set with n, intervals and exclusion counts; a rerun with the same input and seed reproduces the table exactly.
- Leakage tests pass: no row with t0 from 2025-01-01 is read; every scored claim has `resolved_at` before 2025-01-01; prior-surprise history uses only claims resolved before each claim's t0; fold training sets are purged at the fold start.
- The LLM baseline (gpt-oss-120b: weights revision, documented cutoff, serving, prompt, inputs, output schema, decoding) is written in the protocol and smoke-tested for format; no development LLM score exists. Its held-out score is computed once (ADR-0015) and compared with the predictor in M4-02, on claims whose outcome became public after the documented cutoff, with exclusions counted and the ADR-0013 disclosure (documented cutoff only, no knowledge probe).
- The D1 answer (ADR-0014) is shown in the submission evidence.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Held-out outcomes postdate the chosen LLMs' documented pretraining cutoff | gpt-oss model card (June 2024) vs the first held-out outcome date; checked again in M4-02.1. Not verifiable beyond the provider's statement (no knowledge probe, ADR-0013) |
| 2 | The LLM produces numeric predictions with consistent units | 20-claim smoke test, schema and unit checks, no scoring |
| 3 | Numeric baselines plus a frozen LLM pipeline are acceptable under C2.5 | confirmed by the TF 2026-10-18 (ADR-0014, M2-08 Audit log) |
| 4 | The claim identity of the protocol collapses repeated rows without merging different claims | counts in `data.py` output vs `resolved_v0.summary.json` |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Baselines on development | numeric baselines only; numeric plus an LLM on release-eligible subsets; numeric plus a time-sliced LLM (would need an AGENTS.md section 5 change) | numeric only (team decision 2026-10-17) | the trained predictor is compared with the LLM only in M4-02 (M3-04.3, M4-01.3 updated) |
| D5 LLM for M4-02 | release-date rule (Llama 3.3 70B, GPT-4o-2024-11-20); documented-cutoff rule (gpt-oss-120b/20b, Llama 4) | decided 2026-10-18: gpt-oss-120b and gpt-oss-20b under the documented-cutoff rule, no knowledge probe (ADR-0013, accepted); 2026-10-19: gpt-oss-120b on Vertex AI, scored on the held-out test now (ADR-0015); gpt-oss-20b withdrawn | AGENTS.md section 5 reworded; both models reported; serving (Vertex AI managed API or GPU) approved separately |

## Risks and fallbacks

- The predictor is first compared with the LLM in M4-02, when it can no longer be changed. The numeric baselines (guidance midpoint especially) are the bar during development.
- About 89 % of development claims are fulfilled: report Brier and recall on not fulfilled next to accuracy; always-fulfilled sets the accuracy bar.
- Numeric output is not a calibrated probability; each output type is scored on its own terms.
- gpt-oss post-training data dates are not published and no knowledge probe is run, so knowledge of 2025 outcomes cannot be ruled out; every reported score says so (ADR-0013 disclosure). Fallback if the team reverses ADR-0013 before M4-02: Llama 3.3 70B (release-date eligible).

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | ewu18 (owner) | follow | Took ownership; status `in-progress`. Assumption 1 checked: 0 development claims are resolved after the release of `claude-sonnet-5-5`. |
| 2026-10-17 | ewu18 (owner; team decision in the group chat) | modify | Development uses numeric baselines only; the LLM baseline is frozen now and scored once on the held-out test in M4-02 with a model released before 2025-01-01. Always-fulfilled added as a fourth numeric baseline (proposed by a teammate). Title, goal, tasks, acceptance and assumptions replaced; M3-04.3 and M4-01.3 updated to match. |
| 2026-10-17 | ewu18 (owner; team discussion) | modify | LLM eligibility by documented pretraining cutoff (ADR-0013, proposed; AGENTS.md section 5 reworded in the same PR); gpt-oss-120b and gpt-oss-20b predeclared for M4-02; M2-09.3 settings fixed; M2-09.7 knowledge probe added; assumption 1, acceptance, D5 row and risks updated. |
| 2026-10-18 | ewu18 (owner; team decision) | modify | Knowledge probe cancelled (ADR-0013 option 4 rejected): M2-09.7 cut, protocol section 5.1 removed; acceptance, assumption 1 and risks follow; gpt-oss-120b and gpt-oss-20b stay the predeclared LLM baselines. |
| 2026-10-18 | ewu18 (owner; team decision) | modify | ADR-0013 accepted (team, 2026-10-18; PR #52 merged): "proposed" removed from the goal and the D5 row. |
| 2026-10-18 | ewu18 (owner) | follow | TF answer recorded (ADR-0014): M2-09.6 done without fitting; requirement trace, assumption 3 and acceptance updated. |
| 2026-10-18 | ewu18 (owner) | follow | M2-09.3 in progress: inference code written; serving per protocol section 5 (20b local Ollama, 120b hosted, paid by ewu18). |
| 2026-10-19 | ewu18 (owner; team decision) | modify | New task M2-09.8: gpt-oss-120b scored on the held-out test now (ADR-0015) instead of only in M4-02; D5 row updated (Vertex AI, paid by ewu18). |
| 2026-10-19 | ewu18 (owner) | modify | M2-09.8 serving: Vertex AI in the team project with a D5 cap of $10 (agreed by juyuanjuyuan). |
| 2026-10-19 | ewu18 (owner) | follow | M2-09.3 done (both smoke tests); M2-09.8 done for gpt-oss-120b (scores in the task row); gpt-oss-20b held-out run still to do. |
| 2026-10-19 | ewu18 (owner) | modify | gpt-oss-20b withdrawn before any held-out run (ADR-0015 condition 2, decided after the 120b held-out scores were known): goal, model choice, acceptance, M2-09.8 and the D5 row now name gpt-oss-120b only. |
| 2026-10-19 | ewu18 (owner) | modify | Finding recorded under Current state; M2-09.9 (LLM baseline with macro context, blocked by D23) added; D25 (company set) noted as the planned next iteration. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | modify | D25 decided (ADR-0020): the finding's next-iteration line says the 300 are added and that the MS2 numbers stay labelled as the 50-company run. Status unchanged. |
| 2026-12-11 | ewu18 (owner; agent session) | modify | M2-09.9 cut (reason in its row); plan `done` (every task `done` or `cut`). Finding's next-iteration line updated in place. Milestone index, roadmap row and STATUS synced. |
