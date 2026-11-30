# Exploration of strategies on development rows (M4-04.10): how to write and run one

Design and rules: `docs/experiments/ms4-trading-exploration.md`. Code: `src/eval/trading_lab.py`. Tests: `tests/eval/test_trading_lab.py`.

**Nothing here is evidence.** Every row is a development claim. Not investment advice; a guidance miss is not an accusation of
bad faith.

## Files

| File | What it is |
|---|---|
| `strategies/<name>.py` | one strategy per file |
| `trials.jsonl` | the trial log: one line per search run (strategy, file hash, primary and secondary statistics) |
| `report.md`, `ledger_opened.json` | written once, when the ledger is opened at the end |

The ledger of the confirmation runs is local and sealed until then (`ingest_outputs/trading_local/lab_v1/ledger.jsonl`). Do not
read it, decode it or run `report` during the search.

## Commands

    uv run --project src/eval --frozen python -m src.eval.trading_lab search docs/evidence/ms4/trading/exploration/strategies/<name>.py
    uv run --project src/eval --frozen python -m src.eval.trading_lab search --quiet <files...>     # the primary result only

A search run takes a few seconds and appends one line per file to `trials.jsonl`. `confirm` and `report` are run by the session
that directs the exploration, never by the author of a strategy. The local cache needs the licensed CRSP rows (`build`, once per
machine).

## Rules for a strategy

1. **Search mode only.** The lab you get holds the claims issued to 2022-12-31 and no return, factor row, release day or outcome
   after 2022-12-30. The claims issued from 2023-01-01 are kept back; the same file is run on them once, later, by someone else.
2. **The same code must work in both modes.** Do not hard-code dates, years, row counts, thresholds read off the search data, or
   anything else that would not carry over. Do not branch on the mode. Take what you need from earlier rows, at run time.
3. **Point in time.** A signal for a claim (or a company-day) may use only what was public at its t0: the T0 columns of that row
   and of earlier rows, returns up to the entry day, and outcomes of rows that were realised before that t0.
4. **One primary statistic**, chosen before you look at the result: one `lab.slope(...)` or one alpha (`lab.long_short(...)` or
   `lab.alpha_of(...)`). Everything else goes under `secondary`.
5. **Read data only through the lab.** No file reads, no other imports than numpy, pandas, scipy, sklearn, lightgbm and the
   standard numerical modules; no private attribute (`lab._...`). `guard` refuses a file that breaks this.
6. **Deterministic.** Fix every seed (`random_state=0`, `np.random.default_rng(0)`).
7. **Every run is counted.** Each search run is a line of the trial log and is reported. Do not delete lines from it.

## The file

```python
"""One line: what the strategy is."""
import numpy as np

NAME = "my_strategy"              # the file's name without .py; lower case, digits and underscores
FAMILY = "linear_regression"      # the strategy family it belongs to
KIND = "slope"                    # the kind of its primary statistic: "slope" or "alpha"
DESCRIPTION = """
The full specification in words: the unit (claim, or company-day of issue), the signal and everything it is computed from, how
anything fitted is fitted and on which rows, the outcome and its window, the primary statistic, the secondary ones. Somebody
must be able to rebuild the strategy from this text alone.
"""


def run(lab):
    c = lab.claims.copy()
    ...
    return {"primary": lab.slope(c, "car", "signal"), "secondary": {"long_short": lab.long_short(c, "leg")}}
```

