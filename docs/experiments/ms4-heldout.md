# MS4 held-out evaluation: results (M4-02.9)

Owner: juyuanjuyuan (M4-02). Protocol: `docs/experiments/ms4-heldout-protocol.md` (`ms4_heldout_v1`, frozen 2026-11-24) and
`src/eval/config/ms4_heldout.yaml`. Work log: `docs/worklog/juyuanjuyuan/1124.md`, entry "M4-02 held-out runs" (A0);
`docs/worklog/longtimenos/1126.md` (the runs of `b2` and `analyst`); `docs/worklog/juyuanjuyuan/1126.md` (sections 7 and 8). Run records:
`docs/evidence/ms4/heldout/`.

**Status (2026-11-26): complete.** Every candidate of the protocol has run once, each `ok`:
- `a0` on 2026-11-25 (sections 3-6 and 9);
- `b2` (B2 and B2p against B0, section 7) and `analyst` (the ADR-0041 benchmark, section 8) on 2026-11-26, on longtimenos' machine,
  which holds the licensed I/B/E/S and CRSP files.

No rerun is approved and none is needed.

Not investment advice. A guidance miss is not an accusation of bad faith. Held-out claims and their verdicts are public in the app
(ADR-0025); the predictions for them were withheld until this evaluation. Nothing here selects or changes a model (protocol section 1).

## Summary

- **Value (A0, 561 claims, 96 companies):** the frozen t0 model beats both numeric baselines on the held-out test. Its MAE minus the
  guidance midpoint (B3) is -0.34 [-0.58, -0.14]. Its MAE minus the prior surprise (B4) is -0.42 [-0.89, -0.09]. On development the
  difference with B3 was -0.27 [-0.46, -0.09], so the sign holds out of sample.
- **Interval:** the 80% interval covers 0.78 [0.73, 0.84] of realized values, against 0.80 on development. The cell with the lowest
  coverage is the 50 original companies, at 0.73 [0.63, 0.83]. No claim had insufficient support.
- **Probability: A0 does worse than the base rate.** Its Brier is 0.132, against 0.113 for the development base rate B2. The
  difference is +0.019 [-0.000, +0.037], and +0.023 [+0.001, +0.046] for claims issued in 2025. The product-rule check (protocol section
  5; reported, not applied) fails, as on development.
- **Why the probability is worse:** A0 is under-confident. Its mean p is 0.745, but 0.879 of the claims were fulfilled. In every bin
  of the reliability table the share fulfilled is above the mean p. The held-out fulfilment rate is also above the development rate
  that B2 uses (0.797), so B2 misses too, but by less than A0. A0's p ranks claims only weakly: its mean p is 0.753 for fulfilled
  claims and 0.686 for missed ones.
