# M2-09 numeric outcome baselines on development

Not investment advice. A guidance miss is not an accusation of bad faith. No person checked the extraction output (ADR-0010 rejected); extraction errors pass into these numbers unmeasured.

Input `ingest_outputs/resolve_labels/resolved_v0.parquet` sha256 `8a6317e9b399…`, processed run `proc_20261002_r2`, rule `resolve_v0`, code `ba0dd6e`, seed 20261017, 2000 company-clustered bootstrap resamples. Protocol: `docs/experiments/ms2-outcome-baseline.md`.

## Counts

- rows read (t0 before 2025-01-01): 37060; scored 1998; purged (resolved on or after 2025-01-01) 121; conflicting duplicates 0 rows / 0 claims
- claims (first issue): 1128 {'fulfilled': 1005, 'not_fulfilled': 123}; by quantity {'level': 763, 'qoq_pct': 3, 'yoy_pct': 360, 'yoy_usd': 2}
- evaluation claims (t0 in 2018-2024): 864

## Fulfilled vs not fulfilled

| Baseline | n | accuracy | recall not fulfilled | Brier | AUC |
|---|---|---|---|---|---|
| B1_always_fulfilled | 864 | 88.8 % [85.1 %, 92.6 %] | 0.0 % | 0.112 [0.074, 0.149] | n/a |
| B2_base_rate | 864 | 88.8 % [85.1 %, 92.6 %] | 0.0 % | 0.100 [0.070, 0.130] | 0.458 |
| B3_guidance_midpoint | 864 | 88.8 % [85.1 %, 92.6 %] | 0.0 % | n/a | n/a |
| B4_prior_surprise | 864 | 87.2 % [82.6 %, 91.7 %] | 2.1 % | n/a | n/a |

## Realized value

| Quantity | Baseline | n | mean error | median error |
|---|---|---|---|---|
| level (abs. % error) | B3_guidance_midpoint | 572 | 3.2 % [2.5 %, 4.1 %] | 2.0 % |
| level (abs. % error) | B4_prior_surprise | 572 | 2.8 % [2.2 %, 3.5 %] | 1.7 % |
| yoy_pct (abs. error, pp) | B3_guidance_midpoint | 290 | 3.035 [1.739, 4.590] | 1.454 |
| yoy_pct (abs. error, pp) | B4_prior_surprise | 290 | 2.990 [1.778, 4.540] | 1.428 |

B4 falls back to the midpoint (fewer than 2 earlier resolved claims of the company): level 3.7 %, yoy_pct 6.2 %

The LLM outcome baseline is not scored on development: an LLM is scored only on claims resolved after its release (AGENTS.md section 5), and no development claim qualifies for the team's current model. It is scored once on the held-out test in M4-02 with a model released before 2025-01-01.
