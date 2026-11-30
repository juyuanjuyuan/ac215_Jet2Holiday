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