- **gpt-oss-120b (552 claims it answered validly, all inside A0's set):** worse than A0 on both value and probability. A0 minus LLM is
  -1.64 [-2.79, -0.88] on MAE and -0.061 [-0.090, -0.031] on Brier. The LLM is also worse than both simple baselines: its MAE minus B3
  is +1.29 [+0.55, +2.44] and its Brier minus B2 is +0.082 [+0.050, +0.113].
- **Dynamic probability (B2 and B2p against B0, 559 claims):** from 90 days before the release on, both beat the base rate by about
  0.05 Brier. For example, at 30 days B2 minus B0 is -0.053 [-0.072, -0.037] and B2p (the served model) minus B0 is -0.048 [-0.068,
  -0.029]. At t0 the gain is small and its interval reaches zero: B2 -0.013 [-0.025, +0.000], B2p -0.010 [-0.022, +0.004]. On
  development the gain at t0 was -0.027 [-0.035, -0.020].
- **Against the analysts' consensus (ADR-0041 item 4):** at 30 days, on the 240 claims with a consensus, neither model beats the
  consensus-only model. B2 minus consensus-only is -0.005 [-0.015, +0.007], and B2p minus consensus-only is +0.015 [-0.007, +0.043]. At
  t0 and 90 days both beat it. Only 43% of the 30-day snapshots have a consensus, all of them from claims issued in 2025.
- **Preprocessing (M4-02.4, rerun here):** the run covers all five extraction runs the frozen label run rests on. It finds 30,775
  held-out-period records in 3,036 filings. Every record passes the schema and provenance checks, and 30,774 quotes are grounded. These
  are automated checks only; no number here is an accuracy.

## 1. Counts (protocol section 6)

From the run records. All three candidates read the same rows and record the same counts.

| Held-out rows of `labels_20261123_r2` | Rows | `level` | `yoy_pct` | the 50 | the 300 |
|---|---|---|---|---|---|
| all | 29,696 | | | | |
| scored (revenue `level` / `yoy_pct`, resolved by the cut-off) | 981 | 570 | 411 | 305 | 676 |
| indeterminate (all `target_period_ended_before_t0`) | 72 | 47 | 25 | 14 | 58 |
| after the cut-off 2026-10-29 (prospective set, ADR-0036) | 0 | | | | |
| out of scope (other quantities and families) | 28,643 | | | 6,215 | 22,428 |

The out-of-scope rows include, among others: capex level 494, gross-margin level 97, `qoq_pct` 28, capex/revenue 19, gross-margin
YoY 15, capex YoY 7, gross-profit YoY 4, `yoy_usd` 3 and gross-profit level 2. The rest have no scored quantity.

Claims: the 981 scored rows form 562 claims, one per guidance (its first issue): 351 `level` and 211 `yoy_pct`.
- One claim is excluded and listed in `excluded.parquet`: `409633e04b4a7666e360#1`, `implausible_level`.
- 561 claims are modelled: 493 fulfilled, 60 not fulfilled and 8 withdrawn. The withdrawn claims count as not fulfilled in every
  probability metric (ADR-0035).
- 559 of the 561 enter the value metrics. The 2 left out are withdrawn claims without a reported value (decision D-2).
- Recorded checks: 0 claims with the operator swapped by sign, 2 with `tolerance_from_rule`, 0 with insufficient support.

Group B (`b2`, `analyst`) also excludes the 2 claims without a release date (`no_release_date`), so it scores 559 claims (section 7).

LLM responses: there are 557 responses (553 valid). They match 556 claims, and 552 of those matches have a valid answer. One response
matches no claim of this label run.

## 2. Every candidate and attempt

| Candidate | Kind | Attempt | Status | Run (UTC) | Ledger |
|---|---|---|---|---|---|
| `a0` | `quantile_model` (`m401_A0_frozen_20261123_r1`, with B1-B4 and gpt-oss-120b) | 1 of 1 | ok | 2026-11-25 02:04:37 to 02:04:45 | `gs://claimledger/runs/heldout/ms4_heldout_v1/a0/attempt_1.{start,result}.json` |
| `b2` | `dynamic_model` (B2 `m401r2_freeze_B2`, local; B2p `m401_B2p_frozen_20261123_r1`; against B0) | 1 of 1 | ok | 2026-11-26 05:26:09 to 06:19:57 | `gs://claimledger/runs/heldout/ms4_heldout_v1/b2/attempt_1.{start,result}.json` |
| `analyst` | `analyst_benchmark` (as `b2`, plus the consensus-only model `m401r2_freeze_cons`, local; ADR-0041 item 4) | 1 of 1 | ok | 2026-11-26 14:45:19 to 15:34:56 | `gs://claimledger/runs/heldout/ms4_heldout_v1/analyst/attempt_1.{start,result}.json` |

No rerun is approved (`reruns: {}`).

The held-out access log (`ingest_outputs/heldout_access.jsonl`) is kept on each operator's machine:
- **juyuanjuyuan's machine (`a0`), 4 lines:** lines 1 and 2 are the M3-05 API bundle builds of 2026-11-08 and 2026-11-09 (serving,
  not an evaluation); line 3 is the input of the M4-02.8 LLM rerun of 2026-11-24; line 4 is A0's attempt.
- **longtimenos' machine (`b2`, `analyst`), 2 lines:** line 1 is `b2`'s attempt (2026-11-26 05:26:11 UTC), line 2 is `analyst`'s
  (14:45:21 UTC). The log had 0 lines before.

Earlier held-out scores, disclosed by protocol section 2:
- A1 and B2 on the research branch `longtimenos/predict-asof-research`;
- gpt-oss-120b on 2026-10-19 (ADR-0015, the 50 companies), with its numbers labelled as that run.

## 3. A0 and the baselines on the same claims

Every interval is a company-clustered bootstrap: 1,000 draws, seed 20261104, 95% percentile. Value metrics are in the target's units:
percent of the guidance midpoint for `level` claims and percentage points for `yoy_pct` claims.

| Model | Pinball | MAE | RMSE | 80% cov. | Width | Brier | ECE |
|---|---|---|---|---|---|---|---|
| A0 | 1.2644 [0.9335, 1.6575] | 3.0232 [2.2872, 3.8782] | 6.7954 [4.0926, 9.3984] | 0.7818 [0.7253, 0.8402] | 8.9193 [7.7504, 10.1877] | 0.1324 [0.1103, 0.1555] | 0.1341 [0.0880, 0.1822] |
| B1 always fulfilled | | | | | | 0.1212 [0.0798, 0.1714] | 0.1212 [0.0798, 0.1714] |
| B2 development base rate (0.797) | | | | | | 0.1132 [0.0886, 0.1430] | 0.0818 [0.0316, 0.1232] |
| B3 guidance midpoint | | 3.3632 [2.6295, 4.2435] | 6.8669 [4.4146, 9.3142] | | | | |
| B4 prior surprise | | 3.4480 [2.6583, 4.4538] | 7.2931 [4.7194, 9.8846] | | | | |

