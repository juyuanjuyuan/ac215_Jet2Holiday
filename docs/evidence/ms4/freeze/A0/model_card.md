# Model card: outcome predictor v0 (`m3-04-v0:m401_A0_frozen_20261121_r1`)

Not investment advice. A missed guidance is not an accusation of bad faith.

## What it predicts
- For a company's numeric revenue guidance (a revenue level, or year-over-year growth in percent), at the claim's t0 (EDGAR acceptance time): the distribution of the realized value, as 19 quantiles, and the probability that the guidance is met under resolver v0.
- Target: the realized surprise against the guidance midpoint (percent of the midpoint for levels, percentage points for growth). The API gets the 10%, 50% and 90% quantiles on the claim's own scale (an 80% interval) and p(fulfilled).
- Method: one LightGBM quantile regressor per level 0.05 ... 0.95 (config c1, seed 20261104), split-conformal calibration per claim kind (minimum 30 claims), p read off the calibrated distribution at the claim's threshold.

## Inputs (all public at t0)
- Categorical: quantity, op, doc_type, target_is_fy, sic2, conditionality, universe_source.
- Numeric (base): range_width, horizon_q, n_hedge_hits, hedge_proxy, is_conditional_heuristic, last_rev_yoy, rev_yoy_mean_last4, rev_yoy_std_last8, last_gm, gm_yoy_delta_last, gm_std_last8, n_quarters_history, log_revenue_q, track_n, track_mean_surprise, track_hit_rate.
- Sources: the claim (label store), its sentence and filing context and first-reported XBRL revenue (processed run), the company's earlier development claims resolved before t0. No price or licensed data.

## Data
- Label store `labels_20261120_r6` (rule `resolve_v4`), processed run `proc_20261120_r1`, extraction runs ext_doc_v1, ext_doc_v1_d25, ext_doc_v1_d25b. Development split only (issued and resolved before 2025-01-01).
- Development claims modelled: 3959 (5 implausible level claims left out). 101 of them withdrawn: not fulfilled in every probability metric (ADR-0035); in the value model and the value metrics with their reported value when it was public before 2025-01-01 (92 claims; decision D-2 as changed on 2026-11-21).
- Final model: trained on claims resolved before 2024-01-01, calibrated on claims resolved in 2024.
- Predicted: 274 live claims (open, issued from 2025-01-01) and 2529 development claims of 2019-2024 (each from its rolling fold, out of sample). Held-out claims are never read; the API withholds their predictions (ADR-0025).

## Development evaluation (rolling folds, test years 2019-2024)

| n | pinball | MAE | MAE midpoint (B3) | MAE - B3 | 80% coverage | Brier | Brier base rate (B2) | Brier - B2 |
|---|---|---|---|---|---|---|---|---|
| 2529 | 1.853 | 4.383 | 4.624 | -0.241 [-0.447, -0.063] | 0.800 | 0.1672 | 0.1710 | -0.0038 [-0.0110, +0.0021] |

80% coverage by test year: 2019 0.81 / 2020 0.51 / 2021 0.82 / 2022 0.93 / 2023 0.84 / 2024 0.85. Company-clustered 95% intervals.

RMSE 8.233 (B3 8.502, B4 8.326). B4 prior surprise (M2-09; the midpoint for the 7% of claims with fewer than 2 earlier resolved claims of the company and kind): MAE 4.674, MAE - B4 -0.292 [-0.455, -0.145]. ECE of p (10 bins) 0.041 (B1 0.216, B2 0.026).

## Limitations
- The probability shows no skill beyond the base rate on development (the interval of the Brier difference includes zero). On the held-out test, the research t0 candidate (variant base+macro) was worse than the base rate (Brier 0.120 against 0.099; branch `longtimenos/predict-asof-research`, results file 4.9).
- The interval assumes the next year resembles the calibration year; its lowest coverage was 0.51 in 2020.
- For live claims the track-record features stop at the development cutoff: held-out outcomes are not used for model work (AGENTS.md section 5).
- Labels are the label store as published; the research branch's label corrections are not applied.
- Revenue level and growth claims with numeric bounds only; other claims get no model prediction.
