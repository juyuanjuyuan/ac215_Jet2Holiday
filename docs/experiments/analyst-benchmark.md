# Analyst benchmark on development: the dynamic model against the analysts' consensus (2026-11-17)

Decision: ADR-0041 (accepted 2026-11-23). Code: `src/predict/consensus.py` at `c4dad62`; method in its docstring. Run:
`analyst_base_20261117_r1`, whose aggregates are in `docs/evidence/m4/analyst/analyst_base_20261117_r1/`. Work log:
`docs/worklog/longtimenos/1117.md`. The hill-climb that followed (section "Hill-climb on development") has its evidence in
`docs/evidence/m4/analyst/hillclimb_20261117/`.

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
- **At t0 nothing has skill** among these three models. The consensus-only model is worse than the base rate there (0.162 against
  0.157). The hill-climb below finds models that beat the base rate at t0.
- **"Both" uses the consensus as an input.** Its wins show that company information adds to the analysts. They are not a model
  without analysts beating the analysts.
- **The prospective set (D13) is mostly single-quarter claims (Q3 2026 targets),** where the consensus is strongest on development.
  A headline at 30 days is unlikely to show a beat there.

## Hill-climb on development (2026-11-17, research)
Goal (longtimenos, 11-17), in order: (1) a model **without analyst data** that beats the consensus; (2) a model **with analyst data**
that beats the consensus alone; (3) the scenarios where our model wins. Evidence, code as run, lab notebook and literature reviews:
`docs/evidence/m4/analyst/hillclimb_20261117/`. The price block and the per-point models are ported to `src/predict/`
(`price.py`, `points.py`). The ported code reproduces the hill-climb's predictions (largest difference 3e-6) and the four headline
differences (`docs/evidence/m4/analyst/points_20261117_r1/`).

### Protocol
- **Data:** development only (the 3,926 claims and 119,129 snapshots above; held-out access log 0 lines before and after).
  I/B/E/S (statpers to 2024-12-19) and CRSP daily prices (ADR-0003) are local; this file holds aggregates only.
- **Selection folds 2019-2022** for every choice; **confirmation folds 2023-2024** read once, at 19:29, after the final
  declaration at 19:11 (`lab_notebook.md`). The base models' results over 2019-2024 (sections above) were read before this split,
  so the confirmation folds are unseen only for the new models.
- **Every variant** is scored on the same claims (1,812 at 30 days on selection): `variants_selection.csv` (187 rows from 35 runs),
  `tabpfn_t15_metrics_selection.json` (28 variants, 6 seed checks) and `metrics_selection.json` (27 models, 12 of them new).
- **Two benchmarks.** B0 is ADR-0041's consensus-only model (the pre-registered headline, unchanged). B1 is TabPFN v2 fitted per
  evaluation point on the same time and consensus features. B1 was found during the hill-climb and is stronger, so every claim
  below is also measured against it.
- **Measure:** Brier of P(claim met), claims with a consensus at the point, company-clustered 95% interval; "beat" = upper end < 0.

### What was tried (selection folds; B0 at 30 days 0.0832)

