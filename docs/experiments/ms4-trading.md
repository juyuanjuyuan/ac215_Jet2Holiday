# MS4 trading test: results (M4-04.8)

Owner: juyuanjuyuan (M4-04). Rules: protocol `docs/experiments/ms4-heldout-protocol.md`, section 10 (frozen 2026-11-24), and its
addendum `docs/experiments/ms4-trading-addendum.md`. Result files, tables and figures: `docs/evidence/ms4/trading/tests/`. Code:
`src/eval/trading_tests.py`. Plan: `docs/plans/milestone4/04-trading-backtest.md`. Work log: `docs/worklog/juyuanjuyuan/1129.md`,
entries "M4-04.5, M4-04.6" (the runs) and "M4-04.8" (this report); `docs/worklog/juyuanjuyuan/1130.md`, entry "M4-04.9 (c)" (V5 and
V6 on held-out rows).

**Status (2026-11-30): every variant has run once on its evidence rows.** Variants V1 to V4 ran on the held-out revenue claims on
2026-11-29. Variants V5 (each family of M4-15 on its own) and V6 (those families in one test) ran on the held-out claims of four
families on 2026-11-30, after the team's held-out read of M4-15's model (section 9). No rerun is approved.

Not investment advice. A guidance miss is not an accusation of bad faith. Nothing here selects or changes a model (protocol
section 1), and no number of this report is shown in the API or the frontend.

## Summary

- **The question.** Does the model's probability that a revenue guidance claim will be met, computed when the claim is issued,
  say something about the share price that the price had not already taken in? Two tests were registered before any probability
  was joined to a return. Test 1 looks at the three-day abnormal return around the release that resolves the claim. Test 2 holds
  the claims with the highest probabilities long and those with the lowest short, from the guidance to that release.
- **Test 1 (550 claims, 272 events, 96 companies).** A probability higher by 0.1 goes with a three-day abnormal return higher by
  1.03 points. The 95% interval is -0.36 to +2.42 (t = 1.47, p = 0.15). With market-adjusted returns (V2) it is 1.03, -0.41 to
  +2.47.
- **Test 2 (417 trading days, 154 long and 241 short positions).** The alpha is +19.6% a year before costs, 95% interval -7.1%
  to +46.3% (t = 1.44, p = 0.15). Net of 10 bps a side it is +16.8% (-9.9% to +43.6%), net of 25 bps (V3) +12.7% (-14.2% to
  +39.6%). On FF5 plus momentum (V4) it is +16.0% (-9.8% to +41.8%) before costs and +13.2% (-12.6% to +39.1%) net of 10 bps.
- **Reading: a null result.** All seven registered estimates are positive and no interval excludes zero. On this sample the tests
  cannot tell an effect from none. This is not evidence that the probability predicts returns. It is also not evidence that it
  does not: the same intervals hold effects that would be large.
- **Why: the sample is small.** It covers 20 months and 96 companies. Test 1 could find, with a probability of 80%, only a slope
  of about 2.0 points per 0.1 of p, and Test 2 only an alpha of about 38% a year (section 6). The protocol said so before the
  data existed ("only a large effect is detectable"), and the expected interval half-widths were written into the work log
  before the run: 1.3 points and at least 23% a year. The run gave 1.39 and 26.7.
- **The other families, on held-out rows (V5 and V6, 2026-11-30).** M4-15's served model gave 928 held-out claims of four
  families a probability at t0 (revenue, gross margin, capex, directional; non-GAAP and non-numeric have no held-out verdict).
  None of the twelve intervals excludes zero. Every Test 1 slope is negative: -0.92 points per 0.1 of p (revenue), -1.86 (gross
  margin), -1.05 (capex), -2.07 (directional); the four together -0.45 (-0.94 to +0.03) with one sort and -1.12 (-2.37 to +0.14)
  within family. Test 2's alphas run from -8.1% to +22.2% a year, with intervals of 23 to 75 points either side (section 9).
- **Two probabilities of nearly the same claims point opposite ways.** 561 of the revenue claims have both the registered
  probability and M4-15's (correlation 0.48). With the first, Test 1 gives +1.03 (550 claims with prices); with the second, -0.92
  (574 claims: those 550 and 24 that A0 did not score). Neither interval excludes zero, and each model has the sign it had on
  development rows, so neither sign can be read as a finding about returns. Whether the two slopes differ from each other was not
  tested (section 9).
- **The other families on development rows (variant V5).** Never evidence. Of twelve intervals one excludes zero (non-GAAP, Test 1,
  a negative slope), which chance alone gives about half the time.
- **All six families in one test (variant V6), on development rows.** Putting 17,939 claims into one Test 1 narrows its
  interval to about 0.2 points either side, per 0.1 of p, and the slope is slightly negative: -0.16 (-0.33 to +0.01) with one sort, -0.24
  (-0.47 to -0.01) within family. Test 2 gains nothing from the pooling: its alpha is +1.6% and +3.1% a year with intervals of
  about 15 points either side. Not evidence, and V6 was added after the results of V5 were seen (section 8).
- **Every variant is here.** V1 to V4 as registered, V5 and V6 as appended. No variant was dropped or changed. V5 was registered
  before the held-out run of V1 to V4 (2026-11-29 20:13 against 20:42 EST); its held-out rows were fixed in the addendum's section 5
  on 2026-11-30, after those numbers were seen. V6 was added after them (22:47 EST). Each ran once on its held-out rows, and the
  held-out rows of V1 to V4 ran once.
