# MS4 outcome predictor: development results (M4-01.3, M4-01.4)

Owner: ewu18 (M4-01). The runs were made by longtimenos; ewu18 agreed, and the team confirmed the protocol's decisions D-1 to D-4
(relayed by longtimenos, 2026-11-20). Protocol: `docs/experiments/ms4-predictor-protocol.md`. Work log:
`docs/worklog/longtimenos/1120.md`, entry "M4-01.3 group A" (first runs), `docs/worklog/longtimenos/1121.md`, entry "M4-01 withdrawn
claims" (reruns), and `docs/worklog/longtimenos/1123.md`, entry "M4-01 re-freeze on `labels_20261123_r2`" (re-freeze runs). Run records:
`docs/evidence/ms4/predictor/`.

**This file holds group A (the t0 value model) so far.** Group B (the dynamic probability, M4-11) adds its own table. Development data
only: the held-out split was never read. Not investment advice. A guidance miss is not an accusation of bad faith.

## Summary

Three sets of group A runs, all on development data only. Sections 1-9 report the first runs, section 10 the reruns, section 11 the
re-freeze runs.
- **Re-freeze runs of 2026-11-23 on `labels_20261123_r2`** (D-1 changed to the final label run with all 350 companies; D-2 as in the
  reruns; section 11): **A0 stays** for the same reason as in the reruns. A1 is better on pinball (minus A0 -0.0529 [-0.0764, -0.0293])
  and passes the B3 gate, but in 2022 its coverage is 0.8406 against A0's 0.9184. A0's p does not beat the base rate (Brier minus B2
  -0.0047 [-0.0109, +0.0012]).
- **Reruns of 2026-11-21, under decision D-2 as changed by longtimenos** (a withdrawn claim enters fitting and the value metrics with
  its reported value; section 10): **A0 stays.** No eligible candidate passes every gate of section 6.
  - A1 is better on pinball (minus A0 -0.0697 in the first runs, -0.0559 [-0.0800, -0.0336] here) and passes the B3 gate.
  - It fails the coverage gate: in 2022 its 80% coverage is 0.8471 against A0's 0.9275, a drop of 0.080 where the limit is 0.05.
  - A0's p does not beat the base rate (Brier minus B2 -0.0038 [-0.0110, +0.0021]).
- **First runs of 2026-11-20, under D-2 as first confirmed** (withdrawn claims left out of fitting and the value metrics; sections
  1-9): A1 passed all four gates and was selected (pinball minus A0 -0.0697 [-0.0923, -0.0469]).
- In both sets the 88 withdrawn test claims count as not fulfilled in every probability metric (ADR-0035), A6 and A7 fail, and A2-A5
  are ablations, not eligible.
- **Frozen (2026-11-23):** A0's final model on `labels_20261123_r2` is `m401_A0_frozen_20261123_r1`, published create-only at
  `gs://claimledger/models/m401_A0_frozen_20261123_r1/`. Its rolling metrics equal the r4 run's. Freeze manifest:
  `docs/evidence/ms4/freeze_20261123/`. It replaces the M4-01.6 freeze of 2026-11-21 (`m401_A0_frozen_20261121_r1`, on
  `labels_20261120_r6`; `docs/evidence/ms4/freeze/`). A1 was scored on held-out claims on the research branch before this protocol
  (section 9); the disclosure stays with every A1 result.

## 1. Counts (protocol section 2; recorded in its change log before the first fit)

From the 7,242 `level`/`yoy_pct` development rows of `labels_20261120_r6` (all revenue):
- 6,758 rows are scored or withdrawn, none conflicting;
- first-issue de-duplication leaves 3,964 claims;
- 5 implausible levels are left out, so **3,959 claims are modelled**.

The predictor leaves out the 32,172 scored development rows without a quantity that label store v5 adds (M4-12, M4-13) before claims
are built (`scored_rows_without_quantity`). On `labels_20261112_r3`, the M4-01.2 load check modelled 3,935 claims (99 withdrawn).

| Claims | Fulfilled | Not fulfilled | Withdrawn | Total |
|---|---|---|---|---|
| `level` | 2,035 | 365 | 52 | 2,452 |
| `yoy_pct` | 1,115 | 343 | 49 | 1,507 |
| history only, issued 2016-2018 | 1,168 | 249 | 13 | 1,430 |
| test year 2019 | 375 | 102 | 12 | 489 |
| 2020 | 256 | 52 | 62 | 370 |
| 2021 | 444 | 51 | 0 | 495 |
| 2022 | 381 | 129 | 0 | 510 |
| 2023 | 374 | 104 | 6 | 484 |
| 2024 | 152 | 21 | 8 | 181 |
| **all modelled** | 3,150 | 708 | 101 | 3,959 |

