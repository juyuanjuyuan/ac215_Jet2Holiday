# Experiment T1-5 (alias `tabpfn`): TabPFN v2 per evaluation point vs fixed-horizon LightGBM

Research, development data only, selection folds 2019-2022 only (no confirmation fold was fitted, read or evaluated).
Repo code: `a1a59131` (src/ clean), imported read-only (`src.predict.dynamic`, `consensus`, `dataset`, `models`).

## Environment and licence
- Separate venv `RUNS/envs/tabpfn` (Python 3.12.14): tabpfn 10.2.0 (code: Apache-2.0), torch 2.15.0 (CPU, 4 threads),
  lightgbm 4.7.0, scikit-learn 1.9.1, pandas 3.1.1, numpy 2.5.5. `env.sh` holds every setting below.
- tabpfn 10.2.0's DEFAULT checkpoint is TabPFN-3.5 (also v2.5 / v2.6 / v3 / v3.5-fast): non-commercial licences, and the
  download requires a PriorLabs browser login + licence acceptance or a `TABPFN_TOKEN`. **Not used** (no account, no token;
  `TABPFN_NO_BROWSER=1`, `TABPFN_MODEL_VERSION=v2`).
- Used **TabPFN v2** (`ModelVersion.V2`, the Nature 2025 model): Hugging Face repo `Prior-Labs/TabPFN-v2-clf`, checked
  `model_info(token=False)`: public, `gated=False`. File `tabpfn-v2-classifier-finetuned-zk73skhh.ckpt` (29 MB; the model card says
  it is content-identical to `tabpfn-v2-classifier-v2_default.ckpt`), downloaded without any token
  (`HF_HUB_DISABLE_IMPLICIT_TOKEN=1`, `HF_HOME` in the scratchpad) to `RUNS/checkpoints/tabpfn/weights/`.
- Weights licence: **Prior Labs License 1.1** (May 2025) = Apache 2.0 + section 10 "additional attribution": distributing the
  weights, or a product/service/model containing or built with them, requires shipping the licence and displaying
  "Built with PriorLabs-TabPFN" (and "TabPFN" leading the name of a distributed model trained on its outputs); "internal
  benchmarking and testing without external communication" needs no attribution. Copy: `RUNS/checkpoints/tabpfn/hf_license/`.
- No telemetry code found in the tabpfn package (grep telemetry/posthog/analytics: none). Network was used only for pip install,
  one unauthenticated Hugging Face repo-metadata check (gated?), and the Hugging Face downloads (weights; licence + model card).
- `TABPFN_ALLOW_CPU_LARGE_DATASET=1`: tabpfn refuses CPU runs above 1,000 context rows for v2 by default (a speed guard); our
  contexts are 270-2,445 rows, below v2's 10,000-row / 500-feature pretraining limits (those limits are not overridden).
- Sanity check (`check_env.py`): this venv reproduces the base run's snapshot-trained `dynamic` model exactly on fold 2019
  (3,474 rows, max |p - base p_dynamic| = 0).

## What was built (RUNS/experiments/tabpfn/)
- `common.py`: data loading (re-checks every `*_known <= tau`), fixed-horizon tables, a TabPFN wrapper (numeric features +
  ordinal-coded categoricals declared via `categorical_features_indices`; NaN passed through), Platt helper, LightGBM via
  `dynamic.KindModel` with a temporary parameter override.
- `train.py`: for each evaluation point P in (30, 90, 7, t0) and fold Y in 2019-2022 (fold rule of `dataset.folds`: train =
  claims resolved before 1 Jan Y-1, calibration = resolved during Y-1, test = issued in Y) takes ONE snapshot per claim (rows of
  `cache/snapshots.parquet` with `point == P`) and fits every model on that table. Writes `outputs/tabpfn/parts/main_P*_F*.parquet`,
  `outputs/tabpfn/pred.parquet` (sid, i, point, fold, cik, target_is_fy, fulfilled, g_n_update, has_cons, p_*; **no c_* value**),
  `timings_main.csv` (every fit), `train_meta_main.json`.
- `eval.py`: Brier / AUC / ECE per point on claims with a consensus at that point (c_rel not null), company-clustered bootstrap
  95% CIs (`dynamic.cluster_ci`, 1,000 resamples, the harness seed 20261104) of Brier differences vs the base consensus-only
  model (`outputs/base/pred.parquet`, selection-fold rows only, filtered at read time), vs fixed-horizon LightGBM, and vs the
  snapshot-trained dynamic / both models. Asserts every evaluated row has a base prediction (same rows as the base eval).
- `summarize.py`: the markdown tables below. `check_env.py`: the reproduction check. `diag/diag_q.py`: the shift diagnostic.

