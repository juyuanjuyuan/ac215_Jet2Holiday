# Experiment T1-1 `xguide`: cross-target guidance graph (no analyst data)

Hypothesis: near the release the consensus wins because management walks expectations down, and the public traces of that walk-down
are in the company's guidance path across targets (FY vs quarters, other targets' raises/cuts), which the dynamic model ignores.
Result on the selection folds 2019-2022: **not supported near the release.** The block adds nothing at 30 / 7 days. It gives a
significant gain at issue (t0) and a borderline one at 90 days, mostly for full-year claims.

## What was built (`build_features.py`, 29 columns `xg_*` + `xguide_known`, one row per sid, all 119,129 sids)
Inputs: cache/mentions, quarters, claims (t0 attributes only), calendar (fy, fq only), dim (fye_month), snapshots (sid, i, tau).
Mentions are aggregated to one event per (cik, target, quantity, acceptance day): the median of that day's bounds and midpoint.
Each event is classed against the previous mention day of the same key: raise / cut if the midpoint moves more than 0.05% (level) or
0.05 points (growth), else reaffirm; the first mention of a key is an initiation.

| group | columns | definition (all as of tau) |
|---|---|---|
| implied | `xg_impl_rel` | single-quarter: latest same-FY guidance (level, or growth converted with prior-year first-reported revenue) minus that year's quarters reported by tau; the remainder is split over the remaining quarters by prior-year weights, giving the implied target quarter vs the threshold (percent for level claims; growth claims: implied growth minus threshold, points). Full-year: reported quarters + latest single-quarter guidance midpoints of the remaining quarters (else prior-year quarter x trailing growth), giving the implied FY vs the threshold |
| | `xg_impl_resid_rel` | single-quarter: FY guidance - reported quarters - other remaining quarters (their Q guidance, else naive), i.e. the residual version |
| | `xg_impl_strict_rel`, `xg_fy_guided_share`, `xg_qguide_vs_naive` | full-year: implied FY only when every remaining quarter has Q guidance; share of remaining quarters with Q guidance; guided quarters vs their naive estimate (%) |
| | `xg_q_fyg_days_t0`, `xg_q_fyg_age`, `xg_nact` | single-quarter: known date of the FY guidance used minus t0, and its age; quarters of the target FY reported by tau |
| company | `xg_co_{raise,cut,reaff}_{90,180}` | revisions of ANY target with known in (tau-W, tau] |
| | `xg_co_dmid_180`, `xg_oth_net_180` | mean midpoint change of those revisions (reaffirm = 0); raises - cuts of targets other than the claim's own |
| | `xg_co_last_rev_dir`, `xg_co_days_last_rev`, `xg_co_days_last_event` | direction of the latest raise/cut of any target and days since it; days since the latest guidance day of any target |
| own | `xg_own_after_qe`, `xg_own_days_from_qe`, `xg_days_since_qe` | latest mention of the claim's own target after the latest nominal fiscal quarter end before tau (from fye_month); its offset from that quarter end; tau minus the quarter end |
| | `xg_own_is_latest`, `xg_n_oth_days_after_own` | own target mentioned on the company's latest guidance day; other-target guidance days after the latest own mention |
| | `xg_own_width_chg`, `xg_own_low_rel`, `xg_own_high_rel`, `xg_own_narrow_side` | latest own range (mentions after t0) vs the claim's: width change, low / high vs threshold, +1 narrowed upward / -1 downward / 0 |
| | `xg_own_anyq_rel` | latest same-target mention in either quantity (level/yoy), converted to the claim's units, vs threshold |

Staleness and plausibility rules were added after inspecting the first build (pre-COVID FY guidance, multi-year targets and segment
guidance produced implied quarters of -190%):
- FY guidance used for a single-quarter claim must be known on or after t0 - 45 days.
- Quarterly guidance used for another quarter is at most 200 days old at tau.
- Level-equivalent guidance and the implied value must lie within [1/3, 3] x the prior-year actual, else NaN.