Fold sizes (value targets only, training / calibration): 2019 610 / 479, 2020 1,089 / 504, 2021 1,593 / 429, 2022 2,022 / 352,
2023 2,374 / 495, 2024 2,869 / 514. No test claim lacked a prediction (`insufficient_support` 0 in every run).

## 2. Every group A run

Every run reads the same label, processed and extraction files (A1 also the macro files), with `--withdrawn not_fulfilled --evaluate-only`, and scores the same 2,529 claims, 2,441 of them in
the value metrics. Differences against A0 are paired on the same claims. Every interval is company-clustered, 95%, with 1,000 draws
and bootstrap seed 20261104. The runs of record are the `_r2` runs and the seed reruns at commit `3e76304`.

The first runs at `9d62834` came before the count fix that the lead asked for (`docs/evidence/ms4/predictor/README.md`). Their
`metrics.json` files are byte-identical to the `_r2` runs'. So are the seed reruns', to the seed-20261104 runs'.

| Run id | Id | Seed | Commit | Pinball | Pinball - A0 | MAE - B3 | 80% cov. | Brier - B2 | ECE | Role |
|---|---|---|---|---|---|---|---|---|---|---|
| `m401_A0_s20261104_r2` | A0 | 20261104 | 3e76304 | 1.7094 | (reference) | -0.2249 [-0.4194, -0.0329] | 0.7997 | -0.0042 [-0.0111, +0.0015] | 0.0404 | reference (ADR-0028, served) |
| `m401_A1_s20261104_r2` | A1 | 20261104 | 3e76304 | 1.6397 | -0.0697 [-0.0923, -0.0469] | -0.3725 [-0.5404, -0.2106] | 0.8111 | -0.0054 [-0.0137, +0.0016] | 0.0330 | candidate: **selected** |
| `m401_A2_s20261104_r2` | A2 | 20261104 | 3e76304 | 1.7423 | +0.0329 [+0.0132, +0.0552] | -0.1565 [-0.3717, +0.0388] | 0.7849 | -0.0033 [-0.0102, +0.0022] | 0.0429 | ablation: no XBRL history |
| `m401_A3_s20261104_r2` | A3 | 20261104 | 3e76304 | 1.7118 | +0.0023 [-0.0122, +0.0184] | -0.2046 [-0.3897, -0.0242] | 0.7808 | -0.0057 [-0.0125, +0.0001] | 0.0389 | ablation: no track record |
| `m401_A4_s20261104_r2` | A4 | 20261104 | 3e76304 | 1.7076 | -0.0018 [-0.0048, +0.0014] | -0.2381 [-0.4349, -0.0462] | 0.7997 | -0.0039 [-0.0107, +0.0016] | 0.0383 | calibration: pooled |
| `m401_A5_s20261104_r2` | A5 | 20261104 | 3e76304 | 1.6906 | -0.0188 [-0.0410, +0.0059] | -0.3009 [-0.4836, -0.1227] | 0.6956 | -0.0030 [-0.0095, +0.0030] | 0.0704 | calibration: none |
| `m401_A6_s20261104_r2` | A6 | 20261104 | 3e76304 | 2.9538 | +1.2443 [+0.0350, +3.8372] | +2.9926 [-0.2128, +9.6562] | 0.7984 | +0.0004 [-0.0087, +0.0083] | 0.0420 | candidate: linear, fails |
| `m401_A7_s20261104_r2` | A7 | 20261104 | 3e76304 | 1.8117 | +0.1023 [+0.0663, +0.1419] | -0.0338 [-0.1878, +0.1205] | 0.7530 | +0.0083 [+0.0044, +0.0123] | 0.1117 | candidate: empirical, fails |
| `m401_A1_s20261105` | A1 | 20261105 | 3e76304 | 1.6397 | -0.0697 [-0.0923, -0.0469] | -0.3725 [-0.5404, -0.2106] | 0.8111 | -0.0054 [-0.0137, +0.0016] | 0.0330 | seed check |
| `m401_A1_s20261106` | A1 | 20261106 | 3e76304 | 1.6397 | -0.0697 [-0.0923, -0.0469] | -0.3725 [-0.5404, -0.2106] | 0.8111 | -0.0054 [-0.0137, +0.0016] | 0.0330 | seed check |
| `m401_A0_s20261105` | A0 | 20261105 | 3e76304 | 1.7094 | (reference) | -0.2249 [-0.4194, -0.0329] | 0.7997 | -0.0042 [-0.0111, +0.0015] | 0.0404 | seed check |
| `m401_A0_s20261106` | A0 | 20261106 | 3e76304 | 1.7094 | (reference) | -0.2249 [-0.4194, -0.0329] | 0.7997 | -0.0042 [-0.0111, +0.0015] | 0.0404 | seed check |
| `m401_A0_s20261104` | A0 | 20261104 | 9d62834 | 1.7094 | (reference) | -0.2249 [-0.4194, -0.0329] | 0.7997 | -0.0042 [-0.0111, +0.0015] | 0.0404 | first run, repeated as `_r2` |
| `m401_A1_s20261104` | A1 | 20261104 | 9d62834 | 1.6397 | -0.0697 [-0.0923, -0.0469] | -0.3725 [-0.5404, -0.2106] | 0.8111 | -0.0054 [-0.0137, +0.0016] | 0.0330 | first run, repeated as `_r2` |
| `m401_A2_s20261104` | A2 | 20261104 | 9d62834 | 1.7423 | +0.0329 [+0.0132, +0.0552] | -0.1565 [-0.3717, +0.0388] | 0.7849 | -0.0033 [-0.0102, +0.0022] | 0.0429 | first run, repeated as `_r2` |
| `m401_A3_s20261104` | A3 | 20261104 | 9d62834 | 1.7118 | +0.0023 [-0.0122, +0.0184] | -0.2046 [-0.3897, -0.0242] | 0.7808 | -0.0057 [-0.0125, +0.0001] | 0.0389 | first run, repeated as `_r2` |
| `m401_A4_s20261104` | A4 | 20261104 | 9d62834 | 1.7076 | -0.0018 [-0.0048, +0.0014] | -0.2381 [-0.4349, -0.0462] | 0.7997 | -0.0039 [-0.0107, +0.0016] | 0.0383 | first run, repeated as `_r2` |
| `m401_A5_s20261104` | A5 | 20261104 | 9d62834 | 1.6906 | -0.0188 [-0.0410, +0.0059] | -0.3009 [-0.4836, -0.1227] | 0.6956 | -0.0030 [-0.0095, +0.0030] | 0.0704 | first run, repeated as `_r2` |
| `m401_A6_s20261104` | A6 | 20261104 | 9d62834 | 2.9538 | +1.2443 [+0.0350, +3.8372] | +2.9926 [-0.2128, +9.6562] | 0.7984 | +0.0004 [-0.0087, +0.0083] | 0.0420 | first run, repeated as `_r2` |
| `m401_A7_s20261104` | A7 | 20261104 | 9d62834 | 1.8117 | +0.1023 [+0.0663, +0.1419] | -0.0338 [-0.1878, +0.1205] | 0.7530 | +0.0083 [+0.0044, +0.0123] | 0.1117 | first run, repeated as `_r2` |

