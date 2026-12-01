# M4-04.5, M4-04.6: results of Test 1 and Test 2 of the trading test

Written by `python -m src.eval.trading_tests` (command in `src/eval/README.md`) on the event table `../events.parquet` (V5 and V6 on held-out rows: `../families_heldout/events.parquet`). Rules: protocol
`docs/experiments/ms4-heldout-protocol.md`, section 10, and its addendum `docs/experiments/ms4-trading-addendum.md` (variants V5 and
V6; how each open point of section 10 is implemented). Plan: `docs/plans/milestone4/04-trading-backtest.md`. Work log:
`docs/worklog/juyuanjuyuan/1129.md`, entry "M4-04.5, M4-04.6 Test 1 and Test 2 of the trading test", and
`docs/worklog/juyuanjuyuan/1130.md`, entry "M4-04.9 (c)".

**The report is `docs/experiments/ms4-trading.md` (M4-04.8):** the reading of these results, every variant, what the sample
could detect, and the limits. This file stays the record of the result files.

Not investment advice. A guidance miss is not an accusation of bad faith.

| Path | What |
|---|---|
| `results_heldout.json` | **the evidence**: V1 to V4 on the 561 held-out revenue claims (issued from 2025-01-01), run once |
| `results_heldout_families.json` | **the evidence of V5 and V6** (M4-04.9 (c)): each of four families on its own and the four in one test, on the 928 held-out claims M4-15's bundle scored (PR #261), run once with `--families-only` on the table `../families_heldout/`. No registered row |
| `results_development.json` | the same code on development rows: V1 to V4 on the 2,607 claims the frozen candidate scored, V5 on each family of M4-15, and V6 on all six families in one test (block `pooled`: `one_sort`, `within_family`). Never evidence |
| `tables.py` | prints the tables below from a results file and, for the registered rows, every coefficient of Test 1, the factor loadings of Test 2 and the precision of both (in the report) |
| `figures.py`, `fig_heldout.svg`, `fig_families_development.svg`, `fig_families_heldout.svg` | the three figures of the report: every estimate with its 95% interval, drawn from the three result files only (no price row), so they can be redrawn without the licensed data |
| `event_day_check.py`, `event_day_check.txt` | on development rows, the mean absolute market-adjusted return by session around day 0, per family: the check that day 0 is the day the price moves |

The result files hold statistics only: coefficients, intervals and counts. Per-claim abnormal returns and daily portfolio returns are
derived from licensed CRSP rows and stay in the gitignored `ingest_outputs/trading_local/` (ADR-0003).

## Use

- **`results_heldout.json` is the evidence, and it ran once** (2026-11-29 20:42 EST, code `e1ca4fa7`, event table `40131d5a...`). The
  command refuses a second run while the file exists; another run would be a rerun, recorded and reported next to this one. Do not
  tune anything on these numbers.
