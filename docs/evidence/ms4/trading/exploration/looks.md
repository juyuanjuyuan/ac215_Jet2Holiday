# Looks at search rows outside the trial log (M4-04.10)

Rule 10 of `docs/experiments/ms4-trading-exploration.md`: every statistic computed on search rows outside the `search` command is
listed here by whoever computed it. They count as things seen, next to the trial log. Search rows only (claims issued to
2022-12-31, data to 2022-12-30); nothing here is evidence.

## 2026-11-30, the five reviewers of the lab (before any strategy ran)

**Reviewer of the statistical design.** Company-clustered t of the slope of the release's abnormal return on a signal, search rows:

| Signal | t |
|---|---:|
| trailing 20-session market return before entry | -2.60 |
| reference z-score (p within family, against earlier claims) | -1.18 |
| p with family indicators | -1.21 |
| 60-session momentum | -1.17 |
| revision of the company's mean p | -1.06 |
| company-day mean of p | -0.93 |
| horizon | +0.87 |
| number of claims | +0.78 |
| raw p | -0.66 |
| base-rate probability | +0.46 |
| entry-day abnormal return | -0.14 |

V5's specification on search rows only, pp per 0.1 of p (t, n): revenue -0.60 (-1.43, 1,597); gross margin +0.68 (0.68, 167);
capex -0.79 (-1.43, 666); non-GAAP -0.52 (-1.68, 2,670); directional +1.16 (1.39, 204); non-numeric +0.01 (0.03, 6,088).

Slope of the abnormal return on the verdict itself, per standard deviation of the verdict: pooled +0.05 pp (t 0.2); revenue
+0.77 (2.2); non-GAAP +0.56 (1.5); gross margin +0.75 (0.8); directional +0.50 (0.7); capex -0.26 (-0.5); non-numeric -0.38 (-1.3).

Alphas, % a year (standard error): claims held 20 sessions -5.2 (16.8); company-days to the first release +1.6 (3.5); company-days
20 sessions +16.5 (12.8); company-days 60 sessions +1.7 (4.5). Three families of placebo signals, for the size of the tests.

**Reviewer of the probabilities.** 60-session three-factor drift after t0 of company-days with a non-numeric statement: +0.5%
where at least one statement is a lab row (n 2,616) and -1.0% where none is (n 1,649), slope t 2.0 (the row-membership effect of
section 2, item 2).

**Reviewer as an author (dry run).** Four strategies written from the guide and run in search mode with a trial log of their own:
a company-day walk-forward regression on per-family probabilities, a 20-session alpha on a composite z-score, a claim-level
model through `walk_forward`, and a monthly rebalance on open claims (gross alpha +1.75% a year). Their statistics are in the
reviewer's scratch trial log, not in `trials.jsonl`.

**Reviewer of the numbers and reviewer of look-ahead.** Recomputations of the reference strategy and of deliberately wrong
strategies (an in-sample fit: t 12.1 in search mode) to test the lab; no new signal.

## Second review of the lab (2026-11-30, three reviewers, before any strategy ran)

All on search rows, through the `search` command with scratch trial logs of their own (not `trials.jsonl`), unless said
otherwise. Slopes in pp of the outcome per standard deviation of the signal (t, n); alphas in % a year (t, sessions).

**Honest files, written to test the lab and the guide.**

| What | Result |
|---|---|
| Reference z-score, the slope of the release return (with the size control) | -0.26 (t -1.18, n 11,058); without the control -0.33 (t -1.15); by family: revenue -0.66 (t -1.65), non-GAAP -0.55 (t -1.39), capex -0.43 (t -0.85), non-numeric -0.14 (t -0.32) |
| Reference z-score, long-short to the release | +0.65% (t 0.13, 986) |
| Company-day least squares of the first release's return on the six family means of `p`, yearly walk-forward: a missing family filled with 0 | -0.07 (t -0.34, n 2,565); long-short to the first release +5.6% (t 1.30, 719) |
| The same, a missing family filled with the training mean | -0.38 (t -1.68, n 2,565); long-short +1.8% (t 0.32, 726) |
| The same, with missing-family indicators | -0.39 (t -2.04, n 2,565); long-short +3.5% (t 0.74, 727) |
| Revision of the company's mean `p` | +0.09 (t 0.49, n 3,376) |
| Composite of within-family z-scores per company-day, held 20 sessions | +11.6% (t 1.23; 505 sessions counted, 477 dropped); net of 10 bps +1.4%; its slope on the 20-session drift +0.25 (t 1.24, n 4,160) |
| `p` minus the company's public fulfilment rate, 20-session drift | -0.14 (t -0.59, n 9,687); `p` alone +0.06 (t 0.35); the rate alone +0.20 (t 0.74); against the release return -0.38 (t -1.13, n 8,006) |
| Company-demeaned `p`, the release return | -0.21 (t -1.26, n 9,567); long-short -4.1% (t -1.07, 928) |
| Monthly terciles of a company score | -3.4% (t -0.78, 987); the next month's return on the score +0.09 (t 0.75, n 9,002) |
| Monthly rebalance on the mean `p` of a company's open claims | +2.9% (t 0.68, 926) |
| Verdict minus `p`, the three-factor return of sessions 1 to 20 after the verdict was known | -0.79 (t -3.52, n 11,290) |
| LightGBM on `p`, `m_b0`, `m_pool`, `m_fam`, size: yearly | -0.20 (t -0.89, n 7,710); long-short -0.4% (t -0.10); quarterly -0.09 (t -0.24, n 9,406) |
| Quarterly ridge; monthly random forest; logistic regression of the verdict on `p`, `m_b0`, `m_pool` | -0.07 (t -0.35, n 8,407); -0.11 (t -0.29, n 7,424); -0.42 (t -1.27, n 7,710) |
| Reference z-score, 20-session drift after entry | -0.00 (t -0.01, n 13,588); long-short held 20 sessions -13.0% (t -0.75, 826) |
| The market's three-session reaction against the first release's return | -0.18 (t -0.69, n 3,645) |
| An arbitrary 40-position portfolio and a 12-company monthly roll, no signal, to test the alpha's arithmetic | -9.7% (t -0.45) with no minimum of positions |