Units: pinball (the mean over the 19 levels) and MAE of the median are in surprise units, percent of the guidance midpoint for
`level` and percentage points for `yoy_pct`. ECE uses 10 equal-width bins.

Failed attempts:
- The first count-first call raised the v5 `TypeError` (section 1) before any fit.
- Two attempts with the run wrapper stopped in the shell before any predictor started, so they produced no output (entry, Log):
  one call at 21:23, and four calls in one loop at 21:36, after which `seedcheck` refused for lack of runs (exit 2).

Each run took 9.5-49.5 s wall clock on one core (LightGBM `n_jobs=1`; A6 the longest) on an Apple M5 Pro, local CPU only.

## 3. Selection (section 6, group A)

First runs (2026-11-20). Under the reruns A0 stays (section 10).

| Gate | A1 | A6 | A7 |
|---|---|---|---|
| better: pinball - A0 entirely below 0 | -0.0697 [-0.0923, -0.0469]: pass | +1.2443 [+0.0350, +3.8372]: fail | +0.1023 [+0.0663, +0.1419]: fail |
| coverage: pooled in [0.75, 0.85] | 0.8111: pass | 0.7984: pass | 0.7530: pass |
| coverage: no test year more than 0.05 below A0 | largest drop 0.0105 (2019): pass | 2024 0.8208 against 0.9075: fail | 2019 0.7254 against 0.8176; 2022 0.7157 against 0.8314: fail |
| numeric baseline: MAE - B3 entirely below 0 | -0.3725 [-0.5404, -0.2106]: pass | +2.9926 [-0.2128, +9.6562]: fail | -0.0338 [-0.1878, +0.1205]: fail |
| seeds: the sign kept under 20261104-06 | kept (section 8) | not run | not run |
| **Result** | **replaces A0** (item 1; the only one passing, so item 2 does not apply) | fails | fails |