- **`results_heldout_families.json` is the evidence of V5 and V6, and it ran once** (2026-11-30 21:06 EST, code `d23c614e`, event
  table `06234e32...`; the addendum's section 5 says how its rows were built). Twelve intervals, none excludes zero; its tables are in
  section 9 of the report (`python3 tables.py results_heldout_families.json`).
- **`results_development.json` is not evidence.** The code was written and tested on these rows; a development number can suggest
  what to look at, never support a claim. This holds for every development number of V5 and V6; their held-out numbers are in
  `results_heldout_families.json`.
- Units: returns in percent; `b` is the change in the three-day abnormal return, in percentage points, for a probability higher by
  0.1. In the JSON files returns are fractions and `b` is per unit of p.

## Held-out result (V1 to V4; revenue claims issued from 2025-01-01)

**Claims**

| Rows | Claims | With an event | Test 1 covered | Test 1 not covered | Test 2 held (long + short) | Middle tercile | Test 2 not held | Delisted while held |
|---|---:|---:|---:|---|---:|---:|---|---:|
| registered (`p`) | 561 | 559 | 550 | 9 `after_price_end` | 395 | 161 | 3 `after_price_end` | 0 |

**Test 1: CAR over day 0 to day +2 on the probability**

| Rows, variant | Claims | Events | Companies | Mean CAR, % | b per 0.1 of p, pp | 95% interval | t | Market-adjusted events |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| registered (`p`), V1 | 550 | 272 | 96 | +0.03 | +1.03 | [-0.36, +2.42] | +1.47 | 0 |
| registered (`p`), V2 | 550 | 272 | 96 | -0.03 | +1.03 | [-0.41, +2.47] | +1.43 | all |

**Test 2: long the top tercile, short the bottom one**

| Rows, variant | Positions long / short | Days | Mean return, % a year | Alpha, % a year | 95% interval | t |
|---|---:|---:|---:|---:|---|---:|
| registered (`p`), V1 gross | 154 / 241 | 417 | +26.07 | +19.61 | [-7.06, +46.27] | +1.44 |
| registered (`p`), V1 net of 10 bps | 154 / 241 | 417 | +23.33 | +16.84 | [-9.89, +43.57] | +1.23 |
| registered (`p`), V3 net of 25 bps | 154 / 241 | 417 | +19.22 | +12.70 | [-14.18, +39.57] | +0.93 |
| registered (`p`), V4 gross, FF5 + momentum | 154 / 241 | 417 | +26.07 | +16.00 | [-9.77, +41.77] | +1.22 |
| registered (`p`), V4 net of 10 bps, FF5 + momentum | 154 / 241 | 417 | +23.33 | +13.24 | [-12.63, +39.12] | +1.00 |

**Portfolios**

| Rows | First day | Last day | Days with both legs | Long only | Short only | Mean positions long / short | Mean daily turnover long / short | Median holding sessions |
|---|---|---|---:|---:|---:|---:|---:|---:|
| registered (`p`) | 2025-01-08 | 2026-09-08 | 394 | 0 | 22 | 27.0 / 83.8 | 0.058 / 0.050 | 69 |

**Reading.**
- **No interval excludes zero.** Test 1: a claim whose probability is 0.1 higher had a three-day abnormal return 1.03 points higher
  at its resolving release, with a 95% interval of -0.36 to +2.42 (550 claims, 272 events, 96 companies, t = 1.47, p = 0.15); the
  market-adjusted variant gives the same. Test 2: long the top tercile and short the bottom one earned an alpha of 19.6% a year
  before costs, interval -7.1% to +46.3% (417 days, t = 1.44); 16.8% net of 10 bps, 12.7% net of 25 bps, 16.0% on FF5 plus momentum.
- **Both estimates are positive, and neither is distinguishable from zero.** That is the finding: on this sample the tests cannot
  tell an effect of this size from none. It is not evidence that the probability predicts returns, and not evidence that it does
  not.
- **The sample could only show a large effect, as written down before the run** (work log, 20:34): an expected half-width of 1.3
  points per 0.1 of p for Test 1 (it is 1.39) and of at least 23% a year for Test 2 (it is 26.7%).
- **What limits it:** 20 months, 96 companies, one market regime; several claims share an event (550 claims on 272 events), which the
  company clustering carries; the long leg is thin (27 positions a day on average, from 45 companies, against 84 from 69 on the
  short side), because held-out probabilities are lower than development ones (mean 0.74 against 0.78) and the breakpoints are the
  development ones; the long-short return loads on momentum (0.45) and the market (0.20), which the alpha removes. Nine claims
  whose window ends after the last price date (2026-09-30) and two without a resolving release are not in the tests.
- **Five numbers are reported for Test 2 and two for Test 1**, all registered before the run; none was chosen after it.

## Development results (not evidence)

**Claims**

| Rows | Claims | With an event | Test 1 covered | Test 1 not covered | Test 2 held (long + short) | Middle tercile | Test 2 not held | Delisted while held |
|---|---:|---:|---:|---|---:|---:|---|---:|
| registered (`p`) | 2,607 | 2,603 | 2,602 | 1 `no_permno` | 1,732 | 868 | 3 `missing_return_in_window` | 1 |
| V5 capex (`p_families`) | 1,104 | 1,100 | 1,091 | 9 `no_permno` | 730 | 367 | 3 `no_permno` | 3 |
| V5 directional (`p_families`) | 320 | 319 | 318 | 1 `no_permno` | 213 | 106 | none | 0 |
| V5 gross_margin (`p_families`) | 268 | 267 | 267 | none | 180 | 87 | none | 0 |
| V5 non_numeric (`p_families`) | 9,277 | 9,277 | 9,078 | 115 `no_permno`, 84 `series_ends_in_or_before_window` | 6,138 | 3,093 | 2 `missing_return_in_window`, 41 `no_permno`, 2 `no_price_rows`, 1 `series_ends_before_holding_period` | 87 |
| V5 nongaap (`p_families`) | 4,542 | 4,542 | 4,542 | none | 3,023 | 1,514 | 3 `missing_return_in_window`, 2 `no_permno` | 0 |
| V5 revenue (`p_families`) | 2,648 | 2,644 | 2,643 | 1 `no_permno` | 1,760 | 881 | 3 `missing_return_in_window` | 1 |
| V6a all families, one sort (`p_families`) | 18,159 | 18,149 | 17,939 | 126 `no_permno`, 84 `series_ends_in_or_before_window` | 12,040 | 6,050 | 8 `missing_return_in_window`, 48 `no_permno`, 2 `no_price_rows`, 1 `series_ends_before_holding_period` | 77 |
| V6b all families, within family (`p_families`) | 18,159 | 18,149 | 17,939 | 126 `no_permno`, 84 `series_ends_in_or_before_window` | 12,044 | 6,048 | 8 `missing_return_in_window`, 46 `no_permno`, 2 `no_price_rows`, 1 `series_ends_before_holding_period` | 91 |

**Test 1: CAR over day 0 to day +2 on the probability**

| Rows, variant | Claims | Events | Companies | Mean CAR, % | b per 0.1 of p, pp | 95% interval | t | Market-adjusted events |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| registered (`p`), V1 | 2,602 | 1,244 | 135 | -0.03 | +0.37 | [-0.24, +0.98] | +1.20 | 0 |
| registered (`p`), V2 | 2,602 | 1,244 | 135 | -0.06 | +0.47 | [-0.16, +1.09] | +1.47 | all |
| V5 capex (`p_families`) | 1,091 | 518 | 131 | +0.08 | -0.14 | [-0.83, +0.55] | -0.40 | 0 |
| V5 directional (`p_families`) | 318 | 290 | 101 | +0.12 | +0.19 | [-0.82, +1.20] | +0.37 | 0 |
| V5 gross_margin (`p_families`) | 267 | 191 | 29 | -0.34 | +0.29 | [-1.13, +1.70] | +0.42 | 0 |
| V5 non_numeric (`p_families`) | 9,078 | 3,378 | 281 | +0.10 | -0.15 | [-0.51, +0.22] | -0.79 | 3 |
| V5 nongaap (`p_families`) | 4,542 | 1,321 | 178 | -0.17 | -0.40 | [-0.66, -0.13] | -2.94 | 2 |
| V5 revenue (`p_families`) | 2,643 | 1,253 | 135 | -0.02 | -0.29 | [-0.75, +0.16] | -1.28 | 0 |
| V6a all families, one sort (`p_families`) | 17,939 | 4,844 | 289 | +0.00 | -0.16 | [-0.33, +0.01] | -1.81 | 5 |
| V6b all families, within family (`p_families`) | 17,939 | 4,844 | 289 | +0.00 | -0.24 | [-0.47, -0.01] | -2.08 | 5 |

**Test 2: long the top tercile, short the bottom one**

| Rows, variant | Positions long / short | Days | Mean return, % a year | Alpha, % a year | 95% interval | t |
|---|---:|---:|---:|---:|---|---:|
| registered (`p`), V1 gross | 865 / 867 | 1,498 | -0.73 | -1.98 | [-14.07, +10.11] | -0.32 |
| registered (`p`), V1 net of 10 bps | 865 / 867 | 1,498 | -2.58 | -3.83 | [-15.93, +8.27] | -0.62 |
| registered (`p`), V3 net of 25 bps | 865 / 867 | 1,498 | -5.35 | -6.60 | [-18.74, +5.53] | -1.07 |
| registered (`p`), V4 gross, FF5 + momentum | 865 / 867 | 1,498 | -0.73 | -1.60 | [-13.74, +10.55] | -0.26 |
| registered (`p`), V4 net of 10 bps, FF5 + momentum | 865 / 867 | 1,498 | -2.58 | -3.45 | [-15.61, +8.71] | -0.56 |
| V5 capex (`p_families`), gross | 366 / 364 | 1,655 | +2.18 | +3.88 | [-14.22, +21.98] | +0.42 |
| V5 capex (`p_families`), net of 10 bps | 366 / 364 | 1,655 | +0.97 | +2.68 | [-15.41, +20.77] | +0.29 |
| V5 directional (`p_families`), gross | 107 / 106 | 1,485 | +4.17 | +4.78 | [-16.64, +26.20] | +0.44 |
| V5 directional (`p_families`), net of 10 bps | 107 / 106 | 1,485 | +2.99 | +3.60 | [-17.81, +25.02] | +0.33 |
| V5 gross_margin (`p_families`), gross | 90 / 90 | 1,457 | -0.29 | -1.36 | [-23.36, +20.63] | -0.12 |
| V5 gross_margin (`p_families`), net of 10 bps | 90 / 90 | 1,457 | -1.98 | -3.05 | [-25.07, +18.97] | -0.27 |
| V5 non_numeric (`p_families`), gross | 3,080 / 3,058 | 1,510 | +7.83 | +8.17 | [-6.68, +23.03] | +1.08 |
| V5 non_numeric (`p_families`), net of 10 bps | 3,080 / 3,058 | 1,510 | +6.47 | +6.81 | [-8.00, +21.62] | +0.90 |
| V5 nongaap (`p_families`), gross | 1,511 / 1,512 | 1,496 | -1.45 | -3.41 | [-11.93, +5.12] | -0.78 |
| V5 nongaap (`p_families`), net of 10 bps | 1,511 / 1,512 | 1,496 | -3.40 | -5.36 | [-13.89, +3.17] | -1.23 |
| V5 revenue (`p_families`), gross | 880 / 880 | 1,497 | +3.55 | +0.80 | [-9.62, +11.22] | +0.15 |
| V5 revenue (`p_families`), net of 10 bps | 880 / 880 | 1,497 | +1.61 | -1.14 | [-11.55, +9.26] | -0.22 |
| V6a all families, one sort (`p_families`), gross | 6,035 / 6,005 | 1,669 | +0.08 | +1.59 | [-13.39, +16.57] | +0.21 |
| V6a all families, one sort (`p_families`), net of 10 bps | 6,035 / 6,005 | 1,669 | -1.33 | +0.18 | [-14.77, +15.13] | +0.02 |
| V6b all families, within family (`p_families`), gross | 6,034 / 6,010 | 1,669 | +1.43 | +3.10 | [-11.71, +17.90] | +0.41 |
| V6b all families, within family (`p_families`), net of 10 bps | 6,034 / 6,010 | 1,669 | +0.01 | +1.68 | [-13.09, +16.44] | +0.22 |

**Portfolios**

| Rows | First day | Last day | Days with both legs | Long only | Short only | Mean positions long / short | Mean daily turnover long / short | Median holding sessions |
|---|---|---|---:|---:|---:|---:|---:|---:|
| registered (`p`) | 2019-01-04 | 2024-12-16 | 1,489 | 3 | 5 | 53.2 / 90.3 | 0.045 / 0.029 | 73 |
| V5 capex (`p_families`) | 2019-01-24 | 2025-08-22 | 1,471 | 0 | 183 | 30.9 / 55.8 | 0.029 / 0.019 | 205 |
| V5 directional (`p_families`) | 2019-01-24 | 2024-12-16 | 1,453 | 0 | 31 | 11.5 / 15.6 | 0.024 / 0.022 | 244 |
| V5 gross_margin (`p_families`) | 2019-01-24 | 2024-11-05 | 1,303 | 0 | 153 | 4.5 / 11.1 | 0.041 / 0.026 | 70 |
| V5 non_numeric (`p_families`) | 2019-01-03 | 2025-01-02 | 1,503 | 0 | 6 | 287.3 / 437.0 | 0.030 / 0.024 | 131 |
| V5 nongaap (`p_families`) | 2019-01-08 | 2024-12-16 | 1,484 | 11 | 0 | 73.3 / 205.6 | 0.054 / 0.023 | 85 |
| V5 revenue (`p_families`) | 2019-01-07 | 2024-12-16 | 1,492 | 0 | 4 | 42.6 / 115.4 | 0.051 / 0.026 | 79 |
| V6a all families, one sort (`p_families`) | 2019-01-03 | 2025-08-22 | 1,502 | 1 | 165 | 397.2 / 765.5 | 0.033 / 0.023 | 129 |
| V6b all families, within family (`p_families`) | 2019-01-03 | 2025-08-22 | 1,503 | 0 | 165 | 408.7 / 762.0 | 0.033 / 0.024 | 130 |

**Reading.**
- On the registered development rows the signs are mixed: Test 1's slope is positive (+0.37 points per 0.1 of p, interval -0.24 to
  +0.98), Test 2's alpha is slightly negative (-2.0% a year, interval -14.1% to +10.1%). Development and held-out results agree in
  one thing only: neither separates the effect from zero.
