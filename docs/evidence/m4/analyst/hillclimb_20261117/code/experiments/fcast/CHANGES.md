# Experiment T1-2 (alias `fcast`): statistical revenue-forecast engines -> P(actual clears the claim's threshold)

Research, development data only. Selection folds 2019-2022 only (`train.py --years 2019 2020 2021 2022`); the confirmation split was
never evaluated or read. No analyst data in the block, no labels used to build it, no LLM, no network.

## Result
**Negative.** The forecast block does not help, with or without analyst data, in any of the three variants. At 30 days (all claims with
a consensus, n = 1,812) dyn+x stays 0.0125 to 0.0132 Brier worse than the consensus-only model (intervals exclude 0), and both+x ties the
consensus, as `both` already does. Paired against its own base model, every variant is a tie at 30 days: dyn+x - dynamic is +0.0004 to
+0.0012 and both+x - both is -0.0004 to +0.0006, all intervals straddling 0. At t0 the full block hurts (dyn+x - dynamic +0.0045
[+0.0019, +0.0071]). Standalone, the engines' probabilities rank claims much worse than the consensus-only model: 30-day AUC 0.811
(srw) and 0.785 (xs) against 0.902. On single-quarter claims they barely discriminate (AUC 0.59 / 0.55 against 0.70). The one
consistent positive signal is in claims not yet revised at 90 days (see "Subgroup"). It is exploratory only.

## What was built (files in this directory)
- `fcast_lib.py`: the engines, the historical-error (analog) machinery, sigma, and the per-claim features.
- `build_features.py`: builds `RUNS/outputs/<alias>/features.parquet` (one row per sid, all 119,129 sids, NaN allowed), plus
  `analog_errors.parquet` (diagnostics), `states_features.parquet` and `meta_features.json`. Logs go to `RUNS/logs/<alias>/build_*.log`.
- `diag_engines.py`: the design-choice diagnostics, using only errors public before 2019-01-01 (drift window, scale estimator, srw vs xs).
- `pit_test.py`: the point-in-time perturbation test.
- `standalone.py`: fc p alone vs the consensus-only model, plus encompassing. `report.py`: the eval lines and paired differences.
- The harness (`RUNS/bench`) was used unchanged.

**Engine 1, `srw` (firm time series):** a seasonal random walk with drift. Quarter q is forecast from origin t (the latest quarter public
by tau) as `rev[q-4m] * exp(m*g)`, where m >= 1 is the number of years back to a public quarter and g is the mean clipped log YoY growth
of the last W public quarters.
**Engine 2, `xs` (So 2013 style):** one pooled LightGBM regression (huber; 15 leaves; 300 trees; OMP_NUM_THREADS=1) of the log YoY
growth of quarter t+h (h = 1..8) on characteristics at origin t:
- YoY lags 1-4, mean and std of the last 8, the mean of the last 4;
- QoQ and the seasonal QoQ change;
- size and history length;
- the SIC2 and market mean growth of the same calendar quarter, as of the information date;
- h and the target fiscal quarter.

It is retrained on an expanding window, once per calendar quarter (56 models, 2011Q1-2024Q4). The model for a snapshot dated tau is
fitted only on rows whose origin date and target public date are both before the first day of tau's calendar quarter.
**Full-year targets:** the target year's quarters public by tau are summed with forecasts of the remaining quarters.
**Sigma (log scale), per engine and forecast state:**
- **States:** single quarter h = target - origin; full year k = 3/2/1 target-year quarters public, or k = 0 with the origin's lag L = 0..4.
- **Errors used:** log(actual/forecast) of every past target in the same state, each rebuilt from the real-time information set of its
  origin. xs errors come from the model of the origin date's quarter, so they are out of sample.
