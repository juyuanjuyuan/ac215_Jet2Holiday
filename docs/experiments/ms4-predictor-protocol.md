# MS4 outcome predictor: experiment protocol (M4-01.1, pre-registration)

Owner: ewu18. Plan: `docs/plans/milestone4/01-outcome-experiments-and-ablations.md`. Work log: `docs/worklog/ewu18/1117.md`.
Written 2026-11-17, before any M4-01 run. **Status: decisions D-1 to D-4 confirmed by the team** (section 10; relayed by longtimenos on
2026-11-20); D-2 changed by longtimenos on 2026-11-21 (section 10). After the first run, a change to this protocol goes into its change
log (section 12) with the reason, and every variant that ran stays reported.

Not investment advice. A guidance miss is not an accusation of bad faith.

## 1. What this protocol fixes

The outcome predictor is the project's only learned task (ADR-0005). Its target, model, interval and probability rule are decided by
ADR-0028 and served as `m304_v0_base_20261108_r1`. M4-01 compares other variants with that reference on the same target, claims and
folds, then freezes one candidate on 2026-11-23 (M4-01.6). M4-02 evaluates the frozen candidates once on the held-out test.

This file fixes, before any run:
- the candidates (section 4), including the M4-11 dynamic probability as a declared row (M4-11.4);
- the data and the folds (sections 2 and 3);
- the metrics (section 5) and the selection rule with its gates (section 6);
- what is reported, recorded and spent (sections 7 and 8).

Two outputs are selected separately, each with its own rule:
- **A, the t0 value model:** predicted quantiles of the realized outcome, the 80% interval, and p(fulfilled) read off them (ADR-0028).
- **B, the dynamic probability (M4-11):** p(fulfilled) updated as information becomes public after t0.

## 2. Data

