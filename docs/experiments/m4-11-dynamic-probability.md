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

## M4-11.4: the model declared as B2 (2026-11-18)
B2 is the M4-11 row of the M4-01 protocol's group B (`docs/experiments/ms4-predictor-protocol.md`). Code: `src/predict/b2select.py`;
aggregates in `docs/evidence/m4/dynamic/b2select_20261118/`; work log `docs/worklog/longtimenos/1118.md`.

**Rule**, fixed in the work log before any all-claims result was read:
- every development claim at t0 and at 90, 30 and 7 days before the release, rolling folds 2019-2024 (the claims of the table
  above);
- the lowest mean of the four per-point Brier scores wins;
- B2 is the best candidate with any data (longtimenos, 11-18; ADR-0041 addendum of 2026-11-18);
- B2p is the best candidate without licensed data, the fallback in ADR-0041's rollback plan.

**Candidates**, ten, all reported:
- `lgbm_dyn`: the LightGBM model above;
- TabPFN v2 fitted per point (`points.py`, seed 0) on the dynamic features plus each subset of three blocks:
  - guidance `xg` (`xguide.py`, SEC filings only);
  - prices `px` (CRSP, licensed);
  - consensus `cons` (I/B/E/S, licensed);
- `stack_x`: the hill-climb's logit stack (`stacks.py`).

| Candidate | Blocks added to the dynamic features | Licensed data | Mean Brier, 4 points | Brier t0 | Brier 90 | Brier 30 | Brier 7 |
|---|---|---|---|---|---|---|---|
| `tpfnt_dyn_xg_px_cons` | xg, px, cons | yes | 0.0922 | 0.1390 | 0.0835 | 0.0741 | 0.0723 |
| `tpfnt_dyn_xg_cons` | xg, cons | yes | 0.0925 | 0.1398 | 0.0826 | 0.0759 | 0.0717 |
| `tpfnt_both` | cons | yes | 0.0939 | 0.1448 | 0.0830 | 0.0757 | 0.0721 |
| `tpfnt_dyn_px_cons` | px, cons | yes | 0.0945 | 0.1445 | 0.0843 | 0.0760 | 0.0733 |
| `tpfnt_dyn_xg_px` | xg, px | yes | 0.0975 | 0.1392 | 0.0860 | 0.0821 | 0.0829 |
| `stack_x` | logit stack of LightGBM (dynamic + xg) and the consensus model | yes | 0.0985 | 0.1509 | 0.0868 | 0.0785 | 0.0777 |
| `tpfnt_dyn_xg` | xg | no | 0.0990 | 0.1402 | 0.0862 | 0.0864 | 0.0832 |
| `tpfnt_dyn_px` | px | yes | 0.1011 | 0.1472 | 0.0883 | 0.0847 | 0.0843 |
| `tpfnt_dyn` | none | no | 0.1023 | 0.1466 | 0.0914 | 0.0855 | 0.0856 |
| `lgbm_dyn` | none (LightGBM, the model above) | no | 0.1098 | 0.1561 | 0.0972 | 0.0927 | 0.0930 |
| B0, the fold's base rate | | | 0.1656 | 0.1626 | 0.1745 | 0.1627 | 0.1626 |

n claims: 2,501 at t0, 2,014 at 90 days, 2,499 at 30 days, 2,501 at 7 days.

**B2 = `tpfnt_dyn_xg_px_cons`.** Against B0, with company-clustered 95% intervals (1,000 resamples):

| Point | Brier | B0 | difference to B0 | difference to the base rate by kind | ECE | ECE B0 | meets the 11-17 display rule |
|---|---|---|---|---|---|---|---|
| t0 | 0.1390 | 0.1626 | -0.0236 [-0.0307, -0.0163] | -0.0187 [-0.0246, -0.0129] | 0.045 | 0.022 | no |
| 90 | 0.0835 | 0.1745 | -0.0910 [-0.1077, -0.0759] | -0.0851 [-0.1000, -0.0711] | 0.035 | 0.041 | yes |
| 30 | 0.0741 | 0.1627 | -0.0886 [-0.1047, -0.0748] | -0.0837 [-0.0983, -0.0707] | 0.025 | 0.022 | yes |
| 7 | 0.0723 | 0.1626 | -0.0903 [-0.1062, -0.0763] | -0.0854 [-0.0996, -0.0728] | 0.023 | 0.022 | yes |