- **Estimate:** sigma = 1.2533 * (sum of the company's clipped |e| + N0 * pooled mean) / (n_company + N0), with N0 = 6. Company errors
  are those public by tau; pooled errors are those public before the first day of tau's calendar quarter.

**Features, per engine e in {srw, xs}:**
- `fc_e_rel`: forecast vs threshold. Percent for level claims; growth points for growth claims, with the prior-year period as base
  (forecast too when it is not yet public).
- `fc_e_z = (log thr_rev - log F) / sigma`.
- `fc_e_p = 1 - Phi(z)` for 'ge' claims, `Phi(z)` for 'le'.
- `fc_e_sig`: sigma, in percent.

`fcast_known` is the latest public date of anything the row used: company quarters, peers' quarters, the latest model row, and the
latest pooled and company errors.

## Design choices: data public before 2019-01-01, no claim outcomes (`diag_engines.py`, log `RUNS/logs/fcast/diag_*.log`)
- **Drift window W = 1 (the latest YoY growth).** It has the lowest MAE in every state that matters near the release:

  | Drift window | q1 MAE | fy3 MAE | fy2 MAE |
  |---|---|---|---|
  | W = 1 | 0.125 | 0.031 | 0.062 |
  | W = 4 | 0.155 | 0.041 | 0.083 |

  W = 2-4 is better only for fy0L0. Variant V3 runs the brief's suggested W = 4.
- **Scale: clipped mean absolute error x 1.2533, not RMS.** It ranks future absolute errors best:

  | Scale estimator | Spearman q1 | Spearman fy3 | Spearman fy2 |
  |---|---|---|---|
  | Clipped MAE (chosen) | 0.460 | 0.359 | 0.362 |
  | RMS clipped at 0.5 | 0.430 | 0.221 | 0.324 |

  Errors are very fat-tailed: q1 median |e| is 4.5%, but 5% of errors exceed 50%. Per-company RMS ranges from 4% to 29%.
- The xs LightGBM settings, N0 = 6 and the clips were fixed a priori, not tuned.
- **Engine accuracy before 2019 (MAE):** srw is better one step ahead and xs is better at long horizons.

  | State | srw MAE | xs MAE |
  |---|---|---|
  | q1 | 0.125 | 0.136 |
  | fy3 | 0.031 | 0.035 |
  | fy2 | 0.062 | 0.067 |
  | fy1 | 0.105 | 0.096 |
  | fy0L0 | 0.161 | 0.129 |
  | fy0L1 | 0.170 | 0.144 |

## Point-in-time argument
1. **Snapshot information set:** the company's quarters with `known <= tau`; the origin is the latest of them. Peers' growth is used
   only when both of its quarters are public by tau.
2. **Expanding-window retraining:** the xs model used at tau is fitted on rows with `max(origin_day, target public day) < first day of
   tau's calendar quarter`.
   - Each historical origin row is built from the real-time information set at the origin quarter's own filing date: quarters <= t
     public by then, and peers as of then. So a row's inclusion depends only on its own origin and target dates.
   - The model's latest row date (< quarter start <= tau) enters `fcast_known`.
3. **Sigma:** company errors are public by tau and pooled errors before the first day of tau's quarter. Each historical error is rebuilt
   from the real-time information set at its origin. xs historical errors use the model fitted before the origin date's quarter.
4. **Inputs:** quarters public after the last snapshot (2024-12-10; 1,422 rows, which carry the 2025-26 outcomes) are dropped at load.
   Claims are read for the threshold only. Snapshots are read for `sid, i, tau` only: no labels and no `c_*` columns.
5. **Tests, all passed on the final build:**
   - **Harness check** (`fcast_known <= tau`): passes.
   - **Perturbation test** (`pit_test.py`): the revenue of every quarter public after D is multiplied by U(0.5, 1.5), known dates kept,
     and everything is rebuilt.

     | D | Snapshots on or before D | Changed cells on or before D | Snapshots after D | Changed after D |
     |---|---|---|---|---|
     | 2017-11-14 | 23,009 | 0 | 96,120 | about 91,000 |
     | 2020-06-30 | 62,621 | 0 | 56,508 | about 54,000 |

     The changes after D show the test has power.
   - **Drop-late vs keep-late builds** (`--keep-late`): bit-identical, so no inclusion rule depends on later filings.

## Bug found and fixed (pass 1 superseded)
The drop-late vs keep-late check first failed (xs features differed). It found two problems in the xs training rows and analogs.
- **Negative index (the real bug).** For origins with t+h < 4, `has[q-4]` used a negative index that wrapped to the end of the series.
  The rows got garbage targets: a 2010 quarter compared with one from years later. Those rows entered models only after the wrapped
  quarter was public, so there was no value leak, but the xs engine was trained partly on wrong targets.
- **Inclusion rule.** A row's date was the latest public date of every quarter in its 12-quarter window, taken from the full panel. So
  rows whose window held a quarter first reported late were excluded: a selection based on a later filing. Fixed by item 2 above.

Pass 1 results (superseded, kept in `metrics_selection_pass1_superseded.json` and `RUNS/logs/fcast/report_pass1_superseded.log`), at
30 days, all claims:

| Variant (pass 1) | dyn+x | both+x |
|---|---|---|
| V1 | 0.0970 | 0.0854 |
| V2 | 0.0965 | 0.0857 |
| V3 | 0.0964 | 0.0847 |

The conclusion was the same as in pass 2.

## Coverage (share of snapshots with fc p)
| Point | All snapshots | Full year | Single quarter | Selection comparison rows |
|---|---|---|---|---|
| 30 days | 97.9% | 96.5% | 99.4% | 98.3% of 1,812 |
| 90 days | 97.5% | 96.5% | 99.3% | 98.2% of 1,468 |

Full-year rows are missing when a base or target-year quarter is absent from XBRL (data gaps).

## Evaluation (pass 2, final): selection folds 2019-2022, claims with a consensus
Baseline at 30 days: consensus 0.0832, dynamic 0.0952, both 0.0846. Intervals are company-clustered bootstrap 95% (1,000 resamples).
"Paired" is the block against its own base model on the same rows.

V1 `fcast`: W = 1, all 8 features.

| group, point | n | dyn+x | both+x | dyn+x - cons | both+x - cons | paired dyn+x - dyn | paired both+x - both |
|---|---|---|---|---|---|---|---|
| all t0 | 1797 | 0.1660 | 0.1697 | -0.0010 [-0.0081, +0.0063] | +0.0027 [-0.0030, +0.0091] | +0.0045 [+0.0019, +0.0071] | +0.0032 [+0.0007, +0.0060] |
| all 90 | 1468 | 0.0990 | 0.0908 | +0.0041 [-0.0050, +0.0129] | -0.0040 [-0.0111, +0.0025] | +0.0021 [-0.0017, +0.0062] | +0.0012 [-0.0022, +0.0043] |
| all 30 | 1812 | 0.0963 | 0.0851 | +0.0131 [+0.0067, +0.0202] | +0.0020 [-0.0028, +0.0070] | +0.0011 [-0.0021, +0.0045] | +0.0005 [-0.0018, +0.0028] |
| all 7 | 1813 | 0.0968 | 0.0853 | +0.0177 [+0.0115, +0.0245] | +0.0063 [+0.0013, +0.0113] | +0.0011 [-0.0020, +0.0044] | +0.0010 [-0.0013, +0.0036] |
| single_quarter 30 | 814 | 0.1160 | 0.1115 | +0.0112 [+0.0045, +0.0179] | +0.0066 [+0.0020, +0.0118] | +0.0015 [-0.0002, +0.0033] | +0.0003 [-0.0018, +0.0025] |

V2 `fcast_z`: only fc_srw_z and fc_xs_z.

| group, point | dyn+x | both+x | dyn+x - cons | both+x - cons | paired dyn+x - dyn | paired both+x - both |
|---|---|---|---|---|---|---|
| all t0 | 0.1665 | 0.1696 | -0.0005 [-0.0076, +0.0070] | +0.0026 [-0.0031, +0.0088] | +0.0049 [+0.0023, +0.0077] | +0.0031 [+0.0010, +0.0053] |
| all 90 | 0.0985 | 0.0905 | +0.0037 [-0.0047, +0.0130] | -0.0043 [-0.0107, +0.0020] | +0.0016 [-0.0008, +0.0044] | +0.0009 [-0.0011, +0.0029] |
| all 30 | 0.0964 | 0.0852 | +0.0132 [+0.0070, +0.0206] | +0.0021 [-0.0026, +0.0068] | +0.0012 [-0.0011, +0.0036] | +0.0006 [-0.0008, +0.0020] |
| all 7 | 0.0968 | 0.0854 | +0.0177 [+0.0112, +0.0245] | +0.0063 [+0.0017, +0.0110] | +0.0011 [-0.0012, +0.0035] | +0.0011 [-0.0003, +0.0026] |
| single_quarter 30 | 0.1153 | 0.1113 | +0.0105 [+0.0033, +0.0180] | +0.0065 [+0.0010, +0.0125] | +0.0008 [-0.0001, +0.0018] | +0.0002 [-0.0012, +0.0016] |

V3 `fcast_w4`: W = 4 (the brief's suggested drift), all 8 features.

| group, point | dyn+x | both+x | dyn+x - cons | both+x - cons | paired dyn+x - dyn | paired both+x - both |
|---|---|---|---|---|---|---|
| all t0 | 0.1637 | 0.1702 | -0.0032 [-0.0098, +0.0036] | +0.0032 [-0.0024, +0.0093] | +0.0022 [-0.0015, +0.0062] | +0.0037 [+0.0002, +0.0077] |
| all 90 | 0.0963 | 0.0882 | +0.0014 [-0.0069, +0.0098] | -0.0066 [-0.0128, -0.0006] | -0.0006 [-0.0043, +0.0030] | -0.0015 [-0.0037, +0.0010] |
| all 30 | 0.0956 | 0.0843 | +0.0125 [+0.0064, +0.0191] | +0.0011 [-0.0035, +0.0058] | +0.0004 [-0.0028, +0.0035] | -0.0004 [-0.0023, +0.0016] |
| all 7 | 0.0961 | 0.0842 | +0.0171 [+0.0109, +0.0239] | +0.0051 [+0.0003, +0.0101] | +0.0005 [-0.0027, +0.0033] | -0.0001 [-0.0021, +0.0019] |
| single_quarter 30 | 0.1153 | 0.1116 | +0.0105 [+0.0032, +0.0177] | +0.0068 [+0.0014, +0.0126] | +0.0008 [-0.0009, +0.0025] | +0.0004 [-0.0013, +0.0019] |

**V3 both+x at 90 days.** It beats the consensus with an interval excluding 0 (-0.0066; full-year -0.0110 [-0.0211, -0.0023]). But the
baseline `both` is already -0.0052 [-0.0112, +0.0006], and V3 vs both is -0.0015 [-0.0037, +0.0010]. So this is not evidence that the
block adds anything.

**Subgroup (exploratory).** Not-yet-revised claims, block vs its own base model:

| Variant | 90d, dyn+x - dynamic | 90d, both+x - both | 30d, dyn+x - dynamic |
|---|---|---|---|
| V1 | -0.0037 [-0.0081, +0.0001] | not significant | -0.0026 [-0.0056, +0.0002] |
| V3 | -0.0063 [-0.0117, -0.0019] | -0.0039 [-0.0066, -0.0013] | -0.0033 [-0.0071, -0.0001] |

The direction is the same in V1 and V3, but this was found after 3 variants x 12 rows, so treat it as a hypothesis to confirm, not a
result.

**Decomposition at 30 days (V1):**

| Model | Brier | Reliability | Resolution |
|---|---|---|---|
| consensus | 0.0832 | 0.0058 | 0.0862 |
| dynamic | 0.0952 | 0.0032 | 0.0717 |
| dyn+x | 0.0963 | 0.0031 | 0.0705 |
| both | 0.0846 | 0.0033 | 0.0811 |
| both+x | 0.0851 | 0.0032 | 0.0817 |

The block adds no resolution.

**Encompassing at 30 days (harness, V1):** w_dyn+x 0.42 [0.19, 0.67] and w_cons 0.91 [0.70, 1.10]. This is the same as dynamic's
0.44 / 0.91 in the base run.

## Standalone fc p vs the consensus-only model (V1; selection folds; claims with a consensus; `standalone.py`)
"Raw" is no fitting at all. "Platt" is a logistic on logit(p) fitted per fold on the training and calibration claims' snapshots at the
same point. The difference in the table is Platt minus consensus. Encompassing is an in-sample logit of the outcome on logit(Platt p)
and logit(consensus p), with company-cluster bootstrap intervals.

| point / group | fc | n | AUC fc | AUC cons | Brier raw | Brier Platt | Brier cons | Platt - cons | encompassing w_fc |
|---|---|---|---|---|---|---|---|---|---|
| 30 all | srw | 1782 | 0.811 | 0.902 | 0.1676 | 0.1344 | 0.0834 | +0.0510 [+0.0376, +0.0650] | 0.17 [0.06, 0.32] |
| 30 all | xs | 1783 | 0.785 | 0.902 | 0.1936 | 0.1430 | 0.0833 | +0.0597 [+0.0459, +0.0745] | 0.17 [0.03, 0.32] |
| 30 full year | srw | 969 | 0.909 | 0.958 | 0.1154 | 0.1117 | 0.0652 | +0.0464 [+0.0266, +0.0663] | 0.18 [0.08, 0.34] |
| 30 single quarter | srw | 813 | 0.594 | 0.699 | 0.2299 | 0.1180 | 0.1050 | +0.0131 [+0.0032, +0.0250] | 0.08 [-0.74, 0.85] |
| 30 single quarter | xs | 814 | 0.548 | 0.700 | 0.2643 | 0.1185 | 0.1048 | +0.0137 [+0.0036, +0.0255] | -2.36 [-5.14, -0.39] |
| 90 all | srw | 1441 | 0.819 | 0.871 | 0.1646 | 0.1359 | 0.0949 | +0.0410 [+0.0259, +0.0559] | 0.26 [0.12, 0.45] |

W = 4 srw (V3) is weaker: 30-day AUC 0.735, Platt Brier 0.1519. The raw p is badly calibrated: guidance low ends sit near the naive
forecast, yet about 85% of claims are met, and the error distribution is fat-tailed, not normal. The full-year discrimination comes from
the quarters already reported, which the dynamic model already has (o_nowcast_rel, o_req_growth). Reading of the So / Bradshaw
hypothesis: the time-series forecast keeps a small weight next to the consensus only for full-year claims, through information our
dynamic model already contains. For single-quarter claims, where the consensus is strongest, it adds nothing.

## Runtime (laptop, OMP_NUM_THREADS=1, at most 2 processes)
| Step | Time |
|---|---|
| Feature build | 60-72 s (56 expanding-window xs fits about 30 s; analogs about 3 s; 119k snapshots about 25 s) |
| Smoke build | 34 s |
| Harness train, per variant (5 models x 4 folds) | 110-118 s |
| eval.py | about 20-40 s |
| standalone.py | about 30 s |
| Perturbation test | about 62 s per date |
| Diagnostics | about 10 s |

Total compute for everything, both passes included, was about 30 minutes.

## Caveats and doubts
- Three harness variants were run (V1, V2, V3), each twice (pass 1 superseded by the bug fix). All results are reported above. The
  selection folds were used to read all of them, and no confirmation folds were touched.
- **Peer means.** In training, the industry mean is taken as of the origin quarter's filing date; at prediction, as of tau, when more
  peers have reported. This is a mild train/predict shift.
- **Full-year actuals** are the sum of the 4 first-reported quarters. A join check on selection-period claims (year <= 2022) matched the
  resolver's FY value for about 96% of FY claims. Single-quarter actuals match exactly.
- **Rare states are lumped:** h > 8 into q8, and a full-year lag of more than 4 quarters into fy0L4.
- **Unit errors:** a few level claims have fc_rel above 1,000%, which looks like a threshold in the wrong units on the label side. The
  o_* features carry them too.
- **Monotone constraints:** the harness gives the block to both kind models, and the FY model's monotone constraints do not cover fc_*.
  A Q-only block was not tried: the single-quarter paired effect is about 0, so no gain was expected.
- **Gaussian p** is used as the brief specified. For the LightGBM models only the ordering of z matters; for the standalone Brier, the
  shape of the distribution matters.

## How to run
```bash
cd RUNS/experiments/fcast
# smoke test (first 200 claims, all 56 xs models; then a 1-fold harness run)
OMP_NUM_THREADS=1 python build_features.py --alias fcast_smoke --limit-claims 200
cd ../../bench && OMP_NUM_THREADS=1 python train.py --alias fcast_smoke --years 2019 --models consensus dynamic dyn+x \
    --extra ../outputs/fcast_smoke/features.parquet && OMP_NUM_THREADS=1 python eval.py --alias fcast_smoke --bootstrap 200
# full (V1); V3 = add --W 4 --alias fcast_w4; V2 = column subset [sid, fc_srw_z, fc_xs_z, fcast_known] of V1
cd ../experiments/fcast && OMP_NUM_THREADS=1 python build_features.py --alias fcast
OMP_NUM_THREADS=1 python pit_test.py --date 2020-06-30
cd ../../bench && OMP_NUM_THREADS=1 python train.py --alias fcast --years 2019 2020 2021 2022 \
    --models consensus dynamic both dyn+x both+x --extra ../outputs/fcast/features.parquet
OMP_NUM_THREADS=1 python eval.py --alias fcast --encompass dyn+x both+x
cd ../experiments/fcast && OMP_NUM_THREADS=1 python standalone.py --alias fcast && OMP_NUM_THREADS=1 python report.py --aliases fcast fcast_z fcast_w4
OMP_NUM_THREADS=1 python diag_engines.py --windows 1 2 3 4 --scale
```
(`python` = `<REPO>/src/predict/.venv/bin/python`.)
