---
title: One-time evaluation of the frozen candidates on claims issued from 2025-01-01
plan_id: M4-02
milestone: 4
stage: eval
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-25
depends_on: [M4-01, M3-04, M3-01]
course_reqs: []
proposal_refs: ["team proposal MS4: test on claims issued since 2025; compare with existing models", "detailed proposal: Evaluation table, leakage-safe splits, baselines"]
created: 2026-10-08
updated: 2026-10-08
---

# M4-02 Held-out evaluation

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
Each layer is evaluated separately on claims issued from 2025-01-01, once per frozen candidate, against the required baselines, with sample sizes and intervals, and with a log that proves nothing was tuned on it.

## Requirement trace
- Project (no course item): team extension. AGENTS.md sections 5 and 6 item 6: "Touching the held-out test set for anything except the final evaluation" is ask-first. `skills/3-model-experiment.md` 3.2, 3.3, 3.6.
- Required baselines: base rate per metric family; FinBERT-FLS plus rules; zero-shot LLM with the same schema; for the text-aware predictor the structured-feature predictor. Pretrained LLMs are evaluated only on claims resolved after their release.

## Current state (as of 2026-10-08)
- No held-out evaluation has been run and `split.py` (M3-01.6) will make access require `final_evaluation=True`.
- Size: 186 tier-3 revenue sentences have `t0` from 2025-01-01 (including the 2026 claims that are live), before de-duplication and before dropping those not yet resolved. The held-out set is small: this plan reports intervals and treats a null result as a result.
- Data cut-off of the current raw layer: latest filing `t0` 2026-09-24 (`docs/STATUS.md`).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-02.1 | Write the evaluation protocol and commit it **before** any held-out access: candidate list (names and hashes from M4-01.6 and M3-04), metrics per layer, baselines, breakdowns, how intervals are computed, the exact data cut-off (processed run id, label-store version), the list of strategy variants M4-04 will use (if D12 is go), and how claims with unresolved horizons are handled | `docs/experiments/ms4-heldout-protocol.md` | none | todo |
| M4-02.2 | Build the evaluation set: label store rows with split `heldout` (issued 2025-01-01 to the cut-off, outcome reported by the cut-off); claims issued in 2026 whose horizon has not passed are `live`, not test data. Claims whose outcome arrives after this cut-off are not added to this set; per D13 they form the separate prospective set reported in M5-05 | evaluation set manifest (count, hash) | none | todo |
| M4-02.3 | Evaluation harness with one entry point that sets `final_evaluation=True`, writes an access log (who, when, candidate hashes, commit) to `runs/` and to the repo (`docs/experiments/ms4-heldout-access.log`), and refuses a second run for the same candidate hash without a new ADR | `src/eval/heldout.py` + tests | writes to `runs/` | todo |
| M4-02.4 | Extraction layer: span / field metrics for the frozen adapter and each baseline on held-out sentences that have gold labels (the held-out gold subset is small: if none exists, label a sample of about 100 held-out sentences with the M2-04 procedure **after** the freeze and report that) | table | people-hours | todo |
| M4-02.5 | Resolution layer: agreement of automatic verdicts with a stratified human audit on held-out claims, by tier | table | people-hours | todo |
| M4-02.6 | Prediction layer: Brier score with Murphy decomposition, reliability diagram, ECE; against the base rate (perfect reliability, zero resolution) and the structured model; by family and by year; sample sizes | table + figures | none | todo |
| M4-02.7 | Validity layer: empirical conformal coverage and interval width overall, by family, by year; show degradation in shift periods instead of hiding it; report the share of "insufficient support" | table + figures | none | todo |
| M4-02.8 | Existing-model comparison: FinBERT-FLS plus rules and the zero-shot LLM on the same schema, limited for LLMs to claims resolved after their release date (state the dates); results next to the LoRA candidate | table | API spend if the zero-shot run is repeated (D5) | todo |
| M4-02.9 | Write-up: what the numbers support and do not; every variant listed; limitations (small n, 50 firms, period); the exact commands and run ids to reproduce | `docs/experiments/ms4-heldout.md` | none | todo |

## Acceptance
- The protocol commit is older than the first line of the access log; the access log has one entry per frozen candidate.
- Every table shows n and an interval. No metric is shown for a cell with fewer than the stated minimum n; it shows "insufficient".
- A reader can rerun `python -m src.eval.heldout --candidate <hash>` only by passing the explicit flag and gets the same numbers within tolerance (the access refusal is demonstrated once).
- Baselines are computed on the identical claim set.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | Enough held-out claims have resolved (outcome reported) by the cut-off | label-store counts by split and verdict |
| 2 | Nobody (including previous milestones' scripts) has loaded held-out rows | `grep -rn "heldout\|final_evaluation" src/ scripts/`; the access log; the W&B filter on split |
| 3 | A held-out gold subset exists or can be labelled in 2 days | M2-04 counts by `t0`: the seed set is stratified by year, so it contains some 2025 sentences (check `seed_strata.json`) |
| 4 | LLM release dates are known for the zero-shot baseline model | provider documentation; state in the table |
| 5 | The cut-off is the same for all layers | protocol file |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| D13 prospective claims | report separately; merge into the test | separate | merging changes what the 2025+ set means after the fact |
| Minimum n per cell | 10; 20; 30 | 20 | decides which breakdowns are shown |
| Interval method | bootstrap by company; by accession | by company (claims within a firm are correlated) | wider and more honest |
| Second look | allow a rerun after a bug fix; none | allowed only with an ADR and a new candidate hash | prevents quiet iteration on the test |

## Risks and fallbacks
- The held-out set is too small to separate candidates from baselines: that is the result; keep the baseline comparison and report the intervals.
- A bug found after the evaluation: record it; fix it; a rerun needs the ADR; both results are reported.
- LLM baselines contaminated by outcome knowledge: use only claims resolved after the model's release date; if that leaves too few, say so rather than including them.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