`strategies/ref_claim_p_within_family.py` is a complete example (the reference line: V6b in the lab's terms).

## Data

### `lab.claims`: one row per development claim

Known at the claim's t0 (`trading_lab.T0_COLUMNS`):

| Column | Meaning |
|---|---|
| `claim_id`, `cik`, `guidance_accession` | the claim, its company (10-digit CIK), the filing that issued it |
| `family` | `revenue`, `gross_margin`, `capex`, `nongaap`, `directional`, `non_numeric` (`lab.FAMILIES`) |
| `t0_at`, `t0_date` | the filing's EDGAR acceptance time (US/Eastern) and its date |
| `entry_day` | the first session that opens after `t0_at`; a position can be entered at its close |
| `p` | the probability that the claim is fulfilled: M4-15's kept model (`unified_tpfn35_platt`), rolling fold of the issue year |
| `p_a` | the registered probability of the frozen candidate (group A); revenue claims only, NaN elsewhere |
| `m_b0`, `m_pool`, `m_fam`, `m_fam_lgbm`, `m_uni_raw` | other rolling-fold probabilities of the same run: the base-rate baseline, the pooled model, the per-family model (two fits), the kept model before calibration |
| `quantity`, `target_label`, `guided_low`, `guided_high` | what was guided (empty for non-numeric claims) |
| `target_fy`, `target_fq`, `target_is_fy`, `period_end` | the target period |
| `log_revenue_q` | the log of the last first-reported quarterly revenue public at t0 |
| `company_group`, `inclusion_prob` | `original_50` or `added_300`, and the sampling probability of the company |

Known only after the resolving release (`trading_lab.OUTCOME_COLUMNS`); empty in search mode for a claim not released by the cut:

| Column | Meaning | Public from |
|---|---|---|
| `day0`, `day1`, `day2` | the first session that opens after the release that resolves the claim, and the next two | the release |
| `hold_sessions` | sessions from the entry day to `day2` | the release |
| `release_basis` | how the release was found (`earnings_8k`, `evidence_filing`, `evidence_date`, `fact_filing`) | the release |
| `car`, `car_mkt` | the abnormal return of `day0` to `day2`: three-factor (Test 1's) and market-adjusted | the close of `day2` |
| `y`, `resolved_at` | 1 fulfilled, 0 not, and the day the project's resolver could first set the verdict | the later of `day2` and `resolved_at` |

Never use an outcome column of a row in that row's own signal. `period_end` and the target columns are known at t0; when the
release will come is not.

### `lab.events()`: one row per company and t0 date

`event_id`, `cik`, `t0_date`, `entry_day` (the latest among its claims), `n_claims`, `n_families`, `p_mean`, `p_min`, `p_max`,
`p_<family>` (the mean `p` of that family's claims that day, NaN when it has none), `n_<family>`, `log_revenue_q`,
`company_group`; and as outcomes `first_day0`, `first_day2`, `car_first` (the earliest release among its claims that the lab
holds), `n_resolved`, `last_day2`, `car_mean` (the mean over its distinct releases; both empty unless every claim is resolved).
Build your own panel from `lab.claims` when you need something else.

### Returns and time

| Call | Returns |
|---|---|
| `lab.car(cik, first, last, model="ff3")` | the sum of daily abnormal returns over the sessions `first` to `last`. `ff3`: Test 1's model with betas on sessions -250 to -30 before `first`; `market`: minus the market; `raw`: minus the risk-free rate. NaN when a day has no return or lies after the lab's last day |
| `lab.cars(df, "first_col", "last_col", model="ff3")` | the same for each row of `df` (needs `cik`) |
| `lab.shift(days, k)` | for each day, the session `k` sessions after the first session on or after it |
| `lab.returns(cik, day)` | the daily returns of the company's security on that day, as a Series by session |
| `lab.F` | the daily factors (`mktrf`, `smb`, `hml`, `rf`, `mom`, and the five-factor columns) |
| `lab.cal` | the session calendar (`lab.cal.between(a, b)`, `lab.cal.shift(day, k)` for a session day) |
| `lab.end` | the lab's last day |

A window measured from the entry day: `c["a"] = lab.shift(c.entry_day, 1); c["b"] = lab.shift(c.entry_day, 20);
c["drift"] = lab.cars(c, "a", "b")` is the abnormal return of the 20 sessions after the entry close. Returns before the entry
day (momentum, the market's reaction to the filing) are known at entry: `lab.cars(c, "entry_day", "entry_day")` is the abnormal
return of the entry day itself, known at its close.

### Point-in-time helpers

| Call | Returns |
|---|---|
| `lab.pit_standardize(df, col, by=None, kind="z", min_history=50, lookback_days=None, t0="t0_date")` | `col` against the rows of the same `by` group with a strictly earlier `t0`: `z`, `demean` or `rank` (the share of the history at or below it) |
| `lab.pit_legs(df, score, low=1/3, high=2/3, by=None, min_history=100, lookback_days=None, t0="t0_date")` | `long` above the `high` quantile of the earlier scores, `short` at or below the `low` one, else None |
| `lab.walk_forward(df, fit_predict, t0="t0_date", realized="day2", freq="Y", min_train=200)` | out-of-sample predictions: for each block (year, `Q` quarter, `M` month of `t0`), `fit_predict(train, test)` gets as `train` the rows whose `realized` day is strictly before the block's first day |

`realized` is the day the training target became known: `day2` for `car`, your own window's last day for another return, the
later of `day2` and `resolved_at` for `y`. In search mode the first blocks have little history: with `freq="Y"` and
`min_train=200` the predictions start in 2020.

## The two measures

**Slope** (Test 1's estimator): `lab.slope(df, y, x, controls=[], cluster="cik", standardize=True, t0="t0_date")`. Least squares
of `y` on `x` and the controls over the rows of `df` that have both, errors clustered by company. With `standardize` the estimate
is the change in `y` for one standard deviation of `x`. Returns `estimate`, `se`, `t`, `p_value`, `ci95`, `n`, `clusters`.

**Alpha** (Test 2's estimator): `lab.long_short(df, leg, entry="entry_day", last="day2", id="claim_id", t0="t0_date")`. `leg` is a
column or Series of `long` / `short` / None. A position is entered at the close of `entry` and earns the returns of the next
session through `last`; a row without a `last` day is held to the lab's last day. Legs are equally weighted over the positions
open that day; an empty leg earns the risk-free rate. Returns the gross alpha a year on the three factors plus momentum
(`estimate`, 1.0 is 100%; Newey-West, 5 lags), `net_10bps`, `positions`, `mean_positions`, `mean_daily_turnover`.
`lab.positions`, `lab.daily` and `lab.alpha_of(daily, cost_bps, factors)` are the three steps on their own (`factors="ff5_mom"`
for the five-factor model).

Both measures count only the rows of their mode by the `t0` column you pass: in search mode every row you have. For a strategy
that is not formed at a claim's t0 (a monthly rebalance), pass the formation date as `t0`.

One position per row: pass one row per company-day to hold a company once, however many claims it issued.

## Sizes, to plan with

Search rows: 14,050 claims of 299 companies; 4,269 company-days of issue (1,500 or so with two or more families); 11,517 claims
released by the cut. By family (released): non-numeric 6,209, non-GAAP 2,670, revenue 1,598, capex 668, directional 205, gross
margin 167. The standard deviation of `car` is about 0.09, so a slope has a standard error near 0.002 per standard deviation of
a claim-level signal, and a long-short alpha held to the release has a standard error near 5% a year.

## Look-ahead: what a reviewer will check

- No outcome column of a row in its own signal; no outcome of a row not yet realised at the signal's t0.
- Fits only through `walk_forward` (or an equally strict rule you write out); standardisation and breakpoints only from earlier rows.
- Returns used in a signal end on or before the entry day.
- Nothing hard-coded from the search data; no dependence on the mode; fixed seeds.
- The DESCRIPTION says everything the code does.