- **Taken together: no held-out sign either way, for either probability.** No held-out interval excludes zero. With the
  registered probability (A0) the Test 1 slope is positive and wide: +1.03 (-0.36 to +2.42; V1). With M4-15's probability it is
  negative in all four families and in both pooled forms: -0.45 (-0.94 to +0.03) with one sort, -1.12 (-2.37 to +0.14) within
  family. On the revenue claims that have both, the two point opposite ways (section 9). Neither is evidence that a probability
  predicts abnormal returns, nor that it does not. The development rows are not evidence (section 8). There, V6's 17,939 claims
  with M4-15's probability give -0.16 and -0.24, and A0's 2,602 claims give +0.37 (-0.24 to +0.98).

![Held-out rows: every registered estimate with its 95% interval](../evidence/ms4/trading/tests/fig_heldout.svg)

Figure 1. The seven registered estimates on the held-out rows, each with its 95% interval; the vertical line is zero. Drawn from
`results_heldout.json` by `docs/evidence/ms4/trading/tests/figures.py`; the numbers are in sections 3 and 4.

## 1. What was tested

Protocol section 10, frozen on 2026-11-24, before the event table existed. In short:

| Item | Registered rule |
|---|---|
| Probability | p(fulfilled) of the frozen candidate A0 (`m401_A0_frozen_20261123_r1`) at the claim's t0, from information up to t0 only |
| Resolving release | the company's first earnings release 8-K that reports the target period and was accepted after t0; if none, the filing that first reported the realized fact. Event time: its EDGAR acceptance time |
| Day 0 | the first trading session (NYSE calendar, US/Eastern) that opens after the acceptance time |
| Test 1 | CAR over days 0 to +2. Abnormal return = return minus the Fama-French 3-factor expected return, betas from days -250 to -30 (at least 120 returns, else market-adjusted). Regression CAR = a + b p + c'Z, with Z = claim kind, guidance range width, log of the last first-reported quarterly revenue, the company's track-record mean surprise, all known at t0. Errors clustered by company |
| Test 2 | Enter at the close of the first session that opens after the guidance filing's acceptance time; exit at the close of day +2 of the resolving release. Long the top tercile of p, short the bottom one, equal weights, daily returns. The tercile breakpoints come from the development predictions (0.742167 and 0.8482), not from held-out p. Alpha on FF3 plus momentum, Newey-West errors with 5 lags; turnover; gross and net of 10 bps a side |
| Variants | V1 the above; V2 Test 1 with market-adjusted returns; V3 Test 2 net of 25 bps a side; V4 Test 2 alpha on FF5 plus momentum; V5 and V6 appended on 2026-11-29 (sections 8 and 9) |
| Evidence rows | only claims issued from 2025-01-01 |

Section 10 leaves some points open (whether the factor model keeps its intercept, what a missing control is, how turnover is
counted, and others). Each was fixed on development rows before the held-out run and is listed in the addendum, section 2. The
tests in `tests/eval/test_trading_tests.py` check each against a second computation; `tests/eval/test_trading_timing.py` holds
the timing rules (entry after acceptance, breakpoints from development rows, controls known at t0, evidence rows from 2025).

## 2. Data and counts

- **Event table:** `docs/evidence/ms4/trading/events.parquet` (sha256 `40131d5a...`), built by `src/eval/trading_events.py`
  (M4-04.4). The registered rows are the 561 held-out revenue claims the frozen candidate scored in M4-02.
- **Prices:** CRSP daily returns and delistings to 2026-09-30 (`raw/crsp/`, licensed, ADR-0003). **Factors:** Ken French daily
  FF3, FF5 and momentum to 2026-09-30.

**Claims**

| Rows | Claims | With an event | Test 1 covered | Test 1 not covered | Test 2 held (long + short) | Middle tercile | Test 2 not held | Delisted while held |
|---|---:|---:|---:|---|---:|---:|---|---:|
| registered (`p`) | 561 | 559 | 550 | 9 `after_price_end` | 395 | 161 | 3 `after_price_end` | 0 |

- 2 claims have no resolving release. 9 have a window that ends after the last price date (2026-09-30). The other 550 are in
  Test 1: 272 events (company and event day) of 96 companies, so an event carries two claims on average. Every one of the 550
  had at least 120 returns in the estimation window, so none fell back to market-adjusted returns under V1.
- Test 2 holds 395 claims (154 long, 241 short). 161 are in the middle tercile and are not held, by design. Of the 9 claims
  past the last price date, 3 would have been in a leg and are not held; the other 6 are middle-tercile claims. No company
  delisted in a holding period.
- The legs are unequal because the breakpoints are the development ones and held-out probabilities are lower (mean 0.74,
  against 0.78 on development).

## 3. Test 1: the reaction at the resolving release

**Test 1: CAR over day 0 to day +2 on the probability**

| Rows, variant | Claims | Events | Companies | Mean CAR, % | b per 0.1 of p, pp | 95% interval | t | Market-adjusted events |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| registered (`p`), V1 | 550 | 272 | 96 | +0.03 | +1.03 | [-0.36, +2.42] | +1.47 | 0 |
| registered (`p`), V2 | 550 | 272 | 96 | -0.03 | +1.03 | [-0.41, +2.47] | +1.43 | all |