| Idea (literature) | Result at 30 days unless stated |
|---|---|
| Diagnostics: Murphy decomposition, encompassing test | The dynamic model's gap to B0 is resolution (0.0717 vs 0.0862), not calibration. It is not encompassed by B0 (weight 0.44 [0.23, 0.66]) |
| Cross-target guidance: other guidance and revisions known by the snapshot (8 runs) | t0 0.1513: beats B0 (-0.0157 [-0.0243, -0.0077]) and the base rate (-0.0082 [-0.0147, -0.0018]). 30 days 0.0951: no gain |
| Revenue forecast engine (3 variants) | Worse: 0.0963 |
| Forward XBRL indicators: RPO, deferred revenue, backlog (6 runs incl. a placebo) | Worse: 0.0992-0.1021. A placebo block does the same damage: the full-year LightGBM is hurt by any extra column |
| Text changes and 8-K events (5 variants) | Worse: 0.1000 |
| TabPFN v2 per point (28 variants, 6 seed checks) | B1 0.0770. TabPFN on our features and the consensus 0.0742 |
| Market prices: returns since issue, market- and industry-adjusted, volatility; last close before the snapshot (prices lead earnings; 16 LightGBM models incl. a placebo, 2 TabPFN) | Univariate AUC 0.65. Adds to our model, not to the consensus (encompassing coefficient +1.58 [+0.51, +2.67] vs +0.96 [-0.33, +2.32]). LightGBM 0.0925-0.0987, TabPFN 0.0867 |
| Peers' guidance outcomes; sandbagging profile; stronger consensus features | 0.0956 (neutral); 0.0978-0.1110 (overfits); 0.0847 (not stronger) |
| Combining with the consensus: residual boosting; 3-parameter logit stack; per-point stacks with B1 | 0.0818; stack_x 0.0798 (-0.0034 [-0.0061, -0.0006]); 0.0767-0.0778 (tie with B1) |
| Control: the same stack on the consensus alone | Worse than B0 (+0.0014 [+0.0009, +0.0019]): stack_x's gain is information, not recalibration |

### Candidates
Declared at 19:11, before the confirmation read:
- **P1:** TabPFN per point, our features plus prices, no analyst data (`tpfnt_dyn_px`).
- **P2:** TabPFN per point, our features plus the consensus (`tpfnt_both`).

The first declaration (17:20: dynamic + cross-target guidance; stack_x) is reported too.

### Headline: 30 days before the release, claims with a consensus

| Model | Split | n | Brier | minus B0 | minus B1 |
|---|---|---|---|---|---|
| B0 consensus-only (ADR-0041) | selection | 1,812 | 0.0832 | - | +0.0061 [-0.0001, +0.0122] |
| B0 consensus-only (ADR-0041) | confirmation | 645 | 0.0899 | - | +0.0091 [-0.0004, +0.0178] |
| B1 consensus-only, TabPFN | selection | 1,812 | 0.0770 | -0.0061 [-0.0122, +0.0001] | - |
| B1 consensus-only, TabPFN | confirmation | 645 | 0.0807 | -0.0091 [-0.0178, +0.0004] | - |
| P1 no analyst data | selection | 1,812 | 0.0867 | +0.0035 [-0.0045, +0.0113] | +0.0097 [+0.0024, +0.0175] |
| P1 no analyst data | confirmation | 645 | 0.0808 | -0.0091 [-0.0198, +0.0023] | +0.0000 [-0.0137, +0.0132] |
| P2 with consensus | selection | 1,812 | 0.0742 | **-0.0090 [-0.0148, -0.0028]** | **-0.0028 [-0.0057, -0.0000]** |
| P2 with consensus | confirmation | 645 | 0.0769 | **-0.0130 [-0.0216, -0.0045]** | -0.0038 [-0.0087, +0.0004] |
| 17:20 P1 (dynamic + cross-target guidance) | selection | 1,812 | 0.0951 | +0.0120 [+0.0051, +0.0198] | +0.0181 [+0.0095, +0.0274] |
| 17:20 P1 (dynamic + cross-target guidance) | confirmation | 645 | 0.0860 | -0.0039 [-0.0153, +0.0077] | +0.0052 [-0.0098, +0.0212] |
| 17:20 P2 (stack_x) | selection | 1,812 | 0.0798 | **-0.0034 [-0.0061, -0.0006]** | +0.0027 [-0.0032, +0.0085] |
| 17:20 P2 (stack_x) | confirmation | 645 | 0.0748 | **-0.0150 [-0.0232, -0.0078]** | -0.0059 [-0.0146, +0.0015] |

Bold: the interval lies below zero. P2's selection interval against B1 ends at -0.00002, on the boundary.

### By point (all claims with a consensus; P1 and P2 as above)

