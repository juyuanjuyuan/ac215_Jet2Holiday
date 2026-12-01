# MS4 trading test: addendum to the pre-registration (protocol section 10)

Owner: juyuanjuyuan. Plan: `docs/plans/milestone4/04-trading-backtest.md` (M4-04). Protocol: `docs/experiments/ms4-heldout-protocol.md`,
section 10 (frozen 2026-11-24). Code: `src/eval/trading_tests.py`. Work log: `docs/worklog/juyuanjuyuan/1129.md`.

Not investment advice. A guidance miss is not an accusation of bad faith.

**Why this is a separate file.** Section 10 says "a variant added later is appended to this list before it runs and never replaces
one". The protocol document itself cannot change any more: its sha256 is in the run records of the three held-out candidates
(`docs/evidence/ms4/heldout/*/run.json`, `doc_sha256`), and `tests/eval/test_heldout.py` holds the document to it. What section 10
calls "appended to this list" is therefore appended here. Sections 1 and 2 are read as part of section 10; nothing in them changes
V1 to V4 or any other section of the protocol.

## 1. Variant V5: each scored family on its own

Appended 2026-11-29, before any return was joined to a row, on the owner's decision "这五类的结果也要算 分别记录就好了" (M4-04.9).
First committed as an edit of section 10 (commit `affe8357`, 2026-11-29 20:13 EST, when `src/eval/trading_tests.py` did not exist)
and moved here with the same text when the pinned hash was found.

V5 adds to V1 to V4 and replaces none. Test 1 and Test 2 run once per family of M4-15 (revenue, gross margin, capex, non-GAAP,
directional, non-numeric) and are reported per family with n; no number pools families.

- **Probability:** p(fulfilled) of M4-15's kept model, the unified TabPFN 3.5 model with one Platt map (`unified_tpfn35_platt`,
  ADR-0043 as amended on 2026-11-24). Development claims: its rolling-fold probability (`p_families` of the event table). Claims
  issued from 2025-01-01: the probability the served bundle `m415_bundle_20261124_r1` gives the claim at t0. Revenue under V5 is
  therefore another probability than under V1, on M4-15's revenue claims.
- **Resolving release:** for the five families with a target period, the rule of section 10; a non-GAAP claim without an earnings
  8-K takes the release M4-12 read, and capex is dated by the earnings release although its fact is often first in the 10-Q or 10-K.
  For a non-numeric claim, the evidence its verdict cites: the acceptance time of that SEC filing, or, for a web page or a filing the
  processed run does not hold, its date (day 0 is that date when it is a session, else the next session). That event is found by the
  reader that set the verdict; it is disclosed with the family's result.
- **Test 1:** as V1, with Z = the log of the last first-reported quarterly revenue (the one control that exists for every family).
- **Test 2:** as V1, with the tercile breakpoints of that family's development probabilities.
- **Reading:** six families and two tests give twelve intervals, reported unadjusted; by chance alone about one in twenty excludes
  zero.
- **Evidence rows:** only claims issued from 2025-01-01. For the families other than revenue under V1 they need a held-out read that
  ADR-0043 item 8 reserves (its own freeze and a team decision). Until that read, V5 has development results only, and a development
  result is never evidence.

## 2. What section 10 leaves open, as implemented

Fixed on development rows on 2026-11-29, before the held-out run of V1 to V4; the held-out result names the code commit. None of
these changes a registered rule; each is a choice a reader could have made differently, so each is stated.

| Section 10 says | Implemented as |
|---|---|
| "abnormal return = return minus the Fama-French 3-factor expected return with betas estimated on days [-250, -30]" | The factor model with its intercept: AR = (r - rf) - (a + b'F), a and b by least squares on the returns of that window. V2 (market-adjusted): AR = r - (Mkt-RF + RF). The CAR is the sum of the three daily abnormal returns |
| "Z = claim kind, guidance range width, log of the last first-reported quarterly revenue, and the company's track-record mean surprise (all known at t0)" | The frozen candidate's own features (`src/predict/features.py`): the quantity (`yoy_pct` against `level`), `range_width`, `log_revenue_q`, `track_mean_surprise`. The track record of a held-out claim is built from development claims only, as the candidate's scorer builds it. A missing control is 0 with an indicator column; a column that adds nothing to those before it is left out and named |
| "standard errors clustered by company; b with its 95% interval, two-sided" | The sandwich estimator with the factor G/(G-1) x (N-1)/(N-K); the interval uses Student's t with G-1 degrees of freedom. One row per claim, so an event with several claims enters several times and the clustering carries it |
| "Long the top tercile, short the bottom, equal-weighted, daily calendar-time returns (an empty leg holds cash)" | One position per claim; a leg weights the positions open that day equally; an empty leg earns the risk-free rate; the days run from the first entry to the last exit. Long above the high breakpoint, short at or below the low one |
| "turnover; returns gross and net of a flat 10 bps per side" | Trades are at the close. A leg's turnover on a day is the sum of the absolute weight changes between the positions of that day and of the next (entries, exits, and the re-weighting of the positions that stay; drift inside the day is ignored). The cost is 10 bps times that sum, for each leg |
| "Alpha from daily long-short returns on FF3 plus momentum, Newey-West standard errors with 5 lags" | Least squares of the daily long-short return on the factors; Bartlett weights, 5 lags, no small-sample factor, normal interval. V4 uses the five factors of the FF5 file plus momentum. Annualised figures multiply by 252 |
| "a delisting return is used when a company delists inside a holding window" | CRSP's daily return of the delisting day includes the delisting return (`dlydelflg` Y). A position earns the daily returns through the company's last day and leaves its leg after it. A company whose last day has no return in CRSP is held to its last return and counted |

## 3. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-11-29 | juyuanjuyuan (owner; agent session) | First version: V5 (section 1) and the implementation table (section 2) | The owner's decision that the other five families count and are recorded separately; the protocol document's hash is pinned, so the list of section 10 continues here |