B4 falls back to the guidance midpoint for 3% of the claims, those with fewer than 2 earlier resolved development claims of the same
company and kind.

| Paired difference (same claims) | Estimate [95%] |
|---|---|
| A0 minus B3, MAE | -0.3401 [-0.5827, -0.1396] |
| A0 minus B4, MAE | -0.4248 [-0.8889, -0.0854] |
| A0 minus B2, Brier | +0.0192 [-0.0003, +0.0367] |

**Product-rule check** (protocol section 5): the rule asks whether A0's Brier minus B2 has a 95% interval entirely below zero. It
does not, so the check **fails**. The rule that decides what the app shows was applied on development (ADR-0028, M4-01 section 6),
and this result does not change it.

## 4. Breakdowns (protocol section 6)

| Cell | n (value) | Companies | Fulfilled / withdrawn | A0 pinball | A0 MAE - B3 | A0 80% cov. | A0 Brier - B2 |
|---|---|---|---|---|---|---|---|
| pooled | 561 (559) | 96 | 493 / 8 | 1.2644 [0.9335, 1.6575] | -0.3401 [-0.5827, -0.1396] | 0.7818 [0.7253, 0.8402] | +0.0192 [-0.0003, +0.0367] |
| kind `level` | 350 (349) | 74 | 314 / 5 | 1.2557 [0.9034, 1.7796] | -0.3852 [-0.6151, -0.1809] | 0.7679 [0.7008, 0.8288] | +0.0126 [-0.0044, +0.0282] |
| kind `yoy_pct` | 211 (210) | 48 | 179 / 3 | 1.2789 [0.7969, 1.8580] | -0.2650 [-0.5882, +0.0039] | 0.8048 [0.7123, 0.8894] | +0.0301 [-0.0053, +0.0616] |
| issue year 2025 | 449 (447) | 95 | 388 / 8 | 1.3652 [0.9780, 1.8585] | -0.3197 [-0.5675, -0.0937] | 0.7740 [0.7059, 0.8383] | +0.0230 [+0.0006, +0.0460] |
| issue year 2026 | 112 (112) | 42 | 105 / 0 | 0.8622 [0.6070, 1.1656] | -0.4212 [-0.6847, -0.1905] | 0.8125 [0.6916, 0.9151] | +0.0038 [-0.0093, +0.0173] |
| the 50 | 184 (184) | 24 | 176 / 3 | 0.7171 [0.5489, 1.0055] | -0.4331 [-0.8045, -0.1298] | 0.7337 [0.6267, 0.8259] | +0.0286 [-0.0052, +0.0539] |
| the 300, weighted by `inclusion_prob` | 377 (375) | 72 | 317 / 5 | 1.4985 [1.0759, 2.0296] | -0.2657 [-0.5562, -0.0282] | 0.7876 [0.7002, 0.8709] | +0.0160 [-0.0106, +0.0403] |
| the 350, unweighted (reference) | 561 (559) | 96 | 493 / 8 | 1.2644 [0.9335, 1.6575] | -0.3401 [-0.5827, -0.1396] | 0.7818 [0.7253, 0.8402] | +0.0192 [-0.0003, +0.0367] |

No cell has fewer than 30 claims, so every cell shows its metrics. Claims issued in 2026 have smaller errors (pinball 0.86, against
1.37 in 2025) and are nearly all fulfilled (105 of 112).

## 5. Probability: decomposition and reliability

| Model | Brier | Reliability | Resolution | Uncertainty | Within-bin |
|---|---|---|---|---|---|
| A0 | 0.1324 | 0.0310 | 0.0055 | 0.1065 | 0.0003 |
| B1 always fulfilled | 0.1212 | 0.0147 | 0.0000 | 0.1065 | 0.0000 |
| B2 development base rate | 0.1132 | 0.0067 | 0.0000 | 0.1065 | -0.0000 |

A0's p separates fulfilled from missed claims a little (resolution 0.0055). Its calibration error, however, is larger (reliability
0.031), so its Brier is worse than the constant base rate.

| A0: bin of p | n | Mean p | Share fulfilled |
|---|---|---|---|
| 0.0-0.1 | 2 | 0.025 | 1.000 |
| 0.2-0.3 | 2 | 0.279 | 1.000 |
| 0.3-0.4 | 12 | 0.365 | 0.917 |
| 0.4-0.5 | 14 | 0.464 | 0.857 |
| 0.5-0.6 | 63 | 0.562 | 0.825 |
| 0.6-0.7 | 100 | 0.647 | 0.760 |
| 0.7-0.8 | 148 | 0.753 | 0.865 |
| 0.8-0.9 | 117 | 0.845 | 0.932 |
| 0.9-1.0 | 103 | 0.932 | 0.981 |