The runner-up, `tpfnt_dyn_xg_cons`, is within noise at every point (B2 minus it: t0 -0.0008 [-0.0021, +0.0005], 90 +0.0009
[-0.0008, +0.0025], 30 -0.0018 [-0.0041, +0.0006], 7 +0.0006 [-0.0007, +0.0021]).

**B2p = `tpfnt_dyn_xg`:**

| Point | Brier | B0 | difference to B0 | difference to the base rate by kind | ECE | ECE B0 | meets the 11-17 display rule |
|---|---|---|---|---|---|---|---|
| t0 | 0.1402 | 0.1626 | -0.0224 [-0.0294, -0.0155] | -0.0175 [-0.0231, -0.0120] | 0.056 | 0.022 | no |
| 90 | 0.0862 | 0.1745 | -0.0883 [-0.1046, -0.0730] | -0.0824 [-0.0963, -0.0686] | 0.029 | 0.041 | yes |
| 30 | 0.0864 | 0.1627 | -0.0763 [-0.0912, -0.0635] | -0.0715 [-0.0848, -0.0601] | 0.031 | 0.022 | yes |
| 7 | 0.0832 | 0.1626 | -0.0794 [-0.0948, -0.0666] | -0.0745 [-0.0880, -0.0628] | 0.024 | 0.022 | yes |

B2p minus `tpfnt_dyn` (the same without the guidance block): t0 -0.0064 [-0.0127, -0.0006], 90 -0.0052 [-0.0117, +0.0011], 30
+0.0009 [-0.0045, +0.0058], 7 -0.0023 [-0.0077, +0.0019].

**Seed check** (protocol section 3): B2 and B2p were rerun with TabPFN seeds 20261104, 20261105 and 20261106 on the same claims.
Every difference to B0 keeps its sign under all three seeds, and every interval stays below zero.

| Model | Mean Brier, seeds 20261104 / 05 / 06 (seed 0) | Largest spread of a point's Brier across the three seeds |
|---|---|---|
| B2 `tpfnt_dyn_xg_px_cons` | 0.0921 / 0.0920 / 0.0921 (0.0922) | 0.0007 (t0) |
| B2p `tpfnt_dyn_xg` | 0.0984 / 0.0984 / 0.0986 (0.0990) | 0.0013 (t0) |

**By claim kind** (descriptive, after the rule; difference to B0):

| Claims | Point | n | B0 | B2 | B2p | `lgbm_dyn` |
|---|---|---|---|---|---|---|
| Full-year | t0 | 1,297 | 0.2052 | -0.0375 [-0.0500, -0.0249] | -0.0358 [-0.0476, -0.0248] | -0.0059 [-0.0162, +0.0038] |
| Full-year | 30 | 1,297 | 0.2052 | -0.1534 [-0.1798, -0.1290] | -0.1373 [-0.1640, -0.1122] | -0.1250 [-0.1487, -0.1020] |
| Full-year, not yet revised | 30 | 538 | 0.1854 | -0.1102 [-0.1388, -0.0850] | -0.0763 [-0.1054, -0.0498] | -0.0605 [-0.0812, -0.0385] |
| Single-quarter | t0 | 1,204 | 0.1168 | -0.0086 [-0.0137, -0.0026] | -0.0079 [-0.0139, -0.0014] | -0.0071 [-0.0131, -0.0010] |
| Single-quarter | 30 | 1,202 | 0.1169 | -0.0186 [-0.0250, -0.0115] | -0.0106 [-0.0162, -0.0049] | -0.0106 [-0.0171, -0.0039] |
| Single-quarter | 7 | 1,204 | 0.1168 | -0.0231 [-0.0303, -0.0158] | -0.0120 [-0.0176, -0.0063] | -0.0103 [-0.0165, -0.0039] |