Variants (`make_variants.py`, column subsets or derived columns; `train_mono.py` = bench train.py with two extra monotone constraints):
- v2_split: `xg_impl_rel` split by kind into `xg_fyimpl_rel` / `xg_qimpl_rel`. The single-quarter model is fitted on all claims, and
  the shared column mixed two meanings.
- g_implied, g_company, g_own: one group each.
- v3_imp_co: implied + company.
- v4: v3 with monotone +1 on `xg_fyimpl_rel` and `xg_impl_strict_rel` (full-year model).
- v5: v3 plus the claim's own t0 mention classed against the previous mention day of the same target (`xg_own_t0_rev`,
  `xg_own_t0_dmid`).

Suggested features: all four suggested families were implemented. Two adaptations:
- The share of the year covered by guidance is the share of the *remaining* quarters with Q guidance.
- The single-quarter implied value is given twice, proportional and residual. The residual version is very noisy (sd ~25 points at 30
  days).

## Point in time
- Every value comes from `features_at(claim, tau)` through a `View` that sees only mention days with known (acceptance date) <= tau and
  quarters with known (XBRL filing date) <= tau. Claim inputs are t0 attributes only (bounds, tolerance, side, quantity, target, t0).
  `load_inputs` reads only those columns. Release, resolved_at, fulfilled, realized and verdict are never read.
- `xguide_known` = the latest known date of any mention or quarter the row used. The harness asserts it is <= tau (passed).
- Independent check: 3,000 random snapshots were recomputed from company data physically truncated at tau: 0 mismatches
  (`--verify`, build log). Revision classes compare a day only with earlier days.
- Same-day convention: a filing accepted on tau counts as known at tau, as in the existing g_* features.