B2 puts all 561 claims in one bin, with p = 0.797; 0.879 of those claims were fulfilled.

## 6. gpt-oss-120b (M4-02.8, protocol section 8)

The responses are the early ADR-0015 run (2026-10-19) plus the M4-02.8 rerun (2026-11-24), which used the same frozen setup and the
same prompt hash. They were scored inside A0's attempt. The common set and the LLM's full set are the same 552 claims, because every
valid answer is on a claim A0 scores.

| Model (552 claims, 96 companies) | MAE | RMSE | Brier | ECE |
|---|---|---|---|---|
| A0 | 3.0049 [2.2601, 3.8575] | 6.8153 [4.0789, 9.4272] | 0.1298 [0.1079, 0.1536] | 0.1424 [0.0940, 0.1907] |
| gpt-oss-120b | 4.6442 [3.3885, 6.2357] | 12.9788 [6.2635, 19.8446] | 0.1903 [0.1679, 0.2141] | 0.2726 [0.2268, 0.3177] |
| B2 | | | 0.1079 [0.0835, 0.1378] | 0.0907 [0.0404, 0.1318] |
| B3 | 3.3547 [2.6195, 4.2585] | 6.8881 [4.4099, 9.3408] | | |

| Paired difference (552 claims) | Estimate [95%] |
|---|---|
| A0 minus LLM, MAE | -1.6393 [-2.7887, -0.8784] |
| A0 minus LLM, Brier | -0.0605 [-0.0899, -0.0312] |
| LLM minus B3, MAE | +1.2894 [+0.5487, +2.4448] |
| LLM minus B2, Brier | +0.0824 [+0.0503, +0.1129] |
| A0 minus B3, MAE (this set) | -0.3498 [-0.5918, -0.1452] |
| A0 minus B2, Brier (this set) | +0.0219 [+0.0020, +0.0401] |

Eligibility rests on the documented pretraining cutoff (June 2024; ADR-0013). Post-training data dates are not published and no
knowledge probe was run, so the model may know some outcomes. Even so, its error is larger than that of the simple baselines.

## 7. B2 and B2p against B0 (candidate `b2`, protocol sections 3 and 5)

**Names.** In this section and the next, B2 is the M4-11 dynamic model with I/B/E/S and CRSP features (`tpfnt_dyn_xg_px_cons`, local,
never served), B2p the same model without licensed data (`tpfnt_dyn_xg`, the served model, ADR-0041), and B0 the development base rate
of the 2025 fold (0.799, pooled). They are not the baselines B1-B4 of sections 3-6, where B2 is the development base rate of group A.

`b2` ran once (attempt 1, `ok`). It reads the same 29,696 held-out rows and records the same counts as A0 (section 1). Of A0's 561
modelled claims, 2 have no release date and are excluded with that reason (`no_release_date`), so group B scores 559 claims of 96
companies. Each claim is scored at t0 and at 90, 30 and 7 days before its release while it is still open (2,100 snapshots). Withdrawn
claims count as not fulfilled (group B's withdrawn handling): 6 of them at t0, 1 at each later point.

| Point | Claims | Companies | Fulfilled | B0 | B2 | B2p | B2 - B0 | B2p - B0 |
|---|---|---|---|---|---|---|---|---|
| t0 | 559 | 96 | 0.882 | 0.1111 | 0.0979 | 0.1014 | -0.0132 [-0.0253, +0.0004] | -0.0097 [-0.0223, +0.0042] |
| 90 days | 433 | 93 | 0.871 | 0.1178 | 0.0621 | 0.0602 | -0.0557 [-0.0864, -0.0285] | -0.0576 [-0.0874, -0.0329] |
| 30 days | 554 | 96 | 0.890 | 0.1063 | 0.0537 | 0.0588 | -0.0526 [-0.0716, -0.0366] | -0.0475 [-0.0682, -0.0287] |
| 7 days | 554 | 96 | 0.890 | 0.1063 | 0.0520 | 0.0601 | -0.0543 [-0.0728, -0.0385] | -0.0462 [-0.0675, -0.0260] |

Averaged over the four points the Brier is 0.1104 for B0, 0.0664 for B2 and 0.0701 for B2p.
- **From 90 days on,** both models beat B0 with intervals well below zero, by about 0.05.
- **At t0** the gain is small and both intervals reach zero.
- **Calibration:** B2 and B2p have ECE 0.02-0.05 at every point. B0's ECE is 0.07-0.09, because the held-out fulfilment rate (0.87-0.89)
  is above B0's 0.799.

| Point | B0 rel. / res. | B2 rel. / res. | B2p rel. / res. | Uncertainty | ECE B0 / B2 / B2p |
|---|---|---|---|---|---|
| t0 | 0.0069 / 0.0000 | 0.0062 / 0.0122 | 0.0094 / 0.0120 | 0.1041 | 0.083 / 0.042 / 0.047 |
| 90 days | 0.0052 / 0.0000 | 0.0043 / 0.0541 | 0.0040 / 0.0560 | 0.1126 | 0.072 / 0.024 / 0.022 |
| 30 days | 0.0083 / 0.0000 | 0.0066 / 0.0501 | 0.0034 / 0.0404 | 0.0980 | 0.091 / 0.036 / 0.031 |
| 7 days | 0.0083 / 0.0000 | 0.0037 / 0.0490 | 0.0078 / 0.0457 | 0.0980 | 0.091 / 0.027 / 0.031 |

The gain is resolution: once the quarter is under way, B2 and B2p separate the claims that will miss from the rest. Their reliability
terms stay close to B0's (B2p's is higher at t0).

