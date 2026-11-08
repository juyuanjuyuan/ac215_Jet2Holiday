# Model card: outcome predictor v0 (`m3-04-v0:m304_v0_basemacro_20261108_r1`)

Not investment advice. A missed guidance is not an accusation of bad faith.

## What it predicts
- For a company's numeric revenue guidance (a revenue level, or year-over-year growth in percent), at the claim's t0 (EDGAR acceptance time): the distribution of the realized value, as 19 quantiles, and the probability that the guidance is met under resolver v0.
- Target: the realized surprise against the guidance midpoint (percent of the midpoint for levels, percentage points for growth). The API gets the 10%, 50% and 90% quantiles on the claim's own scale (an 80% interval) and p(fulfilled).
- Method: one LightGBM quantile regressor per level 0.05 ... 0.95 (config c1, seed 20261104), split-conformal calibration per claim kind (minimum 30 claims), p read off the calibrated distribution at the claim's threshold.

## Inputs (all public at t0)
- Categorical: quantity, op, doc_type, target_is_fy, sic2, conditionality, universe_source.
- Numeric (base+macro): range_width, horizon_q, n_hedge_hits, hedge_proxy, is_conditional_heuristic, last_rev_yoy, rev_yoy_mean_last4, rev_yoy_std_last8, last_gm, gm_yoy_delta_last, gm_std_last8, n_quarters_history, log_revenue_q, track_n, track_mean_surprise, track_hit_rate, rt_gdp_yoy, rt_bus_inv_yoy, rt_real_pce_yoy, rt_core_pce_yoy, rt_payrolls_yoy, rt_unrate, rt_cpi_yoy, rt_core_cpi_yoy, rt_indpro_yoy.
- Sources: the claim (label store), its sentence and filing context and first-reported XBRL revenue (processed run), the company's earlier development claims resolved before t0, Philadelphia Fed real-time macro vintages available at t0. No price or licensed data.

## Data
- Label store `labels_20261106_r1` (rule `resolve_v0`), processed run `proc_20261104_r1`, extraction runs ext_doc_v1, ext_doc_v1_d25, ext_doc_v1_d25b. Development split only (issued and resolved before 2025-01-01).
- Development claims modelled: 3926 (5 implausible level claims left out).
- Final model: trained on claims resolved before 2024-01-01, calibrated on claims resolved in 2024.
- Predicted: 276 live claims (open, issued from 2025-01-01) and 2501 development claims of 2019-2024 (each from its rolling fold, out of sample). Held-out claims are never read; the API withholds their predictions (ADR-0025).

## Development evaluation (rolling folds, test years 2019-2024)

| n | pinball | MAE | MAE midpoint (B3) | MAE - B3 | 80% coverage | Brier | Brier base rate (B2) | Brier - B2 |
|---|---|---|---|---|---|---|---|---|
| 2501 | 1.804 | 4.278 | 4.633 | -0.355 [-0.525, -0.209] | 0.795 | 0.1613 | 0.1626 | -0.0013 [-0.0115, +0.0082] |

80% coverage by test year: 2019 0.78 / 2020 0.51 / 2021 0.82 / 2022 0.84 / 2023 0.92 / 2024 0.89. Company-clustered 95% intervals.

## Limitations
- The probability shows no skill beyond the base rate on development (the interval of the Brier difference includes zero). On the held-out test, the research t0 candidate (variant base+macro) was worse than the base rate (Brier 0.120 against 0.099; branch `longtimenos/predict-asof-research`, results file 4.9).
- The interval assumes the next year resembles the calibration year; its lowest coverage was 0.51 in 2020.
- For live claims the track-record features stop at the development cutoff: held-out outcomes are not used for model work (AGENTS.md section 5).
- Labels are the label store as published; the research branch's label corrections are not applied.
- Revenue level and growth claims with numeric bounds only; other claims get no model prediction.