**Reading:**
- **TabPFN per point beats the LightGBM model at every point.** B2's mean Brier is 0.0922, against 0.1098 for `lgbm_dyn`.
- **What each block adds** (point estimates in the table):
  - the consensus helps most near the release, 30 and 7 days before;
  - guidance helps most at t0 and 90 days;
  - prices add little once guidance and the consensus are in.
- **At t0, every TabPFN candidate beats B0, with an interval below zero.** B2: -0.0236 [-0.0307, -0.0163]. The LightGBM model
  does not: -0.0065 [-0.0134, +0.0001]. Every ECE at t0 (0.033 to 0.056) is above B0's 0.022 + 0.01, so no candidate met the
  display rule written on 11-17. longtimenos replaced that rule on 11-18 (protocol D-4, the team confirms): the model is shown at every
  horizon, t0 included, next to the base rate.
- **Full-year claims gain the most;** the gain is smaller but clear for single-quarter claims and for full-year guidance not yet
  revised.

**Against the analysts' consensus (descriptive, ADR-0041 benchmarks).** These rows use claims with a consensus at the point. B0
is ADR-0041's consensus-only LightGBM; B1 is TabPFN on time and consensus features. This is not a test: B2 and B2p were chosen
after the hill-climb had read 2023-2024. The test is the prospective set (ADR-0041, addendum of 2026-11-18).
Aggregates: `docs/evidence/m4/dynamic/b2select_20261118/vs_consensus.json`.

| Point | Folds | n claims | B2 - B0 | B2 - B1 | B2p - B0 | B2p - B1 |
|---|---|---|---|---|---|---|
| t0 | 2019-2024 | 2,441 | -0.0231 [-0.0320, -0.0149] | -0.0100 [-0.0149, -0.0055] | -0.0222 [-0.0312, -0.0130] | -0.0091 [-0.0140, -0.0041] |
| t0 | 2023-2024 | 644 | -0.0169 [-0.0286, -0.0065] | -0.0070 [-0.0157, +0.0018] | -0.0167 [-0.0293, -0.0057] | -0.0068 [-0.0172, +0.0031] |
| 90 | 2019-2024 | 1,987 | -0.0165 [-0.0243, -0.0088] | -0.0088 [-0.0156, -0.0024] | -0.0134 [-0.0222, -0.0045] | -0.0056 [-0.0139, +0.0033] |
| 90 | 2023-2024 | 519 | -0.0186 [-0.0291, -0.0091] | -0.0096 [-0.0199, -0.0004] | -0.0230 [-0.0392, -0.0079] | -0.0140 [-0.0328, +0.0025] |
| 30 | 2019-2024 | 2,457 | -0.0111 [-0.0165, -0.0057] | -0.0042 [-0.0092, +0.0004] | +0.0021 [-0.0056, +0.0099] | +0.0091 [+0.0011, +0.0176] |
| 30 | 2023-2024 | 645 | -0.0107 [-0.0208, +0.0006] | -0.0016 [-0.0078, +0.0051] | -0.0039 [-0.0168, +0.0092] | +0.0053 [-0.0087, +0.0208] |
| 7 | 2019-2024 | 2,460 | -0.0102 [-0.0159, -0.0039] | -0.0016 [-0.0063, +0.0030] | +0.0018 [-0.0062, +0.0095] | +0.0103 [+0.0021, +0.0181] |
| 7 | 2023-2024 | 647 | -0.0138 [-0.0245, -0.0035] | -0.0025 [-0.0091, +0.0036] | -0.0080 [-0.0222, +0.0054] | +0.0033 [-0.0134, +0.0188] |

- **B2, with analyst data,** is better than B0 at every point on 2019-2024. It is better than B1 at t0 and 90 days, and tied
  with B1 at 30 and 7 days.
