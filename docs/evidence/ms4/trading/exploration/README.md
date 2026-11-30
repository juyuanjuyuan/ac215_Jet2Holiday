# Exploration of strategies on development rows (M4-04.10): how to write and run one

Design and rules: `docs/experiments/ms4-trading-exploration.md`. Code: `src/eval/trading_lab.py`. Tests: `tests/eval/test_trading_lab.py`.

**Nothing here is evidence.** Every row is a development claim. Not investment advice; a guidance miss is not an accusation of
bad faith.

## Files

| File | What it is |
|---|---|
| `strategies/<name>.py` | one strategy per file |
| `trials.jsonl` | the trial log: one line per search run, failed runs included |
| `tried/<hash>_<name>.py` | a copy of every file that was searched, by its hash |
| `looks.md` | statistics computed on search rows outside the `search` command |
| `submissions.json` | the list of strategies to confirm, committed when the search is closed |
| `report.md`, `ledger_opened.json` | written once, when the ledger is opened at the end |

## Commands

    uv run --project src/eval --frozen python -m src.eval.trading_lab search docs/evidence/ms4/trading/exploration/strategies/<name>.py
    uv run --project src/eval --frozen python -m src.eval.trading_lab search --quiet <files...>     # the primary and the look-ahead check only

A search run takes 5 to 30 seconds. It checks the file (a refused file is a failed run), runs it, runs it twice more on shorter
data for the look-ahead check, prints the result and appends one line to `trials.jsonl`. Set `TRADING_LAB_AGENT=<your name>` so
that the line says who ran it. Explore only through `search`: do not compute statistics on outcomes in a shell of your own, do
not pass `--explore`, do not run `confirm`, `report` or `build`, and never set `TRADING_LAB_OPEN`.

## Rules for a strategy

1. **Search mode only.** The lab you get holds the claims issued to 2022-12-31 and no return, factor row, release day or outcome
   after 2022-12-30. Later, once, someone else runs the same file with everything to 2024-12-31; it then counts only what the
   search could not see (outcomes and sessions of 2023 and 2024).
2. **The same code must work in both runs.** Do not hard-code dates, years, row counts or thresholds read off the search data.
   Take what you need from earlier rows, at run time.
3. **Point in time.** A signal for a claim (or a company-day) may use only what was public at its t0: the T0 columns of that row
   and of earlier rows, returns up to the entry day, and outcomes of rows that were realised before that t0 (`pit_history`,
   `walk_forward`). Never an outcome column of the row itself.
4. **One primary statistic**, chosen before you look at the result: one `lab.slope(...)` of an abnormal return, or one alpha
   (`lab.long_short(...)` or `lab.alpha_of(...)`). Everything else goes under `secondary`.
5. **Read data only through the lab.** Imports: numpy, pandas, scipy, sklearn, lightgbm, math, itertools, functools, collections,
   warnings, typing, dataclasses, datetime, re, statistics, bisect, operator. No file reads or writes, no name or attribute that
   starts with an underscore, no `getattr` / `type` / `open`. The check catches accidents; it is not what keeps the search honest.
6. **Deterministic.** Give every model `random_state=0` (the lab seeds numpy and `random` before each run). Two runs of a file
   must give the same numbers.
7. **Every run is counted** and reported, failed ones too. Think before you run; do not sweep a parameter.
8. **No signal from the number or the presence of rows.** A claim is a row only if it was later resolved, so `n_claims`,
   `n_<family>`, "the company has an open claim" and missing-family indicators carry later information. If a strategy needs one,
   say so in its DESCRIPTION; a reviewer will weigh it.

## The file

```python
"""One line: what the strategy is."""
import numpy as np

NAME = "linreg_event_ols"         # the file's name without .py: lower case, digits, underscores
FAMILY = "linear_regression"      # the strategy family it belongs to
KIND = "slope"                    # the kind of its primary statistic: "slope" or "alpha"
SEEN = ""                         # "" or one sentence naming the seen result it relates to (below)
PARENT = ""                       # optional: the strategy it was derived from
DESCRIPTION = """
The full specification in words: the unit (claim, or company-day of issue), the signal and everything it is computed from, how
anything fitted is fitted and on which rows, the outcome and its window, the primary statistic, the secondary ones. Somebody
must be able to rebuild the strategy from this text alone.
"""


def run(lab):
    c = lab.claims
    ...
    return {"primary": lab.slope(c, "car", "signal", realized="day2"), "secondary": {"long_short": lab.long_short(c, "leg")}}
```