Every coefficient of the two regressions, in percentage points of CAR per unit of the term (so the first row is ten times the
slope above):

| Term | V1 coefficient | 95% interval | t | V2 coefficient | 95% interval | t |
|---|---:|---|---:|---:|---|---:|
| p (the probability, from 0 to 1) | +10.26 | [-3.63, +24.16] | +1.47 | +10.32 | [-4.05, +24.69] | +1.43 |
| growth claim (`yoy_pct`), 0 or 1 | +0.94 | [-1.05, +2.93] | +0.94 | +0.78 | [-1.22, +2.78] | +0.77 |
| guidance range width (% of the midpoint; points for a growth claim) | -0.24 | [-0.61, +0.13] | -1.31 | -0.20 | [-0.57, +0.18] | -1.04 |
| log of the last first-reported quarterly revenue | -0.48 | [-1.35, +0.38] | -1.11 | -0.45 | [-1.32, +0.41] | -1.04 |
| track-record mean surprise, % | +0.38 | [-0.39, +1.16] | +0.98 | +0.40 | [-0.41, +1.21] | +0.99 |
| constant | +2.31 | [-21.87, +26.48] | +0.19 | +1.47 | [-22.88, +25.83] | +0.12 |
| track-record mean surprise: missing, 0 or 1 | -1.38 | [-3.72, +0.95] | -1.17 | -1.45 | [-3.61, +0.71] | -1.34 |

R2: V1 0.033, V2 0.033. Standard deviation of the CAR: 11.33%; of p: 0.150 (mean 0.743).

- **Size.** The slope says that a claim with a probability one standard deviation higher (0.15) had an abnormal return about
  1.5 points higher over the three days. The abnormal returns themselves have a standard deviation of 11.3%, and the regression
  explains 3% of their variance.
- **Precision.** The interval runs from -0.36 to +2.42 points per 0.1 of p. Zero is inside it, and so is a slope more than twice
  the estimate.
- **V2 agrees with V1.** Taking out the market return only, in place of the three-factor model, gives the same slope.
- No control has an interval that excludes zero.

## 4. Test 2: the long-short portfolio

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

Factor loadings of the daily long-short return, before costs:

| Regression | Factor | Loading | 95% interval | t |
|---|---|---:|---|---:|
| V1, FF3 + momentum | Mkt-RF | +0.20 | [+0.10, +0.31] | +3.74 |
| V1, FF3 + momentum | SMB | +0.06 | [-0.14, +0.25] | +0.56 |
| V1, FF3 + momentum | HML | -0.08 | [-0.25, +0.08] | -0.97 |
| V1, FF3 + momentum | Mom | +0.45 | [+0.31, +0.59] | +6.31 |
| V4, FF5 + momentum | Mkt-RF | +0.15 | [+0.03, +0.28] | +2.39 |
| V4, FF5 + momentum | SMB | -0.07 | [-0.32, +0.17] | -0.58 |
| V4, FF5 + momentum | HML | +0.04 | [-0.16, +0.25] | +0.43 |
| V4, FF5 + momentum | RMW | -0.35 | [-0.61, -0.09] | -2.63 |
| V4, FF5 + momentum | CMA | -0.18 | [-0.50, +0.13] | -1.15 |
| V4, FF5 + momentum | Mom | +0.34 | [+0.18, +0.49] | +4.23 |

- **Return and alpha.** The portfolio earned 26.1% a year before costs, with a daily standard deviation of 1.36% (21.5% a
  year). It loads on momentum (0.45) and on the market (0.20), which says that the long leg held more recent winners than the
  short leg. The factor model takes these out and leaves an alpha of 19.6% a year, with an interval of -7.1% to +46.3%.
- **Costs.** A leg turns over 5% to 6% of its weight a day. 10 bps a side costs 2.7 points a year and 25 bps costs 6.9. The
  cost model is flat; it has no borrowing fee for the short leg and no price impact.
- **The long leg is thin.** On an average day it holds 27 positions (from 45 companies over the period) against 84 on the
  short side (from 69). On 22 of the 417 days only the short leg holds a position, and the long leg then earns the risk-free
  rate; on one day neither leg holds one.
- **V4.** With the five factors and momentum the alpha is 16.0%. The portfolio loads against profitability (RMW -0.35).
- This is a test of information, not a strategy that could be run: positions are equal-weighted per claim, trades are at the
  close with a flat cost, and a company with several claims has several positions.

## 5. Every variant

