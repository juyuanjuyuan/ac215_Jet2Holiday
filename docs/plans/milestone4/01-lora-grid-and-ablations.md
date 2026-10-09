---
title: Outcome predictor experiments, ablations and candidate freeze
plan_id: M4-01
milestone: 4
stage: predict
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-23
depends_on: [M3-01, M3-03, M3-04]
course_reqs: []
proposal_refs: ["detailed proposal: experiment grid 2 base models x 3 LoRA ranks x 3 seeds, with and without distilled data, 36 runs, 50-70 A100-hours", "detailed proposal MS4: full grid and ablations", "detailed proposal: trainable component 3 variant (b) LoRA backbone with quantile head"]
created: 2026-10-08
updated: 2026-10-09
---

# M4-01 Outcome predictor experiments, ablations and candidate freeze

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).
> The existing filename is retained so earlier work-log links remain valid; this plan no longer schedules extractor training.

## Goal

Select and freeze a supported outcome predictor using development data only, with a small predeclared comparison of model/feature/calibration variants. The ordinary LLM on structured claims remains a reference baseline. No extraction LoRA rank/base-model/distillation grid is run.

## Requirement trace

- Project experiment plan for the sole learned task (ADR-0005). Final held-out evaluation is M4-02, never a selection dataset.
- Compare realized numerical outcomes with XBRL labels; probability and uncertainty metrics supplement numerical prediction metrics.

## Current state (as of 2026-10-09)

- M3-04 will deliver the outcome predictor, chronological development folds and conformal calibration. M2-09 delivers the ordinary LLM outcome baseline; M3-02 delivers inference-only structured claims.
- The old 36-run extractor grid and 50-70 A100-hour estimate are retired. No training run or budget is approved by this plan edit.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-01.1 | Pre-register a compact outcome experiment matrix: simple/quantile models, claim fields only vs plus t0 history, calibration choices, fixed seeds and time-ordered validation. Select by a declared numeric metric such as pinball loss, subject to coverage/minimum-n gates; simpler model breaks ties | `docs/experiments/ms4-predictor-protocol.md` | none | todo |
| M4-01.2 | Run configurations through the existing predictor pipeline; log dataset/split hashes, extraction version, seed, code, targets/units, numerical/probability metrics, time and cost | predictor configs + tracked runs | **[SIDE EFFECT]** Vertex spend under D10 if used | todo |
| M4-01.3 | Execute only the predeclared development runs; record every run including failures; score the cached LLM baseline on the same eligible rows and report release-date exclusions | experiment table | capped compute/API spend | todo |
| M4-01.4 | Analyze performance and uncertainty versus baselines, by family/year with n; distinguish zero-shot/few-shot prediction from trained prediction and preprocessing errors | `docs/experiments/ms4-predictor.md` | none | todo |
| M4-01.5 | Ablations: remove company history, remove prior resolved track record, compare calibration choices. Do not alter target labels or split per variant; prompt experiments use development rows only | ablation table | declared compute budget | todo |
| M4-01.6 | Freeze predictor artifact/hash, training/calibration versions, feature builder, and extraction model/prompt/example/schema hashes. Publish any batch extraction/label-store updates create-only before M4-02; freeze LLM outcome baseline configuration too | `data_versions.yaml`, model card, immutable manifests | **[SIDE EFFECT]** publication; D17 approval | todo |
| M4-01.7 | Former predictor variant relying on an extractor-trained LoRA backbone cut: that backbone is absent under ADR-0005. A future text-aware outcome model needs its own spec and compares against the structured predictor on the same target | historical task id retained | none | cut |

## Acceptance

- Every comparison uses declared development folds and actual XBRL numerical labels; outcome-heldout never used for choices.
- Candidate hashes include preprocessing version so results are attributable to one pipeline.
- Report numerical loss, coverage/width and available probability calibration; LLM point estimates are not presented as calibrated probabilities.
- Local reproduction from manifests meets recorded tolerances; no hidden runs or silently altered label definitions.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Development sample supports the comparison | counts/intervals by family and chronological fold |
| 2 | Predictor pipeline can reproduce configuration | M3-03 command and tolerance |
| 3 | LLM baseline has eligible post-release outcomes | model release filter and comparison-set manifest |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Experiment size | small declared set; larger tuning search | small set supported by n and D10 | no inherited 36-run requirement |
| Text-aware outcome model | add later; retain structured model | structured model for this plan | no reuse of canceled extractor training |

## Risks and fallbacks

- Too few rows to distinguish variants: report no demonstrated improvement and retain the simpler baseline.
- A change in extraction alters labels/features: publish a new version and repeat development validation before final freeze.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-09 | juyuanjuyuan (Codex; team decision reported by owner) | modify | ADR-0005: outcome prediction is the only learned task; extraction uses LLM few-shot inference. Preserve existing implementation and evaluate preprocessing quality separately. |
