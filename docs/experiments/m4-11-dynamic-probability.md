# M4-11 dynamic probability: development results (2026-11-17)

Plan: `docs/plans/milestone4/11-dynamic-probability.md` (M4-11.3). Code: `src/predict/dynamic.py` at `7004ec0` (method in
`src/predict/README.md`, "Dynamic probability"). Ported from the research branch `longtimenos/predict-asof-research`. Work log:
`docs/worklog/longtimenos/1117.md`.

Development data only. The held-out set is not read: `heldout_access.jsonl` has 0 lines before and after every run.

**Not investment advice.** A missed guidance is not an accusation of bad faith.

## Runs
All three runs use the same code, `7004ec0`, and the same inputs:
- label store `labels_20261106_r1` (sha256 `d95536c6…`);
- processed run `proc_20261104_r1` (`filings` `20d1363f…`, `fin_periods` `8c5afe92…`);
- the 11 extraction record files.

Each run's `run.json` and `metrics.json` are in `docs/evidence/m4/dynamic/<run_id>/`.

| Run | Single-quarter model |
|---|---|
| `m411_dyn_base_20261117_r3` | t0 features `base`, plus peers' revenue shocks (the default) |
| `m411_dyn_nopeer_20261117_r2` | t0 features `base`, without the peer block |
| `m411_dyn_macro_20261117_r2` | t0 features `base+macro` (ADR-0038), plus peers' revenue shocks |

The full-year model uses neither peers nor t0 features, so it is the same in all three runs.

**Earlier runs with the same development numbers:**
- `m411_dyn_base_20261117_r1` (`6e878cd`): live snapshots ran past an earnings release that was already public.
- `m411_dyn_base_20261117_r2`, `m411_dyn_nopeer_20261117_r1`, `m411_dyn_macro_20261117_r1` (`744aa00`): `run.json` recorded 5 of
  the 11 record files' sha256, because file names repeat across directories.

## Claims and snapshots
- **Claims:** 3,926 development revenue claims: the t0 predictor's modelled claims, after `dataset.py` excludes 5 implausible ones.
- **Snapshots:** 119,129. Each claim's snapshots end on the day before its release, found from the earnings 8-K for 3,029 claims
  and from the XBRL report for 897.
- **Evaluated:** claims issued in the fold years 2019-2024, out of fold (`dataset.folds`). At t0 that is 2,501 claims of 131
  companies.
- **Comparison:** on the same claims, the t0 predictor's out-of-fold probability (`predictor.rolling`, the same features) and the
  fold's base rate by claim kind.

## Results, default run (`m411_dyn_base_20261117_r3`)
Points are days before the company's release for the target period. The interval is a 95% company-clustered bootstrap
(1,000 resamples).

| Claims | Point | n claims | Fulfilled | Brier: dynamic | t0 predictor | base rate (kind) | dynamic - t0 predictor [95% CI] | AUC dynamic / t0 | ECE |
|---|---|---|---|---|---|---|---|---|---|
| All | t0 | 2,501 | 0.798 | 0.156 | 0.159 | 0.158 | -0.003 [-0.009, +0.003] | 0.67 / 0.62 | 0.047 |
| All | 90 days | 2,014 | 0.779 | 0.097 | 0.170 | 0.169 | -0.073 [-0.087, -0.060] | 0.87 / 0.62 | 0.020 |
| All | 30 days | 2,499 | 0.798 | 0.093 | 0.159 | 0.158 | -0.066 [-0.079, -0.055] | 0.86 / 0.62 | 0.027 |
| All | 7 days | 2,501 | 0.798 | 0.093 | 0.159 | 0.158 | -0.066 [-0.079, -0.055] | 0.86 / 0.62 | 0.030 |
| Full-year | t0 | 1,297 | 0.732 | 0.199 | 0.201 | 0.198 | -0.002 [-0.012, +0.009] | 0.61 / 0.56 | 0.079 |
| Full-year | 90 days | 1,249 | 0.724 | 0.092 | 0.205 | 0.202 | -0.113 [-0.132, -0.094] | 0.92 / 0.55 | 0.030 |
| Full-year | 30 days | 1,297 | 0.732 | 0.080 | 0.201 | 0.198 | -0.121 [-0.141, -0.101] | 0.93 / 0.56 | 0.032 |
| Full-year | 7 days | 1,297 | 0.732 | 0.081 | 0.201 | 0.198 | -0.120 [-0.141, -0.101] | 0.93 / 0.56 | 0.041 |
| Single-quarter | t0 | 1,204 | 0.869 | 0.110 | 0.114 | 0.115 | -0.004 [-0.009, +0.000] | 0.68 / 0.64 | 0.016 |
| Single-quarter | 90 days | 765 | 0.869 | 0.105 | 0.113 | 0.114 | -0.007 [-0.014, -0.000] | 0.68 / 0.66 | 0.023 |
| Single-quarter | 30 days | 1,202 | 0.869 | 0.106 | 0.114 | 0.115 | -0.008 [-0.013, -0.002] | 0.71 / 0.65 | 0.027 |
| Single-quarter | 7 days | 1,204 | 0.869 | 0.106 | 0.114 | 0.115 | -0.008 [-0.013, -0.002] | 0.70 / 0.64 | 0.021 |
| Full-year, not yet revised | t0 | 1,297 | 0.732 | 0.199 | 0.201 | 0.198 | -0.002 [-0.012, +0.009] | 0.61 / 0.56 | 0.079 |
| Full-year, not yet revised | 90 days | 530 | 0.745 | 0.139 | 0.196 | 0.192 | -0.058 [-0.077, -0.036] | 0.81 / 0.56 | 0.054 |
| Full-year, not yet revised | 30 days | 538 | 0.764 | 0.125 | 0.188 | 0.182 | -0.063 [-0.082, -0.043] | 0.81 / 0.56 | 0.052 |
| Full-year, not yet revised | 7 days | 537 | 0.764 | 0.126 | 0.188 | 0.183 | -0.062 [-0.081, -0.042] | 0.81 / 0.56 | 0.059 |

