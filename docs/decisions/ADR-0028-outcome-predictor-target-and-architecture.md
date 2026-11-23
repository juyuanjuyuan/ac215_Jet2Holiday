# ADR-0028: The outcome predictor's target and architecture (D8): quantile LightGBM on the surprise against the guidance midpoint, with split-conformal intervals per claim kind

- Status: accepted. For the served probability, its display rule (the base rate while p does not beat it) is replaced by
  ADR-0041's addendum of 2026-11-18 (accepted 2026-11-23): the dynamic probability is shown at every horizon, next to the base rate.
- Date: 2026-11-11
- Raised by: longtimenos (M3-04 owner), in `docs/worklog/longtimenos/1111.md` (M3-04.1); D8 in the roadmap decision register
- Decided by: the team, relayed by longtimenos on 2026-11-11 ("m3-04 我们觉得比较合理，如果你也觉得这个做法完全没问题，那就这样": the team
  finds the M3-04 approach reasonable). The M3-04 agent session found no conflict with AGENTS.md sections 5 and 6; the limits it found
  are under Consequences. Every M3-04 decision is the whole team's (team decision 2026-10-29). PR #123 added this ADR;
  longtimenos merged it on 2026-11-11 without a teammate's review (the owner's decision), so no teammate has confirmed the text
  on GitHub. The whole team confirmed the text on 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`).

## Context
- D8 asks for the outcome predictor's architecture. M3-04.1 also asks for its target, inputs, probability, interval level, minimum
  support, deciding metrics and baselines, to be fixed "before experiments".
- D8 stayed open while v0 was built. v0 (PR #113) froze its specification from the local exploration on development folds (branch
  `longtimenos/predict-asof-research`, results file sections 4.1-4.2) before the label-store runs.
- That specification is in service:
  - published as `m304_v0_base_20261108_r1`;
  - served by the API (M3-05, contract 1.1.0);
  - trained on Vertex AI (PR #116).

  This ADR writes it down; no model changes.
- Development evidence, 2,501 claims of 2019-2024 (`docs/experiments/ms3-predictor.md`):
  - the median beats the guidance midpoint: MAE - B3 -0.256 [-0.459, -0.083];
  - 80% coverage is 0.801 pooled, but 0.49 in 2020;
  - p(fulfilled) does not beat the base rate (Brier - B2 -0.0035 [-0.0105, +0.0032]), and its ECE is 0.032 against B2's 0.022.

## Options
1. **Target:**
   - (a) the realized value or growth itself;
   - (b) the realized surprise against the guidance midpoint, in units per claim kind;
   - (c) the binary verdict only. The plan rules this out ("no binary-label-only substitution").
2. **Architecture:**
   - (a) quantile gradient boosting (LightGBM);
   - (b) linear quantile regression;
   - (c) a fine-tuned LLM for numerical outcomes. This is out of the MS3 scope and budget (ADR-0005; ADR-0026: CPU only).

   M3-04.3 compared (a) and (b) on the same folds (`docs/experiments/ms3-predictor.md`, "Variants"). The linear model's pooled MAE is
   5.797 against 4.377, from extreme predictions on a few claims.

## Decision
| Item | Decision |
|---|---|
| Target | Option 1(b): the realized surprise against the guidance midpoint, in percent of the midpoint for revenue levels and in percentage points for year-over-year growth. Each claim's threshold (the surprise at which the verdict flips) is in the same units. |
| Claims | Numeric revenue claims of the level and growth kinds. Other claims are counted and get no prediction. |
| Inputs | Variant `base` of `src/predict/features.py`. All inputs are public at t0, checked by `dataset.assert_point_in_time`: the claim, its wording, first-reported XBRL history, and the company's track record on development claims resolved before t0. No text model, price data or licensed data. `base+macro` stays a research variant until D23 is decided and an ADR covers its source (Philadelphia Fed real-time data). |
| Model | Option 2(a): one LightGBM quantile regressor per level 0.05 ... 0.95 (config c1, seed 20261104). |
| Interval | Split-conformal (CQR) calibration per claim kind, on the claims resolved in the year before the test year. The 80% interval is q0.10-q0.90. The exchangeability assumption is stated next to every result. |
| Minimum support | 30 calibration claims for a kind, else the pooled calibration, else `insufficient_support` (no prediction). |
| Probability | p(fulfilled) is read off the calibrated distribution at the claim's threshold, within [0.025, 0.975], and is evaluated against the base rate. The product shows the development base rate with its interval and n, as contract 1.1.0 does. It does not show p while p does not beat the base rate on development. |
| Deciding metrics | Numeric: MAE of the median against B3 (the guidance midpoint), and RMSE. Interval: 80% coverage, pooled and by year, and width. Probability: Brier against B2 (the base rate), and ECE. Company-clustered 95% intervals. |
| Baselines | On the same claims: B1 always fulfilled, B2 the base rate, B3 the guidance midpoint, B4 the prior surprise (M2-09), and the linear quantile model (M3-04.3). The zero-shot LLM is compared only in M4-02 (team decision 2026-10-17, ADR-0013). |
| Evaluation | Rolling folds 2019-2024: train on claims resolved before Y-1, calibrate on claims resolved in Y-1, test on claims issued in Y. Development only; the held-out set is read only in the final evaluation. |

## Consequences
- The target, model family, interval level, probability rule and metrics are fixed for M3-03's pipeline, the API's prediction table
  (ADR-0021 decision 7) and the model card. Changing any of them needs a new ADR.
- Limits that every result must show (development):
  - **Probability:** p does not beat the base rate, so the product shows the base rate.
  - **Interval:** coverage holds only when the next year resembles the calibration year (2020: 0.49). Adaptive conformal inference
    (M3-04.5) did not fix this, so coverage is reported by year.
  - **Numeric forecast:** it beats the guidance midpoint by a small margin.
- **Compute (C3.3):** one CPU machine. The statement in `deploy/vertex/README.md` stands.
- **MS4:** M4-01 compares other architectures against this one on the same target and folds.

## Rollback plan
The decided specification is the model in service. Changing it takes three steps:
1. a new ADR;
2. a new model run id, published create-only;
3. a new API image.

The current run stays readable in GCS.