- **B2p, without analyst or price data,** is better than both consensus-only models at t0 on 2019-2024, and better than B0 at
  90 days. Near the release the consensus is as good or better: against B1 at 30 days, +0.0091 [+0.0011, +0.0176].
- **On 2023-2024 alone,** 10 of the 16 intervals include zero. The ones that stay below zero:
  - B2 against B0 at t0, 90 and 7 days, and against B1 at 90 days;
  - B2p against B0 at t0 and 90 days.

**Limits:**
- **Choices on the same data:** several candidates come from the hill-climb of 2026-11-17, which made its choices on 2019-2022 and
  read 2023-2024 once. This choice pools all six development years, so its numbers are optimistic for B2. The held-out set was
  not read: the access log has 0 lines in every run.
- **Serving B2:** it needs current consensus and prices for open claims. CRSP here ends 2026-06-30 (`raw/crsp/` reaches 2026-09-30 since
  2026-11-18), and the I/B/E/S development pull ends 2024-12-19.
  - The statistics from 2025 on end 2026-08-20, the latest on WRDS. They were pulled on 2026-11-06, and again on 2026-11-20 with
    the same result.
  - So for an open claim in November 2026, B2's consensus is about three months old and its price features are missing.
  - Until newer data arrives and the team confirms the reading of the WRDS terms (ADR-0041), B2p is the candidate whose inputs are
    current for open claims.
  - Live predictions for either are not built yet.
- **Horizons:** B2 gives p at the four horizons only. Between them the app shows the latest horizon's p.
- **TabPFN weights:** the licence (Prior Labs License 1.1) requires attribution if they are shipped.

## Before the freeze: serving between the points, t0 calibration (2026-11-18)
Rules fixed in `docs/worklog/longtimenos/1118.md` before any result. Development only; B2 and B2p (seed 0), rolling folds 2019-2024,
point models as `points.fit_predict` (`src/predict/between.py`). Evidence: `docs/evidence/m4/dynamic/between_20261118/`. These runs
used TabPFN's default inference, which depends slightly on the other rows of a predict call (see the next section).