**Breakdowns** (protocol section 6; every cell has at least 30 claims, so every cell shows its metrics):

| B2 - B0 | Claims (t0 / 90 / 30 / 7) | t0 | 90 days | 30 days | 7 days |
|---|---|---|---|---|---|
| kind `level` | 349 / 268 / 346 / 346 | -0.016 [-0.029, -0.003] | -0.046 [-0.071, -0.020] | -0.041 [-0.061, -0.023] | -0.043 [-0.061, -0.028] |
| kind `yoy_pct` | 210 / 165 / 208 / 208 | -0.008 [-0.028, +0.013] | -0.072 [-0.117, -0.030] | -0.072 [-0.105, -0.043] | -0.074 [-0.107, -0.044] |
| issue year 2025 | 447 / 366 / 442 / 442 | -0.012 [-0.026, +0.002] | -0.062 [-0.095, -0.032] | -0.061 [-0.085, -0.040] | -0.063 [-0.085, -0.044] |
| issue year 2026 | 112 / 67 / 112 / 112 | -0.018 [-0.031, -0.002] | -0.020 [-0.036, +0.006] | -0.020 [-0.035, -0.002] | -0.020 [-0.033, -0.002] |
| the 50 | 184 / 151 / 182 / 182 | -0.021 [-0.030, -0.010] | -0.040 [-0.072, -0.018] | -0.041 [-0.067, -0.023] | -0.046 [-0.073, -0.031] |
| the 300, unweighted | 375 / 282 / 372 / 372 | -0.009 [-0.028, +0.008] | -0.064 [-0.102, -0.026] | -0.058 [-0.086, -0.034] | -0.058 [-0.086, -0.034] |
| period full year | 272 / 254 / 267 / 267 | -0.005 [-0.028, +0.014] | -0.080 [-0.119, -0.043] | -0.080 [-0.110, -0.052] | -0.081 [-0.109, -0.054] |
| period single quarter | 287 / 179 / 287 / 287 | -0.020 [-0.030, -0.009] | -0.021 [-0.037, -0.002] | -0.027 [-0.040, -0.013] | -0.030 [-0.044, -0.015] |

| B2p - B0 | Claims (t0 / 90 / 30 / 7) | t0 | 90 days | 30 days | 7 days |
|---|---|---|---|---|---|
| kind `level` | 349 / 268 / 346 / 346 | -0.015 [-0.030, -0.001] | -0.050 [-0.076, -0.026] | -0.041 [-0.063, -0.022] | -0.040 [-0.063, -0.020] |
| kind `yoy_pct` | 210 / 165 / 208 / 208 | -0.001 [-0.019, +0.020] | -0.070 [-0.113, -0.031] | -0.058 [-0.092, -0.030] | -0.056 [-0.092, -0.027] |
| issue year 2025 | 447 / 366 / 442 / 442 | -0.008 [-0.022, +0.007] | -0.064 [-0.095, -0.037] | -0.055 [-0.080, -0.031] | -0.053 [-0.078, -0.029] |
| issue year 2026 | 112 / 67 / 112 / 112 | -0.018 [-0.032, -0.000] | -0.021 [-0.042, +0.005] | -0.020 [-0.033, -0.004] | -0.019 [-0.033, -0.002] |
| the 50 | 184 / 151 / 182 / 182 | -0.019 [-0.029, -0.006] | -0.039 [-0.065, -0.019] | -0.041 [-0.065, -0.024] | -0.041 [-0.068, -0.024] |
| the 300, unweighted | 375 / 282 / 372 / 372 | -0.005 [-0.025, +0.014] | -0.068 [-0.105, -0.033] | -0.051 [-0.082, -0.024] | -0.049 [-0.081, -0.020] |
| period full year | 272 / 254 / 267 / 267 | +0.001 [-0.022, +0.023] | -0.083 [-0.121, -0.049] | -0.079 [-0.117, -0.045] | -0.075 [-0.114, -0.040] |
| period single quarter | 287 / 179 / 287 / 287 | -0.020 [-0.030, -0.007] | -0.021 [-0.035, -0.003] | -0.019 [-0.030, -0.007] | -0.019 [-0.032, -0.005] |