## Results (selection folds 2019-2022; Brier difference vs consensus-only with company-clustered 95% CI; negative = beats analysts)
Main run, V1 (the brief's command, `features.parquet`). The same run reproduces the baseline exactly: consensus 0.0832, dynamic
0.0952, both 0.0846 at 30 days.

| group / point | n | dyn+x - cons | both+x - cons | for reference: dynamic - cons, both - cons |
|---|---|---|---|---|
| all t0 | 1797 | **-0.0157 [-0.0243, -0.0077]** | **-0.0117 [-0.0195, -0.0044]** | -0.0054 [-0.0124, +0.0015]; -0.0004 |
| all 180 | 720 | -0.0063 [-0.0260, +0.0122] | **-0.0164 [-0.0321, -0.0021]** | +0.0126; -0.0079 |
| all 90 | 1468 | -0.0023 [-0.0107, +0.0065] | **-0.0105 [-0.0173, -0.0041]** | +0.0021; -0.0052 [-0.0112, +0.0006] |
| all 30 | 1812 | +0.0120 [+0.0051, +0.0198] | +0.0013 [-0.0038, +0.0070] | +0.0120 [+0.0059, +0.0191]; +0.0015 [-0.0031, +0.0066] |
| all 7 | 1813 | +0.0162 [+0.0094, +0.0241] | +0.0051 [-0.0003, +0.0112] | +0.0166; +0.0052 [+0.0005, +0.0101] |
| single_quarter 30 | 814 | +0.0117 [+0.0040, +0.0200] | +0.0069 [+0.0008, +0.0141] | +0.0097 [+0.0024, +0.0170]; +0.0063 [+0.0002, +0.0128] |
| full_year t0 | 984 | **-0.0259 [-0.0386, -0.0116]** | **-0.0199 [-0.0301, -0.0076]** | -0.0062; +0.0008 |
| full_year 90 | 960 | -0.0041 [-0.0164, +0.0090] | **-0.0165 [-0.0263, -0.0074]** | +0.0028; -0.0089 [-0.0182, -0.0002] |

Brier at 30 days, all: consensus 0.0832, dyn+x 0.0951, both+x 0.0845.

Increment of the block (V1) over its own base model (same rows; `increments.py`):

| point | dyn+x - dynamic | both+x - both | dyn+x - base rate |
|---|---|---|---|
| all t0 | -0.0103 [-0.0157, -0.0051] | -0.0112 [-0.0175, -0.0056] | -0.0082 [-0.0147, -0.0018] |
| full_year t0 | -0.0197 [-0.0282, -0.0109] | -0.0207 [-0.0300, -0.0107] | -0.0154 [-0.0256, -0.0058] |
| all 90 | -0.0043 [-0.0095, +0.0009] | -0.0054 [-0.0087, -0.0019] | |
| all 30 | -0.0001 [-0.0046, +0.0043] | -0.0002 [-0.0040, +0.0033] | |
| single_quarter 30 | +0.0020 [-0.0017, +0.0063] | +0.0006 [-0.0026, +0.0039] | |

Every variant tried. The 30-day columns are vs consensus; the baselines for comparison are dynamic +0.0120 and both +0.0015 (all),
dynamic +0.0097 and both +0.0063 (single_quarter).

| variant | cols | all 30 dyn+x | all 30 both+x | single_q 30 dyn+x | single_q 30 both+x | all t0 dyn+x |
|---|---|---|---|---|---|---|
| V1 all | 29 | +0.0120 [+0.0051, +0.0198] | +0.0013 [-0.0038, +0.0070] | +0.0117 [+0.0040, +0.0200] | +0.0069 [+0.0008, +0.0141] | -0.0157 [-0.0243, -0.0077] |
| v2_split | 30 | +0.0114 [+0.0045, +0.0191] | +0.0011 [-0.0041, +0.0069] | +0.0105 [+0.0029, +0.0189] | +0.0065 [+0.0000, +0.0136] | -0.0161 [-0.0243, -0.0080] |
| g_implied | 9 | +0.0113 [+0.0046, +0.0190] | -0.0001 [-0.0049, +0.0049] | +0.0089 [+0.0006, +0.0175] | +0.0049 [-0.0015, +0.0125] | -0.0069 [-0.0141, +0.0003] |
| g_company | 11 | +0.0141 [+0.0071, +0.0220] | +0.0032 [-0.0022, +0.0086] | +0.0116 [+0.0046, +0.0190] | +0.0077 [+0.0020, +0.0139] | -0.0127 [-0.0209, -0.0052] |
| g_own | 10 | +0.0137 [+0.0067, +0.0215] | +0.0026 [-0.0024, +0.0081] | +0.0110 [+0.0038, +0.0182] | +0.0068 [+0.0007, +0.0134] | -0.0038 [-0.0112, +0.0039] |
| v3_imp_co | 20 | +0.0107 [+0.0037, +0.0185] | -0.0000 [-0.0056, +0.0057] | +0.0099 [+0.0023, +0.0184] | +0.0050 [-0.0011, +0.0119] | -0.0164 [-0.0251, -0.0081] |
| v4 (v3 + monotone) | 20 | +0.0102 [+0.0033, +0.0178] | +0.0000 [-0.0053, +0.0057] | +0.0099 [+0.0023, +0.0184] | +0.0050 [-0.0011, +0.0119] | -0.0165 [-0.0251, -0.0087] |
| v5 (v3 + own t0 rev) | 22 | +0.0110 [+0.0040, +0.0186] | +0.0005 [-0.0049, +0.0061] | +0.0096 [+0.0021, +0.0180] | +0.0051 [-0.0010, +0.0122] | -0.0164 [-0.0247, -0.0089] |

The differences between variants at 30 days are at most 0.004, well inside the intervals, so no variant is distinguishable from
another. V1 stays the headline because it was the pre-specified run. Picking the best of the 8 would be selection on the same folds.

## Why nothing moves at 30 days (diagnostics log)
- Single-quarter claims: by the 30-day point, only **4.5%** have any company guidance day more than 7 days after t0, and only
  **3.2%** have an FY guidance update after t0. The filing-based guidance graph is almost silent between t0 and the release, so a
  walk-down, if it happens, leaves no formal trace in guidance mentions. Full-year claims have new guidance days in 70% of cases, but
  those are mostly updates of the same FY target, which g_* already uses.
- The t0 gain comes from information public at t0 that the dynamic full-year model lacks: whether this claim is itself a raise or cut
  of earlier guidance for the same target, plus the company's recent revisions. 30% of claims are such revisions (741 raises,
  448 cuts). On training claims resolved before 2018, full-year fulfilment was 85% after a raise, 58% after a cut, 64% for an
  initiation. The full-year model (FY_NUMS) has no t0 features at all.

