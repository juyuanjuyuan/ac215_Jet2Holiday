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
  - Until newer data arrives, B2p is the candidate whose inputs are current for open claims (on 2026-11-23 the team confirmed that
    licensed data may be used, ADR-0041 item 2).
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

## M4-01 group B on `labels_20261120_r6` (2026-11-21)
**First run, kept as recorded.** It left withdrawn claims out, a deviation from protocol section 2. The compliant rerun is the next
section.

This is group B of the M4-01 protocol (`docs/experiments/ms4-predictor-protocol.md`, sections 3-8). The team confirmed D-1 to D-4 (relayed by
longtimenos on 2026-11-20). longtimenos ran it with the M4-01 owner's agreement. Development only. The rules were fixed in
`docs/worklog/longtimenos/1120.md` before any result; the runs are logged there and in `1121.md`. Evidence:
`docs/evidence/ms4/predictor/m401b_20261120/`.

**Data and runs:**
- **Labels:** `labels_20261120_r6` (label_store_v5, rule `resolve_v4`, processed run `proc_20261120_r1`): 3,858 development revenue
  claims. The rolling test claims of 2019-2024: 2,441 claims of 130 companies at t0, 1,957 at 90 days, 2,439 at 30 days, 2,441 at 7
  days. M4-11.4 on `labels_20261106_r1` had 2,501.
- **Models:**
  - B2 `tpfnt_dyn_xg_px_cons` and B2p `tpfnt_dyn_xg` as specified: TabPFN v2 per point, split contexts, `stable`, no calibration,
    seed 20261104. The seed check reruns both with seeds 20261105 and 20261106.
  - B0: the fold's base rate.
  - B1: p(fulfilled) at t0 of group A's selected candidate, A1 (`base+macro`).