- **V5, each family on its own** (`p_families`, the family's own terciles, one control). Twelve intervals (six families, two
  tests); one excludes zero: non-GAAP in Test 1, with a negative slope (-0.40 points per 0.1 of p, interval -0.66 to -0.13). With
  twelve intervals the chance that at least one excludes zero when nothing is there is close to one half, and these are development
  rows: it is a thing to check on held-out rows, not a result.
  Revenue under V5 (M4-15's probability) has the opposite sign of revenue under V1 (the frozen A0 probability) in Test 1; the two
  probabilities are different models (correlation 0.53).
- **V6, all six families in one test** (addendum, section 3; added on 2026-11-29 after V5's results were seen). V6a is one
  regression and one sort over all the claims; V6b has a family indicator in Test 1 and sorts each claim by its own family's
  terciles in Test 2. Test 1 on 17,939 claims: -0.16 points per 0.1 of p (-0.33 to +0.01) for V6a and -0.24 (-0.47 to -0.01)
  for V6b, a little more precise than the best single family (non-GAAP, half-width 0.27) and slightly negative. Test 2: +1.6%
  and +3.1% a year, intervals about 15 points either side, no narrower than the larger families on their own. V6b is close to a
  weighted average of the family results, so it is not a second, independent finding; it is a thing to check on held-out rows.
- **Non-numeric:** 199 of its 9,277 claims have no Test 1 coverage and 87 positions end with a delisting (a deal that closes); for
  11 of them, all of one company, CRSP has no delisting return and the position is held to its last return.

## Is day 0 the right day?

`event_day_check.py` on development rows: the mean absolute market-adjusted return by session around day 0
(`event_day_check.txt`). For revenue it is 6.5% on day 0 against 1.6% to 2.4% on the sessions around it, and day 0 stands out in
every family (5.5% to 7.8% for the families dated by an earnings release; 3.8% for a non-numeric claim dated by a filing and 2.5%
for one dated by a date only, against 1.5% to 2.5% around). So the event table puts the release on the session where the price
moves.

## How the numbers are computed

Section 10 of the protocol fixes the tests; `docs/experiments/ms4-trading-addendum.md`, section 2, lists what it leaves open and
how each point is implemented (the factor model keeps its intercept; a missing control is 0 with an indicator; errors clustered by
company with Student's t; one position per claim, an empty leg earns the risk-free rate; costs on turnover at the close; Newey-West
with 5 lags). These were fixed on development rows and reviewed before the held-out run; `tests/eval/test_trading_tests.py` checks
each against a second computation, and `tests/eval/test_trading_timing.py` holds the timing rules (M4-04.7).

## Reproduce

```
uv run --project src/eval --frozen python -m src.eval.trading_tests --split development \
    --events docs/evidence/ms4/trading/events.parquet --frozen-run ingest_outputs/predict_m401/m401_A0_frozen_20261123_r1 \
    --crsp-dir ingest_outputs/raw_cache/raw/crsp --factors-dir ingest_outputs/raw_cache/raw/kenfrench/factors-daily \
    --out <a directory> --local-out ingest_outputs/trading_local/<run>
python3 docs/evidence/ms4/trading/tests/tables.py <a directory>/results_development.json
uv run --project src/eval --frozen --with matplotlib==3.11.2 python docs/evidence/ms4/trading/tests/figures.py
```
The development file is byte-identical on a rerun of the same commit. It needs the local copies of `raw/crsp/` (licensed) and of
the factor files, the label run `labels_20261123_r2`, the extraction records and `proc_20261122_r1`. The held-out file is not
rerun. `tables.py` and `figures.py` read the committed result files only; `figures.py` writes the same bytes on a rerun
(matplotlib 3.11.2, which is not a dependency of any stage and is added by `--with` for that command).