What followed from item 5 under the first runs: replacing A0 changes the served specification, so it needs a new ADR (ADR-0028,
Consequences) and a new model run id at the freeze (M4-01.6). After the reruns A0 stays, so no such ADR is needed. A0
(`m304_v0_base_20261108_r1`) is still the served model.

## 4. Ablations and calibration choices (A2-A5 next to A0; section 6, item 4: not eligible)

| Id | Change from A0 | Pinball - A0 | MAE - A0 | Brier - A0 | 80% cov. | Width |
|---|---|---|---|---|---|---|
| A0 | none | | | | 0.7997 | 12.47 |
| A2 | drops the 7 XBRL-history features | +0.0329 [+0.0132, +0.0552] | +0.0685 [+0.0124, +0.1267] | +0.0009 [-0.0029, +0.0045] | 0.7849 | 12.33 |
| A3 | drops the 3 track-record features | +0.0023 [-0.0122, +0.0184] | +0.0203 [-0.0265, +0.0722] | -0.0015 [-0.0044, +0.0012] | 0.7808 | 12.29 |
| A4 | one calibration group | -0.0018 [-0.0048, +0.0014] | -0.0132 [-0.0210, -0.0049] | +0.0003 [-0.0007, +0.0013] | 0.7997 | 12.19 |
| A5 | no conformal step | -0.0188 [-0.0410, +0.0059] | -0.0760 [-0.1201, -0.0307] | +0.0012 [-0.0031, +0.0057] | 0.6956 | 8.62 |

- The company's XBRL history helps: dropping it (A2) is worse on pinball and MAE.
- The track record adds nothing measurable (A3).
- Per-kind and pooled calibration are indistinguishable on pinball (A4).
- Without the conformal step (A5) the intervals are 31% narrower and cover 0.70: the calibration step is what keeps coverage near 0.80.

## 5. M2-09 numeric baselines on the same claims (ADR-0028)

On the same 2,529 claims (2,441 in the value metrics):

| Baseline | Value | Probability |
|---|---|---|
| B1 always fulfilled | | Brier 0.2163, ECE 0.2163 |
| B2 the fold's base rate | | Brier 0.1720, ECE 0.0469 |
| B3 the guidance midpoint | MAE 4.3253, RMSE 7.6821 | |
| B4 the prior surprise (the midpoint for the 7.2% of claims with fewer than 2 earlier ones) | MAE 4.3265, RMSE 7.4738 | |

| Id | MAE | MAE - B3 | MAE - B4 | RMSE | Brier | Brier - B2 |
|---|---|---|---|---|---|---|
| A0 | 4.1004 | -0.2249 [-0.4194, -0.0329] | -0.2261 [-0.3871, -0.0783] | 7.3699 | 0.1678 | -0.0042 [-0.0111, +0.0015] |
| A1 | 3.9528 | -0.3725 [-0.5404, -0.2106] | -0.3737 [-0.5274, -0.2253] | 7.3066 | 0.1665 | -0.0054 [-0.0137, +0.0016] |
| A2 | 4.1688 | -0.1565 [-0.3717, +0.0388] | -0.1577 [-0.3187, -0.0110] | 7.4715 | 0.1687 | -0.0033 [-0.0102, +0.0022] |
| A3 | 4.1207 | -0.2046 [-0.3897, -0.0242] | -0.2058 [-0.3826, -0.0458] | 7.3958 | 0.1663 | -0.0057 [-0.0125, +0.0001] |
| A4 | 4.0872 | -0.2381 [-0.4349, -0.0462] | -0.2393 [-0.4026, -0.0911] | 7.3651 | 0.1681 | -0.0039 [-0.0107, +0.0016] |
| A5 | 4.0244 | -0.3009 [-0.4836, -0.1227] | -0.3021 [-0.4617, -0.1543] | 7.3554 | 0.1690 | -0.0030 [-0.0095, +0.0030] |
| A6 | 7.3179 | +2.9926 [-0.2128, +9.6562] | +2.9914 [-0.1729, +9.7241] | 67.8455 | 0.1723 | +0.0004 [-0.0087, +0.0083] |
| A7 | 4.2915 | -0.0338 [-0.1878, +0.1205] | -0.0350 [-0.2099, +0.1412] | 7.5966 | 0.1803 | +0.0083 [+0.0044, +0.0123] |