| Variant | What | Registered | Ran on | Result |
|---|---|---|---|---|
| V1 | the primary specification of Test 1 and Test 2 | 2026-11-24, with the protocol | held-out rows, once (2026-11-29 20:42 EST); development rows | sections 3 and 4 |
| V2 | Test 1 with market-adjusted returns | 2026-11-24 | the same | section 3 |
| V3 | Test 2 net of 25 bps a side | 2026-11-24 | the same | section 4 |
| V4 | Test 2 alpha on FF5 plus momentum | 2026-11-24 | the same | section 4 |
| V5 | Test 1 and Test 2 for each of the six families of M4-15, with M4-15's probability | 2026-11-29 20:13 EST, in the addendum, before the test code existed; its held-out rows in the addendum's section 5 (2026-11-30), before their returns were computed | held-out rows of four families, once (2026-11-30 21:06 EST); development rows | sections 8 and 9 |
| V6 | Test 1 and Test 2 on the claims of all six families together, in two forms: V6a one sort; V6b within family (a family indicator in Test 1, each family's own terciles in Test 2) | 2026-11-29 22:47 EST, in the addendum, before its code existed; after the development results of V5 and the held-out results of V1 to V4 were seen | held-out rows of four families, once (2026-11-30 21:06 EST); development rows | sections 8 and 9 |

Seven numbers were registered for the held-out rows (two for Test 1, five for Test 2) and seven are reported. The two primary
ones are V1 of Test 1 and V1 of Test 2 before costs. The intervals are not adjusted for the number of tests; none excludes zero
in any case. V5 and V6 add twelve held-out intervals (section 9); none excludes zero. No other specification was run on the
held-out rows.

## 6. What this sample can show

| Test | Unit | Estimate | Standard error | Half-width of the 95% interval | Effect found with a probability of 80% (2.8 standard errors) |
|---|---|---:|---:|---:|---:|
| Test 1, V1 | points of CAR per 0.1 of p | +1.03 | 0.70 | 1.39 | 1.96 |
| Test 2, V1 gross | alpha, % a year | +19.61 | 13.60 | 26.67 | 38.09 |

- **Before the run** (work log, 2026-11-29 20:34 EST, from development results and held-out counts only): an expected half-width
  of about 1.3 points per 0.1 of p for Test 1 and of at least 23% a year for Test 2. The run gave 1.39 and 26.7. The tests were
  as imprecise as expected, not more.
- **What could have been found.** An effect of 2.8 standard errors is found at the 5% level with a probability of 80%. Here
  that is a slope of about 2.0 points per 0.1 of p and an alpha of about 38% a year. Effects of that size would be very large,
  so the tests could not have found anything of a plausible size.
- **What the estimates would need.** If the true effects were as large as the estimates (1.0 point; 19.6% a year), finding them
  with that probability would take about four times the sample: roughly 1,000 events, or six years of daily returns. This is a
  rough scaling that assumes the same variance.
- **Development rows agree on one thing only.** On the 2,602 development claims the slope of Test 1 is +0.37 points per 0.1 of
  p (-0.24 to +0.98) and the alpha of Test 2 is -2.0% a year (-14.1% to +10.1%). The signs differ between the two tests there;
  neither set of rows separates an effect from zero.

## 7. Limits

- **Sample (V1 to V4).** 20 months (2025-01-08 to 2026-09-08), 96 companies, 272 events, one market period. Prices end on 2026-09-30, so
  9 claims are outside Test 1 and 3 positions outside Test 2.
- **The probability (V1 to V4).** It is the frozen candidate's (A0). On the same held-out claims M4-02 found it under-confident and worse
  than the base rate on the Brier score (0.132 against 0.113), and it ranks claims weakly: its mean is 0.753 for fulfilled
  claims and 0.686 for missed ones (`docs/experiments/ms4-heldout.md`). A probability that separates outcomes weakly gives the
  tests little to work with.
- **V5 and V6 on held-out rows.** These use M4-15's probability (`platt`) on 928 claims of four families. Test 1 covers 910 claims,
  on 350 events of 152 companies. Prices end on 2026-09-30, so 12 claims are outside Test 1 and 9 positions outside Test 2, and
  2 capex claims have no CRSP link. Their other limits are in section 9, "What these rows are".
- **What a positive slope would mean.** A company that meets its guidance tends to see its price rise at the release, and a
  model with any skill gives such claims higher probabilities. So a positive slope in Test 1 would say that the model knew, at
  t0, something about the outcome that the price did not yet hold. It would not say why.
- **Overlap.** Several claims share an event (550 claims on 272 events) and holding periods overlap. The company clustering and
  the Newey-West errors are there for this; they are large-sample corrections on a small sample.
- **Choices outside the protocol.** The points section 10 leaves open were fixed by the owner's agent session on development
  rows and read by a second, independent agent session before the held-out run (no error that changes a number; four guards
  added). No teammate has reviewed them.
- **Day 0.** The event is dated by the EDGAR acceptance time. On development rows the mean absolute market-adjusted return is
  6.5% on day 0 against 1.6% to 2.4% on the sessions around it (`docs/evidence/ms4/trading/tests/event_day_check.txt`), so
  day 0 is the session where the price moves. This was not checked on held-out rows.
- **Costs.** Flat, per side, on turnover at the close. Real costs differ by company and by day.

## 8. Variants V5 and V6 on development rows (not evidence)

On 2026-11-29 the owner decided that the other five families count and are recorded separately. V5 runs Test 1 and Test 2 once
per family of M4-15 (revenue, gross margin, capex, non-GAAP, directional, non-numeric), with the probability of M4-15's kept
model (`unified_tpfn35_platt`), that family's own development terciles, and one control (the log of the last quarterly
revenue). The full rule is in the addendum, section 1.

Later the same day the owner asked to try the families together ("合并一下不同类别的试试"). V6 puts the claims of all six families
into one Test 1 and one Test 2, in two forms (addendum, section 3):
- **V6a, one sort:** one regression with V5's control, and one pair of tercile breakpoints for all the claims (0.703506 and
  0.820027).
