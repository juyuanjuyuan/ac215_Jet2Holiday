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

    TRADING_LAB_AGENT=<your name> uv run --project src/eval --frozen python -m src.eval.trading_lab search docs/evidence/ms4/trading/exploration/strategies/<name>.py
    uv run --project src/eval --frozen python -m src.eval.trading_lab search --quiet <files...>     # the primary and the look-ahead check only
    uv run --project src/eval --frozen python -m src.eval.trading_lab trials --name <name>          # the latest run of one strategy, again
    uv run --project src/eval --frozen python -m src.eval.trading_lab trials --by <your name>       # your runs, one line each

A search run takes 5 to 30 seconds. It checks the file (a refused file is a failed run), runs it, runs it twice more on shorter
data for the look-ahead check, prints the record and appends one line to `trials.jsonl`. The record is short: the primary, the
look-ahead check and one line per secondary (estimate, standard error, t, rows); `--full` prints everything as json (several
hundred lines). A record you lost is printed again by `trials --name`: do not run a file twice to read it. `TRADING_LAB_AGENT=<your
name>` is required: the line says who ran it. Nothing the file prints reaches the screen: what a run shows is its record. Keep
scratch files in a folder of your own (several authors share the scratch directory), and start Python from the repository root
(`uv run --project src/eval --frozen python`, then `from src.eval.trading_lab import Lab`; a script kept elsewhere needs
`PYTHONPATH=<the repository root>`). In the short record an alpha line reads "sessions counted, dropped as thin, positions held
long L short S" and its factor loadings. Explore only
through `search`: do not compute statistics on outcomes in a shell of your own, do not pass `--explore`, do not run `confirm`,
`report`, `build` or `check`, never set `TRADING_LAB_OPEN`, and open nothing under `ingest_outputs/` and no parquet file under
`docs/evidence/ms4/trading/` (other folders of this machine hold the outcomes of 2023 and 2024).

## Rules for a strategy

1. **Search mode only.** The lab you get holds the claims issued to 2022-12-31 and no return, factor row, release day or outcome
   after 2022-12-30. Later, once, someone else runs the same file with everything to 2024-12-31; it then counts only what the
   search could not see (outcomes and sessions of 2023 and 2024).
2. **The same code must work in both runs.** Do not hard-code dates, years, row counts or thresholds read off the search data.
   Take what you need from earlier rows, at run time.