**Not reported: the 300 weighted by `inclusion_prob`.** Protocol section 6 asks for the company groups in ADR-0020's three columns. The
`dynamic_model` scorer, frozen at `bba1dea`, breaks group B down as `src/predict/groupb.py` does on development: the 50 and the 300
unweighted. The pooled row (the 350 unweighted) is the table above. The weighted column of the 300 is not in the run record. Computing
it now would read held-out outcomes outside the one attempt, so it stays unreported.

**Development and held-out** (development: the M4-01 group B run the freeze selected on, `docs/evidence/ms4/predictor/m401r2_20261123/`):

| Point | Claims dev / held-out | B2 - B0 dev | B2 - B0 held-out | B2p - B0 dev | B2p - B0 held-out |
|---|---|---|---|---|---|
| t0 | 2,603 / 559 | -0.027 [-0.035, -0.020] | -0.013 [-0.025, +0.000] | -0.026 [-0.034, -0.019] | -0.010 [-0.022, +0.004] |
| 90 days | 2,029 / 433 | -0.082 [-0.096, -0.068] | -0.056 [-0.086, -0.029] | -0.079 [-0.094, -0.065] | -0.058 [-0.087, -0.033] |
| 30 days | 2,516 / 554 | -0.080 [-0.094, -0.068] | -0.053 [-0.072, -0.037] | -0.071 [-0.084, -0.060] | -0.048 [-0.068, -0.029] |
| 7 days | 2,518 / 554 | -0.082 [-0.096, -0.070] | -0.054 [-0.073, -0.039] | -0.072 [-0.086, -0.061] | -0.046 [-0.068, -0.026] |

The sign holds at every point. The differences are smaller on the held-out test, and so is B0's own Brier: 0.106-0.118 held-out
against 0.153-0.170 on development, because more held-out claims were fulfilled (0.87-0.89 against 0.79-0.81). At t0 the held-out
interval no longer excludes zero. D-4 of the predictor protocol shows the probability at every horizon; this result does not change that
rule (protocol section 5).

The reliability tables for every point are printed by `python3 docs/evidence/ms4/heldout/tables.py`.

## 8. Analyst benchmark (candidate `analyst`, ADR-0041 item 4)

`analyst` ran once (attempt 1, `ok`) on the same 559 claims and 2,100 snapshots as `b2`. It compares B2 and B2p with ADR-0041's
consensus-only model (LightGBM on I/B/E/S features, fold 2025, local, never uploaded) on the snapshots that have a consensus. The rule
fixed before the run: a model "beats" the consensus-only model when the 95% interval of its Brier minus the consensus-only model's lies
entirely below zero. The headline point is 30 days before the release.

**Headline (30 days, 240 claims with a consensus): neither B2 nor B2p beats the consensus-only model.**

| Difference | Estimate [95%] | Beats |
|---|---|---|
| B2 minus consensus-only | -0.0048 [-0.0146, +0.0072] | no |
| B2p minus consensus-only | +0.0148 [-0.0070, +0.0431] | no |

| Point | Claims with a consensus | Fulfilled | Consensus-only | B2 | B2p | Base rate by kind | B2 - cons. | B2p - cons. | Base rate - cons. |
|---|---|---|---|---|---|---|---|---|---|
| t0 | 443 | 0.867 | 0.1256 | 0.1068 | 0.1113 | 0.1179 | -0.0188 [-0.0279, -0.0088] | -0.0143 [-0.0244, -0.0031] | -0.0077 [-0.0202, +0.0052] |
| 90 days | 349 | 0.862 | 0.0770 | 0.0616 | 0.0595 | 0.1235 | -0.0154 [-0.0316, -0.0036] | -0.0176 [-0.0370, -0.0031] | +0.0464 [+0.0254, +0.0709] |
| 30 days | 240 | 0.892 | 0.0595 | 0.0547 | 0.0743 | 0.1002 | -0.0048 [-0.0146, +0.0072] | +0.0148 [-0.0070, +0.0431] | +0.0408 [+0.0156, +0.0690] |
| 7 days | 176 | 0.903 | 0.0444 | 0.0365 | 0.0611 | 0.0875 | -0.0079 [-0.0165, +0.0009] | +0.0168 [-0.0063, +0.0479] | +0.0431 [+0.0167, +0.0761] |