| Point | Split | n | B0 | B1 | P1 | P1 minus B0 | P1 minus B1 | P2 | P2 minus B0 | P2 minus B1 |
|---|---|---|---|---|---|---|---|---|---|---|
| t0 | sel. | 1,797 | 0.1670 | 0.1527 | 0.1522 | **-0.0148 [-0.0229, -0.0073]** | -0.0005 [-0.0053, +0.0041] | 0.1488 | **-0.0182 [-0.0263, -0.0106]** | **-0.0039 [-0.0068, -0.0011]** |
| t0 | conf. | 644 | 0.1487 | 0.1388 | 0.1334 | **-0.0153 [-0.0282, -0.0051]** | -0.0054 [-0.0160, +0.0037] | 0.1342 | **-0.0145 [-0.0256, -0.0051]** | -0.0046 [-0.0139, +0.0030] |
| 90 days | sel. | 1,468 | 0.0948 | 0.0875 | 0.0896 | -0.0052 [-0.0148, +0.0047] | +0.0022 [-0.0071, +0.0117] | 0.0802 | **-0.0147 [-0.0230, -0.0070]** | **-0.0073 [-0.0126, -0.0019]** |
| 90 days | conf. | 519 | 0.1143 | 0.1053 | 0.0852 | **-0.0291 [-0.0451, -0.0148]** | **-0.0201 [-0.0373, -0.0052]** | 0.0896 | **-0.0247 [-0.0391, -0.0131]** | **-0.0157 [-0.0268, -0.0063]** |
| 30 days | sel. | 1,812 | 0.0832 | 0.0770 | 0.0867 | +0.0035 [-0.0045, +0.0113] | +0.0097 [+0.0024, +0.0175] | 0.0742 | **-0.0090 [-0.0148, -0.0028]** | **-0.0028 [-0.0057, -0.0000]** |
| 30 days | conf. | 645 | 0.0899 | 0.0807 | 0.0808 | -0.0091 [-0.0198, +0.0023] | +0.0000 [-0.0137, +0.0132] | 0.0769 | **-0.0130 [-0.0216, -0.0045]** | -0.0038 [-0.0087, +0.0004] |
| 7 days | sel. | 1,813 | 0.0790 | 0.0715 | 0.0871 | +0.0081 [+0.0001, +0.0162] | +0.0156 [+0.0078, +0.0244] | 0.0710 | **-0.0081 [-0.0143, -0.0021]** | -0.0005 [-0.0040, +0.0033] |
| 7 days | conf. | 647 | 0.0903 | 0.0791 | 0.0784 | -0.0120 [-0.0254, +0.0010] | -0.0007 [-0.0167, +0.0127] | 0.0726 | **-0.0177 [-0.0297, -0.0060]** | **-0.0064 [-0.0122, -0.0014]** |

### By claim kind (scenarios)