- **Label run:** since 2026-11-23 `labels_20261123_r2` (schema `label_store_v5`, rule `resolve_v5`, sha256 `13661d96de17...`; PR
  #205), built from `proc_20261122_r1` with all 350 companies (decision D-1, changed 2026-11-23 by longtimenos: groups A and B are
  rerun on it and the freeze is redone). Before it: the M4-14.3 run `labels_20261120_r6` (rule `resolve_v4`, sha256
  `4637b6971934...`; PR #193; processed run `proc_20261120_r1`), whose runs stay reported. Every run records the sha256 of each input
  file.
  - The newest published run is `labels_20261112_r3` (schema `label_store_v4`, sha256 `851c88d64af5...`; processed run
    `proc_20261104_r1`; extraction runs `ext_doc_v1`, `ext_doc_v1_d25`, `ext_doc_v1_d25b`). Against `labels_20261106_r1`, the M3-04 run,
    its revenue verdicts are the same except the claims that `resolve_v2` marks `withdrawn` (ADR-0022; 194 revenue rows outside
    held-out), and gross-margin rows are added (they are not modelled, below).
  - Capex is not modelled, but the M4-14.1 processed run also applies the R2 revenue guard of ADR-0030 (expected to change the CHTR
    periods; some of the 11 held companies may return) and other pending `processed/` decisions, so a few revenue verdicts and features
    can change. M4-14.3 compares every family's verdicts with the previous run (`src.resolve.check labels --previous`).
- **Splits:** rows are read only through `src.resolve.split.read_split`, for `development` (evaluation and training) and `live` (the
  prediction table). The held-out split is never read in M4-01 (section 9).
- **Claims modelled:** numeric revenue claims of the quantities `level` and `yoy_pct` (`data.NUMERIC_QUANTITIES`), one per claim (its
  first issue), as in M3-04. Each guidance version is its own claim and keeps its own prediction (team decision 2026-11-12). Other
  quantities, including the gross-margin quantities of ADR-0033 (`gm_level_pct`, `gm_yoy_bps`, `gm_qoq_bps`, `gp_level_usd`,
  `gp_yoy_pct`), are counted and get no prediction.
- **Target and threshold:** as ADR-0028: the realized surprise against the guidance midpoint (percent of the midpoint for `level`,
  percentage points for `yoy_pct`); the threshold is the surprise at which the verdict flips.
- **Withdrawn claims (ADR-0035):**
  - binary labels and every probability metric count `withdrawn` as `not_fulfilled`, with the count reported (decided, ADR-0035 item 2);
  - the value model includes a withdrawn claim with its reported value when that value exists and became public before 2025-01-01
    (decision D-2 as changed on 2026-11-21; ADR-0035 item 4 leaves this to M4-01). The claim then counts as resolved on the day that
    value became public, after its withdrawal, so the value reaches no fold or feature earlier. Without such a value it stays out of
    fitting and of the value metrics. Every withdrawn claim gets a prediction, and its p is scored as `not_fulfilled`.
  - group B: a withdrawn claim is scored at a snapshot only while it is still open, that is when the snapshot is before its withdrawal
    (section 4). Its snapshots are placed against the period's release as for any claim (the earnings 8-K, else the date its reported
    value became public), not against the withdrawal. A withdrawn claim without a release date is left out and counted.
  - code: `dataset.development_claims(..., withdrawn)`: `not_fulfilled` (M4-01.2, PR #186) for group B, `reported_value` for group A;
    `drop` reproduces the runs that left withdrawn claims out. Each run records its handling and counts.
- **Count first.** Before any model is fitted, a count-only run on the chosen label run reports the development claims by quantity,
  test year and verdict (withdrawn separately). M3-04 had 3,926 modelled claims and 2,501 test claims (2019-2024) on
  `labels_20261106_r1`; the counts on the new run are recorded in the change log before the first fit.

## 3. Folds and seeds

- **Rolling folds** (ADR-0028), test years 2019-2024: for test year Y, train on claims resolved before Y-1, calibrate on claims resolved
  in Y-1, test on claims issued in Y. Development only. Every candidate of group A is scored on the same test claims.
- **Seeds:** model seed `models.SEED` = 20261104; bootstrap seed 20261104, 1,000 company-clustered draws (as M3-04).
- **Seed check:** the candidate selected by section 6 and the reference A0 are each rerun with seeds 20261105 and 20261106. The selection
  stands only if the difference keeps its sign under all three seeds; the spread is reported.
- **No tuning:** LightGBM keeps the research config c1 (`models.CONFIG`) in every candidate. No hyperparameter search (D10 budget, small
  n).

## 4. Candidates

### Group A: the t0 value model

All rows: the ADR-0028 target and folds, the claims of section 2. The column "Changes" names the one thing that differs from A0.

| Id | Model | Features | Calibration | Changes | Role |
|---|---|---|---|---|---|
| A0 | LightGBM quantile, one per level 0.05-0.95 (c1) | `base` | split-conformal per claim kind, min 30, else pooled | none | reference (ADR-0028, served) |
| A1 | as A0 | `base+macro` | as A0 | adds 9 Philadelphia Fed real-time features (vintage known at t0, ADR-0038) | candidate |
| A2 | as A0 | `base` without the company's XBRL history | as A0 | drops `last_rev_yoy`, `rev_yoy_mean_last4`, `rev_yoy_std_last8`, `last_gm`, `gm_yoy_delta_last`, `gm_std_last8`, `n_quarters_history` | ablation (M4-01.5) |
| A3 | as A0 | `base` without the track record | as A0 | drops `track_n`, `track_mean_surprise`, `track_hit_rate` | ablation (M4-01.5) |
| A4 | as A0 | `base` | split-conformal, pooled over kinds | one calibration group | calibration choice |
| A5 | as A0 | `base` | none (raw LightGBM quantiles) | no conformal step | calibration choice |
| A6 | linear quantile regression (`models.LinearQuantileModel`, M3-04.3) | `base` | as A0 | linear model | simpler model |
| A7 | empirical quantiles of the training target per claim kind (no features) | none | as A0 | no model | simplest model |

A2 to A5 are reported whatever the outcome; they show what each part contributes. A1, A6 and A7 can replace A0 under section 6.

### Group B: the dynamic probability (M4-11, owner longtimenos)

| Id | Model | Snapshots | Role |
|---|---|---|---|
| B0 | the development base rate (B2 of M2-09) | all | reference |
| B1 | p(fulfilled) of the group A candidate frozen by section 6 | t0 | reference |
| B2 | the M4-11 dynamic model as specified on 2026-11-18 (below): TabPFN v2 per horizon, `src/predict/points.py` model `tpfnt_dyn_xg_px_cons` | t0, 90, 30 and 7 days before the release | candidate |
| B2p | the same without licensed data, model `tpfnt_dyn_xg`; served instead of B2 if licensed features cannot be shown (ADR-0041) | t0, 90, 30 and 7 days before the release | candidate |

The M4-11 owner writes B2's specification into this table (features, model, calibration, seeds) in a change-log entry **before** any
M4-11.3 run. Each snapshot is scored on the claims still open at that date, with the same folds.

**B2 and B2p, specified by longtimenos on 2026-11-18 (M4-11.4):**
- **Model:** TabPFN v2 (public weights `Prior-Labs/TabPFN-v2-clf`, `tabpfn` 10.2.0, CPU), fitted per horizon and fold
  (`points.fit_predict`):
  - full-year claims: the fold's full-year training claims as context, with the full-year features;
  - single-quarter claims: all its training claims as context, with the single-quarter features;
  - columns without variation in a context are settled from the context alone before TabPFN (`TabPFNKind(stable=True)`, added
    2026-11-18): dropped, or the missing indicator when the column is one value or missing. Without it TabPFN's default inference made
    a probability depend on the other rows of the predict call (`docs/experiments/m4-11-dynamic-probability.md`).
- **Features**, each known by the snapshot date:
  - the dynamic features: `dynamic.FY_NUMS` for full-year claims; for single-quarter claims, `dynamic.q_nums("base")` without
    `track_n` and `n_quarters_history`;
  - the guidance block (`xguide.py`, 29 columns, SEC filings only);
  - B2 only: the price block (`price.py`, 8 columns, CRSP) and the consensus block (`consensus.py`, 7 columns, I/B/E/S development
    pull).
- **Calibration:** none; raw TabPFN probabilities. Check B of 2026-11-18: Platt or isotonic fitted on the calibration year made t0
  worse for both models.
- **Between the evaluation points** (what the app shows weekly): the next point's model, the t0 model on the issue date only (check A
  of 2026-11-18, rule fixed beforehand).