- **Early on, both models beat the consensus-only model.** At t0 and at 90 days both intervals lie below zero.
- **Close to the release, they do not.** At 30 and 7 days B2 is level with the consensus-only model. B2p, without licensed data, is
  worse in its estimate, but its interval reaches zero.
- **By guidance period at 30 days:** B2 beats the consensus-only model on full-year guidance, -0.0200 [-0.0350, -0.0044] over 87
  claims. On single-quarter guidance it does not, +0.0039 [-0.0083, +0.0197] over 153 claims. B2p beats it on neither.
- **Guidance not revised before the snapshot** (192 claims at 30 days): B2 -0.0020 [-0.0137, +0.0116], B2p +0.0203 [-0.0065, +0.0539].
- **The base rate by kind** is worse than the consensus-only model from 90 days on.

Murphy decomposition at 30 days (240 claims, uncertainty 0.0966):

| Model | Brier | Reliability | Resolution |
|---|---|---|---|
| Consensus-only | 0.0595 | 0.0116 | 0.0486 |
| B2 | 0.0547 | 0.0065 | 0.0472 |
| B2p | 0.0743 | 0.0094 | 0.0285 |

B2 matches the consensus-only model's resolution and is better calibrated. B2p resolves less: the consensus carries information that
the features without licensed data do not.

**Coverage.** The share of snapshots with a consensus is 0.792 at t0, 0.806 at 90 days, 0.433 at 30 days and 0.318 at 7 days. Every 30-day
snapshot with a consensus is from a claim issued in 2025, so the headline says nothing about 2026 claims. On the claims without a
consensus, both models beat the base rate by kind:

| Point | Claims without a consensus | Fulfilled | B2 | B2p | Base rate by kind | B2 - base | B2p - base |
|---|---|---|---|---|---|---|---|
| 90 days | 84 | 0.905 | 0.0643 | 0.0632 | 0.0951 | -0.0308 [-0.0485, -0.0137] | -0.0319 [-0.0507, -0.0146] |
| 30 days | 314 | 0.889 | 0.0529 | 0.0470 | 0.1054 | -0.0524 [-0.0710, -0.0382] | -0.0584 [-0.0844, -0.0366] |

ADR-0041: this report and the run records hold Brier scores and differences only. They hold no consensus value, no price, and no
probability of the consensus-only model; `snapshots.parquet` holds the claim fields, the outcome and the probabilities of B2, B2p, B0
and the base rate by kind. The API and the frontend show only a model's probability.

## 9. A0 on development and on the held-out test

| A0 | n | Pinball | MAE | MAE - B3 | 80% cov. | Brier | Brier - B2 | ECE |
|---|---|---|---|---|---|---|---|---|
| development (rolling folds 2019-2024; model card) | 2,607 | 1.880 | 4.456 | -0.267 [-0.459, -0.090] | 0.796 | 0.1646 | -0.0047 [-0.0109, +0.0012] | 0.035 |
| held-out (this run) | 561 | 1.264 | 3.023 | -0.340 [-0.583, -0.140] | 0.782 | 0.1324 | +0.0192 [-0.0003, +0.0367] | 0.134 |