**Deliberately wrong files** (a statistic over the issue year or month, the row's own outcome, a wrong public day, the lab's
extent in a signal, an exit day taken from the outcome, a changed result): 41 files, meaningless as signals, with t up to 12.2;
they are in the reviewers' scratch folders and were rerun on the changed lab for their look-ahead result only (all now fail the
check or are stopped, except three that the lab now makes honest by emptying what was not yet public, one noise signal and one
that the check cannot see: information of the company-day used at a claim's own entry day).

**Counts and comparisons without a statistic of a return**: recomputations of `pit_history`, `events()` and `lab.cars` against
brute force; counts of rows by date columns; look-ahead counts of probe files at several pairs of cuts.

The verdict-surprise line (t -3.52) is the only one of these with |t| above 3. It was seen before the search by a reviewer and
by the author of this file; a strategy of that family is still searched and confirmed like any other, and this note is where
the earlier look is recorded.

## After the search (2026-11-30)

**Re-runs before the batch** (author `rerun_before_batch` in `trials.jsonl`; no new statistic). On the lab before round 3
(version 450f9db92a0dea2a): `linreg_event_ols`, `verdict2_nonheadline_base_rate`, `guidrev_capex_sign_drift`,
`ref_claim_p_within_family`, `placebo_claim_random`, `placebo_event_random_alpha`. On the final lab (ca3ff6c44e88e997, after
round 3): `verdict2_nonheadline_base_rate`, `linreg_event_ols`, `react_priced_in`, `ref_claim_p_within_family`,
`placebo_claim_random`, `placebo_event_random_alpha`. Each gave its logged primary to every printed digit and passed the
look-ahead check. (Corrected after the batch: this paragraph first called the earlier lab the final one.)

**Reviewers' runs** (authors `review_<family>`): five search runs of kept files by the reviewers of the three rounds (round 3:
`review_react`, `react_priced_in`), each repeating a logged primary.

**The closing review** read the logged records of the eight primaries with |t| of 2 or more (`trials --name`) and ran nothing.

**`check`** on a full cache rebuilt into a separate folder, then deleted: V6b reproduced; no outcome statistic of a strategy
was computed.

## After the confirmation batch (2026-11-30)

Two independent agents checked the opened ledger; neither ran `confirm` or `report`, and nothing in the repository or the cache
was changed by them.

**Recomputation** of the confirmation and search estimates of `verdict2_nonheadline_base_rate` and `ref_claim_p_within_family` from
the full cache with code written apart from the lab: agreement to ten significant digits.

**Reading**: every one-sided p, Holm and BH value, every rule-8 flag (both clauses, all six rows), every report cell, the six file
hashes and the trial table recomputed from the ledger and `trials.jsonl`; all agree. Clause-2 ratios: `verdict2_nonheadline_base_rate`
2.029, `placebo_claim_random` 2.373, `linreg_event_ols` 1.048, `placebo_event_random_alpha` 0.560, `react_priced_in` 0.231,
`ref_claim_p_within_family` -0.309.

**Placebo calibration** (statistics on search rows computed outside the search command, rule 10): 200 independent N(0,1)
signals per claim (seeds 0 to 199) measured with the lab's estimator (standardised signal, intercept, standard errors clustered
by company) against the placebo's own outcome, on the search rows (n 11,392, 288 companies) and on the confirmation rows (n 6,545,
247 companies). Search rows: mean t +0.03, standard deviation of t 0.981 (95% 0.893 to 1.088), |t| > 1.96 in 5.5% of draws,
largest |t| 2.52. Confirmation rows: standard deviation 1.026 (0.934 to 1.138), |t| > 1.96 in 5.5%. The clause-2 ratio between
the two periods: standard deviation 1.040, |ratio| >= 2.37 in 1.5% of draws. Signals shared within a group (one draw per
release, per outcome day, per outcome month, per company): standard deviations 0.85 to 1.10, |t| > 1.96 in 2.0% to 7.5%; the
largest, one draw per outcome day on the confirmation rows (1.095, 0.997 to 1.214), is not significant. The placebo's own
estimates were reproduced to nine digits (search t -1.5391, confirmation t +1.8135).