- **Seeds:** TabPFN `random_state` 20261104; the seed check reruns it with 20261105 and 20261106.
- **How they were chosen:** on development, by the rule in `docs/worklog/longtimenos/1118.md`, among ten candidates. Every
  candidate is reported in `docs/experiments/m4-11-dynamic-probability.md`, section "M4-11.4". M4-11.3's evaluation of the LightGBM
  model ran on 2026-11-17, before this protocol existed.
- **Run:** `python -m src.predict.points --models tpfnt_dyn_xg_px_cons tpfnt_dyn_xg --seed 20261104`, with the `research`
  dependency group of `src/predict`.

### Baselines on the same claims

B1 always fulfilled, B2 the fold's base rate, B3 the guidance midpoint, B4 the prior surprise (M2-09; ADR-0028). The zero-shot LLM
outcome baseline is not scored on development; it is compared only in M4-02 (team decision 2026-10-17, ADR-0013).

## 5. Metrics

As M3-04 (`src/predict/predictor.py`), on the rolling test claims:
- **Value (group A):** pinball loss averaged over the 19 levels (the deciding metric); MAE of the median, against B3 and B4; RMSE.
- **Interval:** 80% coverage (q0.10-q0.90) and width, pooled and by test year; the share of claims with `insufficient_support`.
- **Probability (groups A and B):** Brier against B2 with the Murphy decomposition (reliability, resolution, uncertainty); ECE and the
  reliability table, 10 equal-width bins. The Murphy decomposition is not in `predictor.py` yet; M4-01.2 adds it.
- **Intervals of differences:** paired against A0 (group A) or B0 (group B) on the same claims, company-clustered 95% intervals.
- **Breakdowns, each with n:** claim kind (`level`, `yoy_pct`), test year, company group (the original 50, the added 300).

## 6. Selection rule (fixed before any run)

### Group A
1. A candidate (A1, A6 or A7) can replace A0 only if all of these hold on development:
   - **better:** its pooled pinball minus A0's has a 95% interval entirely below zero;
   - **coverage:** pooled 80% coverage in [0.75, 0.85], and in no test year more than 0.05 below A0's coverage in that year;
   - **numeric baseline:** MAE minus B3 has a 95% interval entirely below zero;
   - **seeds:** the seed check of section 3 keeps the sign.