Development source: `docs/evidence/ms4/freeze_20261123/A0/model_card.md`. The held-out guidance errors are smaller than the
development ones (B3's MAE 3.36 against 4.72), so the absolute losses do not compare. Compare the paired differences instead.
- **Value:** the advantage over B3 holds.
- **Probability:** it moved from no better than the base rate to worse than it. This follows the higher fulfilment rate after 2024.

## 10. Preprocessing and resolver checks (protocol section 9)

**Extraction (M4-02.4, rerun 2026-11-24).** The first run (`docs/evidence/ms4/preprocessing/`, 2026-11-20) covered 3 extraction runs
and the sentences of `proc_20261104_r1`. The frozen label run rests on 5 runs and `proc_20261122_r1`, so the check was rerun on those
inputs, as the plan row says (`docs/evidence/ms4/preprocessing_labels_r2/`). It reads extraction records, sentences and run logs only,
and no label row.

| Period | Filings with records | Records | Schema ok | Provenance ok | Quote grounded | Verifier: kept / fixed / added |
|---|---|---|---|---|---|---|
| development (t0 before 2025) | 18,946 | 186,133 | 186,133 | 186,133 | 186,132 | 161,901 / 4,561 / 19,632 |
| held-out period (from 2025) | 3,036 | 30,775 | 30,775 | 30,775 | 30,774 | 27,069 / 735 / 2,969 |

Call counts come from the run logs of all 13 shards, which cover every filing with records. For the held-out period:
- 3,440 filings run, 4,080 chunks, 4,124 extraction and 4,086 verifier call attempts;
- 0 failed filings and 201 rejected propositions.

The two ungrounded quotes, one per period, are listed in `records_not_passing.csv`.

**Resolver.**
- `labels_20261123_r2` was built twice at `84fabe3`, and the second build was byte-identical (`docs/worklog/longtimenos/1123.md`, entry
  "M4-01 re-freeze").
- Its verdict counts by tier, reason and `verdict_source` outside the held-out split are in its `manifest.json`. That file leaves the
  held-out verdict counts empty on purpose.
- Inside the scored held-out set, the counts are those of section 1: 493 fulfilled, 60 not fulfilled, 8 withdrawn, and 72 rows
  indeterminate for `target_period_ended_before_t0`.
- No accuracy figure exists for extraction or verdicts (team decision 2026-11-12: no human checks).

## 11. Disclosures (protocol section 11)

- Not investment advice. A miss is not an accusation of bad faith.
- Held-out claims and their verdicts are public in the app (ADR-0025), and their predictions were withheld until this evaluation.
- A1, B2 and gpt-oss-120b were scored on held-out claims before this protocol (section 2). For group B the run records say it too:
  this model family's held-out claims were read on the research branch `longtimenos/predict-asof-research` (2026-11-04 and 2026-11-06).
  B2 and B2p were chosen on development data (M4-11.4).
- B2 and the consensus-only model use licensed I/B/E/S and CRSP data. This report gives only their Brier scores and differences, and no
  consensus value or price (ADR-0041).
- LLM eligibility rests on the provider's documented pretraining cutoff only, so knowledge of later outcomes cannot be ruled out
  (ADR-0013).
- Extraction and verdicts are reported by automated checks only.

## 12. Commands and provenance

```
uv run --project src/eval python -m src.eval.heldout check --protocol src/eval/config/ms4_heldout.yaml          # ready: true
uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate a0 \
    --candidate-dir ingest_outputs/scratch/heldout_freeze/a0 --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet \
    --out docs/evidence/ms4/heldout/a0/
uv run --project src/predict --group research --frozen python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml \
    --candidate b2 --candidate-dir <b2 dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout/b2/          # longtimenos' machine
uv run --project src/predict --group research --frozen python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml \
    --candidate analyst --candidate-dir <analyst dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout/analyst/
python3 docs/evidence/ms4/heldout/tables.py                     # the tables of sections 3-8 from the run records
uv run --project src/eval python -m src.eval.preprocessing --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \
    --sentences ingest_outputs/processed_local/proc_20261122_r1/sentences.parquet \
    --run-logs 'ingest_outputs/extractions_gcs_runlogs/ext_doc_v1*/shard_*/*.json' --out docs/evidence/ms4/preprocessing_labels_r2
```

| Item | Value |
|---|---|
| protocol | `ms4_heldout_v1`, YAML sha256 `81ac967b...`, document sha256 `50deb999...`, committed at `c47cd38` (2026-11-24 13:55 ET) |
| frozen code | `bba1dea` (`src/eval`, `src/predict`, `src/resolve/split.py`); evaluated commit `217d52e` (no change to those paths) |
| labels | `labels_20261123_r2`, sha256 `13661d96...` (`label_store_v5`, `resolve_v5`, `proc_20261122_r1`) |
| A0 | `m401_A0_frozen_20261123_r1` (`gs://claimledger/models/m401_A0_frozen_20261123_r1/`), 580 artifacts with the sha256 of the YAML file, 557 LLM responses in `llm/` |
| outputs | `claims.parquet` sha256 `2512a38f...`, `excluded.parquet` sha256 `939cab56...`; `run.json` byte-identical to the ledger's `attempt_1.result.json` (sha256 `52a8506f...`) |
| access log | 3 lines before, 4 after; line 4 at 2026-11-25 02:04:39 UTC |
| `b2`, `analyst` | evaluated at `8fd105f` and `0d9818e` (a work log commit on top of it), frozen paths equal to `bba1dea`; Python 3.13.15 with the freeze environment's package versions; 6 and 14 artifacts with the sha256 of the YAML file (`b2/`, `b2p/`, and `consensus/` for `analyst`) |
| `b2`, `analyst` outputs | `snapshots.parquet` sha256 `e47c0373...` and `excluded.parquet` `933ae508...`, the same files for both; `run.json` sha256 `efcebaed...` (`b2`) and `1f070cfe...` (`analyst`), each byte-identical to its ledger record as checked by longtimenos (`docs/worklog/longtimenos/1126.md`) |
| `b2`, `analyst` access log | longtimenos' machine: 0 lines before, 1 after `b2`, 2 after `analyst` |