Models (feature lists imported from the repo: FY = `dynamic.FY_NUMS` (16), Q = `dynamic.q_nums('base')` (38), CONS =
`consensus.CONS` (7), TIME; categoricals quantity/op/doc_type/conditionality in every model, as in `KindModel`):
| name | what |
|---|---|
| `tpf_{dyn,both}` | TabPFN split like `KindModel`: full-year claims by a model fitted on full-year claims (FY [+CONS]); single-quarter claims by a model fitted on all claims (Q [+CONS]); fit on train; raw probabilities |
| `tpf_{dyn,both}_platt` | **primary (declared before the full run)**: same fit, Platt on the calibration year (FY model: FY calibration claims; Q model: all calibration claims, as `KindModel`) |
| `tpf_cons[_platt]` | control: TabPFN on TIME+CONS (the consensus-only feature set) |
| `tpfkind_{dyn,both}[_platt]` | single-quarter claims from a model whose context holds only single-quarter claims (FY part = `tpf_`) |
| `tpfnt_{dyn,both}[_platt]` | Q model without `track_n`, `n_quarters_history` (see the shift diagnostic; FY part = `tpf_`) |
| `tpf_{dyn,both}_tc` | context = train + calibration claims (all labels public before Y), raw |
| `tpfpool_{dyn,both}[_platt]` | one TabPFN on all claims, Q features + a target_is_fy indicator |
| `lgbm_{dyn,both,cons}` | `dynamic.KindModel` (set B, seeds 1-3, FY monotone + beta, Q Platt) on the same fixed table: the brief's comparison |
| `lgbm_{dyn,both}_mcs20` | the same with `min_child_samples` 20 (set B's 200 counts snapshots, ~30 per claim, in the pooled table) |
| `lgbm_{dyn,both}_mcs20_nt` | mcs20 with the Q model minus `track_n`, `n_quarters_history` (as `tpfnt`) |
| `lgbm_cons_mcs20` | added after the 30-day look (tag `lgbmx`): mcs20 on TIME+CONS, the fixed-horizon LightGBM control for `tpf_cons` |
| `*@seed1` | seed check (tag `seed1`): `tpf_{dyn,both,cons}[_platt]` with `random_state=1`, 30 days only |
TabPFN: `random_state=0`, `n_estimators="auto"` (= 8), device cpu, all other settings at the v2 defaults of tabpfn 10.2.0.

## Point in time
- Every feature is a column of `cache/snapshots.parquet`, built by `dynamic.build` / `consensus.consensus_block` with known dates;
  `common.load` re-asserts `g_known, o_known, pq_known, c_known <= tau` for every row used (0 violations).
- One row per (claim, point): the snapshot P days before that claim's own release (t0 = its issue date), so a training row
  never holds information later than its own tau.
- Labels: TabPFN's context and LightGBM's training rows are claims resolved before 1 Jan Y-1 (`_tc`: before 1 Jan Y); Platt and
  beta calibration use claims resolved during Y-1; test claims are issued in Y. `common.tables` asserts all three. Every label
  a fold uses was public before the test year started.
- No held-out / 2025+ claim (the cache is development only), no confirmation fold (train/eval refuse years outside 2019-2022),
  no LLM, no licensed column written anywhere (c_* used in memory only; outputs carry a boolean `has_cons`).

## Shift diagnostic that motivated the `nt` variants (logs/tabpfn/diag_q_20261117_165542.log; fold 2019, 30 days, Q-only)
A Q-only TabPFN with the Q features predicted a mean 0.762 for test claims whose rate was 0.903 (context rate 0.892). Dropping
track_n, n_quarters_history, log_revenue_q moved the mean to 0.865; FY_NUMS alone gave 0.902. Counts that grow with calendar
time put the test year outside the context, and TabPFN falls back toward its prior (trees extrapolate flat). The `nt` variants
drop only the two counts that trend by construction. NOTE: this choice was made after looking at fold-2019 test claims (a
selection fold); it is a secondary variant and its intervals are not adjusted for that look.

## Results (selection folds 2019-2022 pooled; claims with a consensus at the point; company-clustered 95% CIs, 1,000 resamples)
Rows are exactly the base eval's (t0 1,797, 90 1,468, 30 1,812, 7 1,813 claims). Base rows reproduce the brief: 30 days consensus
0.0832, dynamic 0.0952, both 0.0846. Brier (difference vs the base consensus-only model [95% CI]); negative = better than analysts.

| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| consensus-only (base, snapshot LightGBM) | 0.1670 | 0.0948 | 0.0832 | 0.0790 |
| base rate by kind (harness p_base) | 0.1595 | 0.1675 | 0.1609 | 0.1609 |
| dynamic (base, snapshot LightGBM) | 0.1616 (-0.0054 [-0.0124, +0.0015]) | 0.0969 (+0.0021 [-0.0064, +0.0103]) | 0.0952 (+0.0120 [+0.0059, +0.0191]) | 0.0957 (+0.0166 [+0.0103, +0.0237]) |
| both (base, snapshot LightGBM) | 0.1665 (-0.0004 [-0.0059, +0.0051]) | 0.0897 (-0.0052 [-0.0112, +0.0006]) | 0.0846 (+0.0015 [-0.0031, +0.0066]) | 0.0843 (+0.0052 [+0.0005, +0.0101]) |
| **TabPFN-dyn, Platt (primary)** | 0.1632 (-0.0038 [-0.0099, +0.0017]) | 0.0961 (+0.0012 [-0.0070, +0.0095]) | 0.0925 (+0.0094 [+0.0025, +0.0167]) | 0.0914 (+0.0124 [+0.0061, +0.0192]) |
| **TabPFN-both, Platt (primary)** | 0.1582 (-0.0087 [-0.0144, -0.0032]) | 0.0860 (-0.0088 [-0.0152, -0.0027]) | 0.0788 (-0.0044 [-0.0089, +0.0002]) | 0.0763 (-0.0028 [-0.0066, +0.0010]) |
| TabPFN-dyn, raw | 0.1568 (-0.0102 [-0.0204, -0.0001]) | 0.0960 (+0.0012 [-0.0088, +0.0114]) | 0.0923 (+0.0091 [+0.0011, +0.0171]) | 0.0896 (+0.0105 [+0.0024, +0.0185]) |
| TabPFN-both, raw | 0.1528 (-0.0142 [-0.0225, -0.0067]) | 0.0817 (-0.0131 [-0.0217, -0.0056]) | 0.0785 (-0.0047 [-0.0113, +0.0023]) | 0.0731 (-0.0059 [-0.0123, +0.0003]) |
| LightGBM-dyn fixed, set B | 0.1609 (-0.0060 [-0.0120, +0.0002]) | 0.1206 (+0.0258 [+0.0142, +0.0368]) | 0.1152 (+0.0321 [+0.0232, +0.0422]) | 0.1146 (+0.0356 [+0.0270, +0.0453]) |
| LightGBM-both fixed, set B | 0.1587 (-0.0083 [-0.0144, -0.0022]) | 0.1154 (+0.0206 [+0.0088, +0.0327]) | 0.1012 (+0.0180 [+0.0106, +0.0272]) | 0.0978 (+0.0187 [+0.0113, +0.0274]) |
| LightGBM-dyn fixed, mcs20 | 0.1615 (-0.0055 [-0.0115, +0.0005]) | 0.0982 (+0.0034 [-0.0070, +0.0133]) | 0.0940 (+0.0108 [+0.0036, +0.0188]) | 0.0932 (+0.0142 [+0.0071, +0.0215]) |
| LightGBM-both fixed, mcs20 | 0.1628 (-0.0042 [-0.0106, +0.0020]) | 0.0910 (-0.0038 [-0.0109, +0.0035]) | 0.0813 (-0.0018 [-0.0068, +0.0040]) | 0.0792 (+0.0002 [-0.0039, +0.0044]) |
| control: TabPFN-cons (TIME+CONS), raw | 0.1527 (-0.0143 [-0.0223, -0.0065]) | 0.0875 (-0.0074 [-0.0136, -0.0010]) | 0.0770 (-0.0061 [-0.0122, +0.0001]) | 0.0715 (-0.0076 [-0.0127, -0.0028]) |
| control: LightGBM-cons fixed, mcs20 | 0.1666 (-0.0004 [-0.0069, +0.0060]) | 0.1020 (+0.0072 [+0.0021, +0.0125]) | 0.0877 (+0.0045 [-0.0006, +0.0097]) | 0.0824 (+0.0034 [-0.0005, +0.0077]) |
| TabPFN-dyn nt, raw (best without analyst data) | 0.1524 (-0.0146 [-0.0245, -0.0048]) | 0.0936 (-0.0012 [-0.0112, +0.0092]) | 0.0887 (+0.0056 [-0.0020, +0.0136]) | 0.0893 (+0.0102 [+0.0019, +0.0182]) |
| TabPFN-both nt, raw (best overall) | 0.1488 (-0.0182 [-0.0263, -0.0106]) | 0.0802 (-0.0147 [-0.0230, -0.0070]) | 0.0742 (-0.0090 [-0.0148, -0.0028]) | 0.0710 (-0.0081 [-0.0143, -0.0021]) |

Every other variant (Q-only context, pooled, train+calibration context, Platt/raw, nt LightGBM, seed 1) is in Appendix A.

### Findings
1. **No analyst data (goal 1): not met.** Primary TabPFN-dyn is worse than the consensus at 30 days (+0.0094 [+0.0025, +0.0167];
   the snapshot LightGBM was +0.0120) and at 7 days, ties at 90 days and t0. Best no-analyst variant (nt, raw, chosen after the
   diagnostic): ties at 30 days (+0.0056 [-0.0020, +0.0136]) and loses at 7 days.
2. **With analyst data (goal 2): beats the base consensus model, but mostly by fitting the consensus better.** Primary
   TabPFN-both beats it at t0 and 90 days, borderline at 30 days (-0.0044 [-0.0089, +0.0002]), ties at 7. But TabPFN on the
   consensus features ALONE beats the base consensus model at every point (30 days -0.0061 [-0.0122, +0.0001]; seed 1: -0.0079
   [-0.0139, -0.0021]). It does this through calibration (30-day REL 0.0009 vs 0.0058, at the same resolution 0.0864 vs 0.0862). A
   fixed-horizon LightGBM on the same features does not (+0.0045), so the gain comes from the learner, not the fixed horizon.
   Against this stronger consensus-only benchmark, TabPFN-both: 30 days +0.0014 [-0.0018, +0.0046] (adds nothing), 7 days +0.0016
   [-0.0022, +0.0057], 90 days -0.0058 [-0.0111, -0.0008] (adds), t0 +0.0001. TabPFN-both nt: 30 days -0.0028 [-0.0057, -0.0000],
   90 days -0.0073 [-0.0126, -0.0019].
3. **TabPFN vs fixed-horizon LightGBM (same table, same features).** Against set B (the brief's parameters), TabPFN wins by
   0.02-0.03 at 90/30/7 days. Set B is degenerate on one-row-per-claim tables (`min_child_samples` 200 vs 270-1,081 full-year
   rows; fold 2019 cannot split at all, full-year AUC 0.500), so that comparison says nothing. Against mcs20 (leaf size set in
   advance for a one-row-per-claim table):
   - TabPFN-dyn Platt ties at every point (30 days -0.0015 [-0.0054, +0.0022]).
   - TabPFN-both Platt ties at 30 days (-0.0026 [-0.0063, +0.0006]) and t0, and wins at 90 days (-0.0050 [-0.0090, -0.0011]) and
     7 days (-0.0030 [-0.0062, -0.0001]).
   - TabPFN-cons beats LightGBM-cons mcs20 at every point (30 days -0.0106 [-0.0178, -0.0043]).
   - By kind, TabPFN wins on full-year claims (30 days: dyn Platt -0.0064 [-0.0125, -0.0004], both Platt -0.0076 [-0.0124,
     -0.0031]; raw both -0.0114 [-0.0205, -0.0030]). It loses or ties on single-quarter claims (dyn Platt +0.0046 [+0.0006,
     +0.0093]; both Platt +0.0036 [-0.0006, +0.0080]).
   - So the hypothesis is supported only in part. TabPFN extracts more from the small full-year table (16-23 features), not from
     the single-quarter table (42-49 features, calendar-trending counts). Its edge is not larger at 30 days than at 90 or 7.
4. **Scenarios.** Full-year claims are where TabPFN beats the analysts. TabPFN-both vs consensus: t0 -0.0264, 90 days -0.0202,
   30 days -0.0148 [-0.0254, -0.0044], 7 days -0.0136 [-0.0229, -0.0047]. Against TabPFN-cons at 30 days the dynamic features
   still add -0.0054 [-0.0103, -0.0014]. Single-quarter claims and not-yet-revised claims: nothing beats the consensus near the
   release (best single-quarter at 30 days: TabPFN-cons -0.0021, TabPFN-both nt -0.0018, both ties).
5. **At t0, TabPFN with the consensus beats the base rate.** This contradicts "nothing beats the base rate at issue":
   TabPFN-both -0.0067 [-0.0124, -0.0010], TabPFN-cons -0.0068 [-0.0113, -0.0019], TabPFN-both nt -0.0107 [-0.0160, -0.0055].
   Without analyst data it ties (TabPFN-dyn -0.0027 [-0.0107, +0.0049]). The base consensus LightGBM is worse than the base rate
   at t0 (+0.0075 [-0.0001, +0.0153]).
6. **Other variants.**
   - Platt does not help TabPFN (raw is better at t0/90/7 and ties at 30): raw TabPFN is already calibrated to its context.
   - A train + calibration context helps a little (30 days both 0.0778 vs 0.0785; t0 0.1498 vs 0.1528).
   - A Q-only context and the pooled model with an indicator are worse than the split model.
   - Dropping the trending counts (nt) helps the TabPFN Q model but not LightGBM.
   - Seed: random_state 0 vs 1 changes 30-day Brier by 0.0009-0.0023 (TabPFN-both 0.0785 vs 0.0808; TabPFN-cons 0.0770 vs 0.0753).

## Runtime (CPU, torch 4 threads, LightGBM 1 thread; other agents loaded the machine, load average 3-12)
- TabPFN per fit: median 12.9 s, mean 18.6 s, range 1.6-63.7 s over 256 fits. "fit" is preprocessing only (0.09 s); the rest
  is forward passes over calibration + test rows. The cost grows with context size: mean 8.8 s at fold 2019 (~540 context rows)
  up to 28.7 s at fold 2022 (~1,600). Full-year models take 6-8 s; single-quarter models (all-claims context, 42-49 features)
  take 25-30 s; the consensus-only model takes 7 s.
- LightGBM pair (3 seeds x 2 kinds + calibration) per cell: 0.2-1.3 s.
- Main grid (16 cells, 256 TabPFN + 112 LightGBM fits): 80 min wall. Seed-1 check (24 fits): 6.4 min. LightGBM control: 17 s.
  Smoke test (30 days, fold 2019, all groups): 119-179 s.

## Caveats / doubts
- About 30 variants were scored on the same four selection folds, and the best (TabPFN-both nt raw) is selected optimistically.
  The nt variant came from looking at fold-2019 test claims. The primary declared in advance (Platt) was not the best. The
  confirmation folds were never touched; any claim should be re-checked there once, by the coordinator.
- The CIs cluster by company over pooled fold years: they do not reflect year-to-year variation (only 4 years; 2020 is unusual).
- The grid used one TabPFN seed (8-member ensemble). Seed noise of about 0.001-0.002 Brier is the size of several of the
  "tie vs win" differences above.
- The fixed-horizon LightGBM is one setting chosen in advance (mcs20), not tuned; set B (brief) is degenerate on these tables.
- The base consensus-only model (0.0832) is not the strongest consensus benchmark: TabPFN-cons reaches 0.0770 (seed 1: 0.0753)
  from the same consensus features. "Beats the analysts" claims should be measured against a well-calibrated consensus model.
- Fixed-horizon tables use one snapshot per claim, so TabPFN never sees the other snapshots. The snapshot-pooled LightGBM uses
  them all. Under the rolling-origin split TabPFN is sensitive to features that trend with calendar time.
- TabPFN v2 is pretrained on synthetic data (Hollmann et al. 2025), so its weights carry no look-ahead. I did not verify the
  training data of this specific checkpoint beyond the model card. tabpfn 10.2.0's v2 inference defaults (8 estimators,
  preprocessing) may differ from the paper's code.
- Licence: research benchmarking needs no attribution. Shipping TabPFN in the API, the frontend or a distributed model would
  trigger section 10 of the Prior Labs License (licence copy + "Built with PriorLabs-TabPFN"). The default v3.5 weights are
  non-commercial and gated.

## How to run
```
source RUNS/experiments/tabpfn/env.sh && cd $RUNS/experiments/tabpfn
$PY check_env.py --year 2019                                            # venv reproduces the base dynamic model (diff 0)
$PY train.py --points 30 --years 2019 --tag smoke && $PY eval.py --tag smoke         # smoke: one point, one fold (~2-3 min)
$PY train.py --points 30 90 7 t0 --tag main --resume                    # full grid (~80 min, restartable per cell)
$PY train.py --groups lgbmx --tag lgbmx                                 # fixed-horizon LightGBM consensus control (~20 s)
$PY train.py --points 30 --groups tpf --seed 1 --tag seed1              # seed check (~6 min)
$PY eval.py --tag main --merge lgbmx seed1                              # -> outputs/tabpfn/metrics_selection.json
$PY summarize.py --tag main --group all                                 # markdown tables
```
Outputs: `RUNS/outputs/tabpfn/pred.parquet` (+ `pred_lgbmx.parquet`, `pred_seed1.parquet`), `metrics_selection.json`,
`timings_*.csv`, `train_meta_*.json`. Logs: `RUNS/logs/tabpfn/` (timestamped). Weights: `RUNS/checkpoints/tabpfn/weights/`.

## Appendix A: every variant, all claims with a consensus (selection folds 2019-2022 pooled)

### all: Brier (difference vs consensus-only [95% company-clustered CI]); folds [2019, 2020, 2021, 2022]
| model | t0 (n=1797) | 90 (n=1468) | 30 (n=1812) | 7 (n=1813) |
|---|---|---|---|---|
| consensus | 0.1670 | 0.0948 | 0.0832 | 0.0790 |
| dynamic | 0.1616 (-0.0054 [-0.0124, +0.0015]) | 0.0969 (+0.0021 [-0.0064, +0.0103]) | 0.0952 (+0.0120 [+0.0059, +0.0191]) | 0.0957 (+0.0166 [+0.0103, +0.0237]) |
| both | 0.1665 (-0.0004 [-0.0059, +0.0051]) | 0.0897 (-0.0052 [-0.0112, +0.0006]) | 0.0846 (+0.0015 [-0.0031, +0.0066]) | 0.0843 (+0.0052 [+0.0005, +0.0101]) |
| base | 0.1595 (-0.0075 [-0.0153, +0.0001]) | 0.1675 (+0.0726 [+0.0568, +0.0882]) | 0.1609 (+0.0778 [+0.0647, +0.0922]) | 0.1609 (+0.0818 [+0.0693, +0.0962]) |
| tpf_dyn | 0.1568 (-0.0102 [-0.0204, -0.0001]) | 0.0960 (+0.0012 [-0.0088, +0.0114]) | 0.0923 (+0.0091 [+0.0011, +0.0171]) | 0.0896 (+0.0105 [+0.0024, +0.0185]) |
| tpf_dyn_platt | 0.1632 (-0.0038 [-0.0099, +0.0017]) | 0.0961 (+0.0012 [-0.0070, +0.0095]) | 0.0925 (+0.0094 [+0.0025, +0.0167]) | 0.0914 (+0.0124 [+0.0061, +0.0192]) |
| tpf_both | 0.1528 (-0.0142 [-0.0225, -0.0067]) | 0.0817 (-0.0131 [-0.0217, -0.0056]) | 0.0785 (-0.0047 [-0.0113, +0.0023]) | 0.0731 (-0.0059 [-0.0123, +0.0003]) |
| tpf_both_platt | 0.1582 (-0.0087 [-0.0144, -0.0032]) | 0.0860 (-0.0088 [-0.0152, -0.0027]) | 0.0788 (-0.0044 [-0.0089, +0.0002]) | 0.0763 (-0.0028 [-0.0066, +0.0010]) |
| tpf_cons | 0.1527 (-0.0143 [-0.0223, -0.0065]) | 0.0875 (-0.0074 [-0.0136, -0.0010]) | 0.0770 (-0.0061 [-0.0122, +0.0001]) | 0.0715 (-0.0076 [-0.0127, -0.0028]) |
| tpf_cons_platt | 0.1618 (-0.0052 [-0.0110, +0.0004]) | 0.0910 (-0.0038 [-0.0084, +0.0009]) | 0.0794 (-0.0038 [-0.0080, +0.0004]) | 0.0759 (-0.0031 [-0.0068, +0.0003]) |
| tpfkind_dyn | 0.1569 (-0.0101 [-0.0205, -0.0000]) | 0.0962 (+0.0014 [-0.0087, +0.0116]) | 0.0947 (+0.0115 [+0.0029, +0.0208]) | 0.0917 (+0.0126 [+0.0045, +0.0211]) |
| tpfkind_dyn_platt | 0.1670 (+0.0000 [-0.0063, +0.0059]) | 0.0973 (+0.0025 [-0.0061, +0.0113]) | 0.0979 (+0.0147 [+0.0071, +0.0231]) | 0.0959 (+0.0169 [+0.0095, +0.0248]) |
| tpfkind_both | 0.1513 (-0.0156 [-0.0237, -0.0081]) | 0.0825 (-0.0123 [-0.0212, -0.0044]) | 0.0824 (-0.0008 [-0.0086, +0.0078]) | 0.0746 (-0.0045 [-0.0106, +0.0019]) |
| tpfkind_both_platt | 0.1624 (-0.0045 [-0.0096, +0.0007]) | 0.0870 (-0.0078 [-0.0147, -0.0012]) | 0.0870 (+0.0039 [-0.0021, +0.0103]) | 0.0816 (+0.0025 [-0.0025, +0.0075]) |
| tpfnt_dyn | 0.1524 (-0.0146 [-0.0245, -0.0048]) | 0.0936 (-0.0012 [-0.0112, +0.0092]) | 0.0887 (+0.0056 [-0.0020, +0.0136]) | 0.0893 (+0.0102 [+0.0019, +0.0182]) |
| tpfnt_dyn_platt | 0.1617 (-0.0053 [-0.0116, +0.0005]) | 0.0944 (-0.0005 [-0.0089, +0.0080]) | 0.0912 (+0.0081 [+0.0017, +0.0152]) | 0.0909 (+0.0119 [+0.0055, +0.0189]) |
| tpfnt_both | 0.1488 (-0.0182 [-0.0263, -0.0106]) | 0.0802 (-0.0147 [-0.0230, -0.0070]) | 0.0742 (-0.0090 [-0.0148, -0.0028]) | 0.0710 (-0.0081 [-0.0143, -0.0021]) |
| tpfnt_both_platt | 0.1570 (-0.0099 [-0.0156, -0.0040]) | 0.0844 (-0.0104 [-0.0166, -0.0042]) | 0.0775 (-0.0056 [-0.0100, -0.0011]) | 0.0754 (-0.0036 [-0.0074, +0.0001]) |
| tpf_dyn_tc | 0.1571 (-0.0099 [-0.0186, -0.0014]) | 0.0895 (-0.0053 [-0.0139, +0.0038]) | 0.0902 (+0.0071 [+0.0001, +0.0146]) | 0.0898 (+0.0108 [+0.0030, +0.0182]) |
| tpf_both_tc | 0.1498 (-0.0171 [-0.0241, -0.0105]) | 0.0814 (-0.0134 [-0.0218, -0.0050]) | 0.0778 (-0.0054 [-0.0110, +0.0014]) | 0.0738 (-0.0052 [-0.0114, +0.0013]) |
| tpfpool_dyn | 0.1594 (-0.0076 [-0.0172, +0.0011]) | 0.0985 (+0.0037 [-0.0059, +0.0131]) | 0.0952 (+0.0120 [+0.0038, +0.0202]) | 0.0943 (+0.0153 [+0.0076, +0.0233]) |
| tpfpool_dyn_platt | 0.1699 (+0.0029 [-0.0044, +0.0100]) | 0.1023 (+0.0075 [-0.0017, +0.0162]) | 0.0988 (+0.0157 [+0.0082, +0.0239]) | 0.0976 (+0.0186 [+0.0118, +0.0261]) |
| tpfpool_both | 0.1586 (-0.0083 [-0.0183, +0.0008]) | 0.0895 (-0.0053 [-0.0131, +0.0023]) | 0.0836 (+0.0004 [-0.0066, +0.0079]) | 0.0781 (-0.0009 [-0.0072, +0.0061]) |
| tpfpool_both_platt | 0.1681 (+0.0011 [-0.0061, +0.0083]) | 0.0936 (-0.0012 [-0.0084, +0.0056]) | 0.0849 (+0.0018 [-0.0031, +0.0071]) | 0.0822 (+0.0031 [-0.0010, +0.0080]) |
| lgbm_dyn | 0.1609 (-0.0060 [-0.0120, +0.0002]) | 0.1206 (+0.0258 [+0.0142, +0.0368]) | 0.1152 (+0.0321 [+0.0232, +0.0422]) | 0.1146 (+0.0356 [+0.0270, +0.0453]) |
| lgbm_both | 0.1587 (-0.0083 [-0.0144, -0.0022]) | 0.1154 (+0.0206 [+0.0088, +0.0327]) | 0.1012 (+0.0180 [+0.0106, +0.0272]) | 0.0978 (+0.0187 [+0.0113, +0.0274]) |
| lgbm_cons | 0.1652 (-0.0018 [-0.0077, +0.0042]) | 0.1227 (+0.0279 [+0.0173, +0.0396]) | 0.1066 (+0.0234 [+0.0166, +0.0310]) | 0.1028 (+0.0238 [+0.0163, +0.0324]) |
| lgbm_dyn_mcs20 | 0.1615 (-0.0055 [-0.0115, +0.0005]) | 0.0982 (+0.0034 [-0.0070, +0.0133]) | 0.0940 (+0.0108 [+0.0036, +0.0188]) | 0.0932 (+0.0142 [+0.0071, +0.0215]) |
| lgbm_both_mcs20 | 0.1628 (-0.0042 [-0.0106, +0.0020]) | 0.0910 (-0.0038 [-0.0109, +0.0035]) | 0.0813 (-0.0018 [-0.0068, +0.0040]) | 0.0792 (+0.0002 [-0.0039, +0.0044]) |
| lgbm_dyn_mcs20_nt | 0.1609 (-0.0060 [-0.0120, +0.0003]) | 0.0977 (+0.0028 [-0.0074, +0.0127]) | 0.0937 (+0.0106 [+0.0034, +0.0184]) | 0.0930 (+0.0139 [+0.0069, +0.0214]) |
| lgbm_both_mcs20_nt | 0.1620 (-0.0050 [-0.0115, +0.0013]) | 0.0904 (-0.0044 [-0.0118, +0.0029]) | 0.0810 (-0.0021 [-0.0071, +0.0039]) | 0.0783 (-0.0007 [-0.0049, +0.0038]) |
| lgbm_cons_mcs20 | 0.1666 (-0.0004 [-0.0069, +0.0060]) | 0.1020 (+0.0072 [+0.0021, +0.0125]) | 0.0877 (+0.0045 [-0.0006, +0.0097]) | 0.0824 (+0.0034 [-0.0005, +0.0077]) |
| tpf_dyn@seed1 | - | - | 0.0933 (+0.0102 [+0.0020, +0.0185]) | - |
| tpf_dyn_platt@seed1 | - | - | 0.0934 (+0.0102 [+0.0034, +0.0178]) | - |
| tpf_both@seed1 | - | - | 0.0808 (-0.0024 [-0.0094, +0.0049]) | - |
| tpf_both_platt@seed1 | - | - | 0.0797 (-0.0035 [-0.0081, +0.0014]) | - |
| tpf_cons@seed1 | - | - | 0.0753 (-0.0079 [-0.0139, -0.0021]) | - |
| tpf_cons_platt@seed1 | - | - | 0.0782 (-0.0050 [-0.0092, -0.0008]) | - |

### all: TabPFN minus fixed-horizon LightGBM (set B | mcs20 | mcs20_nt where defined)
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| tpf_dyn | -0.0041 [-0.0140, +0.0049] ; -0.0047 [-0.0140, +0.0031] | -0.0246 [-0.0367, -0.0129] ; -0.0022 [-0.0093, +0.0048] | -0.0230 [-0.0328, -0.0138] ; -0.0017 [-0.0077, +0.0039] | -0.0250 [-0.0349, -0.0158] ; -0.0036 [-0.0092, +0.0017] |
| tpf_dyn_platt | +0.0023 [-0.0014, +0.0061] ; +0.0017 [-0.0021, +0.0058] | -0.0245 [-0.0334, -0.0169] ; -0.0021 [-0.0073, +0.0029] | -0.0227 [-0.0302, -0.0160] ; -0.0015 [-0.0054, +0.0022] | -0.0232 [-0.0310, -0.0163] ; -0.0018 [-0.0057, +0.0017] |
| tpf_both | -0.0059 [-0.0150, +0.0025] ; -0.0100 [-0.0190, -0.0012] | -0.0337 [-0.0456, -0.0220] ; -0.0093 [-0.0150, -0.0037] | -0.0227 [-0.0343, -0.0127] ; -0.0029 [-0.0105, +0.0038] | -0.0246 [-0.0361, -0.0146] ; -0.0061 [-0.0119, -0.0011] |
| tpf_both_platt | -0.0005 [-0.0044, +0.0039] ; -0.0045 [-0.0087, +0.0002] | -0.0294 [-0.0394, -0.0200] ; -0.0050 [-0.0090, -0.0011] | -0.0224 [-0.0312, -0.0151] ; -0.0026 [-0.0063, +0.0006] | -0.0215 [-0.0304, -0.0140] ; -0.0030 [-0.0062, -0.0001] |
| tpf_cons | -0.0124 [-0.0206, -0.0047] ; -0.0139 [-0.0219, -0.0059] | -0.0352 [-0.0481, -0.0223] ; -0.0146 [-0.0211, -0.0087] | -0.0295 [-0.0402, -0.0200] ; -0.0106 [-0.0178, -0.0043] | -0.0313 [-0.0419, -0.0218] ; -0.0110 [-0.0166, -0.0056] |
| tpf_cons_platt | -0.0034 [-0.0072, +0.0008] ; -0.0048 [-0.0085, -0.0007] | -0.0317 [-0.0432, -0.0206] ; -0.0110 [-0.0158, -0.0063] | -0.0271 [-0.0355, -0.0197] ; -0.0082 [-0.0117, -0.0054] | -0.0269 [-0.0356, -0.0196] ; -0.0065 [-0.0096, -0.0038] |
| tpfkind_dyn | -0.0041 [-0.0141, +0.0055] ; -0.0046 [-0.0140, +0.0040] | -0.0244 [-0.0363, -0.0123] ; -0.0020 [-0.0089, +0.0047] | -0.0206 [-0.0315, -0.0109] ; +0.0007 [-0.0061, +0.0066] | -0.0230 [-0.0334, -0.0134] ; -0.0016 [-0.0074, +0.0040] |
| tpfkind_dyn_platt | +0.0061 [+0.0018, +0.0102] ; +0.0055 [+0.0009, +0.0100] | -0.0233 [-0.0327, -0.0152] ; -0.0009 [-0.0065, +0.0045] | -0.0173 [-0.0260, -0.0094] ; +0.0039 [-0.0011, +0.0081] | -0.0187 [-0.0269, -0.0110] ; +0.0027 [-0.0018, +0.0070] |
| tpfkind_both | -0.0074 [-0.0162, +0.0010] ; -0.0114 [-0.0204, -0.0027] | -0.0329 [-0.0455, -0.0208] ; -0.0085 [-0.0147, -0.0030] | -0.0188 [-0.0317, -0.0072] ; +0.0010 [-0.0074, +0.0091] | -0.0232 [-0.0351, -0.0128] ; -0.0047 [-0.0106, +0.0010] |
| tpfkind_both_platt | +0.0037 [-0.0007, +0.0084] ; -0.0003 [-0.0052, +0.0049] | -0.0284 [-0.0389, -0.0187] ; -0.0040 [-0.0082, -0.0003] | -0.0142 [-0.0249, -0.0041] ; +0.0057 [-0.0008, +0.0119] | -0.0162 [-0.0261, -0.0072] ; +0.0023 [-0.0025, +0.0068] |
| tpfnt_dyn | -0.0086 [-0.0180, +0.0002] ; -0.0091 [-0.0180, -0.0010] ; -0.0086 [-0.0173, -0.0004] | -0.0270 [-0.0385, -0.0151] ; -0.0046 [-0.0112, +0.0024] ; -0.0040 [-0.0104, +0.0030] | -0.0265 [-0.0363, -0.0173] ; -0.0053 [-0.0110, +0.0004] ; -0.0050 [-0.0107, +0.0008] | -0.0253 [-0.0354, -0.0160] ; -0.0040 [-0.0098, +0.0017] ; -0.0037 [-0.0092, +0.0018] |
| tpfnt_dyn_platt | +0.0007 [-0.0027, +0.0045] ; +0.0001 [-0.0037, +0.0043] ; +0.0007 [-0.0031, +0.0049] | -0.0262 [-0.0351, -0.0184] ; -0.0038 [-0.0088, +0.0012] ; -0.0033 [-0.0082, +0.0015] | -0.0240 [-0.0317, -0.0172] ; -0.0028 [-0.0067, +0.0009] ; -0.0025 [-0.0066, +0.0011] | -0.0237 [-0.0316, -0.0168] ; -0.0023 [-0.0062, +0.0012] ; -0.0021 [-0.0059, +0.0014] |
| tpfnt_both | -0.0099 [-0.0187, -0.0014] ; -0.0140 [-0.0233, -0.0049] ; -0.0132 [-0.0223, -0.0045] | -0.0352 [-0.0471, -0.0236] ; -0.0108 [-0.0162, -0.0053] ; -0.0102 [-0.0159, -0.0046] | -0.0270 [-0.0373, -0.0180] ; -0.0071 [-0.0137, -0.0017] ; -0.0068 [-0.0133, -0.0012] | -0.0268 [-0.0377, -0.0171] ; -0.0083 [-0.0138, -0.0036] ; -0.0074 [-0.0129, -0.0024] |
| tpfnt_both_platt | -0.0017 [-0.0054, +0.0028] ; -0.0057 [-0.0099, -0.0008] ; -0.0049 [-0.0092, -0.0002] | -0.0309 [-0.0410, -0.0214] ; -0.0066 [-0.0104, -0.0029] ; -0.0059 [-0.0101, -0.0021] | -0.0237 [-0.0325, -0.0165] ; -0.0038 [-0.0074, -0.0009] ; -0.0035 [-0.0070, -0.0004] | -0.0224 [-0.0310, -0.0152] ; -0.0038 [-0.0071, -0.0007] ; -0.0029 [-0.0063, +0.0002] |
| tpf_dyn_tc | -0.0038 [-0.0113, +0.0040] ; -0.0044 [-0.0114, +0.0022] | -0.0311 [-0.0417, -0.0213] ; -0.0087 [-0.0135, -0.0037] | -0.0250 [-0.0352, -0.0163] ; -0.0038 [-0.0090, +0.0008] | -0.0248 [-0.0350, -0.0156] ; -0.0034 [-0.0087, +0.0014] |
| tpf_both_tc | -0.0089 [-0.0158, -0.0021] ; -0.0129 [-0.0204, -0.0055] | -0.0340 [-0.0451, -0.0237] ; -0.0096 [-0.0150, -0.0045] | -0.0234 [-0.0340, -0.0136] ; -0.0036 [-0.0098, +0.0025] | -0.0239 [-0.0348, -0.0135] ; -0.0054 [-0.0108, -0.0003] |
| tpfpool_dyn | -0.0015 [-0.0100, +0.0061] ; -0.0021 [-0.0105, +0.0060] | -0.0221 [-0.0324, -0.0118] ; +0.0003 [-0.0061, +0.0065] | -0.0200 [-0.0298, -0.0110] ; +0.0012 [-0.0046, +0.0067] | -0.0203 [-0.0304, -0.0110] ; +0.0011 [-0.0046, +0.0066] |
| tpfpool_dyn_platt | +0.0090 [+0.0040, +0.0141] ; +0.0084 [+0.0030, +0.0142] | -0.0183 [-0.0262, -0.0106] ; +0.0041 [-0.0016, +0.0092] | -0.0164 [-0.0245, -0.0095] ; +0.0049 [+0.0000, +0.0100] | -0.0170 [-0.0252, -0.0099] ; +0.0044 [-0.0001, +0.0091] |
| tpfpool_both | -0.0001 [-0.0103, +0.0092] ; -0.0041 [-0.0138, +0.0055] | -0.0259 [-0.0378, -0.0150] ; -0.0015 [-0.0076, +0.0047] | -0.0176 [-0.0291, -0.0066] ; +0.0022 [-0.0050, +0.0092] | -0.0197 [-0.0303, -0.0091] ; -0.0011 [-0.0062, +0.0041] |
| tpfpool_both_platt | +0.0094 [+0.0037, +0.0155] ; +0.0054 [-0.0008, +0.0117] | -0.0218 [-0.0317, -0.0125] ; +0.0026 [-0.0024, +0.0075] | -0.0162 [-0.0252, -0.0082] ; +0.0036 [-0.0005, +0.0073] | -0.0156 [-0.0244, -0.0079] ; +0.0029 [-0.0008, +0.0067] |
| tpf_dyn@seed1 |  |  | -0.0219 [-0.0319, -0.0124] ; -0.0007 [-0.0068, +0.0053] |  |
| tpf_dyn_platt@seed1 |  |  | -0.0218 [-0.0296, -0.0151] ; -0.0006 [-0.0046, +0.0032] |  |
| tpf_both@seed1 |  |  | -0.0204 [-0.0318, -0.0100] ; -0.0005 [-0.0079, +0.0059] |  |
| tpf_both_platt@seed1 |  |  | -0.0215 [-0.0302, -0.0141] ; -0.0017 [-0.0051, +0.0015] |  |
| tpf_cons@seed1 |  |  | -0.0313 [-0.0417, -0.0219] ; -0.0124 [-0.0193, -0.0063] |  |
| tpf_cons_platt@seed1 |  |  | -0.0284 [-0.0369, -0.0210] ; -0.0095 [-0.0128, -0.0066] |  |

### all: difference vs the TabPFN consensus-only control tpf_cons (raw) [95% CI]
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| consensus | +0.0143 [+0.0065, +0.0223] | +0.0074 [+0.0010, +0.0136] | +0.0061 [-0.0001, +0.0122] | +0.0076 [+0.0028, +0.0127] |
| dynamic | +0.0088 [+0.0009, +0.0166] | +0.0094 [-0.0006, +0.0195] | +0.0182 [+0.0106, +0.0268] | +0.0242 [+0.0164, +0.0334] |
| both | +0.0138 [+0.0053, +0.0232] | +0.0022 [-0.0053, +0.0102] | +0.0076 [+0.0009, +0.0146] | +0.0128 [+0.0063, +0.0198] |
| base | +0.0068 [+0.0019, +0.0113] | +0.0800 [+0.0643, +0.0966] | +0.0839 [+0.0693, +0.0997] | +0.0894 [+0.0755, +0.1054] |
| tpf_dyn | +0.0041 [-0.0030, +0.0109] | +0.0086 [-0.0005, +0.0178] | +0.0152 [+0.0082, +0.0231] | +0.0181 [+0.0104, +0.0264] |
| tpf_dyn_platt | +0.0105 [+0.0028, +0.0187] | +0.0086 [-0.0006, +0.0178] | +0.0155 [+0.0077, +0.0241] | +0.0199 [+0.0129, +0.0284] |
| tpf_both | +0.0001 [-0.0031, +0.0034] | -0.0058 [-0.0111, -0.0008] | +0.0014 [-0.0018, +0.0046] | +0.0016 [-0.0022, +0.0057] |
| tpf_both_platt | +0.0055 [-0.0016, +0.0138] | -0.0015 [-0.0073, +0.0045] | +0.0017 [-0.0032, +0.0066] | +0.0048 [+0.0004, +0.0096] |
| tpf_cons_platt | +0.0091 [+0.0022, +0.0168] | +0.0036 [-0.0000, +0.0073] | +0.0024 [-0.0015, +0.0065] | +0.0045 [+0.0004, +0.0087] |
| tpfkind_dyn | +0.0042 [-0.0035, +0.0114] | +0.0088 [-0.0005, +0.0178] | +0.0176 [+0.0099, +0.0262] | +0.0202 [+0.0121, +0.0292] |
| tpfkind_dyn_platt | +0.0143 [+0.0072, +0.0212] | +0.0099 [+0.0002, +0.0184] | +0.0209 [+0.0130, +0.0295] | +0.0244 [+0.0162, +0.0336] |
| tpfkind_both | -0.0014 [-0.0046, +0.0017] | -0.0050 [-0.0107, +0.0007] | +0.0054 [+0.0006, +0.0104] | +0.0031 [-0.0014, +0.0080] |
| tpfkind_both_platt | +0.0097 [+0.0034, +0.0164] | -0.0004 [-0.0069, +0.0054] | +0.0100 [+0.0036, +0.0164] | +0.0101 [+0.0043, +0.0160] |
| tpfnt_dyn | -0.0004 [-0.0072, +0.0065] | +0.0062 [-0.0030, +0.0154] | +0.0117 [+0.0043, +0.0197] | +0.0178 [+0.0099, +0.0263] |
| tpfnt_dyn_platt | +0.0089 [+0.0013, +0.0178] | +0.0069 [-0.0025, +0.0163] | +0.0142 [+0.0065, +0.0226] | +0.0195 [+0.0122, +0.0281] |
| tpfnt_both | -0.0039 [-0.0068, -0.0011] | -0.0073 [-0.0126, -0.0019] | -0.0028 [-0.0057, -0.0000] | -0.0005 [-0.0040, +0.0033] |
| tpfnt_both_platt | +0.0043 [-0.0027, +0.0127] | -0.0030 [-0.0089, +0.0032] | +0.0005 [-0.0047, +0.0058] | +0.0039 [-0.0004, +0.0088] |
| tpf_dyn_tc | +0.0044 [-0.0026, +0.0114] | +0.0021 [-0.0064, +0.0105] | +0.0132 [+0.0058, +0.0212] | +0.0184 [+0.0107, +0.0267] |
| tpf_both_tc | -0.0029 [-0.0071, +0.0017] | -0.0061 [-0.0128, +0.0005] | +0.0008 [-0.0053, +0.0061] | +0.0024 [-0.0036, +0.0081] |
| tpfpool_dyn | +0.0067 [+0.0014, +0.0121] | +0.0111 [+0.0009, +0.0206] | +0.0182 [+0.0101, +0.0264] | +0.0228 [+0.0151, +0.0312] |
| tpfpool_dyn_platt | +0.0172 [+0.0091, +0.0256] | +0.0148 [+0.0048, +0.0250] | +0.0218 [+0.0133, +0.0312] | +0.0262 [+0.0186, +0.0356] |
| tpfpool_both | +0.0059 [+0.0001, +0.0111] | +0.0020 [-0.0041, +0.0080] | +0.0066 [+0.0014, +0.0114] | +0.0066 [+0.0014, +0.0125] |
| tpfpool_both_platt | +0.0154 [+0.0069, +0.0240] | +0.0061 [-0.0011, +0.0133] | +0.0079 [+0.0022, +0.0142] | +0.0107 [+0.0053, +0.0168] |
| lgbm_dyn | +0.0082 [+0.0002, +0.0170] | +0.0331 [+0.0192, +0.0467] | +0.0382 [+0.0272, +0.0509] | +0.0431 [+0.0322, +0.0561] |
| lgbm_both | +0.0060 [-0.0024, +0.0152] | +0.0279 [+0.0151, +0.0412] | +0.0242 [+0.0141, +0.0355] | +0.0263 [+0.0168, +0.0373] |
| lgbm_cons | +0.0124 [+0.0047, +0.0206] | +0.0352 [+0.0223, +0.0481] | +0.0295 [+0.0200, +0.0402] | +0.0313 [+0.0218, +0.0419] |
| lgbm_dyn_mcs20 | +0.0088 [+0.0010, +0.0172] | +0.0107 [-0.0001, +0.0214] | +0.0170 [+0.0088, +0.0265] | +0.0217 [+0.0133, +0.0313] |
| lgbm_both_mcs20 | +0.0100 [+0.0012, +0.0188] | +0.0035 [-0.0034, +0.0111] | +0.0043 [-0.0023, +0.0116] | +0.0078 [+0.0021, +0.0139] |
| lgbm_dyn_mcs20_nt | +0.0082 [+0.0005, +0.0166] | +0.0102 [-0.0004, +0.0208] | +0.0167 [+0.0085, +0.0261] | +0.0215 [+0.0129, +0.0310] |
| lgbm_both_mcs20_nt | +0.0092 [+0.0008, +0.0181] | +0.0029 [-0.0041, +0.0106] | +0.0040 [-0.0026, +0.0115] | +0.0069 [+0.0012, +0.0131] |
| lgbm_cons_mcs20 | +0.0139 [+0.0059, +0.0219] | +0.0146 [+0.0087, +0.0211] | +0.0106 [+0.0043, +0.0178] | +0.0110 [+0.0056, +0.0166] |
| tpf_dyn@seed1 | - | - | +0.0163 [+0.0093, +0.0239] | - |
| tpf_dyn_platt@seed1 | - | - | +0.0164 [+0.0088, +0.0249] | - |
| tpf_both@seed1 | - | - | +0.0038 [+0.0001, +0.0074] | - |
| tpf_both_platt@seed1 | - | - | +0.0026 [-0.0030, +0.0080] | - |
| tpf_cons@seed1 | - | - | -0.0018 [-0.0029, -0.0007] | - |
| tpf_cons_platt@seed1 | - | - | +0.0012 [-0.0030, +0.0059] | - |

### all: difference vs the fold base rate by kind (harness p_base) [95% CI]
| model | t0 (base 0.1595) | 90 (base 0.1675) | 30 (base 0.1609) | 7 (base 0.1609) |
|---|---|---|---|---|
| consensus | +0.0075 [-0.0001, +0.0153] | -0.0726 [-0.0882, -0.0568] | -0.0778 [-0.0922, -0.0647] | -0.0818 [-0.0962, -0.0693] |
| dynamic | +0.0021 [-0.0050, +0.0092] | -0.0706 [-0.0857, -0.0555] | -0.0657 [-0.0781, -0.0536] | -0.0652 [-0.0771, -0.0532] |
| both | +0.0070 [-0.0014, +0.0161] | -0.0778 [-0.0940, -0.0614] | -0.0763 [-0.0902, -0.0632] | -0.0766 [-0.0903, -0.0633] |
| tpf_dyn | -0.0027 [-0.0107, +0.0049] | -0.0714 [-0.0883, -0.0545] | -0.0687 [-0.0822, -0.0554] | -0.0713 [-0.0854, -0.0580] |
| tpf_dyn_platt | +0.0037 [-0.0028, +0.0108] | -0.0714 [-0.0859, -0.0570] | -0.0684 [-0.0808, -0.0564] | -0.0694 [-0.0817, -0.0575] |
| tpf_both | -0.0067 [-0.0124, -0.0010] | -0.0858 [-0.1025, -0.0689] | -0.0825 [-0.0987, -0.0676] | -0.0877 [-0.1034, -0.0731] |
| tpf_both_platt | -0.0012 [-0.0094, +0.0068] | -0.0815 [-0.0969, -0.0665] | -0.0822 [-0.0966, -0.0691] | -0.0846 [-0.0987, -0.0715] |
| tpf_cons | -0.0068 [-0.0113, -0.0019] | -0.0800 [-0.0966, -0.0643] | -0.0839 [-0.0997, -0.0693] | -0.0894 [-0.1054, -0.0755] |
| tpf_cons_platt | +0.0023 [-0.0053, +0.0099] | -0.0764 [-0.0918, -0.0620] | -0.0815 [-0.0960, -0.0687] | -0.0849 [-0.0994, -0.0722] |
| tpfkind_dyn | -0.0026 [-0.0107, +0.0055] | -0.0712 [-0.0879, -0.0549] | -0.0663 [-0.0806, -0.0524] | -0.0692 [-0.0834, -0.0558] |
| tpfkind_dyn_platt | +0.0075 [+0.0020, +0.0138] | -0.0701 [-0.0849, -0.0561] | -0.0630 [-0.0760, -0.0509] | -0.0649 [-0.0773, -0.0533] |
| tpfkind_both | -0.0082 [-0.0134, -0.0028] | -0.0850 [-0.1019, -0.0684] | -0.0786 [-0.0945, -0.0636] | -0.0863 [-0.1019, -0.0722] |
| tpfkind_both_platt | +0.0030 [-0.0038, +0.0096] | -0.0804 [-0.0962, -0.0658] | -0.0739 [-0.0886, -0.0606] | -0.0793 [-0.0931, -0.0664] |
| tpfnt_dyn | -0.0071 [-0.0143, +0.0002] | -0.0738 [-0.0908, -0.0569] | -0.0722 [-0.0857, -0.0590] | -0.0716 [-0.0855, -0.0584] |
| tpfnt_dyn_platt | +0.0022 [-0.0044, +0.0095] | -0.0731 [-0.0873, -0.0586] | -0.0697 [-0.0818, -0.0579] | -0.0699 [-0.0820, -0.0582] |
| tpfnt_both | -0.0107 [-0.0160, -0.0055] | -0.0873 [-0.1043, -0.0704] | -0.0868 [-0.1021, -0.0728] | -0.0899 [-0.1055, -0.0753] |
| tpfnt_both_platt | -0.0024 [-0.0103, +0.0054] | -0.0830 [-0.0982, -0.0680] | -0.0834 [-0.0974, -0.0702] | -0.0855 [-0.0995, -0.0728] |
| tpf_dyn_tc | -0.0024 [-0.0087, +0.0043] | -0.0779 [-0.0934, -0.0624] | -0.0707 [-0.0845, -0.0578] | -0.0710 [-0.0846, -0.0581] |
| tpf_both_tc | -0.0097 [-0.0143, -0.0055] | -0.0860 [-0.1027, -0.0701] | -0.0832 [-0.0982, -0.0690] | -0.0870 [-0.1023, -0.0727] |
| tpfpool_dyn | -0.0001 [-0.0064, +0.0058] | -0.0689 [-0.0830, -0.0550] | -0.0657 [-0.0784, -0.0539] | -0.0666 [-0.0794, -0.0548] |
| tpfpool_dyn_platt | +0.0104 [+0.0031, +0.0180] | -0.0652 [-0.0783, -0.0532] | -0.0621 [-0.0735, -0.0509] | -0.0632 [-0.0748, -0.0524] |
| tpfpool_both | -0.0009 [-0.0077, +0.0056] | -0.0780 [-0.0925, -0.0639] | -0.0774 [-0.0923, -0.0632] | -0.0828 [-0.0967, -0.0695] |
| tpfpool_both_platt | +0.0086 [+0.0008, +0.0171] | -0.0739 [-0.0883, -0.0610] | -0.0760 [-0.0895, -0.0635] | -0.0787 [-0.0917, -0.0664] |
| lgbm_dyn | +0.0014 [-0.0052, +0.0085] | -0.0469 [-0.0583, -0.0358] | -0.0457 [-0.0553, -0.0362] | -0.0463 [-0.0563, -0.0364] |
| lgbm_both | -0.0008 [-0.0085, +0.0074] | -0.0521 [-0.0646, -0.0388] | -0.0598 [-0.0723, -0.0470] | -0.0631 [-0.0756, -0.0507] |
| lgbm_cons | +0.0057 [-0.0015, +0.0126] | -0.0448 [-0.0559, -0.0323] | -0.0544 [-0.0668, -0.0421] | -0.0580 [-0.0711, -0.0455] |
| lgbm_dyn_mcs20 | +0.0020 [-0.0044, +0.0088] | -0.0693 [-0.0848, -0.0547] | -0.0670 [-0.0792, -0.0555] | -0.0676 [-0.0803, -0.0557] |
| lgbm_both_mcs20 | +0.0033 [-0.0050, +0.0116] | -0.0765 [-0.0920, -0.0617] | -0.0796 [-0.0937, -0.0665] | -0.0816 [-0.0954, -0.0687] |
| lgbm_dyn_mcs20_nt | +0.0014 [-0.0048, +0.0083] | -0.0698 [-0.0850, -0.0550] | -0.0672 [-0.0794, -0.0556] | -0.0679 [-0.0804, -0.0561] |
| lgbm_both_mcs20_nt | +0.0025 [-0.0057, +0.0107] | -0.0771 [-0.0926, -0.0619] | -0.0799 [-0.0943, -0.0665] | -0.0825 [-0.0966, -0.0695] |
| lgbm_cons_mcs20 | +0.0071 [-0.0009, +0.0144] | -0.0654 [-0.0801, -0.0503] | -0.0733 [-0.0872, -0.0612] | -0.0784 [-0.0924, -0.0663] |
| tpf_dyn@seed1 | - | - | -0.0676 [-0.0817, -0.0542] | - |
| tpf_dyn_platt@seed1 | - | - | -0.0675 [-0.0800, -0.0557] | - |
| tpf_both@seed1 | - | - | -0.0801 [-0.0962, -0.0646] | - |
| tpf_both_platt@seed1 | - | - | -0.0813 [-0.0955, -0.0683] | - |
| tpf_cons@seed1 | - | - | -0.0857 [-0.1014, -0.0710] | - |
| tpf_cons_platt@seed1 | - | - | -0.0828 [-0.0974, -0.0698] | - |

### all: AUC
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| consensus | 0.566 | 0.870 | 0.902 | 0.912 |
| dynamic | 0.633 | 0.862 | 0.853 | 0.850 |
| both | 0.604 | 0.887 | 0.893 | 0.893 |
| base | 0.581 | 0.581 | 0.582 | 0.582 |
| tpf_dyn | 0.674 | 0.886 | 0.869 | 0.874 |
| tpf_dyn_platt | 0.613 | 0.873 | 0.851 | 0.858 |
| tpf_both | 0.681 | 0.901 | 0.905 | 0.916 |
| tpf_both_platt | 0.637 | 0.886 | 0.898 | 0.910 |
| tpf_cons | 0.695 | 0.888 | 0.916 | 0.926 |
| tpf_cons_platt | 0.632 | 0.877 | 0.903 | 0.913 |
| tpfkind_dyn | 0.673 | 0.879 | 0.857 | 0.864 |
| tpfkind_dyn_platt | 0.591 | 0.858 | 0.824 | 0.833 |
| tpfkind_both | 0.684 | 0.900 | 0.894 | 0.914 |
| tpfkind_both_platt | 0.612 | 0.883 | 0.869 | 0.903 |
| tpfnt_dyn | 0.701 | 0.892 | 0.881 | 0.878 |
| tpfnt_dyn_platt | 0.638 | 0.880 | 0.861 | 0.864 |
| tpfnt_both | 0.720 | 0.908 | 0.915 | 0.925 |
| tpfnt_both_platt | 0.665 | 0.893 | 0.902 | 0.917 |
| tpf_dyn_tc | 0.666 | 0.894 | 0.877 | 0.876 |
| tpf_both_tc | 0.704 | 0.908 | 0.910 | 0.919 |
| tpfpool_dyn | 0.637 | 0.877 | 0.865 | 0.864 |
| tpfpool_dyn_platt | 0.574 | 0.857 | 0.844 | 0.850 |
| tpfpool_both | 0.640 | 0.891 | 0.897 | 0.913 |
| tpfpool_both_platt | 0.586 | 0.873 | 0.890 | 0.910 |
| lgbm_dyn | 0.632 | 0.810 | 0.808 | 0.812 |
| lgbm_both | 0.638 | 0.830 | 0.858 | 0.875 |
| lgbm_cons | 0.574 | 0.807 | 0.849 | 0.859 |
| lgbm_dyn_mcs20 | 0.617 | 0.861 | 0.859 | 0.863 |
| lgbm_both_mcs20 | 0.627 | 0.881 | 0.897 | 0.904 |
| lgbm_dyn_mcs20_nt | 0.623 | 0.863 | 0.859 | 0.863 |
| lgbm_both_mcs20_nt | 0.634 | 0.884 | 0.898 | 0.908 |
| lgbm_cons_mcs20 | 0.594 | 0.844 | 0.889 | 0.895 |
| tpf_dyn@seed1 | - | - | 0.866 | - |
| tpf_dyn_platt@seed1 | - | - | 0.849 | - |
| tpf_both@seed1 | - | - | 0.902 | - |
| tpf_both_platt@seed1 | - | - | 0.895 | - |
| tpf_cons@seed1 | - | - | 0.918 | - |
| tpf_cons_platt@seed1 | - | - | 0.905 | - |


## Appendix: full_year (key models)

### full_year: Brier (difference vs consensus-only [95% company-clustered CI]); folds [2019, 2020, 2021, 2022]
| model | t0 (n=984) | 90 (n=960) | 30 (n=998) | 7 (n=998) |
|---|---|---|---|---|
| consensus | 0.2036 | 0.0891 | 0.0655 | 0.0631 |
| dynamic | 0.1973 (-0.0062 [-0.0177, +0.0059]) | 0.0919 (+0.0028 [-0.0094, +0.0152]) | 0.0795 (+0.0140 [+0.0027, +0.0252]) | 0.0800 (+0.0169 [+0.0058, +0.0284]) |
| both | 0.2044 (+0.0008 [-0.0071, +0.0089]) | 0.0802 (-0.0089 [-0.0182, -0.0002]) | 0.0630 (-0.0025 [-0.0114, +0.0054]) | 0.0623 (-0.0008 [-0.0098, +0.0071]) |
| base | 0.1931 (-0.0105 [-0.0208, +0.0009]) | 0.1993 (+0.1102 [+0.0917, +0.1301]) | 0.1954 (+0.1300 [+0.1123, +0.1509]) | 0.1954 (+0.1323 [+0.1145, +0.1524]) |
| tpf_dyn | 0.1841 (-0.0195 [-0.0372, -0.0017]) | 0.0902 (+0.0011 [-0.0121, +0.0155]) | 0.0710 (+0.0055 [-0.0069, +0.0180]) | 0.0706 (+0.0074 [-0.0041, +0.0192]) |
| tpf_dyn_platt | 0.2000 (-0.0036 [-0.0139, +0.0064]) | 0.0902 (+0.0011 [-0.0107, +0.0132]) | 0.0731 (+0.0076 [-0.0028, +0.0179]) | 0.0726 (+0.0095 [-0.0006, +0.0198]) |
| tpf_both | 0.1772 (-0.0264 [-0.0390, -0.0138]) | 0.0689 (-0.0202 [-0.0322, -0.0092]) | 0.0506 (-0.0148 [-0.0254, -0.0044]) | 0.0496 (-0.0136 [-0.0229, -0.0047]) |
| tpf_both_platt | 0.1921 (-0.0115 [-0.0209, -0.0020]) | 0.0742 (-0.0149 [-0.0241, -0.0065]) | 0.0544 (-0.0111 [-0.0177, -0.0049]) | 0.0553 (-0.0078 [-0.0140, -0.0018]) |
| tpf_cons | 0.1803 (-0.0233 [-0.0347, -0.0115]) | 0.0765 (-0.0126 [-0.0204, -0.0049]) | 0.0561 (-0.0094 [-0.0190, +0.0000]) | 0.0524 (-0.0107 [-0.0189, -0.0028]) |
| tpfnt_dyn | 0.1841 (-0.0195 [-0.0372, -0.0017]) | 0.0902 (+0.0011 [-0.0121, +0.0155]) | 0.0710 (+0.0055 [-0.0069, +0.0180]) | 0.0706 (+0.0074 [-0.0041, +0.0192]) |
| tpfnt_both | 0.1772 (-0.0264 [-0.0390, -0.0138]) | 0.0689 (-0.0202 [-0.0322, -0.0092]) | 0.0506 (-0.0148 [-0.0254, -0.0044]) | 0.0496 (-0.0136 [-0.0229, -0.0047]) |
| tpf_both_tc | 0.1763 (-0.0273 [-0.0367, -0.0182]) | 0.0679 (-0.0212 [-0.0327, -0.0107]) | 0.0509 (-0.0145 [-0.0232, -0.0063]) | 0.0511 (-0.0120 [-0.0197, -0.0047]) |
| lgbm_dyn_mcs20 | 0.1988 (-0.0048 [-0.0146, +0.0051]) | 0.0947 (+0.0056 [-0.0086, +0.0189]) | 0.0795 (+0.0140 [+0.0023, +0.0254]) | 0.0792 (+0.0161 [+0.0047, +0.0270]) |
| lgbm_both_mcs20 | 0.1985 (-0.0051 [-0.0148, +0.0058]) | 0.0808 (-0.0083 [-0.0187, +0.0018]) | 0.0621 (-0.0034 [-0.0116, +0.0050]) | 0.0609 (-0.0023 [-0.0097, +0.0051]) |
| lgbm_cons_mcs20 | 0.2020 (-0.0016 [-0.0110, +0.0094]) | 0.0938 (+0.0047 [-0.0020, +0.0112]) | 0.0697 (+0.0042 [-0.0029, +0.0120]) | 0.0664 (+0.0033 [-0.0024, +0.0100]) |

### full_year: TabPFN minus fixed-horizon LightGBM (set B | mcs20 | mcs20_nt where defined)
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| tpf_dyn | -0.0160 [-0.0320, -0.0009] ; -0.0147 [-0.0291, -0.0006] | -0.0388 [-0.0565, -0.0215] ; -0.0045 [-0.0131, +0.0051] | -0.0458 [-0.0624, -0.0299] ; -0.0085 [-0.0170, -0.0001] | -0.0462 [-0.0625, -0.0307] ; -0.0087 [-0.0170, -0.0004] |
| tpf_dyn_platt | -0.0000 [-0.0060, +0.0062] ; +0.0013 [-0.0057, +0.0084] | -0.0387 [-0.0523, -0.0273] ; -0.0045 [-0.0109, +0.0020] | -0.0438 [-0.0572, -0.0321] ; -0.0064 [-0.0125, -0.0004] | -0.0442 [-0.0576, -0.0324] ; -0.0066 [-0.0125, -0.0007] |
| tpf_both | -0.0172 [-0.0314, -0.0046] ; -0.0212 [-0.0356, -0.0085] | -0.0477 [-0.0652, -0.0301] ; -0.0119 [-0.0188, -0.0048] | -0.0465 [-0.0635, -0.0304] ; -0.0114 [-0.0205, -0.0030] | -0.0497 [-0.0658, -0.0341] ; -0.0113 [-0.0195, -0.0036] |
| tpf_both_platt | -0.0023 [-0.0097, +0.0050] ; -0.0063 [-0.0145, +0.0007] | -0.0425 [-0.0562, -0.0293] ; -0.0066 [-0.0115, -0.0022] | -0.0427 [-0.0568, -0.0307] ; -0.0076 [-0.0124, -0.0031] | -0.0439 [-0.0572, -0.0319] ; -0.0056 [-0.0101, -0.0005] |
| tpf_cons | -0.0199 [-0.0336, -0.0075] ; -0.0217 [-0.0344, -0.0094] | -0.0517 [-0.0711, -0.0329] ; -0.0173 [-0.0258, -0.0095] | -0.0472 [-0.0642, -0.0312] ; -0.0136 [-0.0231, -0.0050] | -0.0516 [-0.0682, -0.0358] ; -0.0140 [-0.0221, -0.0064] |
| tpfnt_dyn | -0.0160 [-0.0320, -0.0009] ; -0.0147 [-0.0291, -0.0006] ; -0.0147 [-0.0291, -0.0006] | -0.0388 [-0.0565, -0.0215] ; -0.0045 [-0.0131, +0.0051] ; -0.0045 [-0.0131, +0.0051] | -0.0458 [-0.0624, -0.0299] ; -0.0085 [-0.0170, -0.0001] ; -0.0085 [-0.0170, -0.0001] | -0.0462 [-0.0625, -0.0307] ; -0.0087 [-0.0170, -0.0004] ; -0.0087 [-0.0170, -0.0004] |
| tpfnt_both | -0.0172 [-0.0314, -0.0046] ; -0.0212 [-0.0356, -0.0085] ; -0.0212 [-0.0356, -0.0085] | -0.0477 [-0.0652, -0.0301] ; -0.0119 [-0.0188, -0.0048] ; -0.0119 [-0.0188, -0.0048] | -0.0465 [-0.0635, -0.0304] ; -0.0114 [-0.0205, -0.0030] ; -0.0114 [-0.0205, -0.0030] | -0.0497 [-0.0658, -0.0341] ; -0.0113 [-0.0195, -0.0036] ; -0.0113 [-0.0195, -0.0036] |
| tpf_both_tc | -0.0181 [-0.0285, -0.0083] ; -0.0222 [-0.0323, -0.0126] | -0.0487 [-0.0636, -0.0341] ; -0.0129 [-0.0202, -0.0071] | -0.0462 [-0.0612, -0.0327] ; -0.0111 [-0.0171, -0.0050] | -0.0481 [-0.0631, -0.0348] ; -0.0098 [-0.0161, -0.0031] |

### full_year: difference vs the TabPFN consensus-only control tpf_cons (raw) [95% CI]
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| consensus | +0.0233 [+0.0115, +0.0347] | +0.0126 [+0.0049, +0.0204] | +0.0094 [-0.0000, +0.0190] | +0.0107 [+0.0028, +0.0189] |
| dynamic | +0.0170 [+0.0046, +0.0281] | +0.0154 [+0.0010, +0.0290] | +0.0234 [+0.0108, +0.0355] | +0.0276 [+0.0153, +0.0399] |
| both | +0.0241 [+0.0106, +0.0365] | +0.0037 [-0.0077, +0.0134] | +0.0069 [-0.0036, +0.0171] | +0.0099 [-0.0006, +0.0201] |
| base | +0.0128 [+0.0056, +0.0205] | +0.1228 [+0.1015, +0.1458] | +0.1394 [+0.1177, +0.1617] | +0.1430 [+0.1239, +0.1646] |
| tpf_dyn | +0.0038 [-0.0079, +0.0165] | +0.0137 [+0.0003, +0.0271] | +0.0149 [+0.0034, +0.0267] | +0.0182 [+0.0063, +0.0300] |
| tpf_dyn_platt | +0.0197 [+0.0081, +0.0317] | +0.0137 [-0.0004, +0.0270] | +0.0170 [+0.0047, +0.0291] | +0.0202 [+0.0079, +0.0321] |
| tpf_both | -0.0031 [-0.0077, +0.0012] | -0.0076 [-0.0162, +0.0005] | -0.0054 [-0.0103, -0.0014] | -0.0028 [-0.0084, +0.0020] |
| tpf_both_platt | +0.0118 [+0.0009, +0.0227] | -0.0023 [-0.0116, +0.0059] | -0.0016 [-0.0090, +0.0049] | +0.0029 [-0.0048, +0.0099] |
| tpfnt_dyn | +0.0038 [-0.0079, +0.0165] | +0.0137 [+0.0003, +0.0271] | +0.0149 [+0.0034, +0.0267] | +0.0182 [+0.0063, +0.0300] |
| tpfnt_both | -0.0031 [-0.0077, +0.0012] | -0.0076 [-0.0162, +0.0005] | -0.0054 [-0.0103, -0.0014] | -0.0028 [-0.0084, +0.0020] |
| tpf_both_tc | -0.0041 [-0.0106, +0.0023] | -0.0086 [-0.0195, +0.0001] | -0.0051 [-0.0137, +0.0023] | -0.0013 [-0.0089, +0.0056] |
| lgbm_dyn_mcs20 | +0.0184 [+0.0068, +0.0304] | +0.0182 [+0.0030, +0.0312] | +0.0234 [+0.0102, +0.0367] | +0.0268 [+0.0139, +0.0403] |
| lgbm_both_mcs20 | +0.0181 [+0.0063, +0.0316] | +0.0043 [-0.0064, +0.0141] | +0.0060 [-0.0037, +0.0159] | +0.0085 [-0.0011, +0.0180] |
| lgbm_cons_mcs20 | +0.0217 [+0.0094, +0.0344] | +0.0173 [+0.0095, +0.0258] | +0.0136 [+0.0050, +0.0231] | +0.0140 [+0.0064, +0.0221] |

### full_year: difference vs the fold base rate by kind (harness p_base) [95% CI]
| model | t0 (base 0.1931) | 90 (base 0.1993) | 30 (base 0.1954) | 7 (base 0.1954) |
|---|---|---|---|---|
| consensus | +0.0105 [-0.0009, +0.0208] | -0.1102 [-0.1301, -0.0917] | -0.1300 [-0.1509, -0.1123] | -0.1323 [-0.1524, -0.1145] |
| dynamic | +0.0042 [-0.0061, +0.0136] | -0.1074 [-0.1263, -0.0894] | -0.1160 [-0.1364, -0.0973] | -0.1154 [-0.1356, -0.0971] |
| both | +0.0113 [-0.0015, +0.0228] | -0.1191 [-0.1386, -0.1002] | -0.1324 [-0.1528, -0.1136] | -0.1331 [-0.1528, -0.1145] |
| tpf_dyn | -0.0090 [-0.0234, +0.0050] | -0.1091 [-0.1327, -0.0864] | -0.1244 [-0.1479, -0.1015] | -0.1249 [-0.1487, -0.1024] |
| tpf_dyn_platt | +0.0069 [-0.0036, +0.0168] | -0.1090 [-0.1275, -0.0916] | -0.1224 [-0.1423, -0.1029] | -0.1228 [-0.1427, -0.1033] |
| tpf_both | -0.0159 [-0.0248, -0.0075] | -0.1304 [-0.1522, -0.1088] | -0.1448 [-0.1679, -0.1227] | -0.1459 [-0.1674, -0.1252] |
| tpf_both_platt | -0.0010 [-0.0129, +0.0102] | -0.1251 [-0.1439, -0.1065] | -0.1410 [-0.1614, -0.1219] | -0.1401 [-0.1600, -0.1214] |
| tpf_cons | -0.0128 [-0.0205, -0.0056] | -0.1228 [-0.1458, -0.1015] | -0.1394 [-0.1617, -0.1177] | -0.1430 [-0.1646, -0.1239] |
| tpfnt_dyn | -0.0090 [-0.0234, +0.0050] | -0.1091 [-0.1327, -0.0864] | -0.1244 [-0.1479, -0.1015] | -0.1249 [-0.1487, -0.1024] |
| tpfnt_both | -0.0159 [-0.0248, -0.0075] | -0.1304 [-0.1522, -0.1088] | -0.1448 [-0.1679, -0.1227] | -0.1459 [-0.1674, -0.1252] |
| tpf_both_tc | -0.0168 [-0.0245, -0.0103] | -0.1314 [-0.1531, -0.1105] | -0.1445 [-0.1657, -0.1250] | -0.1443 [-0.1653, -0.1253] |
| lgbm_dyn_mcs20 | +0.0056 [-0.0033, +0.0143] | -0.1046 [-0.1240, -0.0859] | -0.1159 [-0.1362, -0.0971] | -0.1162 [-0.1362, -0.0974] |
| lgbm_both_mcs20 | +0.0053 [-0.0056, +0.0169] | -0.1185 [-0.1381, -0.0992] | -0.1334 [-0.1547, -0.1131] | -0.1346 [-0.1549, -0.1151] |
| lgbm_cons_mcs20 | +0.0089 [-0.0020, +0.0198] | -0.1055 [-0.1260, -0.0858] | -0.1258 [-0.1453, -0.1067] | -0.1290 [-0.1477, -0.1118] |


## Appendix: single_quarter (key models)

### single_quarter: Brier (difference vs consensus-only [95% company-clustered CI]); folds [2019, 2020, 2021, 2022]
| model | t0 (n=813) | 90 (n=508) | 30 (n=814) | 7 (n=815) |
|---|---|---|---|---|
| consensus | 0.1227 | 0.1057 | 0.1048 | 0.0985 |
| dynamic | 0.1182 (-0.0044 [-0.0106, +0.0028]) | 0.1063 (+0.0007 [-0.0079, +0.0086]) | 0.1145 (+0.0097 [+0.0024, +0.0170]) | 0.1149 (+0.0163 [+0.0103, +0.0236]) |
| both | 0.1207 (-0.0020 [-0.0085, +0.0045]) | 0.1076 (+0.0019 [-0.0060, +0.0095]) | 0.1112 (+0.0063 [+0.0002, +0.0128]) | 0.1111 (+0.0126 [+0.0072, +0.0187]) |
| base | 0.1188 (-0.0039 [-0.0118, +0.0048]) | 0.1074 (+0.0017 [-0.0082, +0.0126]) | 0.1187 (+0.0138 [+0.0038, +0.0255]) | 0.1185 (+0.0200 [+0.0096, +0.0315]) |
| tpf_dyn | 0.1238 (+0.0012 [-0.0057, +0.0084]) | 0.1071 (+0.0014 [-0.0079, +0.0114]) | 0.1183 (+0.0135 [+0.0032, +0.0245]) | 0.1129 (+0.0143 [+0.0060, +0.0243]) |
| tpf_dyn_platt | 0.1186 (-0.0041 [-0.0100, +0.0023]) | 0.1070 (+0.0014 [-0.0065, +0.0093]) | 0.1164 (+0.0115 [+0.0019, +0.0219]) | 0.1145 (+0.0159 [+0.0092, +0.0243]) |
| tpf_both | 0.1232 (+0.0005 [-0.0061, +0.0079]) | 0.1058 (+0.0002 [-0.0077, +0.0095]) | 0.1126 (+0.0078 [-0.0010, +0.0165]) | 0.1020 (+0.0034 [-0.0024, +0.0094]) |
| tpf_both_platt | 0.1172 (-0.0054 [-0.0111, +0.0006]) | 0.1083 (+0.0027 [-0.0050, +0.0118]) | 0.1086 (+0.0038 [-0.0040, +0.0108]) | 0.1020 (+0.0035 [-0.0011, +0.0082]) |
| tpf_cons | 0.1193 (-0.0034 [-0.0111, +0.0056]) | 0.1082 (+0.0026 [-0.0054, +0.0132]) | 0.1027 (-0.0021 [-0.0083, +0.0049]) | 0.0948 (-0.0037 [-0.0078, +0.0006]) |
| tpfnt_dyn | 0.1140 (-0.0087 [-0.0173, +0.0014]) | 0.1002 (-0.0055 [-0.0151, +0.0046]) | 0.1105 (+0.0056 [-0.0029, +0.0153]) | 0.1122 (+0.0137 [+0.0048, +0.0241]) |
| tpfnt_both | 0.1143 (-0.0083 [-0.0170, +0.0018]) | 0.1014 (-0.0042 [-0.0122, +0.0047]) | 0.1031 (-0.0018 [-0.0098, +0.0054]) | 0.0972 (-0.0014 [-0.0060, +0.0037]) |
| tpf_both_tc | 0.1178 (-0.0048 [-0.0131, +0.0038]) | 0.1069 (+0.0013 [-0.0078, +0.0125]) | 0.1107 (+0.0059 [-0.0028, +0.0154]) | 0.1017 (+0.0032 [-0.0049, +0.0115]) |
| lgbm_dyn_mcs20 | 0.1164 (-0.0062 [-0.0128, +0.0009]) | 0.1048 (-0.0009 [-0.0126, +0.0085]) | 0.1118 (+0.0069 [-0.0022, +0.0167]) | 0.1103 (+0.0118 [+0.0035, +0.0203]) |
| lgbm_both_mcs20 | 0.1195 (-0.0031 [-0.0087, +0.0030]) | 0.1103 (+0.0046 [-0.0048, +0.0153]) | 0.1050 (+0.0001 [-0.0086, +0.0079]) | 0.1018 (+0.0032 [-0.0026, +0.0093]) |
| lgbm_cons_mcs20 | 0.1236 (+0.0010 [-0.0048, +0.0068]) | 0.1175 (+0.0119 [+0.0051, +0.0212]) | 0.1097 (+0.0049 [-0.0023, +0.0110]) | 0.1020 (+0.0035 [-0.0013, +0.0086]) |

### single_quarter: TabPFN minus fixed-horizon LightGBM (set B | mcs20 | mcs20_nt where defined)
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| tpf_dyn | +0.0103 [+0.0036, +0.0170] ; +0.0074 [-0.0002, +0.0152] | +0.0023 [-0.0054, +0.0105] ; +0.0023 [-0.0049, +0.0105] | +0.0051 [-0.0011, +0.0112] ; +0.0065 [+0.0000, +0.0131] | +0.0009 [-0.0053, +0.0071] ; +0.0025 [-0.0030, +0.0080] |
| tpf_dyn_platt | +0.0050 [+0.0014, +0.0086] ; +0.0022 [-0.0017, +0.0058] | +0.0023 [-0.0024, +0.0072] ; +0.0023 [-0.0029, +0.0077] | +0.0031 [-0.0019, +0.0083] ; +0.0046 [+0.0006, +0.0093] | +0.0025 [-0.0019, +0.0076] ; +0.0041 [+0.0002, +0.0087] |
| tpf_both | +0.0077 [+0.0009, +0.0145] ; +0.0036 [-0.0036, +0.0113] | -0.0072 [-0.0139, -0.0005] ; -0.0045 [-0.0121, +0.0030] | +0.0064 [-0.0018, +0.0152] ; +0.0076 [-0.0010, +0.0160] | +0.0060 [-0.0012, +0.0133] ; +0.0002 [-0.0058, +0.0060] |
| tpf_both_platt | +0.0018 [-0.0014, +0.0052] ; -0.0023 [-0.0069, +0.0017] | -0.0047 [-0.0103, +0.0016] ; -0.0020 [-0.0099, +0.0054] | +0.0024 [-0.0040, +0.0094] ; +0.0036 [-0.0006, +0.0080] | +0.0060 [+0.0006, +0.0117] ; +0.0002 [-0.0040, +0.0043] |
| tpf_cons | -0.0034 [-0.0084, +0.0019] ; -0.0044 [-0.0103, +0.0021] | -0.0042 [-0.0095, +0.0019] ; -0.0093 [-0.0158, -0.0037] | -0.0079 [-0.0133, -0.0027] ; -0.0070 [-0.0120, -0.0020] | -0.0066 [-0.0112, -0.0020] ; -0.0072 [-0.0117, -0.0032] |
| tpfnt_dyn | +0.0004 [-0.0062, +0.0077] ; -0.0025 [-0.0104, +0.0065] ; -0.0012 [-0.0084, +0.0066] | -0.0045 [-0.0118, +0.0022] ; -0.0046 [-0.0103, +0.0016] ; -0.0030 [-0.0083, +0.0028] | -0.0028 [-0.0085, +0.0028] ; -0.0013 [-0.0072, +0.0054] ; -0.0007 [-0.0073, +0.0063] | +0.0002 [-0.0069, +0.0077] ; +0.0018 [-0.0047, +0.0089] ; +0.0023 [-0.0043, +0.0095] |
| tpfnt_both | -0.0011 [-0.0076, +0.0063] ; -0.0052 [-0.0137, +0.0038] ; -0.0034 [-0.0112, +0.0045] | -0.0116 [-0.0190, -0.0045] ; -0.0089 [-0.0158, -0.0020] ; -0.0071 [-0.0156, +0.0000] | -0.0031 [-0.0091, +0.0032] ; -0.0019 [-0.0067, +0.0026] ; -0.0012 [-0.0061, +0.0034] | +0.0012 [-0.0051, +0.0076] ; -0.0046 [-0.0098, +0.0006] ; -0.0026 [-0.0079, +0.0026] |
| tpf_both_tc | +0.0024 [-0.0035, +0.0080] ; -0.0017 [-0.0099, +0.0060] | -0.0061 [-0.0123, +0.0002] ; -0.0034 [-0.0115, +0.0045] | +0.0045 [-0.0047, +0.0140] ; +0.0057 [-0.0039, +0.0164] | +0.0057 [-0.0025, +0.0142] ; -0.0001 [-0.0081, +0.0075] |

### single_quarter: difference vs the TabPFN consensus-only control tpf_cons (raw) [95% CI]
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| consensus | +0.0034 [-0.0056, +0.0111] | -0.0026 [-0.0132, +0.0054] | +0.0021 [-0.0049, +0.0083] | +0.0037 [-0.0006, +0.0078] |
| dynamic | -0.0011 [-0.0105, +0.0073] | -0.0019 [-0.0140, +0.0092] | +0.0118 [+0.0047, +0.0187] | +0.0200 [+0.0121, +0.0293] |
| both | +0.0014 [-0.0086, +0.0103] | -0.0006 [-0.0130, +0.0110] | +0.0084 [+0.0016, +0.0155] | +0.0163 [+0.0085, +0.0247] |
| base | -0.0005 [-0.0045, +0.0032] | -0.0009 [-0.0105, +0.0098] | +0.0159 [+0.0062, +0.0264] | +0.0237 [+0.0123, +0.0358] |
| tpf_dyn | +0.0045 [-0.0001, +0.0089] | -0.0011 [-0.0102, +0.0070] | +0.0156 [+0.0077, +0.0245] | +0.0180 [+0.0091, +0.0286] |
| tpf_dyn_platt | -0.0007 [-0.0081, +0.0060] | -0.0012 [-0.0098, +0.0063] | +0.0136 [+0.0065, +0.0214] | +0.0196 [+0.0118, +0.0296] |
| tpf_both | +0.0039 [-0.0007, +0.0084] | -0.0024 [-0.0073, +0.0020] | +0.0099 [+0.0046, +0.0154] | +0.0071 [+0.0015, +0.0134] |
| tpf_both_platt | -0.0020 [-0.0098, +0.0050] | +0.0001 [-0.0055, +0.0056] | +0.0059 [+0.0011, +0.0109] | +0.0072 [+0.0017, +0.0135] |
| tpfnt_dyn | -0.0053 [-0.0097, -0.0013] | -0.0080 [-0.0170, -0.0002] | +0.0078 [+0.0002, +0.0158] | +0.0173 [+0.0077, +0.0287] |
| tpfnt_both | -0.0049 [-0.0091, -0.0012] | -0.0068 [-0.0117, -0.0025] | +0.0003 [-0.0039, +0.0045] | +0.0023 [-0.0026, +0.0082] |
| tpf_both_tc | -0.0015 [-0.0069, +0.0032] | -0.0013 [-0.0075, +0.0052] | +0.0080 [+0.0015, +0.0143] | +0.0069 [-0.0012, +0.0154] |
| lgbm_dyn_mcs20 | -0.0029 [-0.0127, +0.0055] | -0.0034 [-0.0150, +0.0062] | +0.0090 [+0.0015, +0.0165] | +0.0155 [+0.0061, +0.0259] |
| lgbm_both_mcs20 | +0.0002 [-0.0089, +0.0084] | +0.0021 [-0.0070, +0.0114] | +0.0023 [-0.0046, +0.0094] | +0.0069 [-0.0005, +0.0151] |
| lgbm_cons_mcs20 | +0.0044 [-0.0021, +0.0103] | +0.0093 [+0.0037, +0.0158] | +0.0070 [+0.0020, +0.0120] | +0.0072 [+0.0032, +0.0117] |

### single_quarter: difference vs the fold base rate by kind (harness p_base) [95% CI]
| model | t0 (base 0.1188) | 90 (base 0.1074) | 30 (base 0.1187) | 7 (base 0.1185) |
|---|---|---|---|---|
| consensus | +0.0039 [-0.0048, +0.0118] | -0.0017 [-0.0126, +0.0082] | -0.0138 [-0.0255, -0.0038] | -0.0200 [-0.0315, -0.0096] |
| dynamic | -0.0005 [-0.0087, +0.0075] | -0.0010 [-0.0130, +0.0098] | -0.0042 [-0.0122, +0.0042] | -0.0037 [-0.0114, +0.0042] |
| both | +0.0019 [-0.0074, +0.0108] | +0.0002 [-0.0121, +0.0121] | -0.0075 [-0.0171, +0.0016] | -0.0074 [-0.0163, +0.0016] |
| tpf_dyn | +0.0050 [-0.0002, +0.0103] | -0.0003 [-0.0093, +0.0088] | -0.0004 [-0.0071, +0.0058] | -0.0057 [-0.0121, +0.0003] |
| tpf_dyn_platt | -0.0002 [-0.0066, +0.0060] | -0.0003 [-0.0094, +0.0076] | -0.0023 [-0.0095, +0.0047] | -0.0041 [-0.0105, +0.0027] |
| tpf_both | +0.0044 [-0.0008, +0.0097] | -0.0015 [-0.0104, +0.0063] | -0.0061 [-0.0147, +0.0019] | -0.0166 [-0.0266, -0.0080] |
| tpf_both_platt | -0.0015 [-0.0085, +0.0049] | +0.0010 [-0.0081, +0.0086] | -0.0100 [-0.0190, -0.0007] | -0.0165 [-0.0278, -0.0074] |
| tpf_cons | +0.0005 [-0.0032, +0.0045] | +0.0009 [-0.0098, +0.0105] | -0.0159 [-0.0264, -0.0062] | -0.0237 [-0.0358, -0.0123] |
| tpfnt_dyn | -0.0048 [-0.0084, -0.0013] | -0.0072 [-0.0170, +0.0021] | -0.0082 [-0.0143, -0.0023] | -0.0063 [-0.0132, -0.0004] |
| tpfnt_both | -0.0044 [-0.0081, -0.0009] | -0.0059 [-0.0167, +0.0029] | -0.0156 [-0.0252, -0.0064] | -0.0214 [-0.0325, -0.0115] |
| tpf_both_tc | -0.0010 [-0.0049, +0.0027] | -0.0004 [-0.0095, +0.0072] | -0.0080 [-0.0171, -0.0005] | -0.0168 [-0.0279, -0.0082] |
| lgbm_dyn_mcs20 | -0.0024 [-0.0111, +0.0060] | -0.0026 [-0.0133, +0.0069] | -0.0069 [-0.0157, +0.0019] | -0.0082 [-0.0167, +0.0006] |
| lgbm_both_mcs20 | +0.0007 [-0.0078, +0.0095] | +0.0029 [-0.0087, +0.0138] | -0.0137 [-0.0252, -0.0021] | -0.0168 [-0.0282, -0.0066] |
| lgbm_cons_mcs20 | +0.0049 [-0.0013, +0.0113] | +0.0102 [-0.0027, +0.0219] | -0.0090 [-0.0197, +0.0017] | -0.0165 [-0.0283, -0.0056] |


## Appendix: not_revised (key models)

### not_revised: Brier (difference vs consensus-only [95% company-clustered CI]); folds [2019, 2020, 2021, 2022]
| model | t0 (n=1797) | 90 (n=908) | 30 (n=1205) | 7 (n=1203) |
|---|---|---|---|---|
| consensus | 0.1670 | 0.1065 | 0.0950 | 0.0896 |
| dynamic | 0.1616 (-0.0054 [-0.0124, +0.0015]) | 0.1210 (+0.0145 [+0.0041, +0.0248]) | 0.1164 (+0.0214 [+0.0148, +0.0298]) | 0.1171 (+0.0275 [+0.0201, +0.0362]) |
| both | 0.1665 (-0.0004 [-0.0059, +0.0051]) | 0.1096 (+0.0031 [-0.0026, +0.0090]) | 0.1022 (+0.0073 [+0.0025, +0.0122]) | 0.1017 (+0.0121 [+0.0076, +0.0170]) |
| base | 0.1595 (-0.0075 [-0.0153, +0.0001]) | 0.1463 (+0.0398 [+0.0258, +0.0545]) | 0.1395 (+0.0445 [+0.0332, +0.0582]) | 0.1396 (+0.0501 [+0.0390, +0.0638]) |
| tpf_dyn | 0.1568 (-0.0102 [-0.0204, -0.0001]) | 0.1200 (+0.0135 [+0.0023, +0.0250]) | 0.1154 (+0.0205 [+0.0111, +0.0309]) | 0.1116 (+0.0220 [+0.0122, +0.0331]) |
| tpf_dyn_platt | 0.1632 (-0.0038 [-0.0099, +0.0017]) | 0.1198 (+0.0133 [+0.0036, +0.0229]) | 0.1147 (+0.0197 [+0.0120, +0.0287]) | 0.1131 (+0.0235 [+0.0162, +0.0323]) |
| tpf_both | 0.1528 (-0.0142 [-0.0225, -0.0067]) | 0.1021 (-0.0044 [-0.0129, +0.0042]) | 0.0994 (+0.0044 [-0.0027, +0.0117]) | 0.0914 (+0.0018 [-0.0048, +0.0089]) |
| tpf_both_platt | 0.1582 (-0.0087 [-0.0144, -0.0032]) | 0.1063 (-0.0002 [-0.0076, +0.0070]) | 0.0967 (+0.0018 [-0.0030, +0.0071]) | 0.0919 (+0.0023 [-0.0021, +0.0066]) |
| tpf_cons | 0.1527 (-0.0143 [-0.0223, -0.0065]) | 0.1024 (-0.0042 [-0.0115, +0.0033]) | 0.0944 (-0.0006 [-0.0061, +0.0057]) | 0.0859 (-0.0037 [-0.0089, +0.0011]) |
| tpfnt_dyn | 0.1524 (-0.0146 [-0.0245, -0.0048]) | 0.1162 (+0.0096 [-0.0016, +0.0214]) | 0.1100 (+0.0150 [+0.0061, +0.0251]) | 0.1111 (+0.0215 [+0.0112, +0.0327]) |
| tpfnt_both | 0.1488 (-0.0182 [-0.0263, -0.0106]) | 0.0998 (-0.0067 [-0.0150, +0.0022]) | 0.0932 (-0.0017 [-0.0072, +0.0044]) | 0.0882 (-0.0014 [-0.0074, +0.0052]) |
| tpf_both_tc | 0.1498 (-0.0171 [-0.0241, -0.0105]) | 0.1023 (-0.0042 [-0.0131, +0.0050]) | 0.0971 (+0.0022 [-0.0045, +0.0100]) | 0.0903 (+0.0007 [-0.0064, +0.0083]) |
| lgbm_dyn_mcs20 | 0.1615 (-0.0055 [-0.0115, +0.0005]) | 0.1195 (+0.0130 [+0.0013, +0.0249]) | 0.1131 (+0.0181 [+0.0105, +0.0269]) | 0.1125 (+0.0229 [+0.0148, +0.0318]) |
| lgbm_both_mcs20 | 0.1628 (-0.0042 [-0.0106, +0.0020]) | 0.1090 (+0.0025 [-0.0052, +0.0110]) | 0.0962 (+0.0013 [-0.0045, +0.0074]) | 0.0933 (+0.0037 [-0.0012, +0.0089]) |
| lgbm_cons_mcs20 | 0.1666 (-0.0004 [-0.0069, +0.0060]) | 0.1136 (+0.0071 [+0.0006, +0.0143]) | 0.1004 (+0.0054 [+0.0003, +0.0106]) | 0.0934 (+0.0038 [-0.0005, +0.0085]) |

### not_revised: TabPFN minus fixed-horizon LightGBM (set B | mcs20 | mcs20_nt where defined)
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| tpf_dyn | -0.0041 [-0.0140, +0.0049] ; -0.0047 [-0.0140, +0.0031] | -0.0057 [-0.0156, +0.0032] ; +0.0005 [-0.0073, +0.0079] | -0.0039 [-0.0121, +0.0032] ; +0.0023 [-0.0044, +0.0090] | -0.0072 [-0.0157, +0.0007] ; -0.0009 [-0.0068, +0.0049] |
| tpf_dyn_platt | +0.0023 [-0.0014, +0.0061] ; +0.0017 [-0.0021, +0.0058] | -0.0059 [-0.0122, -0.0003] ; +0.0003 [-0.0053, +0.0058] | -0.0047 [-0.0097, -0.0001] ; +0.0016 [-0.0027, +0.0055] | -0.0057 [-0.0112, -0.0008] ; +0.0006 [-0.0034, +0.0044] |
| tpf_both | -0.0059 [-0.0150, +0.0025] ; -0.0100 [-0.0190, -0.0012] | -0.0185 [-0.0291, -0.0087] ; -0.0069 [-0.0133, -0.0008] | -0.0040 [-0.0140, +0.0049] ; +0.0031 [-0.0041, +0.0101] | -0.0058 [-0.0162, +0.0035] ; -0.0019 [-0.0076, +0.0031] |
| tpf_both_platt | -0.0005 [-0.0044, +0.0039] ; -0.0045 [-0.0087, +0.0002] | -0.0143 [-0.0235, -0.0062] ; -0.0027 [-0.0079, +0.0021] | -0.0067 [-0.0140, +0.0002] ; +0.0005 [-0.0034, +0.0039] | -0.0053 [-0.0129, +0.0018] ; -0.0014 [-0.0053, +0.0023] |
| tpf_cons | -0.0124 [-0.0206, -0.0047] ; -0.0139 [-0.0219, -0.0059] | -0.0208 [-0.0309, -0.0115] ; -0.0113 [-0.0173, -0.0050] | -0.0130 [-0.0211, -0.0056] ; -0.0060 [-0.0118, -0.0008] | -0.0159 [-0.0245, -0.0083] ; -0.0076 [-0.0126, -0.0026] |
| tpfnt_dyn | -0.0086 [-0.0180, +0.0002] ; -0.0091 [-0.0180, -0.0010] ; -0.0086 [-0.0173, -0.0004] | -0.0095 [-0.0192, -0.0007] ; -0.0033 [-0.0105, +0.0039] ; -0.0024 [-0.0092, +0.0047] | -0.0094 [-0.0173, -0.0015] ; -0.0031 [-0.0095, +0.0034] ; -0.0030 [-0.0095, +0.0036] | -0.0077 [-0.0165, +0.0007] ; -0.0014 [-0.0080, +0.0052] ; -0.0009 [-0.0078, +0.0058] |
| tpfnt_both | -0.0099 [-0.0187, -0.0014] ; -0.0140 [-0.0233, -0.0049] ; -0.0132 [-0.0223, -0.0045] | -0.0208 [-0.0322, -0.0109] ; -0.0092 [-0.0158, -0.0031] ; -0.0085 [-0.0155, -0.0023] | -0.0102 [-0.0185, -0.0026] ; -0.0030 [-0.0083, +0.0018] ; -0.0026 [-0.0079, +0.0023] | -0.0090 [-0.0184, -0.0002] ; -0.0051 [-0.0102, -0.0007] ; -0.0038 [-0.0092, +0.0009] |
| tpf_both_tc | -0.0089 [-0.0158, -0.0021] ; -0.0129 [-0.0204, -0.0055] | -0.0183 [-0.0283, -0.0092] ; -0.0067 [-0.0128, -0.0004] | -0.0063 [-0.0159, +0.0025] ; +0.0009 [-0.0066, +0.0084] | -0.0070 [-0.0168, +0.0024] ; -0.0030 [-0.0094, +0.0029] |

### not_revised: difference vs the TabPFN consensus-only control tpf_cons (raw) [95% CI]
| model | t0 | 90 | 30 | 7 |
|---|---|---|---|---|
| consensus | +0.0143 [+0.0065, +0.0223] | +0.0042 [-0.0033, +0.0115] | +0.0006 [-0.0057, +0.0061] | +0.0037 [-0.0011, +0.0089] |
| dynamic | +0.0088 [+0.0009, +0.0166] | +0.0186 [+0.0068, +0.0322] | +0.0220 [+0.0140, +0.0325] | +0.0312 [+0.0226, +0.0429] |
| both | +0.0138 [+0.0053, +0.0232] | +0.0073 [-0.0021, +0.0170] | +0.0078 [+0.0016, +0.0154] | +0.0159 [+0.0092, +0.0232] |
| base | +0.0068 [+0.0019, +0.0113] | +0.0440 [+0.0291, +0.0603] | +0.0451 [+0.0321, +0.0601] | +0.0538 [+0.0409, +0.0700] |
| tpf_dyn | +0.0041 [-0.0030, +0.0109] | +0.0177 [+0.0075, +0.0288] | +0.0211 [+0.0126, +0.0304] | +0.0257 [+0.0167, +0.0368] |
| tpf_dyn_platt | +0.0105 [+0.0028, +0.0187] | +0.0175 [+0.0074, +0.0289] | +0.0203 [+0.0120, +0.0303] | +0.0272 [+0.0188, +0.0375] |
| tpf_both | +0.0001 [-0.0031, +0.0034] | -0.0002 [-0.0046, +0.0045] | +0.0050 [+0.0008, +0.0092] | +0.0056 [+0.0008, +0.0108] |
| tpf_both_platt | +0.0055 [-0.0016, +0.0138] | +0.0039 [-0.0013, +0.0105] | +0.0024 [-0.0027, +0.0075] | +0.0061 [+0.0019, +0.0108] |
| tpfnt_dyn | -0.0004 [-0.0072, +0.0065] | +0.0138 [+0.0031, +0.0254] | +0.0156 [+0.0071, +0.0251] | +0.0252 [+0.0160, +0.0365] |
| tpfnt_both | -0.0039 [-0.0068, -0.0011] | -0.0026 [-0.0073, +0.0023] | -0.0011 [-0.0048, +0.0023] | +0.0023 [-0.0019, +0.0070] |
| tpf_both_tc | -0.0029 [-0.0071, +0.0017] | -0.0000 [-0.0053, +0.0062] | +0.0028 [-0.0019, +0.0078] | +0.0044 [-0.0015, +0.0102] |
| lgbm_dyn_mcs20 | +0.0088 [+0.0010, +0.0172] | +0.0171 [+0.0048, +0.0302] | +0.0187 [+0.0106, +0.0286] | +0.0266 [+0.0174, +0.0375] |
| lgbm_both_mcs20 | +0.0100 [+0.0012, +0.0188] | +0.0066 [-0.0007, +0.0150] | +0.0019 [-0.0044, +0.0090] | +0.0074 [+0.0015, +0.0142] |
| lgbm_cons_mcs20 | +0.0139 [+0.0059, +0.0219] | +0.0113 [+0.0050, +0.0173] | +0.0060 [+0.0008, +0.0118] | +0.0076 [+0.0026, +0.0126] |

### not_revised: difference vs the fold base rate by kind (harness p_base) [95% CI]
| model | t0 (base 0.1595) | 90 (base 0.1463) | 30 (base 0.1395) | 7 (base 0.1396) |
|---|---|---|---|---|
| consensus | +0.0075 [-0.0001, +0.0153] | -0.0398 [-0.0545, -0.0258] | -0.0445 [-0.0582, -0.0332] | -0.0501 [-0.0638, -0.0390] |
| dynamic | +0.0021 [-0.0050, +0.0092] | -0.0253 [-0.0377, -0.0138] | -0.0231 [-0.0335, -0.0141] | -0.0226 [-0.0331, -0.0137] |
| both | +0.0070 [-0.0014, +0.0161] | -0.0367 [-0.0509, -0.0234] | -0.0373 [-0.0504, -0.0266] | -0.0379 [-0.0508, -0.0271] |
| tpf_dyn | -0.0027 [-0.0107, +0.0049] | -0.0263 [-0.0404, -0.0124] | -0.0241 [-0.0372, -0.0132] | -0.0281 [-0.0415, -0.0168] |
| tpf_dyn_platt | +0.0037 [-0.0028, +0.0108] | -0.0265 [-0.0380, -0.0156] | -0.0248 [-0.0358, -0.0157] | -0.0266 [-0.0378, -0.0171] |
| tpf_both | -0.0067 [-0.0124, -0.0010] | -0.0442 [-0.0609, -0.0283] | -0.0401 [-0.0557, -0.0275] | -0.0482 [-0.0640, -0.0353] |
| tpf_both_platt | -0.0012 [-0.0094, +0.0068] | -0.0400 [-0.0545, -0.0264] | -0.0427 [-0.0569, -0.0317] | -0.0477 [-0.0618, -0.0358] |
| tpf_cons | -0.0068 [-0.0113, -0.0019] | -0.0440 [-0.0603, -0.0291] | -0.0451 [-0.0601, -0.0321] | -0.0538 [-0.0700, -0.0409] |
| tpfnt_dyn | -0.0071 [-0.0143, +0.0002] | -0.0301 [-0.0454, -0.0156] | -0.0295 [-0.0415, -0.0189] | -0.0285 [-0.0410, -0.0177] |
| tpfnt_both | -0.0107 [-0.0160, -0.0055] | -0.0465 [-0.0630, -0.0305] | -0.0462 [-0.0608, -0.0341] | -0.0515 [-0.0669, -0.0386] |
| tpf_both_tc | -0.0097 [-0.0143, -0.0055] | -0.0440 [-0.0597, -0.0288] | -0.0424 [-0.0569, -0.0310] | -0.0494 [-0.0650, -0.0367] |
| lgbm_dyn_mcs20 | +0.0020 [-0.0044, +0.0088] | -0.0268 [-0.0396, -0.0137] | -0.0264 [-0.0371, -0.0173] | -0.0272 [-0.0387, -0.0177] |
| lgbm_both_mcs20 | +0.0033 [-0.0050, +0.0116] | -0.0373 [-0.0515, -0.0234] | -0.0432 [-0.0570, -0.0318] | -0.0464 [-0.0608, -0.0345] |
| lgbm_cons_mcs20 | +0.0071 [-0.0009, +0.0144] | -0.0327 [-0.0471, -0.0187] | -0.0391 [-0.0527, -0.0281] | -0.0462 [-0.0599, -0.0354] |


## Appendix: decomposition and folds at 30 days

| model | Brier | REL | RES | UNC | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|
| consensus | 0.0832 | 0.0058 | 0.0862 | 0.1638 | 0.0931 | 0.1028 | 0.0598 | 0.0819 |
| dynamic | 0.0952 | 0.0032 | 0.0717 | 0.1638 | 0.1083 | 0.1248 | 0.0720 | 0.0834 |
| both | 0.0846 | 0.0033 | 0.0811 | 0.1638 | 0.0975 | 0.1071 | 0.0596 | 0.0800 |
| base | 0.1609 | 0.0005 | 0.0040 | 0.1638 | 0.1664 | 0.1994 | 0.1044 | 0.1822 |
| tpf_cons | 0.0770 | 0.0009 | 0.0864 | 0.1638 | 0.0869 | 0.0902 | 0.0561 | 0.0781 |
| tpf_dyn | 0.0923 | 0.0037 | 0.0732 | 0.1638 | 0.1184 | 0.1176 | 0.0584 | 0.0813 |
| tpf_dyn_platt | 0.0925 | 0.0037 | 0.0732 | 0.1638 | 0.1110 | 0.1182 | 0.0643 | 0.0833 |
| tpf_both | 0.0785 | 0.0035 | 0.0877 | 0.1638 | 0.0954 | 0.0969 | 0.0519 | 0.0743 |
| tpf_both_platt | 0.0788 | 0.0026 | 0.0864 | 0.1638 | 0.0920 | 0.0961 | 0.0540 | 0.0773 |
| tpfnt_dyn | 0.0887 | 0.0015 | 0.0747 | 0.1638 | 0.1053 | 0.1172 | 0.0584 | 0.0813 |
| tpfnt_both | 0.0742 | 0.0018 | 0.0902 | 0.1638 | 0.0850 | 0.0921 | 0.0501 | 0.0740 |
| lgbm_dyn_mcs20 | 0.0940 | 0.0020 | 0.0715 | 0.1638 | 0.1113 | 0.1164 | 0.0665 | 0.0876 |
| lgbm_both_mcs20 | 0.0813 | 0.0021 | 0.0836 | 0.1638 | 0.0979 | 0.0957 | 0.0553 | 0.0799 |
| lgbm_cons_mcs20 | 0.0877 | 0.0020 | 0.0778 | 0.1638 | 0.1039 | 0.0937 | 0.0652 | 0.0892 |

## Appendix: runtime per fit (seconds, 4 torch threads, CPU)

\`\`\`
                    fits  n_train_mean  fit_s  pred_s  total_mean  total_max  total_sum
model                                                                                  
lgbm_both             16       1267.75   0.35     NaN        0.35       0.70       5.57
lgbm_both_mcs20       16       1267.75   0.85     NaN        0.85       1.32      13.63
lgbm_both_mcs20_nt    16       1267.75   0.86     NaN        0.86       1.33      13.80
lgbm_cons             16       1267.75   0.22     NaN        0.22       0.43       3.50
lgbm_dyn              16       1267.75   0.31     NaN        0.31       0.61       5.00
lgbm_dyn_mcs20        16       1267.75   0.68     NaN        0.68       1.00      10.87
lgbm_dyn_mcs20_nt     16       1267.75   0.68     NaN        0.68       1.05      10.80
tpf_both              32        971.16   0.08   18.62       18.70      58.76     598.36
tpf_both_tc           32       1312.91   0.10   22.21       22.31      63.72     713.93
tpf_cons              32        971.16   0.06    6.72        6.78      17.10     216.84
tpf_dyn               32        971.16   0.08   15.67       15.75      49.07     504.00
tpf_dyn_tc            32       1312.91   0.09   18.39       18.48      54.10     591.49
tpfkind_both          16        593.19   0.08    9.58        9.66      18.33     154.60
tpfkind_dyn           16        593.19   0.07    8.13        8.19      15.36     131.06
tpfnt_both            16       1267.75   0.11   28.70       28.81      52.43     460.90
tpfnt_dyn             16       1267.75   0.09   24.32       24.41      46.82     390.49
tpfpool_both          16       1267.75   0.11   33.73       33.84      60.18     541.49
tpfpool_dyn           16       1267.75   0.10   28.18       28.29      52.92     452.61
\`\`\`