| Kind | Point | Split | n | B0 | B1 | P1 | P1 minus B0 | P1 minus B1 | P2 | P2 minus B0 | P2 minus B1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Full-year | t0 | sel. | 984 | 0.2036 | 0.1803 | 0.1839 | **-0.0197 [-0.0317, -0.0075]** | +0.0036 [-0.0041, +0.0111] | 0.1772 | **-0.0264 [-0.0390, -0.0138]** | -0.0031 [-0.0077, +0.0012] |
| Full-year | t0 | conf. | 286 | 0.1985 | 0.1808 | 0.1734 | **-0.0252 [-0.0464, -0.0077]** | -0.0074 [-0.0211, +0.0068] | 0.1790 | **-0.0195 [-0.0369, -0.0043]** | -0.0018 [-0.0114, +0.0092] |
| Full-year | 90 days | sel. | 960 | 0.0891 | 0.0765 | 0.0853 | -0.0037 [-0.0170, +0.0101] | +0.0089 [-0.0038, +0.0220] | 0.0689 | **-0.0202 [-0.0322, -0.0092]** | -0.0076 [-0.0162, +0.0005] |
| Full-year | 90 days | conf. | 280 | 0.1111 | 0.0905 | 0.0680 | **-0.0431 [-0.0657, -0.0199]** | **-0.0226 [-0.0480, -0.0009]** | 0.0729 | **-0.0382 [-0.0594, -0.0199]** | **-0.0176 [-0.0337, -0.0044]** |
| Full-year | 30 days | sel. | 998 | 0.0655 | 0.0561 | 0.0706 | +0.0051 [-0.0071, +0.0183] | +0.0145 [+0.0031, +0.0255] | 0.0506 | **-0.0148 [-0.0254, -0.0044]** | **-0.0054 [-0.0103, -0.0014]** |
| Full-year | 30 days | conf. | 289 | 0.0874 | 0.0673 | 0.0615 | **-0.0259 [-0.0459, -0.0049]** | -0.0058 [-0.0296, +0.0196] | 0.0634 | **-0.0240 [-0.0412, -0.0060]** | -0.0039 [-0.0103, +0.0015] |
| Full-year | 7 days | sel. | 998 | 0.0631 | 0.0524 | 0.0703 | +0.0072 [-0.0043, +0.0192] | +0.0179 [+0.0062, +0.0294] | 0.0496 | **-0.0136 [-0.0229, -0.0047]** | -0.0028 [-0.0084, +0.0020] |
| Full-year | 7 days | conf. | 289 | 0.0903 | 0.0652 | 0.0585 | **-0.0318 [-0.0551, -0.0098]** | -0.0067 [-0.0368, +0.0181] | 0.0613 | **-0.0290 [-0.0476, -0.0079]** | **-0.0039 [-0.0081, -0.0004]** |
| Single-quarter | t0 | sel. | 813 | 0.1227 | 0.1193 | 0.1138 | -0.0089 [-0.0182, +0.0011] | **-0.0055 [-0.0105, -0.0011]** | 0.1143 | -0.0083 [-0.0170, +0.0018] | **-0.0049 [-0.0091, -0.0012]** |
| Single-quarter | t0 | conf. | 358 | 0.1089 | 0.1053 | 0.1015 | -0.0074 [-0.0191, +0.0032] | -0.0038 [-0.0140, +0.0037] | 0.0985 | -0.0104 [-0.0223, +0.0002] | -0.0068 [-0.0179, +0.0011] |
| Single-quarter | 90 days | sel. | 508 | 0.1057 | 0.1082 | 0.0977 | -0.0079 [-0.0184, +0.0013] | **-0.0105 [-0.0206, -0.0035]** | 0.1014 | -0.0042 [-0.0122, +0.0047] | **-0.0068 [-0.0117, -0.0025]** |
| Single-quarter | 90 days | conf. | 239 | 0.1182 | 0.1227 | 0.1055 | -0.0127 [-0.0299, +0.0016] | **-0.0172 [-0.0372, -0.0015]** | 0.1092 | -0.0090 [-0.0214, +0.0028] | **-0.0135 [-0.0264, -0.0030]** |
| Single-quarter | 30 days | sel. | 814 | 0.1048 | 0.1027 | 0.1065 | +0.0016 [-0.0069, +0.0112] | +0.0038 [-0.0048, +0.0131] | 0.1031 | -0.0018 [-0.0098, +0.0054] | +0.0003 [-0.0039, +0.0045] |
| Single-quarter | 30 days | conf. | 356 | 0.0919 | 0.0917 | 0.0964 | +0.0045 [-0.0055, +0.0165] | +0.0048 [-0.0058, +0.0165] | 0.0879 | -0.0041 [-0.0103, +0.0027] | -0.0038 [-0.0110, +0.0027] |
| Single-quarter | 7 days | sel. | 815 | 0.0985 | 0.0948 | 0.1076 | +0.0091 [+0.0000, +0.0193] | +0.0128 [+0.0023, +0.0233] | 0.0972 | -0.0014 [-0.0060, +0.0037] | +0.0023 [-0.0026, +0.0082] |
| Single-quarter | 7 days | conf. | 358 | 0.0904 | 0.0902 | 0.0944 | +0.0040 [-0.0057, +0.0138] | +0.0042 [-0.0052, +0.0137] | 0.0818 | **-0.0086 [-0.0189, -0.0002]** | **-0.0084 [-0.0185, -0.0001]** |