- Every LightGBM variant beats B3 and B4 on MAE except A2 against B3.
- No candidate's Brier beats B2: every interval of Brier - B2 includes zero or lies above it.
- A6's RMSE of 67.8 comes from a few claims: 4 have an absolute error above 1,000 (the largest 1,907). Without its 10 largest
  errors, A6's RMSE is 7.21.

Murphy decomposition (10 bins; brier = reliability - resolution + uncertainty + within-bin):

| | Brier | Reliability | Resolution | Uncertainty | Within-bin |
|---|---|---|---|---|---|
| A0 | 0.167777 | 0.003278 | 0.004623 | 0.169509 | -0.000387 |
| A1 | 0.166508 | 0.002633 | 0.005927 | 0.169509 | 0.000292 |
| B2 | 0.171954 | 0.002343 | 0.000912 | 0.169509 | 0.001013 |

A1 resolves more than B2 (0.0059 against 0.0009) but is less reliable (0.0026 against 0.0023).

## 6. 80% coverage by test year (the limit ADR-0028 asks every result to show)

| Id | 2019 (n 477) | 2020 (308) | 2021 (495) | 2022 (510) | 2023 (478) | 2024 (173) | pooled (2,441) |
|---|---|---|---|---|---|---|---|
| A0 | 0.8176 | 0.5455 | 0.8182 | 0.8314 | 0.8536 | 0.9075 | 0.7997 |
| A1 | 0.8071 | 0.5682 | 0.8364 | 0.8333 | 0.8828 | 0.9191 | 0.8111 |
| A2 | 0.7862 | 0.5519 | 0.8182 | 0.8294 | 0.8138 | 0.8902 | 0.7849 |
| A3 | 0.7966 | 0.5390 | 0.8020 | 0.8039 | 0.8410 | 0.8728 | 0.7808 |
| A4 | 0.8176 | 0.5617 | 0.8101 | 0.8314 | 0.8515 | 0.9075 | 0.7997 |
| A5 | 0.6499 | 0.4675 | 0.5495 | 0.8118 | 0.8556 | 0.8613 | 0.6956 |
| A6 | 0.7736 | 0.6299 | 0.8364 | 0.8333 | 0.8473 | 0.8208 | 0.7984 |
| A7 | 0.7254 | 0.5519 | 0.8303 | 0.7157 | 0.8054 | 0.9306 | 0.7530 |

In 2020 every candidate covers between 0.47 and 0.63. The interval assumes the test year resembles the calibration year, and 2020
did not.

## 7. A0 and A1 by claim kind, company group and year (n with each)

| Block | n (value, withdrawn) | A0 pinball | A1 pinball | A0 MAE - B3 | A1 MAE - B3 | A0 cov. | A1 cov. |
|---|---|---|---|---|---|---|---|
| `level` | 1,542 (1,501, 41) | 1.5960 | 1.5159 | -0.2641 [-0.4706, -0.0665] | -0.4533 [-0.6356, -0.2780] | 0.8048 | 0.8254 |
| `yoy_pct` | 987 (940, 47) | 1.8906 | 1.8376 | -0.1624 [-0.3868, +0.0474] | -0.2433 [-0.4219, -0.0730] | 0.7915 | 0.7883 |
| original 50 | 717 (705, 12) | 1.2171 | 1.1510 | -0.4028 [-0.8638, -0.0076] | -0.5486 [-0.9617, -0.1932] | 0.8383 | 0.8440 |
| added 300 | 1,812 (1,736, 76) | 1.9094 | 1.8382 | -0.1527 [-0.4008, +0.0343] | -0.3009 [-0.4980, -0.1430] | 0.7840 | 0.7978 |