**A. Which point model serves a snapshot between the evaluation points.** R1 "last point reached" (180 days -> the t0 model,
60 -> 90, 14 -> 30, 1 -> 7) against R2 "next point" (180 -> 90, 60 -> 30, 14 -> 7, 1 -> 7). Rule: the lower mean Brier over 180,
60 and 14 days for B2. B2: R1 0.1140, R2 0.1051, so **R2**. B2 by snapshot (B0 = the fold's base rate):

| Days before the release | Claims | Brier B0 | R1 | R2 | R1 minus R2 | ECE R1 | ECE R2 | ECE B0 |
|---|---|---|---|---|---|---|---|---|
| 180 | 928 | 0.2483 | 0.1876 | 0.1534 | +0.0342 [+0.0162, +0.0518] | 0.140 | 0.111 | 0.155 |
| 60 | 2,475 | 0.1624 | 0.0795 | 0.0884 | -0.0088 [-0.0166, -0.0008] | 0.026 | 0.063 | 0.022 |
| 14 | 2,501 | 0.1626 | 0.0750 | 0.0736 | +0.0014 [-0.0015, +0.0046] | 0.031 | 0.018 | 0.022 |
| 1 | 2,501 | 0.1626 | 0.0728 | 0.0728 | same model | 0.028 | 0.028 | 0.022 |

B2p: R1 0.1254, R2 0.1080 (R1 minus R2: 180 days +0.0609, 60 days -0.0128, 14 days +0.0040). At 60 days R1 is better for both
models. Every between snapshot is far below B0.

The serving rule needs the release date, which a live claim does not have yet: the expected release (period end plus the company's
median lag over its last four releases of the same kind known at t0) misses the actual one by a median of 3 days, by 7 days or
fewer for 80% of the 3,322 development claims with such a history.

**B. Calibration at t0.** Per kind, fitted on the fold's calibration-year claims. Rule: the lowest t0 ECE among the candidates whose
t0 Brier is not above none's. Both calibrators make t0 worse, so **none** (2,501 claims; B0: Brier 0.1626, ECE 0.022):

| Model | Calibrator | Brier | minus B0 | ECE | minus none |
|---|---|---|---|---|---|
| B2 | none | 0.1391 | -0.0235 [-0.0306, -0.0162] | 0.045 | |
| B2 | Platt | 0.1482 | -0.0144 [-0.0206, -0.0083] | 0.043 | +0.0091 [+0.0041, +0.0148] |
| B2 | isotonic | 0.1486 | -0.0140 [-0.0217, -0.0059] | 0.047 | +0.0095 [+0.0037, +0.0156] |
| B2p | none | 0.1402 | -0.0224 [-0.0294, -0.0155] | 0.056 | |
| B2p | Platt | 0.1486 | -0.0140 [-0.0198, -0.0082] | 0.039 | +0.0084 [+0.0033, +0.0138] |
| B2p | isotonic | 0.1519 | -0.0107 [-0.0179, -0.0029] | 0.065 | +0.0117 [+0.0056, +0.0184] |

A calibrator fitted on the year before the test year does not carry over, as the hill-climb found for Platt.

**TabPFN's default inference depends on the other rows of a predict call.** `freeze.py` did not reproduce the M4-11.4 predictions on
fold 2024 (B2: largest difference 0.026; B2p: 0.011), although `points.run` reproduces them exactly and both fit identical training
matrices. TabPFN fits its constant-feature mask and feature-group scaling over the training rows and every row of the predict call
(`tabpfn/architectures/tabpfn_v2.py`); `points.run` predicts the calibration-year and test rows together, `freeze.py` the test rows
only. Only features cross, no label, and the calibration claims precede the test claims. Since 2026-11-18 `TabPFNKind(stable=True)`
settles the columns without variation in the context from the context alone (dropped, or the missing indicator when the column is
one value or missing), so a probability no longer depends on the rows predicted with it. The M4-11.4 numbers above were computed
before; `--keep-constant-columns` reproduces them.

**Reruns with `stable=True`** (GCP VM, `docs/evidence/m4/dynamic/stable_20261118/`):
- Batch check, fold 2024, both models at t0 and 30 days, both kinds: test rows alone vs with the calibration rows differ by at most
  6e-8.
- B2 and B2p on the folds (seed 0): mean Brier of the four points 0.0922 and 0.0990, as in M4-11.4; per point Brier within 0.0003
  and ECE within 0.004 (B2 at t0: 0.1393, minus B0 -0.0233 [-0.0304, -0.0163], ECE 0.046).
- Checks A and B again: the same choices. A: B2 R1 0.1147, R2 0.1051 (R1 minus R2 at 60 days -0.0086 [-0.0163, -0.0007]). B: Platt
  minus none +0.0093 [+0.0042, +0.0149] for B2.
- `freeze.py check` on fold 2024 against the rerun: all 654 rows, largest difference 6e-8 (B2) and 1e-6 (B2p).
- With the protocol's seed 20261104 (M4-11.4's inputs, so not the M4-01 run): mean Brier B2 0.0921, B2p 0.0985, as before `stable`
  (0.0921, 0.0984). Every difference to B0 has the same sign as at seed 0, with its interval below zero; a point's Brier moves at
  most 0.0006 (B2) and 0.0025 (B2p at 30 days) between the two seeds. B2 at t0: 0.1392, minus B0 -0.0235 [-0.0307, -0.0161], ECE
  0.044. `freeze.py check` against these runs: 654 rows, largest difference 5e-7 (B2) and 7e-7 (B2p).
- `stable` moves single probabilities, not the scores: against the runs before it, median change 0.0007, 95th percentile 0.02,
  largest 0.15 (B2, seed 0).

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
  - prices, FRED and analysts' consensus, in the LightGBM model above. B2 (section M4-11.4) uses prices and the consensus.