2. If several pass: the lowest pooled pinball. If their pinball intervals overlap one another, the simpler model wins (A7, then A6, then
   A0's model with fewer features).
3. If none passes: **A0 stays.** The result is "no demonstrated improvement" (plan M4-01, Risks).
4. A2-A5 are ablations and calibration checks; they are not eligible to replace A0 in MS4.
5. Replacing A0 changes the served specification, so it needs a new ADR (ADR-0028, Consequences) and a new model run id.
6. **Showing p:** unchanged from ADR-0028. The product shows p(fulfilled) only if the frozen candidate's Brier minus B2 has a 95% interval
   entirely below zero; otherwise it shows the base rate with its interval and n.

### Group B
7. **Showing the dynamic probability (D-4).** The frozen B2 (or B2p, when it is the served model) is shown at every horizon, t0
   included, next to B0 with its interval and n. At each horizon its Brier minus B0 (95% interval) and its ECE next to B0's are
   reported with it (section 7). The served probability is then group B's at every horizon, and group A gives the value and its
   interval, so item 6 does not decide what is shown (ADR-0041). Proposed by the M4-11 owner on 2026-11-18; the team confirms
   (section 10).

## 7. What is reported (`docs/experiments/ms4-predictor.md`, M4-01.4)

- Every run of section 4, including failed and repeated runs, with its run id: one table for group A, one for group B, the baselines
  on the same claims, and the counts of section 2 (withdrawn claims separately).
- The ablation table (A2-A5) next to A0.
- The seed check.
- The limits that every result must show (ADR-0028): coverage by year (2020), and whether p beats the base rate.

## 8. Records, compute and cost

- **Run record:** every run writes the `run.json` that `predictor.py` writes (config, seed, label run, processed run, input sha256,
  code commit, counts, held-out access log lines before and after). Evidence goes to `docs/evidence/ms4/predictor/<run_id>/`.
  A run made through `src/predict/train.py` or the pipeline also writes `run_record.json` and a W&B run (the run-logging contract in
  `docs/experiments/README.md`, ADR-0026).
- **Code:** the variants of section 4 that `src/predict` cannot run today (A2-A5, A7, withdrawn handling, the Murphy decomposition, the
  seed check) are added in M4-01.2 with offline tests, in coordination with the `src/predict` owner (longtimenos). A0 and A1 run as
  they are; A6 runs through `variants.py`.
- **Compute:** local CPU. A Vertex job, if any, stays within D10: USD 10 in total for MS4, CPU only, at most 30 minutes per job
  (ADR-0039).
- **No LLM call** in M4-01.

## 9. The held-out set

- M4-01 never reads it: no feature, no selection, no error analysis (AGENTS.md section 5). Every run records the held-out access log
  before and after; the two counts must be equal.
- **Disclosure.** Two candidates have already been scored on held-out claims on the research branch `longtimenos/predict-asof-research`:
  the t0 variant `base+macro` (A1; Brier 0.120 against the base rate's 0.099, `docs/experiments/ms3-predictor.md`, Limitations) and the
  dynamic model (B2; 2026-11-06, plan M4-11). Those numbers play no part in this protocol or its selection rule. Whether A1 and B2 stay
  eligible for the freeze is decision D-3; M4-02 reports the disclosure either way.
- **B2 as specified on 2026-11-18** (TabPFN per horizon) has not itself been scored on held-out claims. The model scored on 2026-11-06
  was the research branch's LightGBM dynamic model. The held-out set was read for this model family on 2026-11-04 and 2026-11-06
  (ADR-0041).

## 10. Decisions the team confirmed before the first run

| Id | Decision | Options | Decided (confirmed by the team, relayed by longtimenos on 2026-11-20) | Consequence |
|---|---|---|---|---|
| D-1 | Label run | `labels_20261112_r3`; wait for the M4-14.3 run (with capex) | **confirmed:** the M4-14.3 run, `labels_20261120_r6` (longtimenos, 2026-11-18); **changed 2026-11-23 by longtimenos:** `labels_20261123_r2` (all 350 companies, rule `resolve_v5`), with groups A and B rerun and a new freeze | capex is not modelled, but the M4-14.1 processed run also applies the R2 revenue guard (ADR-0030), so a few revenue verdicts can change (M4-14.3 compares them); a later run means rerunning everything before the freeze; the M4-01 runs start once M4-14.3 is published (M4-14 internal due 2026-11-20, freeze 2026-11-23) |
| D-2 | Withdrawn claims in the value model | leave out of fitting and value metrics; include with the reported value | **confirmed:** leave out (2026-11-20); **changed 2026-11-21 by longtimenos:** include with the reported value, without waiting for the M4-01 owner's confirmation | the binary label is `not_fulfilled` either way (ADR-0035); group A reran under the change, and the first runs stay reported |
| D-3 | A1 and B2, already seen on held-out | eligible with disclosure; reported on development only, not eligible | **confirmed:** eligible with disclosure (longtimenos, 2026-11-18) | AGENTS.md section 5: the held-out set is not used for selection; the selection rule here uses development only; section 9 states the disclosure either way |
| D-4 | Group B display rule (section 6, item 7) | shown at every horizon; shown only at horizons where B2 beats B0 in Brier and ECE (the rule of 2026-11-17) | **confirmed:** shown at every horizon (longtimenos, the M4-11 owner, 2026-11-18) | B2 beats B0 in Brier at all four points on development; at t0 its ECE is 0.045 against B0's 0.022 (`docs/experiments/m4-11-dynamic-probability.md`) |

## 11. Not in the matrix, and why

Recorded so they are not proposed again without new evidence:
- **Adaptive conformal inference:** M3-04.5 ran it on these folds; it was worse on every pooled metric in both feature variants
  (`docs/experiments/ms3-predictor.md`, Variants).
- **Gross margin as a predicted family:** ADR-0028 limits the claims to revenue; 733 development gross-margin rows exist
  (`labels_20261112_r1`). Adding it is a new ADR, not an M4-01 variant.
- **`dir_verdict` as training data:** allowed (ADR-0027 amendment, 2026-11-12). Tier 1-2 claims have no midpoint, so they have no value
  target; using them would need a separate binary model, a new architecture. Not run in MS4.
- **Hyperparameter search, a text model, a fine-tuned LLM:** small n and the D10 budget; ADR-0005 and ADR-0040.

## 12. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-11-17 | ewu18 (agent session) | First version, before any run | M4-01.1 |
| 2026-11-18 | longtimenos (agent session) | Group B: B2 specified and B2p added; section 9: the held-out status of the specified B2 | M4-11.4; longtimenos' decision of 2026-11-18: the best model, any data (ADR-0041 addendum) |
| 2026-11-18 | longtimenos (agent session) | Section 6 item 7: the dynamic probability is shown at every horizon (D-4); section 10: longtimenos' proposals for D-3 and D-4 | longtimenos' decisions of 2026-11-18, before any M4-01 run; the team confirms them in section 10 |
| 2026-11-18 | longtimenos (agent session) | Group B: columns settled before TabPFN (`stable`); calibration stays none; between the points the next point's model | development checks A and B (rules fixed beforehand) and the batch dependence found by `freeze.py`, before any M4-01 run |
| 2026-11-18 | longtimenos (agent session) | Sections 2 and 10: D-1 is the M4-14.3 label run; its consequence corrected (the M4-14.1 run also applies the R2 revenue guard, so revenue verdicts can change) | longtimenos' decision of 2026-11-18, before any M4-01 run; the team confirms it |
| 2026-11-20 | longtimenos (agent session) | Section 10: D-1 to D-4 confirmed; status line; section 2 names the M4-14.3 run `labels_20261120_r6` | the team's confirmation, relayed by longtimenos on 2026-11-20; ewu18 (M4-01 owner) agreed that longtimenos runs M4-01 |
| 2026-11-20 | longtimenos (agent session) | Counts before the first fit (section 2), group B's data path on `labels_20261120_r6`: 3,858 development revenue claims (level 2,400, yoy_pct 1,458; fulfilled 3,150, not fulfilled 708); test claims 2019-2024: 477, 308, 495, 510, 478 and 173 (2,441). Withdrawn claims: next row | section 2 asks for the counts before the first fit; `data.build_claims` now leaves out label_store_v5's scored rows without a quantity, which it could not read (commit `eda87f5`) |
| 2026-11-20 | longtimenos (agent session) | **Deviation, group B:** withdrawn claims are left out, not counted as `not_fulfilled` (section 2). 195 of the 6,758 development revenue `level`/`yoy_pct` rows that are fulfilled, not fulfilled or withdrawn are withdrawn; by t0 year: 2016 15, 2017 15, 2018 3, 2019 24, 2020 110, 2023 16, 2024 12 (`read_split` development). They form 101 claims, 88 of them in the test years 2019-2024. B1 is scored on the same claims as B2. A compliant rerun, with withdrawn claims as not fulfilled, is open for the team | the M4-11 data path (`points.development_tables` -> `dataset.development_claims`) keeps only `data.SCORED`, and B2's specification of 2026-11-18 declared that command; M4-01.2's option (PR #186) is not wired into it |
| 2026-11-20 | longtimenos (agent session) | Group B: pooled vs split contexts re-tested for B2 and B2p (seed 20261104, same folds); B2's specification stays split unless the rule fixed in `docs/worklog/longtimenos/1120.md` before any result says otherwise | longtimenos' request of 2026-11-18 |
| 2026-11-20 | longtimenos (agent session) | Count first (section 2) on D-1's label run `labels_20261120_r6` (PR #193; `label_store_v5`, rule `resolve_v4`, sha256 `4637b6971934...`; processed run `proc_20261120_r1`), before the first fit, with `--withdrawn not_fulfilled` (D-2): 6,758 scored or withdrawn `level`/`yoy_pct` development rows, 3,964 claims (first issue, none conflicting), 5 implausible levels left out: **3,959 modelled** (`level` 2,452, `yoy_pct` 1,507; 3,150 fulfilled, 708 not fulfilled, 101 withdrawn). Test claims 2019-2024: 2,529 (88 withdrawn); by year 489, 370, 495, 510, 484, 181 (`docs/experiments/ms4-predictor.md`, Counts) | D-1 to D-4 confirmed by the team, ewu18 agreed that longtimenos runs M4-01 (relayed by longtimenos, 2026-11-20); section 2 asks for these counts before the first fit (`docs/worklog/longtimenos/1120.md`) |
| 2026-11-21 | longtimenos (agent session) | Sections 2 and 10: D-2 changed to "include with the reported value". A withdrawn claim whose reported value exists and became public before 2025-01-01 enters fitting and the value metrics, and counts as resolved on the day that value became public. Group A reruns A0-A7 and the seed check as `m401_<id>_s<seed>_r3` under section 6 as written; the first runs stay reported | longtimenos' decision of 2026-11-21, made without waiting for ewu18 (M4-01 owner). On development, by the reported value 34 of the 92 decided withdrawn revenue claims would have met their guidance, against 81.6% of the other claims, so leaving them out conditions on an outcome. Rules fixed before any rerun result (`docs/worklog/longtimenos/1121.md`) |
| 2026-11-21 | longtimenos (agent session) | Group B rerun as section 2 asks, ending the 2026-11-20 deviation: withdrawn claims count as not fulfilled in B0, B1, B2 and B2p; at each point only the claims still open at the snapshot are scored (section 4); snapshots are placed against the period's release, not the withdrawal; a withdrawn claim without a release date is left out and counted. Seeds, folds, the pooled-vs-split rule and the freeze as in the first run, whose results stay reported | longtimenos' decision of 2026-11-21 (ADR-0035 item 2); rules fixed before any rerun result (`docs/worklog/longtimenos/1121.md`) |
| 2026-11-21 | longtimenos (agent session) | Counts before the reruns' first fit (`labels_20261120_r6`, development): 3,959 modelled claims, 101 of them withdrawn; 92 have a reported value, all public before 2025-01-01, and 34 of those values meet the guidance. Group A (`reported_value`): 2,529 test claims of 2019-2024, 88 withdrawn; claims in the value metrics 2,441 -> 2,525. Group B (`not_fulfilled`): 3,959 revenue claims; 8 withdrawn claims have no release date and are left out; test claims at t0, 90, 30 and 7 days: 2,525, 1,957, 2,441 and 2,443, of which withdrawn 84, 0, 2 and 2 (most withdrawals come more than 90 days before the release) | section 2's count first, before any rerun fit |
| 2026-11-23 | longtimenos (agent session) | Sections 2 and 10: D-1 changed to `labels_20261123_r2` (all 350 companies: the 11 companies the earlier processed runs held are back). Groups A and B are rerun on it under the same rules, and the freeze is redone; the runs on `labels_20261120_r6` stay reported | longtimenos' decision of 2026-11-23 (terminal), before any run on `labels_20261123_r2` |