## Caveats / doubts
- Part of the t0 gain may be a proxy for the t0 features the full-year model lacks (track record, range width). Worth one ablation:
  the full-year model with t0 features but without xguide.
- Actuals are dated by the XBRL filing (10-Q/10-K), not the earlier 8-K release. This is conservative, but implied values lag the
  release by about 1-4 weeks.
- Quarter ends are nominal month ends; 52/53-week years are off by a few days.
- Mentions are LLM-extracted. Segment and organic-vs-reported confusions are only partly removed by the [1/3, 3] filter.
- The mention table has no purged rows (targets resolved from 2025). This affects only late-2024 snapshots, which are not in the
  selection folds.
- The variant pred.parquet files carry the harness's KEEP columns c_rel/c_disp/c_numest/c_age_days, as bench's base pred.parquet
  does. They stay under RUNS/outputs. features.parquet has no consensus data. The confirmation split was never read or run.

## Runtime
- Feature build: 24 s, including the 3,000-snapshot truncation check.
- V1 harness run (5 models x 4 folds x 3 seeds): 101 s.
- Each variant (3 models): 65-80 s, run 2 at a time with OMP_NUM_THREADS=1.
- eval: about 2 s each; increments: about 30 s.
- About 9 minutes of compute in total.

## Files
`build_features.py`, `make_variants.py`, `train_mono.py`, `eval_variant.py` (selection-only copy of bench/eval.py for variant
dirs), `run_variants.sh`, `increments.py`. Outputs: `RUNS/outputs/xguide/{features.parquet, coverage.json, pred.parquet,
metrics_selection.json, smoke/, variants/<v>/}`. Logs: `RUNS/logs/xguide/`.

## How to run (from RUNS/experiments/xguide, OMP_NUM_THREADS=1)
```
PY=<REPO>/src/predict/.venv/bin/python
# smoke: 150 claims, PIT check, then one fold with two models
$PY build_features.py --limit-claims 150 --verify 200 --out ../../outputs/xguide/smoke/features.parquet
(cd ../../bench && $PY train.py --alias xguide --years 2019 --models dynamic dyn+x --extra ../outputs/xguide/features.parquet --output-dir ../outputs/xguide/smoke)
# full
$PY build_features.py --verify 3000
(cd ../../bench && $PY train.py --alias xguide --years 2019 2020 2021 2022 --models consensus dynamic both dyn+x both+x --extra ../outputs/xguide/features.parquet && $PY eval.py --alias xguide)
$PY make_variants.py && ./run_variants.sh "v2_split,g_implied" "g_company,g_own" "v3_imp_co" "v5_imp_co_t0rev"
V=$(cd ../../outputs/xguide/variants && pwd); mkdir -p $V/v4_imp_co_mono
(cd ../../bench && $PY ../experiments/xguide/train_mono.py --alias xguide --years 2019 2020 2021 2022 --models consensus dyn+x both+x --extra $V/v3_imp_co/features.parquet --output-dir $V/v4_imp_co_mono)
$PY eval_variant.py --pred $V/v4_imp_co_mono/pred.parquet --name v4_imp_co_mono
$PY increments.py
```
