### The corrected family

| Strategy | Family | Kind | Search estimate | Search t | Confirm estimate | Confirm 95% interval | Confirm t | n, or days (long/short held) | p, one-sided | Holm p | BH p | Reading |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| `verdict2_nonheadline_base_rate` | after_verdict | slope | -0.009876 | -3.17 | -0.000670 | -0.007161 to +0.005820 | -0.20 | 3610 | 0.4195 | 0.4195 | 0.4195 | contradicted |

Strategies in the family: 1; replicated: 0; contradicted: 1; inconclusive: 0; signal changes with later data: 0; not checked: 0; of all these, confirmation runs that failed: 0.

### Outside the family (a seen result, a placebo or the reference line): no correction and no verdict

| Strategy | Family | Kind | Search estimate | Search t | Confirm estimate | Confirm 95% interval | Confirm t | n, or days (long/short held) | p, one-sided | Reading |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---|
| `ref_claim_p_within_family` | reference | slope | -0.002638 | -1.18 | -0.003553 | -0.007395 to +0.000288 | -1.82 | 6545 | 0.0348 | no verdict (seen result) |
| `react_priced_in` | release_reaction | event | -0.003011 | -1.14 | -0.002260 | -0.005991 to +0.001470 | -1.19 | 6102 | 0.1169 | no verdict (a description of the release, not a strategy) |
| `linreg_event_ols` | linear_regression | slope | -0.003214 | -1.42 | +0.000053 | -0.004183 to +0.004288 | +0.02 | 1893 | 0.5097 | no verdict (seen result) |
| `placebo_event_random_alpha` | placebo | alpha | -0.0206 | -0.85 | +0.0073 | -0.0782 to +0.0928 | +0.17 | 480 (642/638) | 0.5666 | no verdict (outside the family) |
| `placebo_claim_random` | placebo | slope | -0.001257 | -1.54 | +0.002004 | -0.000173 to +0.004180 | +1.81 | 6545 | 0.9645 | no verdict (outside the family) |

### What the search tried

| Family | Search runs | of which failed | Distinct files | Strategy names | Statistics examined |
|---|---:|---:|---:|---:|---:|
| after_the_release_return | 4 | 0 | 4 | 4 | 33 |
| after_the_verdict_extremes | 5 | 1 | 5 | 4 | 39 |
| after_verdict | 9 | 0 | 5 | 4 | 215 |
| announcement_history | 5 | 0 | 5 | 5 | 47 |
| attention | 5 | 0 | 5 | 5 | 55 |
| company_relative | 7 | 0 | 6 | 6 | 52 |
| company_state | 4 | 0 | 3 | 3 | 38 |
| composite_no_fit | 7 | 0 | 6 | 6 | 67 |
| constrained_models | 4 | 0 | 4 | 4 | 42 |
| disagreement_within_t0 | 7 | 0 | 6 | 6 | 59 |
| drift_clean | 3 | 0 | 3 | 3 | 28 |
| fold_aware_release | 4 | 0 | 4 | 4 | 34 |
| guidance_revision | 7 | 0 | 5 | 5 | 87 |
| holding_window | 7 | 0 | 6 | 6 | 56 |
| initiation_and_horizon | 5 | 0 | 5 | 5 | 46 |
| interactions | 7 | 0 | 6 | 6 | 58 |
| linear_regression | 9 | 0 | 6 | 6 | 50 |
| market_state | 4 | 0 | 4 | 4 | 42 |
| model_vs_market | 4 | 0 | 4 | 4 | 34 |
| nonlinear_models | 7 | 0 | 6 | 6 | 42 |
| placebo | 6 | 0 | 2 | 2 | 6 |
| pre_release | 2 | 0 | 2 | 2 | 16 |
| reaction_credibility | 3 | 0 | 3 | 3 | 35 |
| reference | 3 | 0 | 1 | 1 | 6 |
| regularised_linear | 7 | 0 | 6 | 6 | 91 |
| release_reaction | 6 | 0 | 4 | 4 | 57 |
| revision | 6 | 0 | 5 | 5 | 43 |
| several_models | 6 | 0 | 6 | 6 | 41 |
| size_neutral | 3 | 0 | 3 | 3 | 26 |
| tails | 6 | 0 | 5 | 5 | 43 |
| through_the_release | 3 | 0 | 3 | 3 | 33 |
| verdict_surprise | 6 | 0 | 5 | 5 | 65 |
| all | 171 | 1 | 143 | 141 | 1586 |