- **V6b, within family:** an indicator for each family in Test 1, so the slope compares claims of the same family; in Test 2 each
  claim is sorted by its own family's terciles, and all positions are in one portfolio.

Two forms are needed because the families sit at different levels of probability (two thirds of the capex claims are below
0.40, two thirds of the non-numeric claims above 0.72). The one sort therefore puts families, more than claims, into the legs.

**The rows below are development rows.** The code was written and tested on them, and the probabilities are rolling-fold
predictions. A development number can suggest what to look at; it never supports a claim.

![Development rows, not evidence: each family on its own (V5) and all six in one test (V6)](../evidence/ms4/trading/tests/fig_families_development.svg)

Figure 2. V5 and V6 on development rows: Test 1's slope and Test 2's alpha before costs, with 95% intervals. Drawn from
`results_development.json`. The rows "registered" in the tables below are V1 to V4 on the development claims of the frozen
candidate.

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

- **Twelve intervals, one excludes zero:** non-GAAP in Test 1, with a negative slope (-0.40 points per 0.1 of p, -0.66 to
  -0.13). With twelve intervals and no effect anywhere, the chance that at least one excludes zero is close to one half. It is
  a thing to check on held-out rows, not a result.
- **Revenue has opposite signs under V5 and V1 in Test 1** (-0.29 against +0.37). The two probabilities come from different
  models (correlation 0.53), on slightly different claims.
- **Non-numeric claims** are dated by the evidence their verdict cites, a rule that is not in section 10. 199 of the 9,277
  have no Test 1 coverage, and 87 positions end with a delisting (a deal that closes); for 11 of them, all of one company, CRSP
  has no delisting return and the position is held to its last return.
