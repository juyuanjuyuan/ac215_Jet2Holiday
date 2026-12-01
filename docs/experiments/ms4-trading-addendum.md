# MS4 trading test: addendum to the pre-registration (protocol section 10)

Owner: juyuanjuyuan. Plan: `docs/plans/milestone4/04-trading-backtest.md` (M4-04). Protocol: `docs/experiments/ms4-heldout-protocol.md`,
section 10 (frozen 2026-11-24). Code: `src/eval/trading_tests.py`. Work log: `docs/worklog/juyuanjuyuan/1129.md`, `1130.md`.

Not investment advice. A guidance miss is not an accusation of bad faith.

**Why this is a separate file.** Section 10 says "a variant added later is appended to this list before it runs and never replaces
one". The protocol document itself cannot change any more: its sha256 is in the run records of the three held-out candidates
(`docs/evidence/ms4/heldout/*/run.json`, `doc_sha256`), and `tests/eval/test_heldout.py` holds the document to it. What section 10
calls "appended to this list" is therefore appended here. Sections 1 to 3 are read as part of section 10; nothing in them changes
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

## 3. Variant V6: the six families in one test

Appended 2026-11-29 22:47 EST, before its code existed, on the owner's decision "合并一下不同类别的试试" (M4-04.9). **It was appended
after results had been seen:** the development results of V5 and the held-out results of V1 to V4 (`docs/experiments/ms4-trading.md`).
No return of a held-out claim of the other five families has been computed, so the evidence rows of V6 are unseen.

V6 adds to V1 to V5 and replaces none. Its rows are the claims of V5: every claim with the probability of M4-15's kept model
(`unified_tpfn35_platt`), with V5's event rules. It has two forms. Both run and both are reported.

- **V6a, one sort.** Test 1 as V5 (Z = the log of the last first-reported quarterly revenue) on the claims of all six families
  together. Test 2 with one pair of tercile breakpoints: those of the development probabilities of all six families together
  (0.703506 and 0.820027 in the event table's manifest).
- **V6b, within family.** Test 1 with an indicator for each family next to Z, so that b compares claims of the same family.
  Test 2 with each claim sorted by its own family's development terciles (the breakpoints of V5), and all positions in one
  portfolio.
- **Why two forms.** The families sit at different levels of probability: two thirds of the capex claims are below 0.40 and two
  thirds of the non-numeric claims are above 0.72. The one sort of V6a therefore puts families, more than claims, into the legs.
  V6b is the test of the probability itself on all the claims. V6a is reported because it is what "pooled" first means.
- **Rules that stay:** one row and one position per claim, errors clustered by company, the factor models, the cost model, the
  delisting rule. A release that resolves claims of several families enters once per claim, and a company can be in both legs on
  the same day.
- **Reading:** four more intervals (two forms, two tests), reported unadjusted next to the twelve of V5. They are not independent
  of V5: V6b is close to a weighted average of the family results.
- **Evidence rows:** as for V5, only claims issued from 2025-01-01, after the held-out read that ADR-0043 item 8 reserves. Until
  then V6 has development results only, and a development result is never evidence.

## 4. Exploration on development rows (not a variant)

Appended 2026-11-30, before its code existed, on the owner's words "可以尝试用t0出现的多个概率来做线性回归或是更多样的方式来预测
你可以自主继续选择更多样的策略来实验" (M4-04.10). This section is not read as part of section 10 and registers nothing.

- A search over many strategies runs on development rows only. Its design, written before any strategy ran, is
  `docs/experiments/ms4-trading-exploration.md`: the claims issued to 2022-12-31 are searched with nothing later than
  2022-12-30, what the search could not see (outcomes and sessions of 2023 and 2024) is kept back for one batch of runs, every
  strategy tried is counted and reported, and the strategies confirmed are corrected for the length of their list.
- It has run (2026-11-30): three rounds, 30 families, 138 strategy files; one strategy reached the batch's corrected family and
  did not replicate; the owner's regression on the probabilities of one t0 showed nothing in the search or in the batch. The
  results are in section 7 of that document.
- No result of it is evidence, whatever it shows, and none of it changes V1 to V6.
- No held-out row is read by it.
- A strategy from it that should be tested on evidence rows is appended here as a variant, with its full specification, before it
  runs there, with the statement that it was chosen after development results were seen. The held-out read it needs is the one
  ADR-0043 item 8 reserves for a team decision.

## 5. The held-out rows of V5 and V6, as implemented (M4-04.9 (c))

Written 2026-11-30 (20:51 EST, commit `a8b79860`), after the event table with these rows was built (dates and coverage only) and
before any return of a held-out claim of these families was computed; corrected before the run after an independent review
(21:05 EST, commit `d23c614e`). The run followed at 21:06 (commit `973197e6`). Sections 1 and 3 do not change; this section says what their "evidence rows" are now that the held-out read exists.

- **The decision.** The team's decision of ADR-0043 item 8 (amendment of 2026-11-30, PR #261) made the one held-out evaluation of
  M4-15's served bundle and names variant V5 of this test as a use of its probabilities. V6 (section 3, registered in PR #252, not
  yet merged) uses the same claims and probabilities and needs no further read; it runs on the owner's go-ahead, not on a team
  decision that names it. The owner, the same day, after PR #261: "你看看可以继续".
