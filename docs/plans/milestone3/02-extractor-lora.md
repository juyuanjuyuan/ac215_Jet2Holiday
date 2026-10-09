---
title: LoRA proposition generator - data, tracked Vertex runs, comparison with the MS2 baselines
plan_id: M3-02
milestone: 3
stage: extract
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-06
depends_on: [M2-04, M2-05, M3-03]
course_reqs: [C3.1, C3.2, C3.3]
proposal_refs: ["team proposal MS3: fine-tune the extractor (LoRA) and compare it with zero-shot", "detailed proposal: trainable component 2, 36-run grid (full grid is M4-01)"]
created: 2026-10-08
updated: 2026-10-08
---

# M3-02 Extractor LoRA

> Part of Milestone 3 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
A LoRA-tuned open 7-8B instruction model produces schema-valid proposition records from candidate sentences. A first set of tracked runs (smoke run plus 2-4 runs) is compared with the MS2 baselines on a frozen extraction test set, with every run reported. The best-supported adapter is exported and used for batch extraction over the in-scope candidates.

## Requirement trace
- C3.1 (W&B), C3.2 (serverless training on Vertex AI, at least one logged, reproducible run), C3.3 (multi-GPU if applicable). The course minimum for C3.1 and C3.2 is met by the predictor run in M3-03.4 and M3-03.5; this plan's LoRA runs also satisfy them.
- Scope: **team extension** (team proposal MS3: fine-tune the extractor with LoRA and compare it with zero-shot).
- Project: the "complex model" component of the proposals; baselines required by `skills/3-model-experiment.md` 3.3; GPU time is a side effect (3.5: estimate 50-70 A100-hours for the whole 36-run grid, approval before anything beyond a smoke test).

