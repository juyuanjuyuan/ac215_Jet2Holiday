# ADR-0047: Promotion gate for a retrained outcome predictor (M5-03)

- Status: accepted 2026-11-23 (proposed by longtimenos (agent session) the same day), before any automated run
- Date: 2026-11-23
- Raised by: longtimenos, plan tasks M5-03.1 and M5-03.2 (`docs/worklog/longtimenos/1123.md`, "M5-03")
- Decided by: longtimenos (M5-03 owner), 2026-11-23 (terminal)
- Related: ADR-0028 (the predictor), ADR-0005 (the held-out set is used once), ADR-0026 (the Vertex AI budget and rules), D17 (the
  `models/` prefix), the M4-01 protocol's section 6 (`docs/experiments/ms4-predictor-protocol.md`), the M3-03 evaluate gate
  (`src/predict/steps.py`)

## Context
- C5.3 asks that a retrained model deploy only if it meets thresholds written down beforehand. M5-03.1 asks for them before any
  automated run.
- The Vertex AI pipeline (M3-03) trains the t0 predictor and checks it against baselines only (`steps.evaluate`: MAE of the median no
  worse than B3, pooled 80% coverage in [0.75, 0.85], Brier no worse than B1). It never compares a candidate with the model in
  service.
- The M4-01 protocol compares candidates with A0 on the same development folds: paired pinball, coverage by year, MAE against B3.
- A retrain follows a new label run (M5-04) or a code change. Development claims (issued and resolved before 2025-01-01) change only
  when a label run changes them.

## Decision
1. **Same claims.** The current model's specification (its `run.json`: candidate, seed, withdrawn handling) is rerun
   `--evaluate-only` on the candidate's label file at the candidate's commit. Both models' development predictions on the rolling
   folds 2019-2024 are paired by claim (`read_split` development rows only). At least 2,000 claims are paired.
2. **The M3-03 evaluate gate still holds:** MAE of the median no worse than B3; pooled 80% coverage within [0.75, 0.85]; Brier no
   worse than B1.
3. **Non-inferior value forecast.** The paired pooled pinball difference (candidate minus current, mean over the 19 levels) has a
   company-clustered 95% interval (1,000 draws, bootstrap seed 20261104). Its upper end is at most +0.05, about 2.7 % of A0's 1.8803
   on `labels_20261123_r2`.
4. **Coverage by year.** No test year's 80% coverage is more than 0.05 below the current model's. This is the M4-01 protocol's gate.
5. **Probability.** The paired Brier difference is reported, not gated: group A's probability is not the one served (ADR-0041's
   addendum of 2026-11-18).
6. **Pointer.** A passing candidate is exported create-only under its run id. Then a pointer object is written create-only:
   `gs://claimledger/models/_pointers/predictor/<UTC time>_<run id>.json`. It names the run id, the model version, the label file's
   sha256, the gate file's sha256 and the pointer it replaces.
   - The newest pointer names the model in service. A rollback is a new pointer naming an earlier run.
   - A failing candidate stops the pipeline before the export. Its `gate.json` with the reasons stays in the pipeline's run
     directory (`runs/vertex_pipelines/`).
7. **The held-out split is never read** by the gate. Its run records the held-out access log before and after and stops if the log
   changes.
8. The thresholds live in `src/predict/config/promotion.yaml`. They change only through a new ADR, never to let a candidate pass.

## Consequences
- The first pointer names the current frozen A0 (`m401_A0_frozen_20261123_r1`), written with `promote --first` and no gate. There is
  no earlier model to compare with.
- The serving path reads the model the newest pointer names: `serve.py t0` and then the API bundle.
- Limit: the current model is rerun at the candidate's commit. If a code change alters the current specification's own predictions,
  the gate compares two specifications at the new code. The current model's stored metrics sit next to the rerun's in `gate.json`, so
  the shift is visible.

## Rollback plan
Write a pointer naming the earlier run. Nothing in `models/` is deleted.