`strategies/ref_claim_p_within_family.py` is a complete example (the reference line: V6b in the lab's terms).

**SEEN.** Before the exploration, Test 1 and Test 2 were seen on all development rows, 2023 and 2024 included, for each family's
probability (V5), for the six families together (V6a, V6b) and for the registered probability on revenue. A strategy relates to
a seen result when its signal is a function only of the probability columns (`p`, `p_a`, `m_*`) of the claim or of its
company-day, weights fitted on them included, and its outcome is `car` / `car_first` / `car_mean` or a position held to the
release. Then write `SEEN = "V5/V6 of the trading test: ..."`. It will still be confirmed, but outside the corrected family and
without a verdict. A strategy with another outcome window (the days after t0, the days before the release) or with other
information in its signal (a revision, the market's reaction, a verdict history, a claim's features) has `SEEN = ""`.

## Data

### `lab.claims`: one row per development claim (a fresh copy on every access)

Known at the claim's t0 (`lab.T0_COLUMNS`):

| Column | Meaning |
|---|---|
| `claim_id`, `cik`, `guidance_accession` | the claim, its company (10-digit CIK), the filing that issued it |
| `family` | `revenue`, `gross_margin`, `capex`, `nongaap`, `directional`, `non_numeric` (`lab.FAMILIES`) |
| `t0_at`, `t0_date` | the filing's EDGAR acceptance time (US/Eastern) and its date |
| `entry_day` | the first session that opens after `t0_at`; a position can be entered at its close |
| `event_entry_day` | the latest `entry_day` among the company's claims of the same `t0_date`: **use it as the entry whenever a signal is built from the other claims of the day** (a second filing of the day can come after the first one's entry close) |
| `p` | the probability that the claim is fulfilled: M4-15's kept model (`unified_tpfn35_platt`), rolling fold of the issue year |
| `p_a` | the registered probability of the frozen candidate (group A); revenue claims only, NaN elsewhere |
| `m_b0` | the base-rate baseline of the same run: one value per family and issue year |
| `m_pool`, `m_fam` | the pooled LightGBM model and the per-family LightGBM model of the same run |
| `m_uni_raw` | the kept model before calibration; within an issue year it ranks claims exactly as `p` |
| `quantity`, `target_label`, `guided_low`, `guided_high` | what was guided (empty for non-numeric claims) |
| `target_fy`, `target_fq`, `target_is_fy`, `period_end` | the target period (`target_is_fy` is True / False / None; `period_end` is nominal, from the company's current fiscal year end, and often not a session) |
| `log_revenue_q` | the log of the last first-reported quarterly revenue public by the end of the t0 date (on an earnings day: the quarter the release reports) |
| `company_group`, `inclusion_prob` | `original_50` or `added_300`, and the sampling probability of the company |

Known only after the resolving release (`lab.OUTCOME_COLUMNS`); empty for a claim not released by the lab's last day:

| Column | Meaning | Public from |
|---|---|---|
| `day0`, `day1`, `day2` | the first session that opens after the release that resolves the claim, and the next two | the release |
| `hold_sessions` | sessions from the entry day to `day2` | the release |
| `release_basis` | how the release was found (`earnings_8k`, `evidence_filing`, `evidence_date`, `fact_filing`) | the release |
| `car`, `car_mkt` | the abnormal return of `day0` to `day2`: three-factor (Test 1's; market-adjusted for the few claims with a short price history) and market-adjusted | `day2` |
| `y`, `resolved_at`, `y_known` | 1 fulfilled, 0 not; the day the project's resolver could first set the verdict; the later of `day2` and `resolved_at` | `y_known` |

All claims of one release have the same `car`. Day columns can be compared and subtracted; do not do integer arithmetic on them.
A few claims (22 in the search rows) are released within two sessions of their entry day.

### `lab.events()`: one row per company and t0 date

`event_id`, `cik`, `t0_date`, `entry_day` (the latest among its claims), `n_claims`, `n_families`, `p_mean`, `p_min`, `p_max`,
`p_<family>` (the mean `p` of that family's claims that day, NaN when it has none), `n_<family>`, `log_revenue_q`,
`company_group`. The counts are counts of later-resolved claims (rule 8). Outcomes come last (`lab.EVENT_OUTCOME_COLUMNS`):
`first_day0`, `first_day2`, `car_first` (the earliest release among its claims that the lab holds), `resolved_claims`,
`last_day2`, `car_mean` (the mean over its distinct releases; both empty unless every claim is released in the lab). With events,
pass `realized="first_day2"` for `car_first` and `"last_day2"` for `car_mean`, and `last="first_day2"` to hold to the first
release. Name your feature columns one by one; never select columns by a prefix or a dtype.

### Returns and time

| Call | Returns |
|---|---|
| `lab.car(cik, first, last, model="ff3")` | the sum of daily abnormal returns over the sessions from `first` to `last`. `ff3`: Test 1's model with betas on sessions -250 to -30 before the window; `market`: minus the market; `raw`: minus the risk-free rate. NaN when a session has no return or lies after the lab's last day |
| `lab.cars(df, "first_col", "last_col", model="ff3", name=None)` | the same for each row of `df` (needs `cik`). **Pass `name="<column>"` when the column is to be the outcome of a slope**: a primary slope may explain only `car`, `car_mkt`, `car_first`, `car_mean` or a column so named |
| `lab.shift(days, k)` | a Series: for each day, the session `k` sessions after the first session on or after it (it can lie after `lab.end`; `cars` is then NaN) |
| `lab.returns(cik, day)` | the daily returns of the company's security on that day, as a Series by session, or None |
| `lab.F` | the daily factors (`mktrf`, `smb`, `hml`, `rf`, `mom`, and the five-factor columns) |
| `lab.cal` | the session calendar (`lab.cal.between(a, b)`; `lab.cal.shift(day, k)` for one session day) |
| `lab.end` | the lab's last day (do not compute anything from it that would differ between the two runs) |

A window after the entry close:

```python
c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
c["drift"] = lab.cars(c, "a", "b", name="drift")                      # the 20 sessions after the entry close
res = lab.slope(c, "drift", "signal", realized="b")                    # realised on the window's last day
```

Returns up to the entry day are known at the entry close: `lab.cars(c, "entry_day", "entry_day")` is the abnormal return of the
entry day itself. For a signal that uses returns after t0 (the market's reaction over three sessions), enter on the last day of
the signal window (`entry="b"`) and measure nothing that starts before it.

### Point-in-time helpers

| Call | Returns |
|---|---|
| `lab.pit_standardize(df, col, by=None, kind="z", min_history=50, lookback_days=None, t0="t0_date")` | a T0 column against the rows of the same `by` group with a strictly earlier `t0`: `z`, `demean` or `rank` (the share of the history at or below it). NaN with a short history. Refuses an outcome column |
| `lab.pit_legs(df, score, low=1/3, high=2/3, by=None, min_history=100, lookback_days=None, t0="t0_date")` | `long` above the `high` quantile of the earlier scores, `short` at or below the `low` one, else None; `low=None` or `high=None` for one leg alone |
| `lab.pit_history(df, col, realized, by=None, stat="mean", min_history=1, lookback_days=None, t0="t0_date")` | the `mean`, `sum`, `count` or `std` of an **outcome** over the rows of the same group whose `realized` day is strictly before the row's t0: `lab.pit_history(c, "y", "y_known", by="cik")` is the company's fulfilment rate as it was public at t0 |
| `lab.walk_forward(df, fit_predict, realized=..., freq="Y", min_train=200, t0="t0_date")` | out-of-sample predictions, block by block (years, `Q` quarters, `M` months of `t0`) |

`walk_forward`: for each block, `fit_predict(train, test)` gets as `train` the rows whose `realized` day is strictly before the
block's first day (drop the rows whose target is NaN yourself), and as `test` the block's rows with every outcome column
emptied; it returns one number per test row (an array in `test`'s order, or a Series on `test`'s index). `realized` has no
default: it is the day the training target became public (`day2` for `car`, `y_known` for `y`, your window's last day). The
frame needs a unique index. The search rows run from 2019-01-02 to 2022-12-29 (about 3,500 claims and 1,050 company-days a
year): with yearly blocks the predictions start in 2020. Predictions of different blocks come from different fits; standardise
them (`pit_standardize` with `lookback_days`) before sorting on them.

A company has a median of 33 claims and 15 company-days in the search rows: `by="cik"` needs a small `min_history`.

## The two measures

**Slope** (Test 1's estimator): `lab.slope(df, y, x, realized=..., controls=[], id=None, cluster="cik", standardize=True)`.
Least squares of `y` on `x` and the controls, errors clustered by company. `realized` names the day each row's `y` became
public. `x` is a column name; controls are numeric columns (a missing control is 0 plus an indicator). With `standardize` the
estimate is the change in `y` for one standard deviation of `x`. The frame needs one row per id (`claim_id` or `event_id`, or
pass `id=`). Returns `estimate`, `se`, `t`, `p_value`, `ci95`, `n`, `clusters`, and where rows went (`rows`, `rows_without_y`,
`rows_without_x`).

**Alpha** (Test 2's estimator): `lab.long_short(df, leg, entry="entry_day", last="day2", id=None, t0="t0_date")`. `leg` is a
column name or a Series on the frame's own index holding exactly `"long"`, `"short"` or None. A position is entered at the close
of `entry` (never before the row's `t0` day) and earns the returns of the next session through `last`; a row without a `last`
day is held to the lab's last day. Legs are equally weighted over the positions open that day; an empty leg earns the risk-free
rate; a session counts only when each leg in use holds at least 10 positions. Returns the gross alpha a year on the three factors
plus momentum (`estimate`, 1.0 is 100%; Newey-West, 5 lags), `net_10bps`, `held`, `positions`, `mean_positions`,
`mean_daily_turnover`. The three steps on their own:

```python
pos, counts = lab.positions(df, leg, entry="entry_day", last="day2")    # counts: held, open_at_end, ended_with_the_returns, merged, not_held by reason
daily = lab.daily(pos)                                                  # per session: long, short, n_long, n_short, to_long, to_short, rf
res = lab.alpha_of(daily, cost_bps=0.0, factors="ff3_mom")              # or "ff5_mom"
```

`not_held` reasons: `no_entry_day`, `no_holding_day` (the last day is not after the entry day), `no_price_rows`,
`series_ends_before_holding_period`, `missing_return_in_window`. One position per row: pass one row per company-day to hold a
company once. Two rows of one company in the same leg where one ends on the other's entry day are merged into one position
(`merged`), so a schedule that re-forms the same position (a monthly rebalance: `last` = the next formation day) pays no cost
for it. For a strategy formed on a schedule, pass the formation day as `t0` and as `entry`, and an `id` per row.

In the later run a slope counts the rows realised in 2023 and 2024 and an alpha the sessions of those two years; you do not
write anything for that.

## The look-ahead check

Every search run repeats the file on labs cut at 2021-12-31 and 2020-12-31 and compares, row by row, the signal each run handed
to `slope` (its `x`) and to `positions` (leg and entry day) for the rows issued before the earlier cut. `"ok": true` means they
are the same; `false` means a signal changed with later data (a fit on all rows, a full-sample mean or quantile, a filter on an
outcome before the signal is computed) and the file cannot be confirmed; `null` means no row could be compared (histories too
short at the earlier cuts). Fix a `false` before anything else. The check does not see a wrong `realized`, an outcome column
used on purpose, or a description that does not match the code: a reviewer reads each kept file.

## Sizes, to plan with

Search rows: 14,050 claims of 299 companies; 4,268 company-days of issue (1,688 with two or more families); 11,392 claims with
an abnormal return, in 3,230 releases. By family (released): non-numeric 6,209, non-GAAP 2,670, revenue 1,598, capex 668,
directional 205, gross margin 167. The standard deviation of `car` is about 0.09. A slope's standard error at search size, per
standard deviation of the signal: about 0.09 pp for a signal that varies freely within a release, 0.15 for a company-day signal,
0.22 for the reference z-score, 0.31 for a signal fixed per company. An alpha held to the release has a standard error near 5% a
year; one held for 20 sessions, 13 to 17%. The later run is smaller: errors of roughly 0.3 pp and 6 to 10% a year. A search
statistic with |t| below 2 will not be kept.

The row set is conditional on later resolution (rule 8), and an open claim of the search is one that will be resolved by 2024.
Say so in the DESCRIPTION of a one-legged or "company state" strategy.