"Not yet revised": snapshots taken before the company issued other bounds for the same target. Once guidance is revised, the
revision largely gives the answer away, so these rows are the fair measure of predicting a company's current guidance. Every
evaluation point is in `metrics.json`: t0 and 180, 90, 60, 30, 14, 7 and 1 days.

## Variants: single-quarter claims

| Variant | Point | Brier: dynamic | t0 predictor (same features) | dynamic - t0 predictor [95% CI] | AUC dynamic |
|---|---|---|---|---|---|
| base | t0 | 0.110 | 0.114 | -0.004 [-0.009, +0.000] | 0.68 |
| base | 30 days | 0.106 | 0.114 | -0.008 [-0.013, -0.002] | 0.71 |
| base | 7 days | 0.106 | 0.114 | -0.008 [-0.013, -0.002] | 0.70 |
| no peer | t0 | 0.111 | 0.114 | -0.004 [-0.009, +0.001] | 0.67 |
| no peer | 30 days | 0.108 | 0.114 | -0.006 [-0.012, -0.001] | 0.69 |
| no peer | 7 days | 0.108 | 0.114 | -0.006 [-0.012, -0.001] | 0.69 |
| base+macro | t0 | 0.107 | 0.116 | -0.009 [-0.016, -0.002] | 0.68 |
| base+macro | 30 days | 0.102 | 0.115 | -0.014 [-0.021, -0.006] | 0.71 |
| base+macro | 7 days | 0.102 | 0.116 | -0.014 [-0.021, -0.006] | 0.71 |

## Reading
- **At t0, no skill beyond the base rate,** as for the t0 predictor (ADR-0028).
- **Full-year claims gain the most from later information:** 0.080 against 0.201 thirty days before the release. On claims not yet
  revised the gain is smaller but clear: 0.125 against 0.188, difference -0.063 [-0.082, -0.043].
- **Single-quarter claims gain little:** -0.008 [-0.013, -0.002] seven days before. Of the three variants, the macro t0 features
  help them most (0.102). Which variant goes into the M4-01 freeze is decided there.
- **The research branch, on its corrected labels, reported:** 0.088 against 0.159 for all claims thirty days before, and 0.128
  against 0.181 for full-year claims not yet revised. The numbers here come from the label store as published, without the
  research corrections.

## Live predictions (default run)
- `as_of` is 2026-10-29, the processed run's last acceptance date.
- 276 open claims (222 full-year, 54 single-quarter), in 531 mentions.
- For 5 claims the earnings release for the target period is already public but its XBRL report is not processed yet. Their
  snapshots stop the day before the release, and `released_on` names it.
- Current values need the M5-04 increment: a new processed run and label store.

## Limits
- **Held-out set:** development only. The research branch already evaluated this model once on held-out claims (2026-11-06), so
  how M4-02 treats it is a team decision (plan "Decisions"; AGENTS.md 6.5).
- **Coverage:** revenue claims only. Target periods use nominal month ends (`rule.expected_period_end`) for every claim, since live
  rows have no period dates.
- **Not used:**
  - peers' guidance outcomes: for an open claim they are held-out verdicts;
  - prices, FRED and analysts' consensus: CRSP and I/B/E/S are licensed, and none of them is in the research's deployable
    configuration.
