# Analyst benchmark on development: the dynamic model against the analysts' consensus (2026-11-17)

Decision: ADR-0041 (proposed). Code: `src/predict/consensus.py` at `c4dad62`; method in its docstring. Run:
`analyst_base_20261117_r1`, whose aggregates are in `docs/evidence/m4/analyst/analyst_base_20261117_r1/`. Work log:
`docs/worklog/longtimenos/1117.md`.

- **Data:** development only. I/B/E/S revenue summary statistics with statpers up to 2024-12-19, local and licensed. No I/B/E/S
  value is committed: this file and the evidence hold aggregates only.
- **Held-out:** the access log has 0 lines before and after the run.

**Not investment advice.** A missed guidance is not an accusation of bad faith.

## Setup
- **Claims:** the 3,926 development revenue claims of M4-11 and their 119,129 snapshots. 98.4% of snapshots have a consensus for the
  target period (`metrics.json`, `coverage`).
- **Consensus features:** the latest consensus with statpers on or before the snapshot: its median relative to the threshold and to
  the latest guidance, dispersion, analysts, net revisions, change over a month, age.
- **Models,** on the rolling folds 2019-2024, out of fold:

  | Model | Features | Uses the consensus |
  |---|---|---|
  | consensus only | time and consensus features | yes |
  | dynamic | M4-11's model | no |
  | both | the dynamic model plus the consensus features | yes |

  - All three share M4-11's training: LightGBM set B, seeds 1-3; full-year models monotone with beta calibration; single-quarter
    models with Platt calibration.
  - The dynamic model's probabilities equal M4-11's run (`m411_dyn_base_20261117_r3`) row by row: 17,920 rows, largest difference
    0.0.

## Headline (ADR-0041 definition, here on development)
30 days before the release, all claims with a consensus (2,457 claims). Brier difference, company-clustered 95% interval:
- **dynamic minus consensus:** +0.008 [+0.003, +0.014]. The consensus is better.
- **both minus consensus:** -0.003 [-0.007, +0.002]. Tied: not a beat.

## Results by horizon (claims with a consensus)

| Claims | Point | n | Brier: consensus | dynamic | both | base rate | dynamic - consensus | both - consensus |
|---|---|---|---|---|---|---|---|---|
| All | t0 | 2,441 | 0.162 | 0.156 | 0.160 | 0.157 | -0.007 [-0.014, +0.000] | -0.003 [-0.009, +0.003] |
| All | 180 days | 921 | 0.160 | 0.166 | 0.148 | 0.233 | +0.006 [-0.008, +0.021] | **-0.012 [-0.022, -0.003]** |
| All | 90 days | 1,987 | 0.100 | 0.097 | 0.091 | 0.169 | -0.002 [-0.010, +0.005] | **-0.008 [-0.015, -0.002]** |
| All | 30 days | 2,457 | 0.085 | 0.093 | 0.082 | 0.159 | +0.008 [+0.003, +0.014] | -0.003 [-0.007, +0.002] |
| All | 7 days | 2,460 | 0.082 | 0.094 | 0.082 | 0.158 | +0.012 [+0.006, +0.018] | -0.000 [-0.005, +0.004] |
| Full-year | 180 days | 909 | 0.157 | 0.163 | 0.145 | 0.230 | +0.007 [-0.007, +0.021] | **-0.012 [-0.022, -0.003]** |
| Full-year | 90 days | 1,240 | 0.094 | 0.092 | 0.082 | 0.201 | -0.002 [-0.013, +0.008] | **-0.012 [-0.021, -0.005]** |
| Full-year | 30 days | 1,287 | 0.070 | 0.080 | 0.064 | 0.197 | +0.009 [-0.000, +0.019] | -0.006 [-0.014, +0.001] |
| Single-quarter | 90 days | 747 | 0.110 | 0.107 | 0.107 | 0.115 | -0.003 [-0.014, +0.006] | -0.003 [-0.014, +0.006] |
| Single-quarter | 30 days | 1,170 | 0.101 | 0.108 | 0.102 | 0.117 | +0.007 [+0.002, +0.012] | +0.001 [-0.004, +0.007] |
| Single-quarter | 7 days | 1,173 | 0.096 | 0.108 | 0.102 | 0.117 | +0.012 [+0.007, +0.018] | +0.006 [-0.000, +0.011] |
| Not yet revised | 90 days | 1,264 | 0.111 | 0.119 | 0.110 | 0.144 | +0.008 [-0.001, +0.019] | -0.001 [-0.010, +0.006] |
| Not yet revised | 30 days | 1,679 | 0.095 | 0.112 | 0.098 | 0.134 | +0.017 [+0.011, +0.024] | +0.003 [-0.002, +0.008] |

- Bold: the combined model's interval lies below zero, so it beats the consensus.
- "Not yet revised": snapshots taken before the company issued other bounds for the same target.
- Every point and group, with AUCs and the "both minus dynamic" difference, is in `metrics.json`.
- Snapshots with no consensus are about 2%: 60 claims at t0, 42 at 30 days. They are too few to read.

## Reading
- **The dynamic model alone does not beat the consensus.** It ties at t0 and at 90 days, and loses from 30 days on.
- **Our information adds to the consensus at long horizons.** The combined model beats the consensus 180 and 90 days before the
  release: all claims, and full-year claims. The research branch found the same on its development data.
- **Close to the release the consensus is as good or better.** It ties the combined model at 30 days. For single-quarter claims and
  for guidance not yet revised it beats the dynamic model.
- **At t0 nothing has skill.** The consensus-only model is worse than the base rate there (0.162 against 0.157).
- **"Both" uses the consensus as an input.** Its wins show that company information adds to the analysts. They are not a model
  without analysts beating the analysts.
- **The prospective set (D13) is mostly single-quarter claims (Q3 2026 targets),** where the consensus is strongest on development.
  A headline at 30 days is unlikely to show a beat there.
