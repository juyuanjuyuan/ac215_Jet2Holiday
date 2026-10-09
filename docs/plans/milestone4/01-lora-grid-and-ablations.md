---
title: The 36-run LoRA comparison grid, ablations and the freeze of candidates
plan_id: M4-01
milestone: 4
stage: extract
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-23
depends_on: [M3-02, M3-03]
course_reqs: []
proposal_refs: ["detailed proposal: experiment grid 2 base models x 3 LoRA ranks x 3 seeds, with and without distilled data, 36 runs, 50-70 A100-hours", "detailed proposal MS4: full grid and ablations", "detailed proposal: trainable component 3 variant (b) LoRA backbone with quantile head"]
created: 2026-10-08
updated: 2026-10-08
---

# M4-01 LoRA grid and ablations

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
The comparison grid is run (or its pre-declared reduced version), every run is reported, a candidate extractor is selected by a rule written before the runs, and the frozen candidate (adapter hash, base model, config, data versions) is recorded so M4-02 can evaluate it exactly once.

## Requirement trace
- Project only (no course item): team extension. `skills/3-model-experiment.md` 3.1, 3.3, 3.5, 3.7: state the experiment first, report every variant tried, never tune on the test set, explicit seeds, approval before GPU time beyond a smoke test.
- AGENTS.md section 5: "The held-out set is not used for model or hyperparameter selection; report every variant you tried, not only the best."

## Current state (as of 2026-10-08)
- Nothing exists. M3-02 delivers the training script, the smoke run, 2-4 runs, the frozen extraction test set (M3-02.2), the training data and the evaluation harness; M3-03 delivers the Vertex job spec and the pipeline with a LoRA component.
- Budget estimate in the proposal: roughly 10,000 examples per run, 1-2 A100-hours each, 50-70 GPU-hours for 36 runs. With a few thousand distilled examples (M3-02.3) the real cost is probably lower; M3-02's measured cost per run replaces this estimate.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-01.1 | Pre-register the grid and the selection rule in the repo **before** running: factors (2 base models x LoRA rank {8, 16, 32} x seeds {0, 1, 2} x distilled data {off, on} = 36 runs), the metric that decides (macro field accuracy on the extraction test set, same as M3-02), the tie-break (smaller rank, then lower variance across seeds), and the reduced grid if budget or quota force it (for example 12 runs: rank 16, 3 seeds, 2 models x data on/off) | `docs/experiments/ms4-grid-protocol.md` | none | todo |
| M4-01.2 | Run matrix as code: a single config generating the 36 (or 12) run specs; the Vertex pipeline from M3-03.6 launches them with a concurrency limit; each run logs to W&B with the M3-03 contract; failed runs are retried with the same seed and listed | `deploy/vertex/grid.yaml` | **[SIDE EFFECT]** GPU spend; approval D10 with a cap and a stop rule | todo |
| M4-01.3 | Run the grid; track GPU hours and cost per run against the cap; stop when the cap is hit and report what ran | W&B group; `docs/experiments/ms4-costs.md` | GPU spend | todo |
| M4-01.4 | Analysis: per-factor effects (rank, base model, distilled data) with seed variance; full table of all runs; deltas to the M2/M3 baselines with intervals; a note on any run excluded and why | `docs/experiments/ms4-extractor-grid.md` | none | todo |
| M4-01.5 | Ablations beyond the grid, small and declared: constrained decoding on / off; context sentences (previous / next) on / off; training only on press releases vs all sources | rows in the same report | small GPU | todo |
| M4-01.6 | **Freeze**: apply the pre-registered rule; record the chosen adapter (hash), base model, config, seed set, training data version, extraction test set hash and the W&B run ids in `data_versions.yaml`; run batch extraction (cached per accession) over the full in-scope set with the frozen adapter; publish the extractions and the label-store update create-only (D17). No further changes to the extractor without a new ADR | `models/<run_id>/`, `extractions/<run_id>/`, label store version | **[SIDE EFFECT]** bucket writes; GPU spend for inference | todo |
| M4-01.7 | Stretch: variant (b) of the outcome predictor, the LoRA backbone with a quantile head over the claim text and context, trained on development data only, compared with the structured model of M3-04 on the development test block. Hypothesis: hedged language predicts shortfalls beyond what the numeric predicate says | `src/predict/text_model.py`, rows in `docs/experiments/ms4-predictor.md` | GPU spend | todo |

## Acceptance
- Protocol file is committed before the first grid run (compare `git log` dates).
- All runs (including failed ones) are listed with seed, config, metrics, cost; the selected candidate follows the written rule.
- The frozen candidate record exists and the extraction test set was not in any training file (assertion output attached).
- Cost table totals match the Vertex billing export within a stated tolerance.
- The report states what the grid could and could not separate (intervals overlapping = no demonstrated difference).

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | GPU quota allows parallel runs | M3-03.9 answer; the quota page |
| 2 | M3-02's measured cost per run times 36 fits the approved cap | M3-02 cost table |
| 3 | The extraction test set (about 150 sentences) is large enough to separate configurations | report intervals; if too wide, say the grid is exploratory |
| 4 | Distilled data is ready and audited | M3-02.3 and its 50-example audit |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Full or reduced grid | 36 runs; 12 runs | decide by cost per run from M3-02 and quota | a reduced grid is fine if declared; a quietly dropped run is not |
| Selection metric | macro field accuracy; harmonic mean with schema validity | macro field accuracy, schema validity as a constraint (>= 0.99) | changes the winner; fixed before running |
| Seeds | 3; 5 | 3 | variance estimates are rough at 3 |
| Variant (b) | do it; leave to the final report | stretch only | needs GPU time after the freeze |

## Risks and fallbacks
- Quota or budget forces a smaller grid: use the reduced grid and say so in the slides and report; do not change the selection rule after seeing results.
- Seeds that differ only slightly produce a spurious winner: the tie-break and the reporting of all runs guard against that.
- A good adapter that fails the downstream resolver (schema-valid but wrong periods): the frozen candidate must also be spot-checked by the resolver audit sample (M3-01.9 procedure, 50 extractions).

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