The pooled gain of A1 comes from 2022-2024. Pinball by test year, A0 against A1:

| | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|
| A0 | 1.3662 | 2.8152 | 1.7449 | 1.7360 | 1.5083 | 1.0630 |
| A1 | 1.3738 | 2.8221 | 1.7526 | 1.5212 | 1.4003 | 0.9564 |

A1 is slightly worse in 2019-2021 and better in 2022-2024. Section 6 decides on the pooled pinball, so this does not change the
selection. It does show that the gain depends on the macro regime of the test years.

## 8. Seed check (section 3)

A1 and A0 were rerun with seeds 20261105 and 20261106 at the same commit (`src.predict.seedcheck`,
`docs/evidence/ms4/predictor/seedcheck_A1/seed_check.json`).
- At every seed: A1's pinball 1.6397 minus A0's 1.7094 is -0.0697 [-0.0923, -0.0469] on the same 2,441 claims (130 companies).
- The sign was kept under all three seeds. Both sides' predictions are identical across seeds, so the spread of the difference is 0.
- This was expected: config c1 has no bagging and no feature subsampling, so LightGBM's seed changes no prediction here. The check
  therefore confirms one sign; it does not measure seed variance.
- With each run's seed used as the bootstrap seed, the interval moves by at most 0.0024: [-0.0923, -0.0479] at 20261105,
  [-0.0930, -0.0455] at 20261106.

## 9. Showing p, group B's B1 and what follows

- **Item 6:** A1's Brier minus B2 is -0.0054 [-0.0137, +0.0016], an interval that includes zero. Under item 6 the product would show
  the base rate with its interval and n, not A1's p. D-4 makes group B's probability the served one at every horizon, so item 6
  does not decide what is shown.
- **B1 for group B (first runs):** A1's per-claim rolling predictions, run `m401_A1_s20261104_r2`. The file is local and gitignored: path,
  sha256 and columns are in the entry's Outcome. It has 2,529 claims with `p_fulfilled` and a boolean `withdrawn` (88 true), so B1
  can be scored with or without withdrawn claims.
- **Held-out disclosure (section 9, D-3):** the research branch scored a `base+macro` t0 variant on held-out claims before this
  protocol: Brier 0.120 against the base rate's 0.099 (`docs/experiments/ms3-predictor.md`, Limitations). That number played no part
  in this selection.
- **Before M4-02:**
  - the freeze (M4-01.6) is done: A0 as `m401_A0_frozen_20261121_r1` (the ADR for A1 was needed only under the first runs);
  - `src/eval/candidates.py` should pass `withdrawn="reported_value"`, the frozen A0's handling, so that held-out features match training
    (`docs/worklog/longtimenos/1120.md`, M4-01.2 Handoff).

## 10. Reruns under D-2 as changed (2026-11-21)

longtimenos changed D-2 to "include with the reported value" (protocol, sections 2 and 10 and the change log of 2026-11-21). A
withdrawn claim whose reported value exists and became public before 2025-01-01 enters fitting and the value metrics, and counts as
resolved on the day that value became public. Everything else is as in sections 1-9: label run, folds, seeds, candidates and the
selection rule. Runs `m401_<id>_s<seed>_r3` at `dc1a538` (`runs_r3.tsv`, `compare_group_a_r3.json`, `seedcheck_A1_r3/`); all 16
exited 0, and the held-out access log stayed at 0 lines.

**Counts.** 3,959 modelled claims, 101 withdrawn. 92 have a reported value, all public before 2025-01-01, and 34 of those values meet
the guidance. Test claims 2019-2024: 2,529, of which 88 withdrawn. Claims in the value metrics: 2,525 (2,441 in the first runs).