Finer cells (dispersion, analysts, size, revised guidance, consensus age) on the selection folds are in `scenarios/`.

### Reading
1. **P1 (without analyst data): not met.**
   - At 30 days it ties both benchmarks on confirmation (-0.0091 [-0.0198, +0.0023] against B0, +0.0000 against B1). On selection
     it ties B0 and loses to B1.
   - At t0 it beats B0 in both splits and ties B1. B0 is worse than the base rate there (0.1670 against 0.1595 on selection).
   - At 90 days it beats both benchmarks on confirmation but tied them on selection, so that result is not confirmed.
2. **P2 (with analyst data): met against the ADR-0041 headline.**
   - It beats B0 at 30 days in both splits, and so does the 17:20 candidate stack_x.
   - Against B1 the 30-day gain is 0.0028 on selection, with an interval ending at -0.00002 (the boundary), and 0.0038 on
     confirmation, not significant.
   - Against B1 it wins at 90 days in both splits.
3. **Where our model wins (scenarios):**
   - **Long horizons:** at 90 days P2 beats B1 in both splits, on single-quarter claims in both and on full-year claims on
     confirmation.
   - **Full-year guidance:** with the consensus, at 30 days P2 beats B1 on selection and ties on confirmation. Without it, P1 beats
     B0 at t0 in both splits.
   - **Single-quarter guidance near the release:** the analysts are as good. Neither candidate beats B1 at 30 days in either split;
     one secondary stack does, on confirmation only.
   - **Revised full-year guidance:** without analyst data, our wins there come from a stale monthly consensus. With a fresh
     consensus (10 days or less), only the models that use it still win (against B0; `scenarios/`).
4. **B0 is a weak benchmark.**
   - Its 30-day calibration error is 0.0058 on selection and 0.0119 on confirmation, against 0.0009 and 0.0024 for B1, at about
     the same resolution.
   - On confirmation, recalibrating B0 alone gains 0.0048 (`lgbm_metrics_confirmation.json`, `stack_cons`), so margins against B0
     there are partly B0's calibration.
   - A claim to beat the analysts should be read against B1.
5. **Market prices** carry information about meeting guidance (univariate AUC 0.65), but the consensus already holds most of it.
6. **Supersedes** the "At t0 nothing has skill" reading above, which held for the base models only.

### Limits
- **Confirmation is small:** 645 claims over two years. The company-clustered intervals ignore year-to-year variation: at 30 days
  P1 beats B0 in 2023 (0.0797 against 0.0937) and loses in 2024 (0.0836 against 0.0796).
- **Multiplicity:** 154 variants besides the three base models were scored on selection, and 27 models were read on confirmation. Only the four headline
  differences are claims; the other cells are descriptive.
- **TabPFN:**
  - v2 weights, random_state 0 only (seed noise about 0.001-0.002, T1-5).
  - It is installed with the dependency group `research` of `src/predict` (approved by longtimenos, 2026-11-17); CI and the
    images do not install it.
  - The weights' licence (Prior Labs License 1.1) requires attribution if they are ever shipped.
- **Licensed data:** B1, P2 and the price block use licensed data. Since 2026-11-18 ADR-0041 (accepted 2026-11-23) lets a model with licensed
  features be served, showing only its probability; which dynamic model is served is chosen in M4-11.4.
- **Final test:** the prospective set (D13). Its headline is measured against B1, with B0 also reported (ADR-0041, addendum of
  2026-11-18).

## Serving with a stale consensus (M4-11.6, 2026-11-25)