3. **Point in time.** A signal for a claim (or a company-day) may use only what was public at its t0: the T0 columns of that row
   and of earlier rows, returns up to the entry day, and outcomes of rows that were realised before that t0 (`pit_history`,
   `walk_forward`). Never an outcome column of the row itself before the day it became public.
   **A signal complete only after t0** (the market's reaction over three sessions, a verdict against its probability, anything
   timed on a release) dates the row on the day the signal is complete. Pass that day as `t0=` to `lab.slope`, `lab.long_short`
   and the `pit_*` helpers (`t0="b"` for a reaction window that ends on `b`, `t0="y_known"` for a verdict), enter no earlier
   than it and start the outcome window after it. With the default `t0` the look-ahead check compares rows whose signal did not
   exist yet at its cut and reports `"ok": false` for an honest file.
   **Pass every row to a measure.** Never drop or select rows on an outcome column (`c[c.car.notna()]`, "released claims
   only"): `slope` and `long_short` leave out what they cannot use, and a frame filtered on an outcome fails the look-ahead check
   (`one_run_only`). Select rows only on what is known at t0. For the horizon of a claim use `period_end` minus `t0_date`, never
   `hold_sessions`.
   **An outcome is used as the lab gives it.** Do not overwrite, clip or empty `car`, `y`, `car_first`, `car_mean` or a named
   `lab.cars` column (a measure stops), and do not use an outcome column itself as the signal or as a control.
4. **One primary statistic**, chosen before you look at the result: one `lab.slope(...)` of an abnormal return, clustered by
   company, or one gross alpha from `lab.long_short(...)` with its default `factors` and `min_positions`. Everything else goes
   under `secondary`. **Return every result of a measure, exactly as the lab returned it** (the same dict; no copy, no added
   key): a file that calls `slope`, `long_short` or `alpha_of` and does not return the result is refused, because every
   statistic a file computes is counted. Make the same measure calls in the same order whatever the data holds: no `slope` or
   `long_short` behind an `if` on the data (a measure with too few rows returns `not_run` by itself).
5. **Read data only through the lab.** Imports: numpy, pandas, scipy, sklearn, lightgbm, math, itertools, functools, collections,
   warnings, typing, dataclasses, datetime, re, statistics, bisect, operator. The code check refuses: any attribute that starts
   with `_` or `read_`; the attributes `system`, `environ`, `load`, `loadtxt`, `genfromtxt`, `fromfile`, `memmap`, `open_memmap`,
   `tofile`, `save`, `savetxt`, `savez`, `savez_compressed`, `dump`, `os`, `sys`, `Path`, `frames`, `eval`, `io`, `datasets`,
   `externals`, `compat`, `testing` and every `to_<format>` writer (`to_csv`, `to_parquet`, `to_json`, `to_string`, `to_latex`,
   `to_html`, `to_markdown`, `to_pickle`, `to_excel`, `to_sql`, ...; `to_numpy`, `to_dict`, `to_list` and `tolist` are fine); the
   names `open`, `eval`, `exec`, `compile`, `globals`, `locals`, `getattr`, `setattr`, `delattr`, `hasattr`, `vars`, `dir`,
   `type`, `input`, `breakpoint`, `exit`, `quit`, `SystemExit`, `KeyboardInterrupt` and any name that starts with `__` (not even
   as a variable: call a list `cols`, not `vars`; no `if __name__ == ...`); an assignment to an attribute of `lab`; and, in the
   code (not in comments, docstrings, DESCRIPTION or SEEN), a year or a date (`"2021-06-30"`, `2022`) and the texts `.csv`,
   `.parquet`, `.jsonl`, `ingest_outputs`, `trading_local`. A refused file is a counted failed run. The check catches accidents;
   it is not what keeps the search honest.
6. **Deterministic.** Give every model `random_state=0` (the lab seeds numpy and `random` before each run). Two runs of a file
   must give the same numbers: the later run starts by repeating the search run, and a file that does not reproduce is not
   confirmed. Draw random numbers per company, in the order of t0, from a generator seeded with the company.
7. **Every run is counted** and reported, failed ones too. Think before you run; do not sweep a parameter.
8. **No signal from the number or the presence of rows.** A claim is a row only if it was later resolved, so `n_claims`,
   `n_<family>`, "the company has an open claim" and missing-family indicators carry later information. If a strategy needs one,
   say so in its DESCRIPTION; a reviewer will weigh it. To ask whether a claim was open on a day `d`, test `~(c.day2 <= d)`: the
   lab shows a release, `day0` included, only once its `day2` has passed.

## The file

```python
"""One line: what the strategy is."""
import numpy as np

NAME = "linreg_event_ols"         # the file's name without .py: lower case, digits, underscores; it starts with your family's key
FAMILY = "linear_regression"      # the slug of the strategy family you were given (`placebo` and `reference` are reserved)
KIND = "slope"                    # the kind of its primary statistic: "slope", "alpha", or "event" (a description, below)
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

Family slugs (file names start with the key): `linreg` linear_regression, `reglin` regularised_linear, `nonlin`
nonlinear_models, `composite` composite_no_fit, `disagree` disagreement_within_t0, `revision` revision, `relative`
company_relative, `window` holding_window, `tails` tails, `interact` interactions, `state` company_state, `market`
model_vs_market, `surprise` verdict_surprise, `models` several_models. Round 2: `drift` drift_clean, `fold`
fold_aware_release, `attention` attention, `guidrev` guidance_revision, `init` initiation_and_horizon, `annhist`
announcement_history, `sizeneutral` size_neutral, `constrained` constrained_models, `reactcred` reaction_credibility, `verdict2`
after_verdict, `prerelease` pre_release, `regime` market_state. Round 3: `react` release_reaction (KIND event), `lottery`
through_the_release, `aftermiss` after_the_verdict_extremes, `postrel` after_the_release_return, `nextclaims` the_company_after_a_verdict.

**SEEN.** Before the exploration, Test 1 and Test 2 were seen on all development rows, 2023 and 2024 included, for each family's
probability (V5), for the six families together (V6a, V6b) and for the registered probability on revenue. A strategy relates to
a seen result when both hold. (1) Its signal is built from nothing but probability columns (`p`, `p_a`, `m_*`): of the claim, of
the other claims of its company-day, and, for standardising, sorting or fitting weights, of earlier claims of its family or of
all companies. Counts of claims, missing-family indicators and a fill for a missing family are still nothing but probability
columns. (2) Its outcome holds the release: `car`, `car_mkt`, `car_first`, `car_mean`, or any window or position that includes
day 0 to day +2 of the release, wherever it starts. Then write `SEEN = "V5/V6 of the trading test: ..."`; it is confirmed
outside the corrected family, without a verdict. `SEEN = ""` when the signal also uses the same company's earlier rows (a
revision, the probability against the company's own earlier probabilities, a verdict history), returns (the market's reaction,
momentum) or a feature of the claim or the company (size, horizon, width), or when the outcome leaves the release out: a
fixed span of at most 20 sessions after the entry close (the release falls inside it for about 2% of the claims: say so in the
DESCRIPTION). A longer fixed span, or a position rolled from month to month, holds the release of many claims: with a signal
of probability columns only, write SEEN. When in doubt, write SEEN and say why in one sentence.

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

| Column | Meaning | In the lab from (`realized`) |
|---|---|---|
| `day0`, `day1`, `day2` | the first session that opens after the release that resolves the claim, and the next two | `day2` |
| `hold_sessions` | sessions from the entry day to `day2` | `day2` |
| `release_basis` | how the release was found (`earnings_8k`, `evidence_filing`, `evidence_date`, `fact_filing`) | `day2` |
| `car`, `car_mkt` | the abnormal return of `day0` to `day2`: three-factor (Test 1's; market-adjusted for the few claims with a short price history) and market-adjusted | `day2` |
| `y`, `resolved_at`, `y_known` | 1 fulfilled, 0 not; the day the project's resolver could first set the verdict; the later of `day2` and `resolved_at` | `y_known` |

The last column is the only `realized` the lab accepts for that outcome (`slope`, `pit_history`); another day stops the run.

All claims of one release have the same `car`. Day columns can be compared and subtracted; do not do integer arithmetic on them.
A few claims (22 in the search rows) are released within two sessions of their entry day.

### `lab.events()`: one row per company and t0 date

`event_id`, `cik`, `t0_date`, `entry_day` (the latest among its claims), `n_claims`, `n_families`, `p_mean`, `p_min`, `p_max`,
`p_<family>` (the mean `p` of that family's claims that day, NaN when it has none), `n_<family>`, `log_revenue_q`,
`company_group`. The counts are counts of later-resolved claims (rule 8). `car_mkt_first` is the market-adjusted return of
the first release (realized `first_day2`), the other return model for a company-day strategy. A missing `p_<family>` filled with 0 is a presence
indicator in disguise (no `p` is below 0.10): inside `fit_predict`, fill it with the training mean of the column unless presence
is meant to be part of the signal, and say which you did in the DESCRIPTION. Outcomes come last (`lab.EVENT_OUTCOME_COLUMNS`):
`first_day0`, `first_day2`, `car_first` (the earliest release among its claims that the lab holds), `resolved_claims`,
`last_day2`, `car_mean` (the mean over its distinct releases; both empty unless every claim is released in the lab). With events,
pass `realized="first_day2"` for `car_first` and `"last_day2"` for `car_mean`, and `last="first_day2"` to hold to the first
release. Name your feature columns one by one; never select columns by a prefix or a dtype. The lab's column lists
(`lab.T0_COLUMNS`, `lab.FAMILIES`, ...) are tuples: `list(lab.FAMILIES)` to build on one.

### Returns and time

| Call | Returns |
|---|---|
| `lab.car(cik, first, last, model="ff3")` | the sum of daily abnormal returns over the sessions from `first` to `last`. `ff3`: Test 1's model, intercept and betas fitted on sessions -250 to -30 before the window; `ff3b`: the same betas without the intercept; `market`: minus the market; `raw`: minus the risk-free rate. NaN when a session has no return or lies after the lab's last day |
| `lab.cars(df, "first_col", "last_col", model="ff3", name=None)` | the same for each row of `df` (needs `cik`). **Pass `name="<column>"` when the column is to be the outcome of a slope**: a primary slope may explain only `car`, `car_mkt`, `car_first`, `car_mean` or a column so named (model `ff3`, `ff3b` or `market`). A named column is an outcome public from its `last` day: `realized` must be that column, the frame must keep `cik` and the two day columns, and one name is one window. **A named window longer than five sessions needs `model="ff3b"` or `"market"`** (below) |
| `lab.early(df, t0="t0_date")` | True for the rows dated on or before a fixed day in the middle of the search period (the same day in every run): `df[lab.early(df)]` and `df[~lab.early(df)]` are the two halves of a stability check. Do not split at a median or a quantile of the dates: it moves with the lab's end and fails the look-ahead check |
| `lab.shift(days, k)` | a Series: for each day, the session `k` sessions after the first session on or after it (it can lie after `lab.end`; `cars` is then NaN) |
| `lab.returns(cik, day)` | the daily returns of the company's security on that day, as a Series by session, or None |
| `lab.F` | the daily factors (`mktrf`, `smb`, `hml`, `rf`, `mom`, and the five-factor columns) |
| `lab.cal` | the session calendar (`lab.cal.between(a, b)` returns the sessions as a DatetimeIndex; `lab.cal.shift(day, k)` for one session day). It runs past `lab.end`: a month end is a session whose next session (`lab.shift(days, 1)`) lies in another month |
| `lab.end` | the lab's last day (do not compute anything from it that would differ between the two runs) |

A window after the entry close:

```python
c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")        # the 20 sessions after the entry close
res = lab.slope(c, "drift", "signal", realized="b")                    # realised on the window's last day
```

**Which model for which window.** `ff3` subtracts, on every session of the window, the stock's mean abnormal return of the year
before (the fitted intercept). Over the three sessions of a release that is small. Over 20 sessions it is not: round 1 of the
search found that the `ff3` return of the 20 sessions after a verdict falls 4.5 pp per standard deviation of the stock's
market-adjusted return of the year before (t -8.7), against 0.9 pp (t -1.7) for the market-adjusted return. Any signal that goes
with the past year's return (a verdict does; a probability may) then gets a slope from the return model alone. So a named
window longer than five sessions uses `ff3b` (the betas, no intercept) or `market`, and a strategy on such a window carries as
secondaries the other of the two, a control for the past year's return
(`lab.cars(c, "pa", "pb", model="market")` with `pa`, `pb` = `lab.shift(c.entry_day, -250)`, `lab.shift(c.entry_day, -30)`: a
return known at t0, so a control like any other), and the slope within the month (`fe="M"`, below).

Returns up to the entry day are known at the entry close: `lab.cars(c, "entry_day", "entry_day")` is the abnormal return of the
entry day itself. For a signal that uses returns after t0 (the market's reaction over three sessions), date the row on the last
day of the signal window (`entry="b", t0="b"`) and measure nothing that starts before it. An alpha never enters on a day derived
from `day0` to `day2`; what happens over the release is tested with a slope on `car`.

### Point-in-time helpers

Everything after the column names goes by keyword (the `*` in the signatures).

| Call | Returns |
|---|---|
| `lab.pit_standardize(df, col, *, by=None, kind="z", min_history=50, lookback_days=None, t0="t0_date")` | a T0 column against the rows of the same `by` group with a strictly earlier `t0`: `z`, `demean` or `rank` (the share of the history at or below it). NaN with a short history. Refuses an outcome column |
| `lab.pit_legs(df, score, *, low=1/3, high=2/3, by=None, min_history=100, lookback_days=None, t0="t0_date")` | `long` above the `high` quantile of the earlier scores, `short` at or below the `low` one, else None; `low=None` or `high=None` for one leg alone |
| `lab.pit_history(df, col, realized, *, by=None, stat="mean", min_history=1, lookback_days=None, t0="t0_date")` | the `mean`, `sum`, `count` or `std` of an **outcome** over the rows of the same group whose `realized` day is strictly before the row's t0: `lab.pit_history(c, "y", "y_known", by="cik")` is the company's fulfilment rate as it was public at t0. `count` is the number of such rows whatever `min_history` is |
| `lab.walk_forward(df, fit_predict, *, realized=..., freq="Y", min_train=200, t0="t0_date")` | out-of-sample predictions, block by block (years, `Q` quarters, `M` months of `t0`) |

`walk_forward`: for each block, `fit_predict(train, test)` gets as `train` the rows whose `realized` day is strictly before the
block's first day (drop the rows whose target is NaN yourself), and as `test` the block's rows with every outcome column
emptied; it returns one number per test row (an array in `test`'s order, or a Series on `test`'s index). `realized` has no
default: it is the day the training target became public (`day2` for `car`, `y_known` for `y`, your window's last day). In
`train`, any other outcome column the lab knows is emptied on the rows where it was not yet public before the block (keep its
day column in the frame). The frame needs a unique index. The search rows run from 2019-01-02 to 2022-12-29 (about 3,500 claims
and 1,050 company-days a year): with yearly blocks the predictions start in 2020. Predictions of different blocks come from
different fits, and their spread shrinks as the training set grows: standardise them
(`pit_standardize(df, "pred", kind="z", lookback_days=365)`) before sorting on them and before a slope, so that one standard
deviation is the same unit in the search and in the later run. Never rank or standardise inside a block, a year, a quarter or a
month of issue: later claims are in it, and the look-ahead check fails. A prediction that is constant over a stretch (a fit that
collapsed to its intercept) has a history with a standard deviation of almost zero: its z-score is then a huge number; check the
`x_sd` of the slope.

A company has a median of 33 claims and 15 company-days in the search rows: `by="cik"` needs a small `min_history`.

**The level of `p` moves with the issue year.** The model is refitted and recalibrated for each issue year, and the mean `p` of a
family shifts from year to year (revenue company-days: 0.76, 0.82, 0.73, 0.71 for 2019 to 2022; `m_b0` does not remove it). A
z-score or a rank against the whole history is therefore partly a year indicator. To compare a claim with its own fold, add the
issue year as a column (`c["fold"] = c.t0_date.dt.year`, a T0 fact) and standardise against the earlier claims of the same
family and fold: `lab.pit_standardize(c, "p", by=["family", "fold"], min_history=30)`; or against a recent window only
(`lookback_days=90`). The capex base rate is about 0.30 and the other families' 0.75 to 0.81: never compare raw `p` across
families. The guided width relative to the midpoint is comparable only within one `quantity` kind (a growth rate of 1% to 3% is
"100% wide").

## The two measures

**Slope** (Test 1's estimator):
`lab.slope(df, y, x, *, realized=..., controls=[], id=None, t0="t0_date", cluster="cik", standardize=True, fe=None)`; everything
after `x` goes by keyword. Least squares of `y` on `x` and the controls, errors clustered by company (a primary keeps
`cluster="cik"`). With `fe="M"` (or `"Q"`, `"Y"`) the slope is taken within the calendar month in which the outcomes were
realised: a shock common to bunched outcome days (the spring of 2020) cannot move it. Clustering by company does not cover such a
shock, so a slope that is there without `fe` and gone with it is not a finding; add the `fe="M"` slope as a secondary, or make
it the primary and say so. `realized` names the day each row's `y` became public. `t0` names the day each row's signal was complete; the
frame must hold that column, so a frame of your own (one row per company and month) needs `t0=` and `id=`. `x` is a column name;
controls are numeric columns (a missing control is 0 plus an indicator). A row whose outcome was realised on or before its
`t0` is never counted (`rows_realised_before_the_signal`): the signal could hold the outcome. With `standardize` the estimate is the
change in `y`
for one standard deviation of `x`. The frame needs one row per id (`claim_id` or `event_id`, or pass `id=`). Returns `estimate`,
`se`, `t`, `p_value`, `ci95`, `n`, `clusters`, `x_sd`, and where rows went (`rows`, `rows_without_y`, `rows_without_x`).

**Alpha** (Test 2's estimator): `lab.long_short(df, leg, *, entry="entry_day", last="day2", id=None, t0="t0_date")`. `leg` is a
column name or a Series on the frame's own index holding exactly `"long"`, `"short"` or None. A position is entered at the close
of `entry` (never before the row's `t0` day) and earns the returns of the next session through `last`; a row without a `last`
day is held to the lab's last day. Legs are equally weighted over the positions open that day; a session counts only when each
leg in use holds at least 10 positions, and the legs in use are the legs your labels name (label only `long` for one leg alone;
its empty other leg then earns the risk-free rate). Returns the gross alpha a year on the three factors plus momentum
(`estimate`, 1.0 is 100%; Newey-West, 5 lags), `net_10bps`, `held`, `positions`, `mean_positions`, `mean_daily_turnover`,
`days` (the sessions counted) and `days_dropped_thin` (the sessions left out because a leg held fewer than 10 positions). With a
short holding period most sessions between earnings seasons are left out (about half for company-days held 20 sessions): the
alpha is the alpha of the sessions counted, while `mean_positions` and `mean_daily_turnover` are over all sessions. Say so in
the DESCRIPTION when more than a few sessions are dropped. The primary of a strategy of KIND `alpha` is a result of
`lab.long_short`. For a secondary, the three steps on their own:

```python
pos, counts = lab.positions(df, leg, entry="entry_day", last="day2")    # counts: held, open_at_end, ended_with_the_returns, merged, not_held by reason
daily = lab.daily(pos)                                                  # per session: long, short, n_long, n_short, to_long, to_short, rf
res = lab.alpha_of(daily, cost_bps=0.0, factors="ff3_mom")              # or "ff5_mom"; `daily` exactly as lab.daily returned it
```

`not_held` reasons: `no_entry_day`, `no_holding_day` (the last day is not after the entry day), `no_price_rows`,
`series_ends_before_holding_period`, `missing_return_in_window`. One position per row: pass one row per company-day to hold a
company once. Two rows of one company in the same leg where one ends on the other's entry day are merged into one position
(`merged`), so a schedule that re-forms the same position (a monthly rebalance: `last` = the next formation day) pays no cost
for it.

For a strategy formed on a schedule, build one row per company and formation day with an `id` of your own, and pass the
formation day as `t0` and as `entry`. A claim is known at a formation day's close only if its `entry_day` (`event_entry_day`
when the score uses the other claims of its day) is on or before that day; never select by `t0_date`, because two thirds of the
claims are filed after the open of their t0 date. The cross-section of one formation day is public at its close, so its own
quantiles may set the legs.

In the later run a slope counts the rows realised in 2023 and 2024 and an alpha the sessions of those two years; you do not
write anything for that.

### At the release and after it

The result day T is the release that resolves a claim (`day0`; its return `car` runs from `day0` to `day2`). Three kinds of
question, three ways to write them:

- **A position held through the release** (decided before it): enter on a day known at t0 (`entry_day`, or a day derived from
  earlier rows such as an expected release day) and hold to the release (`last="day2"`, the default). A signal of probability
  columns only with such an outcome relates to a seen result (SEEN).
- **A position after the verdict** (a claim that was near-certain and missed, an unlikely claim that came true): the verdict is
  public on `y_known`, so date the row there (`t0="y_known"`, `entry="y_known"`), and measure the sessions after it
  (`lab.shift(c.y_known, 1)` to `lab.shift(c.y_known, 20)`, `model="ff3b"` or `"market"`), or hold a position from the close of
  `y_known`. The release's own return `car` is known at `day2` and may be part of such a signal.
- **The release itself, as it happens: `lab.reaction`, KIND `event`.** How the return of the release goes with what became
  known at it (the verdict against the probability) cannot be traded: the return and the verdict arrive together. `slope` never
  counts such a row (`rows_realised_before_the_signal`); `lab.reaction(df, y, x, *, realized, controls=[], id=None, t0=...,
  cluster="cik", standardize=True, fe=None, absolute=False)` does, with the same estimator. With `absolute=True` the outcome is
  the size of the return, |y|: does a near-certain claim move the price less when it comes true? A file whose primary is a
  reaction has `KIND = "event"`; it is confirmed like any other file but outside the corrected family, without a verdict, as a
  description of the release. A reaction may also be a secondary of any file.

```python
c = lab.claims
c["s"] = c.y - c.p                                                   # the surprise, known at y_known
c["hit"] = c.y                                                       # a copy: an outcome column itself cannot be a signal
res = lab.reaction(c, "car", "s", realized="day2", t0="y_known", controls=["hit"])   # given the verdict, the higher p, the smaller the jump?
size = lab.reaction(c, "car", "pz", realized="day2", t0="y_known", absolute=True)    # the size of the jump against the probability
```

All claims of one release share its `car`; a reaction across them weights a release by its number of claims. One row per release
(per company and `day0`) is often the cleaner unit; say which you chose. The verdict of most claims is public at `day2` (88% of
the search rows have `y_known` equal to `day2`).

## The look-ahead check

Every search run repeats the file on labs cut at 2021-08-17 and 2020-10-13 (on purpose not the end of a year, a quarter, a
month or a week, so that a statistic over a calendar block of issue is seen to change) and compares, row by row, what each run
handed to `slope` (its `x`) and to `positions` (leg, entry day, and the last day as far as the cut) for the rows dated on or
before the cut: by `t0=` for a slope, by the entry day for a position. Per cut the result gives `calls` (measure calls in the
two runs), `primary_call` (which call is the primary), `compared` (rows with a signal in at least one run), `differ` and
`one_run_only` (rows with a signal that one run handed to a measure and the other did not).

- `"ok": true`: nothing changed, and the 2021 cut compared at least one row.
- `false`: something changed with later data, and the file cannot be confirmed. `differ` above 0: a fit on all rows, a
  full-sample or calendar-block mean, rank or quantile, a split at the median date, an exit day taken from an outcome, a signal
  complete only after the default `t0` (rule 3). `one_run_only` above 0: the rows handed to a measure depend on later data,
  usually a filter on an outcome column. `calls` or `primary_call` unequal: a measure call behind an `if` on the data.
- `null`: the 2021 cut compared no row (histories too short), or the file raised on that shorter lab (`error`). Such a file can
  be confirmed only with a reviewer's written reason.

Fix a `false` before anything else. The check does not see information of the company-day used at a claim's own `entry_day`
(use `event_entry_day`), a signal that is noise, an outcome renamed on purpose, or a description that does not match the code:
a reviewer reads each kept file.

## Sizes, to plan with

Search rows: 14,050 claims of 299 companies; 4,268 company-days of issue (1,688 with two or more families); 11,392 claims with
an abnormal return, in 3,230 releases. By family (released): non-numeric 6,209, non-GAAP 2,670, revenue 1,598, capex 668,
directional 205, gross margin 167. The standard deviation of `car` is about 0.09. A slope's standard error at search size, per
standard deviation of the signal: about 0.09 pp for a signal that varies freely within a release, 0.15 for a company-day signal,
0.22 for the reference z-score, 0.31 for a signal fixed per company. For the 20 sessions after the entry close the outcome's
standard deviation is about 0.13 at company-day level and a slope's standard error 0.2 to 0.4 pp. An alpha held to the release
has a standard error near 5% a year; one held for 20 sessions, 8 to 17%, with about half of the sessions left out as thin. The later run is smaller: errors of roughly 0.3 pp and 6 to 10% a year. A search
statistic with |t| below 2 will not be kept.

The row set is conditional on later resolution (rule 8), and an open claim of the search is one that will be resolved by 2024.
Say so in the DESCRIPTION of a one-legged or "company state" strategy.