| Run | Pinball | Pinball - A0 [95%] | MAE | 80% coverage | Brier | Brier - A0 [95%] |
|---|---|---|---|---|---|---|
| A0 | 1.8531 | | 4.3826 | 0.8004 | 0.1672 | |
| A1 | 1.7973 | -0.0559 [-0.0800, -0.0336] | 4.2688 | 0.7956 | 0.1681 | +0.0008 [-0.0039, +0.0054] |
| A2 | 1.8773 | +0.0241 [+0.0013, +0.0461] | 4.4277 | 0.7869 | 0.1666 | -0.0006 [-0.0042, +0.0026] |
| A3 | 1.8540 | +0.0009 [-0.0160, +0.0201] | 4.4207 | 0.7952 | 0.1637 | -0.0035 [-0.0061, -0.0009] |
| A4 | 1.8526 | -0.0005 [-0.0041, +0.0033] | 4.3686 | 0.8008 | 0.1671 | -0.0002 [-0.0013, +0.0010] |
| A5 | 1.8407 | -0.0125 [-0.0314, +0.0104] | 4.3192 | 0.6796 | 0.1679 | +0.0006 [-0.0040, +0.0055] |
| A6 | 3.0276 | +1.1745 [+0.0352, +3.7374] | 7.4526 | 0.8067 | 0.1725 | +0.0052 [-0.0016, +0.0122] |
| A7 | 1.9488 | +0.0957 [+0.0600, +0.1399] | 4.5577 | 0.7818 | 0.1776 | +0.0103 [+0.0049, +0.0166] |

Paired on 2,525 claims (pinball, MAE) and 2,529 (Brier), company-clustered 95% intervals (1,000 draws, seed 20261104).

| Gate (section 6, item 1) | A1 | A6 | A7 |
|---|---|---|---|
| better: pinball - A0 entirely below 0 | -0.0559 [-0.0800, -0.0336]: pass | +1.1745 [+0.0352, +3.7374]: fail | +0.0957 [+0.0600, +0.1399]: fail |
| coverage: pooled in [0.75, 0.85] | 0.7956: pass | 0.8067: pass | 0.7818: pass |
| coverage: no test year more than 0.05 below A0 | 2022 0.8471 against 0.9275: fail | pass | 2019 0.7301 against 0.8078: fail |
| numeric baseline: MAE - B3 entirely below 0 | -0.3551 [-0.5205, -0.1983]: pass | +2.8287 [-0.2171, +9.4333]: fail | -0.0662 [-0.2043, +0.0709]: fail |
| seeds: the sign kept under 20261104-06 | kept, spread 0 | not run | not run |
| **Result** | fails | fails | fails |

**A0 stays** (item 3). The seed check ran on A1 against A0 by the rule declared before the first runs (when A0 stays, the candidate
side is the eligible candidate with the lowest pinball); config c1 is deterministic, so the predictions are identical across seeds.

**Coverage by test year, A0 / A1:** 2019 0.808 / 0.796; 2020 0.508 / 0.500; 2021 0.820 / 0.836; 2022 0.928 / 0.847; 2023 0.843 / 0.901;
2024 0.853 / 0.864. Fold 2022 calibrates on the claims resolved in 2021, which now include 58 withdrawn claims whose values became
public in 2021 (mean absolute surprise 12.8%, against 4.0% for the other claims). A0's 2022 intervals widen (mean width 20.1, 16.5 in
the first runs) and cover 0.928; A1's narrow (12.4). The gate compares A1 with A0's coverage, not with the nominal 0.80. It was fixed
before any result and is applied as written.

**Baselines on the same claims:** B3 (guidance midpoint) MAE 4.6239, B4 (prior surprise) MAE 4.6743; A0's MAE minus B3 -0.2413
[-0.4473, -0.0632]. B1 (always fulfilled) Brier 0.2163; B2 (base rate) Brier 0.1710, ECE 0.026. The base rate moved from 0.1720 because
a withdrawn claim with a value now enters the folds on the day its value became public, after its withdrawal.

**Item 6 and B1:** A0's Brier minus B2 is -0.0038 [-0.0110, +0.0021], so item 6 would show the base rate (under D-4 group B serves the
probability). Group B's B1 is now A0 (section 4: the candidate frozen by section 6): run `m401_A0_s20261104_r3`, local; path and
sha256 in the work log.

## 11. Re-freeze runs on `labels_20261123_r2` (2026-11-23)

longtimenos decided on 2026-11-23 to re-freeze on the final label run. D-1 became `labels_20261123_r2` (all 350 companies; protocol
sections 2 and 10 and the change log) before any run on it. Everything else is as in section 10: D-2 as changed, folds, seeds,
candidates and the selection rule. Runs `m401_<id>_s<seed>_r4` at `6bf10db` (`runs_r4.tsv`, `compare_group_a_r4.json`,
`seedcheck_A1_r4/`); all 16 exited 0, and the held-out access log stayed at 0 lines.

