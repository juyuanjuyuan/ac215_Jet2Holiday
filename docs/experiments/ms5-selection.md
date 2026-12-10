# MS5 selection-correction tables: development and held-out claims (M5-05.4)

How far is the fulfilment rate of the claims we can score from the rate of all the claims companies make? This repeats the M4-03 tables
(`docs/experiments/ms4-selection.md`, methods in `src/selection/README.md`). It runs on the cut-off label run `labels_20261207_r1` in two
parts:
- once on development claims (issued before 2025-01-01);
- once on the held-out claims (issued from 2025-01-01, outcomes up to 2026-12-07), under the frozen protocol `ms5_selection_v1`
  (`docs/experiments/ms5-selection-protocol.md`).

The tables describe the claims; nothing selects a model. Work log: `docs/worklog/longtimenos/1210.md`, entry "M5-05.4".

Not investment advice. A miss is not an accusation of bad faith.

## 1. Results (revenue, directional verdict of ADR-0027)

| Estimate | Development (2016-2024) | Held-out (2025-2026) | Assumption |
|---|---|---|---|
| Population N (tier >= 1) | 11,564 (221 companies) | 2,071 (125 companies) | |
| Scored | 7,222 (62.5%) | 1,109 (53.5%) | |
| Checkable, outcome not observed | 99 | 2 | |
| Cannot be verified by this method | 4,243 (36.7%) | 960 (46.4%) | |
| Naive rate (scored claims) | 87.2% [86.5, 88.0] | 89.2% [87.2, 90.9] | none; describes the scored claims only |
| Ladder extrapolation | 87.0% | 88.8% | within a tier, unscored claims come true as often as scored ones; monotone across tiers |
| IPW, logistic | 87.1% [85.1, 88.9] | 89.2% [85.1, 93.3] | checkable claims only; missing at random given tier, basis, form, section, issue year and quarters ahead; untestable |
| IPW, boosting | 87.0% [85.0, 88.9] | 89.0% [85.0, 93.0] | as IPW, logistic |
| Worst-case bounds, all N | 54.5%-92.0% | 47.8%-94.2% | none |
| Worst-case bounds, checkable claims | 86.1%-87.4% | 89.0%-89.2% | none |
| Monotone bounds, all N | 54.5%-87.2% | 47.8%-89.2% | unscored claims come true no more often than scored ones |
| Rate at Gamma = 2 | 83.5% | 85.1% | the odds that an unscored claim came true are the scored odds divided by 2 |

Intervals are 95%: Wilson for the naive rate, a company bootstrap (300 resamples) for IPW.

**Ladder, held-out** (tier 3 is the most specific):

| Tier | Claims | Scored | Rate (95%) |
|---|---|---|---|
| 1 | 30 | 12 | 50.0% [25.4, 74.6] |
| 2 | 176 | 75 | 77.3% [66.7, 85.3] |
| 3 | 1,865 | 1,022 | 90.5% [88.6, 92.2] |

The trend across tiers is positive (Cochran-Armitage z = 5.51; development 10.90).

**By issue year, held-out:**

| Year | N | Scored | Naive | Cannot be verified |
|---|---|---|---|---|
| 2025 | 1,376 | 840 | 88.8% | 38.8% |
| 2026 | 695 | 269 | 90.3% | 61.3% |

## 2. What this shows

- **The held-out result repeats the development result.** Specific guidance comes true more often, and reweighting by what we observe
  barely moves the rate.
- **IPW cannot help on the held-out claims.** Only 2 checkable claims lack an outcome, so IPW equals the naive rate up to rounding. The
  gap that matters is the claims this method cannot verify: 46.4% of N. Most of them, 832 of 960, are non-GAAP claims (missing reasons:
  `docs/evidence/ms5/selection/heldout/missing_reasons.parquet`). Only the bounds speak to them, and the worst-case bounds are wide:
  47.8%-94.2%.
- **2026 claims are less often verifiable** (61.3% cannot be verified). Many of their outcomes are not reported yet, and a claim not yet
  reported is outside N.
- **The development rerun is unchanged.** On `labels_20261207_r1` every development table is identical, byte for byte, to M4-03's on
  `labels_20261124_r1`, because the development rows did not change.

## 3. Records and reproduction

- Development: `docs/evidence/ms5/selection/development/` (CSV, `summary.md`, `diagnostics.json`).
  `PYTHONPATH=. uv run --project src/selection python -m src.selection.run --labels <labels_20261207_r1>/labels.parquet --out-dir <dir>`.
- Held-out: `docs/evidence/ms5/selection/heldout/` (`run.json` and the tables as parquet). Ledger:
  `gs://claimledger/runs/heldout/ms5_selection_v1/selection/attempt_1.{start,result}.json`. Frozen code `98ca2083`, protocol commit
  `52e33242`, one attempt, status `ok`. The access log grew by one line (31,926 held-out rows read).
  `PYTHONPATH=. uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms5_selection.yaml --candidate selection --labels <labels_20261207_r1>/labels.parquet --out <dir>`.
- Numbers S9-S14 in `docs/report/numbers.md`.
