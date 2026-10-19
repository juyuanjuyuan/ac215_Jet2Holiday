# ADR-0014: MS2 baseline requirement met by rule-based baselines on development and the LLM baseline on the held-out test

- Status: accepted
- Date: 2026-10-18
- Raised by: ewu18, in `docs/worklog/ewu18/1018.md` (entry "Record the TF answer on the MS2 baseline (D1)"); D1 in the roadmap
- Decided by: the TF (Peter), email reply of 2026-10-18

## Context
- The MS2 course page asks to "train or adapt a baseline model" with scripts, datasets, key hyperparameters, model versions and early
  results (C2.5). It does not say whether rule-based baselines count.
- M2-09 scores four rule-based baselines on development (always fulfilled, base rate per metric family, guidance midpoint, prior
  surprise; time-ordered folds 2018-2024). The pretrained-LLM baseline (gpt-oss-120b and gpt-oss-20b, ADR-0013) cannot be scored on
  development without outcome leakage, so it is frozen and scored once on the held-out test in M4-02.

## Options
1. Keep this setup if the TF accepts it.
2. Add a minimal fitted outcome model on the same development folds before submission (M2-09.6 contingency).

## Decision
Option 1. Asked "Would this setup (rule-based baselines on development, the LLM baseline on the test set only) meet the MS2 baseline
requirement?", the TF answered: "Yes! This setup looks good to me." (email, 2026-10-18). M2-09.6 adds no fitted model.

## Consequences
- D1 is decided for the baseline question. MS2 evidence for C2.5 is the M2-09 protocol, code, run log and baseline table.
- The trained predictor (M3-04) remains the first learned model; the TF asked earlier to see its iteration process.

## Rollback plan
If a later TF or rubric statement contradicts this, activate M2-09.6 (fitted regression on the same folds) and record the new answer here.