- **V6: pooling makes Test 1 more precise, and its slope is slightly negative.** With 17,939 claims (4,844 events, 289
  companies) the half-width of the interval is 0.17 points per 0.1 of p for V6a and 0.23 for V6b; the most precise single family,
  non-GAAP, has 0.27. The slope is -0.16 (-0.33 to +0.01) for V6a and -0.24 (-0.47 to -0.01, t = -2.08) for V6b: inside a family,
  claims with a higher probability had a slightly lower abnormal return at their release. That is the opposite sign of the
  held-out estimate of V1 (which uses another model's probability, on revenue only), and not what "the probability holds good
  news the price has not taken in" would give. The tests do not say why.
- **V6: pooling does not help Test 2.** The alpha is +1.6% a year for V6a (-13.4% to +16.6%) and +3.1% for V6b (-11.7% to
  +17.9%). The intervals, about 15 points either side, are no narrower than those of the larger families on their own (8.5 for
  non-GAAP, 10.4 for revenue, 14.9 for non-numeric). Pooling lets the same companies enter more times; the daily long-short
  return is not less noisy for it, and the number of days is about the same.
- **How to read V6.** It was added after V5's results were seen, and it is not independent of them: V6b is close to a weighted
  average of the family results, and non-GAAP, whose interval already excluded zero, is one of its two largest families. V5 and
  V6 together give sixteen intervals and two exclude zero, both in Test 1 and both negative. A development result is a thing to
  check on held-out rows, not a result.
- **Their evidence rows** came with the team's held-out read of M4-15's bundle (ADR-0043 item 8, 2026-11-30): section 9.

## 9. Variants V5 and V6 on held-out rows (M4-04.9 (c))

**What ran.** The addendum's section 5 says how these rows were built, before their returns were computed:
- **Decision.** On 2026-11-30 the team made the one held-out evaluation of M4-15's served bundle (`m415_bundle_20261124_r1`; ADR-0043
  item 8, PR #261), and named V5 as a use of its probabilities. V6 uses the same claims and probabilities, on the owner's go-ahead.
- **Probability.** The bundle's probability at t0 of 928 held-out claims: revenue 585, gross margin 71, capex 216, directional 56.
  Non-GAAP and non-numeric have no held-out verdict, so the bundle scored none of their claims and they have no evidence row.
- **Claim terms.** Each claim's target period and guidance filing come from one logged read of the label run, of predicate
  columns only.
- **A0 rows.** 561 of the revenue claims are V1's, and they keep V1's rows.
- **The run.** Once, at 21:06 EST, with `--families-only` (V1 to V4 did not run again). The table is
  `docs/evidence/ms4/trading/families_heldout/events.parquet`; the result file is
  `docs/evidence/ms4/trading/tests/results_heldout_families.json`. The held-out access log had 5 lines before and after the run.
  The one read was at the build, from 4 to 5.

The tables are printed by `tables.py` from that file. Units are as in sections 3 and 4.

Claims

| Rows | Claims | With an event | Test 1 covered | Test 1 not covered | Test 2 held (long + short) | Middle tercile | Test 2 not held | Delisted while held |
|---|---:|---:|---:|---|---:|---:|---|---:|
| V5 capex (`p_families`) | 216 | 215 | 212 | 1 `after_price_end`, 2 `no_permno` | 155 | 58 | 1 `after_price_end`, 1 `no_permno` | 0 |
| V5 directional (`p_families`) | 56 | 55 | 53 | 2 `after_price_end` | 36 | 18 | 1 `after_price_end` | 0 |
| V5 gross_margin (`p_families`) | 71 | 71 | 71 | none | 54 | 17 | none | 0 |
| V5 revenue (`p_families`) | 585 | 583 | 574 | 9 `after_price_end` | 417 | 159 | 7 `after_price_end` | 0 |
| V6a all families, one sort (`p_families`) | 928 | 924 | 910 | 12 `after_price_end`, 2 `no_permno` | 684 | 229 | 9 `after_price_end`, 2 `no_permno` | 0 |
| V6b all families, within family (`p_families`) | 928 | 924 | 910 | 12 `after_price_end`, 2 `no_permno` | 662 | 252 | 9 `after_price_end`, 1 `no_permno` | 0 |

Test 1: CAR over day 0 to day +2 on the probability

| Rows, variant | Claims | Events | Companies | Mean CAR, % | b per 0.1 of p, pp | 95% interval | t | Market-adjusted events |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| V5 capex (`p_families`) | 212 | 106 | 93 | +0.75 | -1.05 | [-2.36, +0.25] | -1.60 | 0 |
| V5 directional (`p_families`) | 53 | 48 | 33 | +1.29 | -2.07 | [-7.18, +3.04] | -0.83 | 0 |
| V5 gross_margin (`p_families`) | 71 | 56 | 19 | +1.05 | -1.86 | [-4.17, +0.45] | -1.69 | 0 |
| V5 revenue (`p_families`) | 574 | 277 | 96 | -0.02 | -0.92 | [-2.40, +0.56] | -1.23 | 0 |
| V6a all families, one sort (`p_families`) | 910 | 350 | 152 | +0.32 | -0.45 | [-0.94, +0.03] | -1.84 | 0 |
| V6b all families, within family (`p_families`) | 910 | 350 | 152 | +0.32 | -1.12 | [-2.37, +0.14] | -1.76 | 0 |

Test 2: long the top tercile, short the bottom one

| Rows, variant | Positions long / short | Days | Mean return, % a year | Alpha, % a year | 95% interval | t |
|---|---:|---:|---:|---:|---|---:|
| V5 capex (`p_families`), gross | 72 / 83 | 400 | -11.73 | -8.09 | [-40.63, +24.44] | -0.49 |
| V5 capex (`p_families`), net of 10 bps | 72 / 83 | 400 | -14.09 | -10.45 | [-43.05, +22.15] | -0.63 |
| V5 directional (`p_families`), gross | 23 / 13 | 412 | -5.09 | +6.32 | [-57.52, +70.16] | +0.19 |
| V5 directional (`p_families`), net of 10 bps | 23 / 13 | 412 | -6.91 | +4.49 | [-59.37, +68.34] | +0.14 |
| V5 gross_margin (`p_families`), gross | 31 / 23 | 392 | +43.53 | +22.18 | [-52.33, +96.69] | +0.58 |
| V5 gross_margin (`p_families`), net of 10 bps | 31 / 23 | 392 | +41.23 | +19.94 | [-54.61, +94.49] | +0.52 |
| V5 revenue (`p_families`), gross | 223 / 194 | 422 | +4.44 | +2.41 | [-24.89, +29.71] | +0.17 |
| V5 revenue (`p_families`), net of 10 bps | 223 / 194 | 422 | +1.54 | -0.50 | [-28.00, +27.00] | -0.04 |
| V6a all families, one sort (`p_families`), gross | 256 / 428 | 433 | -3.49 | -3.08 | [-25.63, +19.47] | -0.27 |
| V6a all families, one sort (`p_families`), net of 10 bps | 256 / 428 | 433 | -6.46 | -6.05 | [-28.74, +16.63] | -0.52 |
| V6b all families, within family (`p_families`), gross | 349 / 313 | 423 | -0.16 | -0.90 | [-25.10, +23.30] | -0.07 |
| V6b all families, within family (`p_families`), net of 10 bps | 349 / 313 | 423 | -3.10 | -3.84 | [-28.31, +20.62] | -0.31 |

Portfolios

| Rows | First day | Last day | Days with both legs | Long only | Short only | Mean positions long / short | Mean daily turnover long / short | Median holding sessions |
|---|---|---|---:|---:|---:|---:|---:|---:|
| V5 capex (`p_families`) | 2025-01-21 | 2026-08-24 | 398 | 0 | 1 | 18.3 / 47.8 | 0.052 / 0.041 | 196 |
| V5 directional (`p_families`) | 2025-01-07 | 2026-08-28 | 391 | 5 | 15 | 5.5 / 5.1 | 0.041 / 0.031 | 72 |
| V5 gross_margin (`p_families`) | 2025-01-24 | 2026-08-17 | 381 | 6 | 4 | 5.1 / 10.3 | 0.057 / 0.034 | 66 |
| V5 revenue (`p_families`) | 2025-01-08 | 2026-09-15 | 408 | 5 | 8 | 34.2 / 82.6 | 0.067 / 0.048 | 68 |
| V6a all families, one sort (`p_families`) | 2025-01-07 | 2026-09-29 | 413 | 0 | 19 | 39.4 / 174.2 | 0.065 / 0.053 | 78 |
| V6b all families, within family (`p_families`) | 2025-01-07 | 2026-09-15 | 408 | 5 | 9 | 61.6 / 142.1 | 0.064 / 0.053 | 76 |

![Held-out rows: V5 and V6, every estimate with its 95% interval](../evidence/ms4/trading/tests/fig_families_heldout.svg)

Figure 3. V5 and V6 on the held-out rows, before costs, each estimate with its 95% interval. Drawn from
`results_heldout_families.json` by `docs/evidence/ms4/trading/tests/figures.py`.

**Reading**
- **None of the twelve intervals excludes zero.** By chance alone about one in twenty would.
- **Every Test 1 slope is negative.** The pooled forms come closest to zero being excluded: -0.45 (t -1.84) with one sort and
  -1.12 (t -1.76) within family. They have the sign of the development rows (-0.16 and -0.24, section 8). They are not
  independent tests: V6 is close to a weighted average of V5, and revenue is most of its claims. With M4-15's probability, a
  higher probability did not go with a higher abnormal return at the release.
- **Revenue, two probabilities.** V5's revenue rows are mostly V1's claims: 561 of them have both probabilities, with correlation
  0.48 (rank 0.58).
  - The registered probability gives +1.03 (-0.36 to +2.42) on the 550 of them that have prices.
  - M4-15's gives -0.92 (-2.40 to +0.56) on 574 claims: those 550 and 24 that A0 did not score.
  - Neither interval excludes zero, and each model has the sign it had on development rows (+0.37 and -0.29, section 8). So the two
    probabilities give opposite signs on nearly the same claims, and neither sign can be read as a finding about returns.
  - Whether the two slopes differ from each other was not tested: that needs the per-claim CARs of both regressions.
- **Capex.** It is the one family where the bundle beat its base rate on held-out claims (PR #261: Brier -0.025, interval
  -0.045 to -0.006). Its Test 1 slope is -1.05 (-2.36 to +0.25) and its Test 2 alpha -8.1% a year (-40.6% to +24.4%). Separating
  capex outcomes better than a base rate did not turn into returns. Under V6a all held-out capex claims with an event are in the
  short leg, because their probabilities sit below the pooled breakpoints. The one sort sorts families more than claims, as
  section 8 says.
- **Test 2 says little.** The alphas run from -8.1% to +22.2% a year.
  - Half-widths of their intervals, in points: revenue 27.3, gross margin 74.5, capex 32.5, directional 63.8, V6 22.5 and 24.2.
  - The addendum expected at least 19% for revenue, 37% to 42% for the other three and 29% for V6. Revenue is above its bound.
    Gross margin and directional are 1.5 to 1.8 times wider than expected. Capex and V6 are narrower, so the scaling was not a
    lower bound.
  - Gross margin is the widest: 54 positions (31 long, 23 short).
- **Precision against the expectation.** Test 1 half-widths per 0.1 of p (expected in brackets): revenue 1.48 (1.0), gross
  margin 2.31 (2.6), capex 1.30 (1.5), directional 5.11 (2.4), V6 0.49 and 1.25 (0.8 to 1.0). Directional is the widest in Test 1:
  53 claims, 33 companies.
- **What these rows are.**
  - They are the claims whose verdict was decided: the bundle's evaluation scored only those, as M4-02 did for V1. Test 2 is
    therefore a test of the probability on these claims, not a strategy that could have run at t0.
  - One directional claim has no window and no target period, so it is counted, not used (addendum, section 5).
  - The size control is known by date, as for every other row.

## 10. Not done

- **Non-GAAP and non-numeric on held-out rows.** Their readers (M4-12, M4-13) ran on development claims only, so no held-out verdict
  exists and the bundle scored none of their claims. A held-out row of theirs would need those readers to run on held-out claims and
  a new decision.
- **Another calibration of M4-15's model.** M4-04 reads `platt`, the one M4-15 kept. The choice is not neutral (67% to 86% of
  the claims are in the same pooled tercile under the other three; `docs/evidence/ms4/trading/calibrations.txt`). Another
  calibration would be another variant, appended before it runs.
