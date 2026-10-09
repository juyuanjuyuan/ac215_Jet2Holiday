# ADR-0005: Outcome prediction is the only learned task

- Status: accepted
- Date: 2026-10-09
- Raised by: juyuanjuyuan; `docs/worklog/juyuanjuyuan/1009.md`
- Decided by: project owner, reporting the team's discussion in the Codex chat on 2026-10-09 and requesting the plan changes.

## Context

The proposals and old MS3/MS4 plans trained an extractor and an outcome predictor. The team now wants one learning task: predict the later financial result of a structured claim. Extraction can use a pretrained LLM with few-shot examples. Open PR #14 contains useful B0/B1 preprocessing checks, proposition schema v0 (ADR-0004 proposed) and tests; this decision preserves that work.

## Options

1. Train extraction and prediction models, including the original LoRA/distillation grid.
2. Use LLM few-shot extraction as preprocessing and train only the outcome predictor; use an ordinary LLM consuming structured claims as an initial outcome baseline.

## Decision

Option 2. No extractor weight training, FinBERT adaptation, frontier-model training-data distillation, extractor adapters or extractor GPU training grid. Human examples/audits support prompt construction and quality checks. Outcome targets are later first-reported XBRL realized values (or a declared realized-minus-threshold transformation); LLM predictions are not labels. Model family for the trained outcome predictor remains a plan decision; no mandatory outcome LLM fine-tuning is introduced by this ADR.

MS2 begins with ordinary LLM outcome inference/evaluation (M2-09); MS3 supplies trained outcome prediction and tracked Vertex jobs. The MS2 course page, checked 2026-10-09, requests training/adaptation but does not say whether prompt adaptation qualifies. D1/M2-08.1 must record the TF answer. A minimal fitted outcome baseline is a contingency if required, not an automatic obligation or a reason to restore extractor training.

## Consequences

- M3-02 becomes few-shot batch extraction; M4-01 becomes outcome experiments and freeze; M3-03/M5-03 train and retrain only the predictor. Stable plan/task ids and legacy filenames preserve historical references; canceled tasks are explicitly cut.
- Separate extraction and outcome LLM configs/caches/budgets. Freeze provider/model, prompts, example ids, schema and input hashes; a prompt change creates a new extraction version.
- Keep proposition schema v0, source provenance, resolver audits, leakage tests, issue-date split/purge, verdicts, universe and metric scope. Outcome LLM evaluation still obeys the post-model-release rule in AGENTS.md.
- No new GCS prefix, schema field, paid provider, quota or resource is authorized here. D5, D10 and D17 approvals remain separate.
- The original MS1 proposal files remain historical; `docs/requirements/README.md`, architecture and STATUS point to this accepted scope update. No trained extractor is an active prerequisite even when legacy playbooks mention one.
- PR #14's M2-05 plan/status evidence must be reconciled when merging; do not overwrite completed tasks or reintroduce M2-05.7.

## Rollback plan

A later team-approved ADR can restore an extractor training experiment with its own dataset, budget and independent evaluation. Earlier raw/processed data and inference caches remain intact; no bucket object is changed by this decision.