**Counts.** 4,064 modelled claims, 104 withdrawn (r6: 3,959 and 101). 95 withdrawn claims have a reported value public before
2025-01-01, and 35 of those values meet the guidance. Test claims 2019-2024: 2,607, of which 91 withdrawn. Claims in the value metrics:
2,603.

| Run | Pinball | Pinball - A0 [95%] | MAE | 80% coverage | Brier | Brier - A0 [95%] |
|---|---|---|---|---|---|---|
| A0 | 1.8803 | | 4.4559 | 0.7964 | 0.1646 | |
| A1 | 1.8274 | -0.0529 [-0.0764, -0.0293] | 4.3617 | 0.8029 | 0.1660 | +0.0014 [-0.0036, +0.0060] |
| A2 | 1.9060 | +0.0257 [+0.0033, +0.0500] | 4.5046 | 0.7937 | 0.1649 | +0.0003 [-0.0036, +0.0038] |
| A3 | 1.8797 | -0.0006 [-0.0156, +0.0161] | 4.4983 | 0.7895 | 0.1619 | -0.0027 [-0.0054, -0.0004] |
| A4 | 1.8801 | -0.0002 [-0.0041, +0.0036] | 4.4535 | 0.8014 | 0.1642 | -0.0004 [-0.0016, +0.0007] |
| A5 | 1.8725 | -0.0078 [-0.0292, +0.0150] | 4.4034 | 0.6596 | 0.1644 | -0.0002 [-0.0048, +0.0045] |
| A6 | 2.7265 | +0.8463 [+0.0273, +2.6360] | 6.1862 | 0.8037 | 0.1701 | +0.0055 [-0.0012, +0.0124] |
| A7 | 1.9752 | +0.0949 [+0.0568, +0.1389] | 4.6334 | 0.7803 | 0.1752 | +0.0105 [+0.0049, +0.0167] |

Paired on 2,603 claims (pinball, MAE) and 2,607 (Brier), company-clustered 95% intervals (1,000 draws, seed 20261104).

| Gate (section 6, item 1) | A1 | A6 | A7 |
|---|---|---|---|
| better: pinball - A0 entirely below 0 | -0.0529 [-0.0764, -0.0293]: pass | +0.8463 [+0.0273, +2.6360]: fail | +0.0949 [+0.0568, +0.1389]: fail |
| coverage: pooled in [0.75, 0.85] | 0.8029: pass | 0.8037: pass | 0.7803: pass |
| coverage: no test year more than 0.05 below A0 | 2022 0.8406 against 0.9184: fail | pass | 2023 0.7920 against 0.8600: fail |
| numeric baseline: MAE - B3 entirely below 0 | -0.3610 [-0.5289, -0.2121]: pass | +1.4635 [-0.2368, +4.9693]: fail | -0.0893 [-0.2318, +0.0484]: fail |
| seeds: the sign kept under 20261104-06 | kept, spread 0 | not run | not run |
| **Result** | fails | fails | fails |

**A0 stays** (item 3), as in section 10.

**Coverage by test year, A0 / A1:** 2019 0.786 / 0.804; 2020 0.492 / 0.521; 2021 0.824 / 0.835; 2022 0.918 / 0.841; 2023 0.860 / 0.910;
2024 0.859 / 0.898.

**Baselines on the same claims:** B3 (guidance midpoint) MAE 4.7227, B4 (prior surprise) MAE 4.7633; A0's MAE minus B3 -0.2668
[-0.4589, -0.0898]. B1 (always fulfilled) Brier 0.2137; B2 (base rate) Brier 0.1693, ECE 0.0225.

**Item 6 and B1:** A0's Brier minus B2 is -0.0047 [-0.0109, +0.0012], so item 6 shows the base rate. Group B's B1 is A0 of this run
(`m401_A0_s20261104_r4`, local).

**Frozen:** `m401_A0_frozen_20261123_r1` (`--candidate A0 --withdrawn reported_value --seed 20261104`, at `6bf10db`): trained on the
3,554 development claims resolved before 2024-01-01 and calibrated on the 501 resolved in 2024; 287 live claims predicted. Its rolling
`metrics.json` and `rolling.parquet` are byte-identical to the r4 run's. Published create-only with read-back sha256; freeze manifest
`docs/evidence/ms4/freeze_20261123/`. The model that M5-03's newest pointer names (`m503_ci_20261124_45305731662`, A0's specification
retrained by CI on the same label run) gives the same predictions: probabilities identical, value quantiles within 6.1e-5.