## Current state (as of 2026-10-08)
- No training code, no GPU quota recorded (the request is M3-03.9, to be filed on 2026-10-21), no tracker project, no base model chosen (the team proposal's model name is a placeholder token, see `docs/requirements/README.md`).
- Candidates: 145,546 candidate-FLS sentences; with `in_scope_metric` revenue or gross margin: 11,130. Recall of those rules for FLS is not measured; assumption 3 has a cheap check.
- Gold labels and baselines come from M2-04 / M2-05 (this plan assumes they exist; if not, the gold set is the first thing to finish).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-02.1 | Choose two base models (D8): 7-8B open instruction models checked for licence, tokenizer, JSON-schema constrained decoding support, vLLM support, Vertex availability and memory fit (QLoRA or bf16 on the quota's GPU). Write the checklist and the choice as an ADR with rejected models | `docs/decisions/ADR-NNNN-base-models.md` | none | todo |
| M3-02.2 | Extraction test set, frozen **first**: about 150 gold sentences (grouped by accession, stratified by form); hash recorded in `data_versions.yaml`; never used for tuning. Note: this is the *extraction* test set, not the outcome held-out set | `extract_test_v1.jsonl` + hash | none | todo |
| M3-02.3 | Training data: remaining gold (train fold) plus distilled examples from a frontier model on candidate sentences with `t0 < 2025-01-01` only; keep an example only if schema-valid and resolvable (dry run through resolver v1), de-duplicate, drop anything in the test set; record counts and cost. Cap and provider per D5 | `train_v1.jsonl` + `train_v1.stats.json` | **[SIDE EFFECT]** paid API calls; approval D5 | todo |
| M3-02.4 | Training script (Hugging Face transformers + peft, fixed seeds, config file), logs config, seed, data versions, commit, metrics and the adapter artifact to W&B; local smoke test on 50 examples first | `src/extract/train/` + Dockerfile + `pyproject.toml` + `uv.lock` + tests | none | todo |
| M3-02.5 | Vertex AI custom jobs: one smoke job (under 15 minutes), then 2-4 runs: 2 base models x (with / without distilled data), rank 16, seed 0. Adapters to the models prefix (D17). Record job ids, GPU type, duration, estimated cost | runs in W&B; Vertex job ids in the log | **[SIDE EFFECT]** GPU spend; approval D10 with a stated cap | todo |
| M3-02.6 | Batch inference with schema-constrained decoding (vLLM or the library chosen in the ADR) over the in-scope candidates (11,130 sentences, plus gold); results cached per accession; throughput and cost recorded | `extractions/<run_id>/propositions.jsonl` (prefix per D17) | GPU spend (small) | todo |
| M3-02.7 | Evaluation on the extraction test set against B0, B1, B1+rules, B2 and the adapted baseline from M2-05: tasks T1-T3 as in the M2-05 protocol plus T4-T6 (horizon kind, tier, proposition field accuracy), which M2-05 did not measure, so the baselines are scored on them here for the first time; schema validity, metric-concept accuracy, by source type (8-K vs 10-K/10-Q); 95% intervals; **all** runs listed, including the failed ones; the hypothesis and the deciding metric written before the runs | `docs/experiments/ms3-extractor.md` | none | todo |
| M3-02.8 | C3.3: state whether multi-GPU is applicable. Expected answer: not needed (7-8B LoRA fits one GPU); write why. Stretch: a 2-GPU data-parallel run if quota allows, documented as a demonstration | paragraph in README / log | GPU spend if demonstrated | todo |
| M3-02.9 | Write-up: which M2-05.8 failure classes the LoRA model fixed, which remain, what the full grid in M4-01 should vary | section in the log | none | todo |

## Acceptance
- Hypothesis (fill in before running): "LoRA improves the hard fields (target period, comparison base, magnitude, basis) over zero-shot with the same schema." Deciding metric: macro field accuracy on the extraction test set with 95% intervals (T6). A result inside the intervals of B2 is reported as "no demonstrated difference".
- Every run has a W&B page with config, seed, data versions, commit, metrics and artifact; a second person reproduces one run's metric within the tolerance written in the log.
- Test set untouched by training and tuning: assert in code that no test `sent_id` is in the training file.
- `uv run --project src/extract pytest tests/extract -q` passes; skipped count quoted.
- Cost table: each job, GPU hours, estimated cost, cumulative vs the approved cap.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | GPU quota is available in time | M3-03.9 answer; otherwise fall back (see Risks) |
| 2 | About 400 gold sentences plus a few thousand distilled examples are enough to see a difference | smoke run learning curves; report if not |
| 3 | The in-scope candidates are the right extraction scope | recall is not measured; read 50 random non-candidate sentences from `sentences.parquet` and count the forward-looking ones; if more than a few, widen to all 145,546 candidates and cost it |
| 4 | Constrained decoding is available for the chosen model/library | ADR checklist item, tested on 20 sentences |
| 5 | Distilled labels are consistent with the guideline | audit 50 distilled examples by hand; report the error rate before training on them |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| D8 models and grid size | which two models; MS3 runs 2-4 vs more | two models, 2-4 runs, full grid in MS4 | the full 36-run grid is the largest GPU spend of the project |
| D5 distillation | provider, cap, number of examples | cap set by the budget owner; start with 2,000 examples | no bulk calls before the cap is written in the work log entry |
| Training period | `t0 < 2025-01-01`; all periods | `t0 < 2025-01-01` | removes any question about 2025+ text in training; the cost is a smaller training set |
| Tracker | W&B (D4) | W&B | decided in M3-03 |

## Risks and fallbacks
- No GPU in time: train a smaller model (for example 1-3B) on the available GPU, or run the smoke job only and document; never block M3-03/M3-05 on this plan (their jobs use the CPU predictor).
- LoRA does not beat zero-shot: that is a result. Report it, keep the baselines in the product path, and use M4-01 to vary rank, data and base model.
- Pretrained models may have seen filings: the extraction task uses no outcomes, but the outcome predictor must never use an LLM's pretrained knowledge of results; evaluate any LLM-based outcome feature only on claims resolved after the model's release (AGENTS.md section 5).
- Spend overrun: stop at the cap; the log records the stop.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