- **A second run on later prices.** The protocol allows it: "a snapshot stored after the first trading run gives a second run
  reported next to the first, never a replacement". The claims past 2026-09-30 (9 of V1; 12 of V5 and V6 in Test 1), and claims
  resolved later, would enter. No such snapshot is stored and no such run is planned.
- **Anything not registered:** value weights, other windows, other sorts, other cost models. None was run as a test or on held-out
  rows. On development rows only, M4-04.10 searched other holding windows, quintile and decile sorts, a 10 bps cost and combinations
  of the probabilities of one t0 (`docs/experiments/ms4-trading-exploration.md`; addendum, section 4). That search is not a variant
  and never evidence: the one strategy in its corrected family did not replicate (t -0.20).
- **A chart of the portfolio's daily return.** The daily series is derived from licensed CRSP rows and stays local.

## 11. Disclosures (protocol section 11)

- Not investment advice. A guidance miss is not an accusation of bad faith.
- Held-out claims and their verdicts are public in the app (ADR-0025). The frozen candidate's held-out probabilities were
  scored against outcomes in M4-02 (2026-11-25) before this run; they were joined to returns here for the first time, under
  rules frozen on 2026-11-24.
- CRSP data is licensed (ADR-0003). Only derived statistics are published here: coefficients, intervals and counts. Per-claim
  abnormal returns and the daily portfolio returns stay in the gitignored `ingest_outputs/trading_local/`.