- **Fix before the runs:** label_store_v5 also scores 31,876 development rows without a quantity (M4-13's non-numeric claims), and
  `data.build_claims` could not read them. They are now counted and left out.
- **Deviation from protocol section 2, open for the team:** withdrawn claims are left out instead of scored as not fulfilled.
  - 195 of the 6,758 revenue `level`/`yoy_pct` development rows (by t0 year: 2016 15, 2017 15, 2018 3, 2019 24, 2020 110, 2023 16,
    2024 12): 101 claims, 88 of them in 2019-2024.
  - Every number below excludes them, and B1 is scored on the same claims.
  - A compliant rerun, with withdrawn claims as not fulfilled, is open for the team.

**B2 and B2p against B0**, with company-clustered 95% intervals (1,000 resamples, seed 20261104):

| Point | n | B0 Brier | B0 ECE | B2 Brier | B2 - B0 | B2 ECE | B2p Brier | B2p - B0 | B2p ECE |
|---|---|---|---|---|---|---|---|---|---|
| t0 | 2,441 | 0.1535 | 0.014 | 0.1332 | -0.0203 [-0.0266, -0.0142] | 0.036 | 0.1334 | -0.0201 [-0.0265, -0.0143] | 0.043 |
| 90 | 1,957 | 0.1645 | 0.031 | 0.0834 | -0.0811 [-0.0952, -0.0678] | 0.035 | 0.0848 | -0.0798 [-0.0938, -0.0657] | 0.028 |
| 30 | 2,439 | 0.1536 | 0.014 | 0.0752 | -0.0784 [-0.0925, -0.0657] | 0.021 | 0.0835 | -0.0701 [-0.0832, -0.0580] | 0.027 |
| 7 | 2,441 | 0.1535 | 0.014 | 0.0729 | -0.0805 [-0.0947, -0.0679] | 0.023 | 0.0834 | -0.0701 [-0.0830, -0.0577] | 0.027 |

Mean Brier over the four points: B2 0.0912, B2p 0.0963, B0 0.1563. Under D-4 the model is shown at every horizon next to B0. B2's
Brier is below B0's at all four points, with every interval below zero. Its ECE is above B0's at every point, most at t0 (0.036
against 0.014).

**Murphy decomposition** (10 equal-width bins; Brier = REL - RES + UNC plus the within-bin term). The reliability tables are in
`groupb_metrics.json`.

| Point | UNC | B0 REL / RES | B2 REL / RES | B2p REL / RES |
|---|---|---|---|---|
| t0 | 0.1527 | 0.0002 / 0 | 0.0021 / 0.0203 | 0.0030 / 0.0208 |
| 90 | 0.1629 | 0.0010 / 0 | 0.0024 / 0.0806 | 0.0016 / 0.0784 |
| 30 | 0.1528 | 0.0002 / 0 | 0.0006 / 0.0767 | 0.0012 / 0.0690 |
| 7 | 0.1527 | 0.0002 / 0 | 0.0009 / 0.0794 | 0.0012 / 0.0697 |

B0's resolution is 0: every fold's base rate falls in the same bin.

**B1 at t0** (A1 `base+macro`, rolling folds, seed 20261104; `ingest_outputs/predict_m401/m401_A1_s20261104_r2/rolling.parquet`,
commit `3cb92b9`):
- **Coverage:** B1 has 2,529 claims. With its 88 withdrawn claims left out, it covers all 2,441 of B2's t0 claims, and no claim is on
  one side only.
- **B1:** Brier 0.1505, minus B0 -0.0030 [-0.0119, +0.0061], ECE 0.043.
- **Against B1:** B2 -0.0173 [-0.0267, -0.0079], B2p -0.0171 [-0.0266, -0.0079].

**Seed check** (protocol section 3): stable for both models. Every difference to B0 keeps its sign under seeds 20261104, 20261105 and
20261106, with every interval below zero.

| Model | Mean Brier, seeds 20261104 / 05 / 06 | Largest spread of a point's Brier across the seeds |
|---|---|---|
| B2 | 0.0912 / 0.0912 / 0.0911 | 0.0008 (30 days) |
| B2p | 0.0963 / 0.0966 / 0.0966 | 0.0011 (7 days) |

**Pooled vs split** (longtimenos' request of 2026-11-18):
- **Alternative tested:** one context of all training claims for both kinds, with the union of the two feature lists and the kind
  indicator `target_is_fy` (`points --context pooled`). Seed 20261104, same folds.
- **Rule, fixed before any result:** keep the split unless the pooled model's Brier averaged over the four points is lower, with a
  paired company-clustered 95% interval entirely below 0.

| Pooled minus split | t0 | 90 | 30 | 7 | Mean of the four | Verdict |
|---|---|---|---|---|---|---|
| B2 | +0.0015 [-0.0023, +0.0051] | +0.0008 [-0.0018, +0.0034] | +0.0011 [-0.0009, +0.0033] | -0.0005 [-0.0030, +0.0019] | +0.0008 [-0.0009, +0.0026] | split stays |
| B2p | +0.0023 [-0.0015, +0.0060] | +0.0007 [-0.0029, +0.0040] | +0.0004 [-0.0019, +0.0033] | -0.0007 [-0.0041, +0.0026] | +0.0007 [-0.0017, +0.0032] | split stays |

The pooled mean Brier is 0.0919 for B2 and 0.0970 for B2p. Every interval includes zero. The split stays, and B2's specification is
unchanged.

**Breakdowns** (difference to B0, n at t0; all four points, with ECE, in `groupb_metrics.json`):

| Claims | n | B0 Brier, t0 | B2 - B0, t0 | B2 - B0, 30 days | B2p - B0, t0 | B2p - B0, 30 days |
|---|---|---|---|---|---|---|
| `level` | 1,501 | 0.1307 | -0.0163 [-0.0225, -0.0111] | -0.0653 [-0.0791, -0.0543] | -0.0165 [-0.0227, -0.0112] | -0.0591 [-0.0731, -0.0480] |
| `yoy_pct` | 940 | 0.1899 | -0.0266 [-0.0386, -0.0150] | -0.0994 [-0.1242, -0.0785] | -0.0257 [-0.0372, -0.0147] | -0.0878 [-0.1086, -0.0700] |
| full-year | 1,237 | 0.1909 | -0.0321 [-0.0436, -0.0208] | -0.1367 [-0.1624, -0.1127] | -0.0323 [-0.0433, -0.0216] | -0.1282 [-0.1538, -0.1046] |
| single-quarter | 1,204 | 0.1150 | -0.0082 [-0.0129, -0.0027] | -0.0183 [-0.0250, -0.0113] | -0.0075 [-0.0127, -0.0020] | -0.0104 [-0.0159, -0.0048] |
| original 50 | 705 | 0.1018 | -0.0144 [-0.0201, -0.0073] | -0.0555 [-0.0744, -0.0380] | -0.0128 [-0.0191, -0.0035] | -0.0529 [-0.0716, -0.0353] |
| added 300 | 1,736 | 0.1745 | -0.0226 [-0.0314, -0.0151] | -0.0877 [-0.1059, -0.0703] | -0.0230 [-0.0311, -0.0156] | -0.0771 [-0.0951, -0.0609] |
| 2019 | 477 | 0.1700 | -0.0235 [-0.0420, -0.0087] | -0.0909 [-0.1246, -0.0626] | -0.0225 [-0.0394, -0.0081] | -0.0741 [-0.1076, -0.0458] |
| 2020 | 308 | 0.1403 | -0.0034 [-0.0152, +0.0086] | -0.0476 [-0.0748, -0.0238] | -0.0041 [-0.0163, +0.0086] | -0.0330 [-0.0528, -0.0153] |
| 2021 | 495 | 0.0994 | -0.0097 [-0.0173, -0.0024] | -0.0513 [-0.0673, -0.0361] | -0.0115 [-0.0190, -0.0040] | -0.0462 [-0.0604, -0.0337] |
| 2022 | 510 | 0.1953 | -0.0333 [-0.0481, -0.0182] | -0.1149 [-0.1462, -0.0866] | -0.0323 [-0.0477, -0.0171] | -0.1062 [-0.1379, -0.0775] |
| 2023 | 478 | 0.1727 | -0.0252 [-0.0392, -0.0120] | -0.0919 [-0.1243, -0.0574] | -0.0240 [-0.0374, -0.0115] | -0.0908 [-0.1199, -0.0626] |
| 2024 | 173 | 0.1097 | -0.0195 [-0.0289, -0.0092] | -0.0313 [-0.0503, -0.0138] | -0.0193 [-0.0300, -0.0084] | -0.0307 [-0.0548, -0.0120] |

Every interval in the evidence lies below zero, except two cells for both models: test year 2020 at t0 (above), and test year 2024
at 90 days (119 claims: B2 -0.0193 [-0.0395, +0.0022]).

**Frozen bundles** (`python -m src.predict.freeze fit --model B2` and `--model B2p`):
- **Contexts:** all development claims of r6, one context per issue year. Year 2025 uses the development claims resolved before
  2024-01-01; 2026 and later use all of them. Seed 20261104, `stable`.
- **Storage:** local only, in `ingest_outputs/predict_local/m401b_freeze_B2/` and `m401b_freeze_B2p/`. B2's context holds features
  built from licensed data.
- **sha256:**
  - B2: `context.parquet` `b3bccdcec31e0e4bd3226af35dbe6e0afce36f8e2cf5775763dc815e4dd2b68d`, `bundle.json`
    `8c6684eaa400a101b4cdbede042f846a2125ac4bf103b7c0e6c5d898deba4a69`;
  - B2p: `context.parquet` `e3177df0080f95f998b3ed66afabc375857bc99420fba1c2d23679d556f7b745`, `bundle.json`
    `674aedf39858051bdb3808b7888a8510a3b89198033b84cf30a886220bf5d97d`.
- **`freeze check`** on fold 2024 against the split run with seed 20261104: 638 rows, 0 unmatched. Largest difference 8.1e-6 for B2 and
  1.2e-7 for B2p.

**Compute:** one GCP VM, n2-standard-32, for 4 h 04 min (2026-11-20 21:30 to 11-21 01:34), about USD 6.4. Deleted with its disk.

**Reading:**
- **The base rate:** on r6, B2 and B2p beat B0 at every point, as on `labels_20261106_r1` in M4-11.4. B2's mean Brier, 0.0912, is
  close to M4-11.4's 0.0921 (seed 20261104), on different claims (2,441 against 2,501).
- **Licensed features:** B2p's Brier, without them, is within 0.0015 of B2's at t0 and 90 days (0.1334 against 0.1332; 0.0848
  against 0.0834). B2's is lower at 30 and 7 days (0.0752 against 0.0835; 0.0729 against 0.0834).
- **B1 at t0:** group A's A1 shows no demonstrated gain over B0 (its interval includes zero). B2 and B2p beat both B0 and B1, with
  intervals below zero.
- **Where B2 helps least:** single-quarter claims, and test year 2020 at t0.

**Limits:**
- The withdrawn deviation above.
- B2 and B2p were chosen on these development years (M4-11.4, on `labels_20261106_r1`), so their numbers are optimistic.
- The held-out set was not read: the access log has 0 lines in every run.
- Not investment advice; a miss is not an accusation of bad faith.

## M4-01 group B rerun: withdrawn claims as not fulfilled (2026-11-21)
This rerun follows protocol section 2 and ends the first run's deviation. longtimenos decided on 2026-11-21 to rerun at once. The rules
were fixed before any rerun result, in `docs/worklog/longtimenos/1121.md` (entry "M4-01 withdrawn claims") and in the protocol's change
log. Development only. Evidence: `docs/evidence/ms4/predictor/m401w_20261121/`.

**What changed.** Only the handling of withdrawn claims. Labels, models, seeds and folds are as in the first run.
- **Label:** a withdrawn claim counts as not fulfilled in B0, B1, B2 and B2p. Its withdrawal date is its outcome date (folds, base rate).
- **Snapshots:** they are placed against the period's release (the earnings 8-K, else the day the reported value became public), not
  against the withdrawal. At each point a withdrawn claim is scored only while it is still open, that is, when its snapshot is before
  the withdrawal.
- **Left out:** 8 withdrawn claims have no release date (4 of them test claims).
- **B1:** group A's A0, which section 6 kept in the group A rerun (`docs/experiments/ms4-predictor.md`, section 10). Its withdrawn claims
  are included.

**Claims:** 3,951 development revenue claims (93 withdrawn) and 116,616 snapshots. Test claims at t0 / 90 / 30 / 7 days: 2,525 / 1,957 /
2,441 / 2,443. Of these, 84 / 0 / 2 / 2 are withdrawn. The 84 at t0 by year: 2019 12, 2020 62, 2023 6, 2024 4.

**B2 and B2p against B0** (company-clustered 95% intervals, 1,000 resamples, seed 20261104):

| Point | n | B0 Brier | B0 ECE | B2 Brier | B2 - B0 | B2 ECE | B2p Brier | B2p - B0 | B2p ECE | B2 - B0, first run |
|---|---|---|---|---|---|---|---|---|---|---|
| t0 | 2,525 | 0.1713 | 0.046 | 0.1442 | -0.0271 [-0.0358, -0.0202] | 0.044 | 0.1443 | -0.0271 [-0.0356, -0.0200] | 0.054 | -0.0203 |
| 90 | 1,957 | 0.1640 | 0.024 | 0.0834 | -0.0806 [-0.0937, -0.0685] | 0.036 | 0.0846 | -0.0794 [-0.0929, -0.0665] | 0.027 | -0.0811 |
| 30 | 2,441 | 0.1543 | 0.020 | 0.0753 | -0.0790 [-0.0927, -0.0673] | 0.020 | 0.0836 | -0.0707 [-0.0830, -0.0591] | 0.028 | -0.0784 |
| 7 | 2,443 | 0.1542 | 0.020 | 0.0731 | -0.0811 [-0.0947, -0.0690] | 0.023 | 0.0837 | -0.0705 [-0.0827, -0.0588] | 0.027 | -0.0805 |

Mean Brier over the four points: B2 0.0940, B2p 0.0991, B0 0.1610. The Murphy decomposition and the reliability tables are in
`groupb_metrics.json`.

**Where the t0 change comes from** (post hoc and descriptive, written after the results; `withdrawn_t0.json`):
- On the 84 withdrawn t0 claims, B2 - B0 is -0.152 per claim. On the other 2,441 it is -0.0228.
- Test year 2020: 62 of 370 claims are withdrawn, 59 of them full-year. B2's mean p is 0.73 for the withdrawn claims and 0.875 for the
  others; B0 is 0.83. B2 - B0 for 2020 at t0 moves from -0.0034 [-0.0152, +0.0086] in the first run to -0.0261 [-0.0419, -0.0107].

**B1 at t0** (A0, `ingest_outputs/predict_m401/m401_A0_s20261104_r3/rolling.parquet`, sha256 `7308794fbe20...`):
- **Coverage:** B1 covers all 2,525 of B2's t0 claims. Its other 4 claims are withdrawn claims without a release date, which group B
  leaves out.
- **B1:** Brier 0.1666, minus B0 -0.0048 [-0.0119, +0.0011], ECE 0.041.
- **Against B1:** B2 -0.0223 [-0.0310, -0.0148], B2p -0.0223 [-0.0311, -0.0145].

**Seed check:** stable for both models. Under seeds 20261104, 20261105 and 20261106 every difference to B0 keeps its sign, with its
interval below zero. Mean Brier by seed: B2 0.0940 / 0.0940 / 0.0940, B2p 0.0991 / 0.0994 / 0.0993. The largest spread of a point's
Brier across seeds is 0.0010 for B2 (30 days) and 0.0013 for B2p (7 days).

**Pooled vs split** (same rule as the first run): **the split stays.**
- Pooled minus split, mean of the four points: B2 +0.0015 [-0.0004, +0.0036], B2p +0.0011 [-0.0016, +0.0041].
- At t0 the pooled model is worse for both: B2 +0.0042 [+0.0004, +0.0081], B2p +0.0045 [+0.0004, +0.0082].

**Breakdowns** (`groupb_metrics.json`: quantity, claim kind, company group and test year at all four points): every interval is below
zero except four cells, all in test year 2024:
- t0 (177 claims): B2 -0.0152 [-0.0307, +0.0047], B2p -0.0163 [-0.0315, +0.0017];
- 90 days (119 claims): B2 -0.0213 [-0.0410, +0.0020], B2p -0.0268 [-0.0561, +0.0031].

**B0 sensitivity** (declared before the results, not deciding; `b0_sensitivity.py`, `b0_sensitivity.json`). At 90, 30 and 7 days,
B0 is recomputed without the withdrawn claims that are no longer open at that point:
- the fold base rates rise by up to 0.032 (fold 2021 at 90 days: 0.7815 to 0.8131);
- B0's Brier changes by at most 0.0005, and B2 - B0 and B2p - B0 by at most 0.0005;
- no conclusion changes.

**Frozen bundles, refitted under this rule** (`freeze fit`, seed 20261104, `stable`, context years 2025 and 2026). They replace the first
run's bundles for M4-01.6, frozen on 2026-11-21 (`docs/evidence/ms4/freeze/`):
- B2p is published create-only at `gs://claimledger/models/m401_B2p_frozen_20261121_r1/`.
- B2 stays local only, in `ingest_outputs/predict_local/m401w_freeze_B2/`, because its context holds features built from licensed data.
- **sha256:**
  - B2: `context.parquet` `17c52b9d5469a51ec172d3de8a6f5cedd024927c7444efe74ff41349b8e3c9ab`, `bundle.json`
    `9ff42f1012193136e5a3ef355d811e69222987455b666d2cd66b31b2e962fd42`;
  - B2p: `context.parquet` `96d36ebce24534ab12e618b05e599e91abe5c39f7bb721da9fd595b65880186b`, `bundle.json`
    `b9b0656c08311d1ff6813e1e5cbef88ce203d298ddb4397a5dd04a57f805f2df`.
- **`freeze check`** on fold 2024 against the split run with seed 20261104: 642 rows, 0 unmatched. Largest difference 1.2e-7 for B2 and
  6.0e-8 for B2p.

**Compute:** one GCP VM, n2-standard-32, for 4 h 01 min (2026-11-21 10:36 to 14:37 EST), about USD 6.3. Deleted with its disk.

**Reading:**
- **Base rate:** counting withdrawn claims as misses lowers the t0 fulfilled rate from 0.812 to 0.785, and B0's Brier at t0 rises from
  0.1535 to 0.1713.
- **B2 and B2p** still beat B0 at all four points. The t0 gain grows from -0.0203 to -0.0271, mostly on the withdrawn claims, which B2
  gives lower probabilities. At 90, 30 and 7 days the results barely move (0 to 2 withdrawn claims per point).
- **Calibration at t0:** B2's ECE is now 0.044, against 0.046 for B0 (first run: 0.036 against 0.014).
- **B1 (A0):** no demonstrated gain over B0. B2 and B2p beat both B0 and B1.

**Limits:**
- B2 and B2p were chosen on these development years (M4-11.4), so their numbers are optimistic.
- Withdrawals come from ADR-0022's classifier. Its accuracy is not measured (no human check).
- The held-out set was not read: the access log has 0 lines in every run.
- Not investment advice; a miss is not an accusation of bad faith.

## M4-01 group B re-freeze on `labels_20261123_r2` (2026-11-23)
longtimenos decided on 2026-11-23 to re-freeze on the final label run (all 350 companies). The protocol's D-1 became
`labels_20261123_r2` before any run on it. Everything else is as in the rerun above: withdrawn claims as not fulfilled, models, seeds,
folds and rules. Development only. Evidence: `docs/evidence/ms4/predictor/m401r2_20261123/`. Work log:
`docs/worklog/longtimenos/1123.md`, entry "M4-01 re-freeze on `labels_20261123_r2`".

**Claims:** 4,056 development revenue claims (96 withdrawn) and 120,898 snapshots; 8 withdrawn claims without a release date are left
out. Test claims at t0 / 90 / 30 / 7 days: 2,603 / 2,029 / 2,516 / 2,518. Of these, 87 / 0 / 2 / 2 are withdrawn. The 87 at t0 by year:
2019 14, 2020 63, 2023 6, 2024 4.

**B2 and B2p against B0** (company-clustered 95% intervals, 1,000 resamples, seed 20261104):

| Point | n | B0 Brier | B0 ECE | B2 Brier | B2 - B0 | B2 ECE | B2p Brier | B2p - B0 | B2p ECE | B2 - B0, 2026-11-21 rerun |
|---|---|---|---|---|---|---|---|---|---|---|
| t0 | 2,603 | 0.1697 | 0.047 | 0.1425 | -0.0272 [-0.0345, -0.0199] | 0.040 | 0.1432 | -0.0264 [-0.0344, -0.0193] | 0.052 | -0.0271 |
| 90 | 2,029 | 0.1617 | 0.025 | 0.0801 | -0.0816 [-0.0962, -0.0680] | 0.027 | 0.0822 | -0.0795 [-0.0942, -0.0654] | 0.026 | -0.0806 |
| 30 | 2,516 | 0.1526 | 0.021 | 0.0727 | -0.0798 [-0.0944, -0.0681] | 0.022 | 0.0811 | -0.0714 [-0.0843, -0.0603] | 0.029 | -0.0790 |
| 7 | 2,518 | 0.1525 | 0.021 | 0.0707 | -0.0818 [-0.0962, -0.0695] | 0.021 | 0.0804 | -0.0721 [-0.0859, -0.0612] | 0.027 | -0.0811 |

Mean Brier over the four points: B2 0.0915, B2p 0.0968, B0 0.1591.

**B1 at t0** (A0 of the group A re-freeze runs, `m401_A0_s20261104_r4`; `docs/experiments/ms4-predictor.md`, section 11):
- **Coverage:** B1 covers all 2,603 of B2's t0 claims. Its other 4 claims are withdrawn claims without a release date.
- **B1:** Brier 0.1640, minus B0 -0.0057 [-0.0120, +0.0002], ECE 0.036.
- **Against B1:** B2 -0.0215 [-0.0301, -0.0139], B2p -0.0207 [-0.0293, -0.0130].

**Seed check:** stable for both models; every difference to B0 keeps its sign under seeds 20261104-06, with its interval below zero.
Mean Brier by seed: B2 0.0915 / 0.0916 / 0.0915, B2p 0.0968 / 0.0972 / 0.0971. The largest spread of a point's Brier is 0.0005 for B2
and 0.0010 for B2p (both at 7 days).

**Pooled vs split:** **the split stays.** Pooled minus split, mean of the four points: B2 +0.0017 [-0.0001, +0.0038], B2p +0.0012
[-0.0014, +0.0041]. At t0: B2 +0.0045 [+0.0005, +0.0090], B2p +0.0038 [-0.0000, +0.0080].

**Breakdowns** (`groupb_metrics.json`): every interval is below zero except test year 2024 at t0 (177 claims): B2 -0.0154 [-0.0304,
+0.0041], B2p -0.0150 [-0.0310, +0.0042].

**B0 sensitivity** (the declared script, unchanged): without the withdrawn claims no longer open, the fold base rates rise by up to
0.032, and B0's Brier at 90, 30 and 7 days changes by at most 0.0005. No conclusion changes.

**Withdrawn claims at t0** (the descriptive script, unchanged): B2 - B0 is -0.162 on the 87 withdrawn claims and -0.0225 on the other
2,516.

**Frozen bundles** (`freeze fit`, seed 20261104, `stable`, context years 2025 and 2026). They replace the bundles of 2026-11-21:
- B2p is published create-only at `gs://claimledger/models/m401_B2p_frozen_20261123_r1/` (a copy of `m401r2_freeze_B2p`).
- B2 stays local only, in `ingest_outputs/predict_local/m401r2_freeze_B2/` (licensed data).
- **sha256:** B2 `context.parquet` `f311ff6d27ca...`, `bundle.json` `96996e062cf6...`; B2p `context.parquet` `feddb0d4fade...`,
  `bundle.json` `dcc498e6390f...`.
- **`freeze check`** on fold 2024 against the split run with seed 20261104: 642 rows, 0 unmatched. B2p: largest difference 6.0e-8.
  **B2: largest difference 1.9e-4 on 6 rows**, above the 1e-5 the work log entry set (2026-11-21: 1.2e-7). The cause was not
  investigated; B2 is not served.

**Compute:** one GCP VM, n2-standard-32, 13:37 to 17:55 EST on 2026-11-23 (4.3 h), about USD 6.7. Deleted with its disk.

**Reading:** on the final labels (all 350 companies), the conclusions of the 2026-11-21 rerun hold: B2 and B2p beat B0 at all four
points, B1 shows no demonstrated gain over B0, and the split models stay. The limits of the rerun above apply.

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