WRDS's I/B/E/S ends on 2026-08-20, so in the weekly run the consensus of a live claim is months old. This test asks how old a
consensus may be before B2 and the consensus-only model stop helping. Setup: the development folds 2019-2024 (2,603 claims, 136
companies, labels `labels_20261123_r2`, seed 20261104, prices from Compustat), with B2's consensus taken 0, 30, 60 or 90 days before
each snapshot (`points.py --consensus-lag-days`). I/B/E/S statistics are monthly, so lag L means a consensus L to L + 30 days old.
24 jobs on a GCP VM (`docs/evidence/m4/analyst_serving/staleness_jobs.txt`); table `staleness.json` (script `staleness.py`, its
rules written before any result).

Brier of B2 minus B2p (company-clustered 95% interval; below 0 means B2 is better):

| Point | n | B2 lag 0 - B2p | lag 30 | lag 60 | lag 90 | B2 without consensus - B2p |
|---|---|---|---|---|---|---|
| t0 | 2,603 | -0.0005 [-0.0024, +0.0014] | -0.0009 [-0.0029, +0.0013] | +0.0002 [-0.0020, +0.0025] | -0.0009 [-0.0033, +0.0016] | +0.0006 [-0.0011, +0.0022] |
| 90 | 2,029 | -0.0027 [-0.0077, +0.0020] | -0.0002 [-0.0043, +0.0033] | +0.0011 [-0.0018, +0.0039] | -0.0009 [-0.0032, +0.0015] | -0.0005 [-0.0022, +0.0012] |
| 30 | 2,516 | -0.0078 [-0.0135, -0.0017] | -0.0038 [-0.0089, +0.0014] | -0.0020 [-0.0055, +0.0017] | +0.0005 [-0.0023, +0.0034] | -0.0004 [-0.0029, +0.0020] |
| 7 | 2,518 | -0.0098 [-0.0147, -0.0041] | -0.0063 [-0.0116, -0.0005] | -0.0029 [-0.0078, +0.0026] | -0.0015 [-0.0051, +0.0023] | -0.0003 [-0.0024, +0.0022] |

Brier of the consensus-only model minus the base rate (claims with a consensus; n at lag 0):

| Point | lag 0 | lag 30 | lag 60 | lag 90 |
|---|---|---|---|---|
| t0 (n 2,542) | +0.0177 [+0.0106, +0.0258] | +0.0136 [+0.0061, +0.0219] | +0.0090 [+0.0021, +0.0166] | +0.0066 [-0.0011, +0.0144] |
| 90 (n 2,002) | -0.0523 [-0.0656, -0.0407] | -0.0380 [-0.0486, -0.0277] | -0.0413 [-0.0518, -0.0310] | -0.0364 [-0.0457, -0.0265] |
| 30 (n 2,474) | -0.0631 [-0.0751, -0.0523] | -0.0579 [-0.0686, -0.0486] | -0.0479 [-0.0584, -0.0387] | -0.0368 [-0.0460, -0.0292] |
| 7 (n 2,477) | -0.0661 [-0.0778, -0.0556] | -0.0606 [-0.0719, -0.0505] | -0.0545 [-0.0651, -0.0452] | -0.0432 [-0.0524, -0.0349] |

Decisions:
- **Combined number (rule fixed on 2026-11-24).** B2 with a 90-day-old consensus does not beat B2p, and neither does B2 without the
  consensus, so the combined number is "not available" while the consensus is stale. B2 beats B2p with an interval below 0 only with
  a consensus up to 30 days back (lag 0 at 30 and 7 days, lag 30 at 7 days), so the serving gate is 60 days.
- **Analyst number (changed after the results).** The rule in `staleness.py` asked the consensus-only model to beat the base rate at
  every point, t0 included. At t0 it is worse than the base rate at every lag, as was known before the rule (section "Reading"), so
  the rule as written never shows the number. longtimenos chose (2026-11-25) to show it where this table supports it: a consensus at
  most 120 days old (lag 90 plus 30) and an expected release at most 90 days away; never at t0 (`serve.py --max-days-to-release`).
- Not used: B2 without the consensus (`tpfnt_dyn_xg_px`) as a fallback, since it does not beat B2p at any point.