- **The probability.** `p_fulfilled` of `docs/evidence/ms4/heldout_m415/unified/predictions.parquet` (protocol `m415_heldout_v1`,
  attempt 1; sha256 `4251978c813d…` as its `run.json` records): the bundle's probability at t0 of 928 held-out claims. Only the
  claim id, CIK, family, t0 date and that probability are read from the file.
- **Four families, not six.** Revenue 585 claims, gross margin 71, capex 216, directional 56. M4-12's and M4-13's readers ran on
  development claims only, so non-GAAP and non-numeric have no held-out verdict, the bundle scored none of their claims, and they
  have no evidence row. V5 therefore has four families with evidence rows; V6 holds those four. V6a keeps its registered breakpoints
  (the development probabilities of all six families together, 0.703506 and 0.820027); V6b has indicators for gross margin, capex
  and directional (revenue is the base).
- **Which claims.** The bundle's evaluation scored only claims whose verdict was decided (fulfilled, not fulfilled or withdrawn),
  so these rows, like V1 to V4's, are chosen by an outcome status a trader at t0 could not know. Test 2 is therefore a test of the
  probability on these claims, not a strategy that could have been run at t0. PR #261's scores of these claims were public when this
  section was written.
- **The predicates.** The file holds no target period or guidance filing, so each claim's predicate comes from the label run of the
  freeze (`labels_20261123_r2`, the sha256 the bundle's evaluation read) in one final-evaluation read of predicate columns
  (`src/eval/trading_events.py`, `heldout_family_claims`; logged on 2026-12-01 01:48:49 UTC). No verdict, realized value or outcome
  date is kept. They are mapped as the development rows of the same family: a directional claim by its window, without bounds;
  the filing that first reported the fact (the fallback of section 10 when there is no earnings 8-K) from the label run for
  revenue, gross margin and capex. One difference: a development directional claim without a window falls back to its target
  period (1 of 320 development directional claims, which then had no resolving release); the held-out mapping takes the window
  only. One held-out directional claim (quantity `window_4q_yoy_pct`) has no window, so it has no target period
  (`no_target_period`) and is counted, not used. Whether the fallback would have given it a period was not checked: that needs a
  second held-out read.
- **One row per claim.** 561 of the 585 revenue claims are A0's held-out claims (V1 to V4). Each keeps A0's row and gains the
  bundle's probability; every other field is equal, and the fact filing of the processed run that A0's rows use equals the label
  run's on 559 of 559 compared. Every development row and every A0 row of the table V1 to V4 ran on is unchanged
  (`tests/eval/test_trading_events.py`). The table: `docs/evidence/ms4/trading/families_heldout/`.
- **Events.** With a resolving release: revenue 583, gross margin 71, capex 215 (212 by an earnings 8-K, 3 by the fact filing),
  directional 55: 924 of 928 (without one: 2 revenue and 1 capex without a resolving release, the directional claim above). With
  the returns Test 1 needs: 574, 71, 212 and 53 (910 claims). Of the others, 12 have their day +2 after the price files end
  (2026-09-30) and 2 capex claims have no CRSP link: they are counted, not used.
- **The control.** Z is the log of the last quarterly revenue first reported by t0, by date: a quarter first reported on the t0
  date counts even when its filing was accepted after the guidance filing that day. V1 to V4 and the development rows use the
  same rule; it is not changed before the run.
- **The run.** `python -m src.eval.trading_tests --split heldout --families-only --out docs/evidence/ms4/trading/tests` once (the
  run-once check is the results file under `--out`), on committed code and the committed table:
  V5 and V6 only, written to `docs/evidence/ms4/trading/tests/results_heldout_families.json`; it refuses to run when that file
  exists. V1 to V4 do not run again. On development rows the same command reproduces the committed V5 and V6 development results
  exactly.
- **Reading.** Four families and two tests give eight intervals for V5, and V6 four more (two forms, two tests): twelve intervals,
  unadjusted. By chance alone about one in twenty excludes zero. V5's revenue rows are mostly V1's claims, whose held-out result was
  seen, so it is not an independent test of revenue.
- **Expected widths**, from the development standard errors scaled by the counts (Test 1, by claims; Test 2, by days, a lower
  bound because the held-out legs are thinner): Test 1 half-width per 0.1 of p about 1.0 point (revenue), 2.6 (gross margin),
  1.5 (capex), 2.4 (directional), 0.8 to 1.0 (V6); Test 2 alpha half-width at least 19% a year (revenue), 37% to 42% (the other
  three), 29% (V6). Only effects of about these sizes can be told from zero.

## 6. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-11-29 | juyuanjuyuan (owner; agent session) | First version: V5 (section 1) and the implementation table (section 2) | The owner's decision that the other five families count and are recorded separately; the protocol document's hash is pinned, so the list of section 10 continues here |
| 2026-11-29 | juyuanjuyuan (owner; agent session) | Section 3: variant V6, the six families in one test, in two forms (one sort; within family). The change log is now section 4 | The owner's decision "合并一下不同类别的试试", after the per-family development results of V5 and the held-out result of V1 to V4 were seen; appended before the code and before any run |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Section 4: an exploration on development rows is declared, as not a variant. The change log is now section 5 | The owner's request to try combinations of the probabilities of a t0 and other strategies; written before the code and before any run, so that no result of it can be read as a registered variant |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Section 4: the kept-back part is what the search could not see (outcomes and sessions of 2023 and 2024), as the design was rewritten before any run; a line says the exploration has run and where its results are | The first bullet still described the earlier split by issue date |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Section 5: the held-out rows of V5 and V6, as implemented (the bundle's probabilities of PR #261, four families, the predicates from one logged read, one row per claim, the one run, the expected widths). The change log is now section 6 | The team's decision of ADR-0043 item 8 (2026-11-30) and the owner's "你看看可以继续"; written after the table's dates and coverage were built and before any held-out return of these families was computed |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Section 5 corrected before the run: V6 runs on the owner's go-ahead (the team decision names V5); the rows are chosen by a decided verdict; one held-out directional claim has no window and no fallback period; the control's date rule; the four claims without an event; the run's `--out`; V6b's three indicators; the Test 2 widths | An independent review of the code, the table and this section before the run (three reviewers, each finding checked by a second; none blocking) |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Section 5, after the run: the approximate times replaced by the commit times (written `a8b79860` 20:51 EST, corrected `d23c614e` 21:05 EST) and a line that the run followed at 21:06 (`973197e6`); no rule, row or specification changed | The earlier "about 21:45 EST" put the pre-run correction after the 21:06 run; the commit times are the record |