- No held-out label row was read by the tests: they need a probability, an event and returns, not a verdict. The held-out
  access log had 4 lines before and after the run.
- A second agent session reviewed the code before the held-out run; no teammate has.
- **V5 and V6 (2026-11-30).**
  - Their held-out rows needed one read of the label run, of predicate columns only, at the build of their table. The access
    log went from 4 to 5 lines then and stayed at 5 through the run.
  - The bundle's held-out scores of these claims (PR #261) were public before the run.
  - Seven agents (three reviewers, each finding checked by a second agent) reviewed the code, the table and the addendum's
    section 5 before the run, read-only. They found nothing blocking, and every correction was made before the run. After the
    run, a second check of the write-up against the result files corrected the wording of section 9 and the summary. No teammate
    has reviewed them.

## 12. Commands and provenance

| Item | Value |
|---|---|
| Held-out result | `docs/evidence/ms4/trading/tests/results_heldout.json`, sha256 `7ef4810589c5c30e838d8e3c4b5873c7b69936df0af81e9a1ac4b5ae733fd506`; run once on 2026-11-29 20:42 EST; committed as written (`8fbc1bcc`) before its numbers were read |
| Development result | `docs/evidence/ms4/trading/tests/results_development.json`, sha256 `aa825d95aac0077b317d60d4e006c10caa566681a2b4e742dadb12e1c36d269b`; byte-identical on a rerun of the same commit. Rewritten on 2026-11-29 with V6; its `registered` and `families` blocks are those of the first file (`47ce9ed7...`, code `0a0e8666`) |
| Code | `src/eval/trading_tests.py` at `e1ca4fa7` (held-out run) and `494c7534` (development run, with V6). V6 adds a block of results and changes no earlier number |
| Event table | `docs/evidence/ms4/trading/events.parquet`, sha256 `40131d5a...`; manifest `7105c521...` |
| Probability | the frozen run `m401_A0_frozen_20261123_r1`; label run `labels_20261123_r2` (history of development claims only); processed run `proc_20261122_r1` |
| Prices and factors | local copies of `raw/crsp/` (folders 2026-10-14, 2026-10-30, 2026-11-18; the newest row of each day) and of `raw/kenfrench/factors-daily/2026-11-24/` |
| Held-out access log | 4 lines before, 4 after |
| Held-out result, V5 and V6 | `docs/evidence/ms4/trading/tests/results_heldout_families.json`, sha256 `0c505469a8a1548b530c6e5c000765b7d596a19178078f3160cd1bc4394bfcf4`; run once on 2026-11-30 21:06 EST with `--families-only`; committed as written (`973197e6`) |
| Their code and table | `src/eval/trading_tests.py` at `d23c614e`; `docs/evidence/ms4/trading/families_heldout/events.parquet`, sha256 `06234e32...` (manifest `62d748a2...`), built at `56e29056` |
| Their probability | `docs/evidence/ms4/heldout_m415/unified/predictions.parquet` (`p_fulfilled`; protocol `m415_heldout_v1`, sha256 `4251978c...`); access log 5 lines before and after the run (the build's read made it 5) |

```
python3 docs/evidence/ms4/trading/tests/tables.py docs/evidence/ms4/trading/tests/results_heldout.json
python3 docs/evidence/ms4/trading/tests/tables.py docs/evidence/ms4/trading/tests/results_development.json
python3 docs/evidence/ms4/trading/tests/tables.py docs/evidence/ms4/trading/tests/results_heldout_families.json
uv run --project src/eval --frozen --with matplotlib==3.11.2 python docs/evidence/ms4/trading/tests/figures.py
uv run --project src/eval --frozen pytest tests/eval -q
```

The first three print every table of this report from the result files; `tests/eval/test_trading_report.py` holds the report to
them. The fourth redraws the three figures from the same files. None of them needs the licensed data. The development run itself
is reproduced with the command in `docs/evidence/ms4/trading/tests/README.md`; the held-out run is not rerun.

## 13. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-11-29 | juyuanjuyuan (owner; agent session) | First version | M4-04.8, after the one held-out run of V1 to V4 |
| 2026-11-29 | juyuanjuyuan (owner; agent session) | Variant V6 (the six families in one test) on development rows: summary, sections 1, 5, 8, 9 and 11, Figure 2 | The owner's "合并一下不同类别的试试" (M4-04.9); V6 is appended in the addendum, section 3 |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | V5 and V6 on held-out rows (M4-04.9 (c)): status, summary, sections 1, 5 and 8, new section 9 with Figure 3, Not done, Disclosures, provenance; sections 9 to 12 renumbered 10 to 13 | The team's held-out read of M4-15's bundle (ADR-0043 item 8, PR #261) and the owner's "你看看可以继续"; the one run of 2026-11-30 |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | After an independent check of the write-up: the rows behind V1's +1.03 (550) and V5's -0.92 (574) named; "the sign is noise" and "no sign that the probability predicts abnormal returns" replaced by what the intervals support; V5's registration time (before the run of V1 to V4); Test 2 widths and the widest family; section 7 for V5 and V6; section 10 on the M4-04.10 exploration | A read-only check of every number and claim against the result files (25 agents, each finding checked by a second) |
