# MS4 trading test: exploration of strategies on development rows (M4-04.10)

Owner: juyuanjuyuan. Plan: `docs/plans/milestone4/04-trading-backtest.md` (M4-04.10). Code: `src/eval/trading_lab.py`. Strategies,
trial log and ledger: `docs/evidence/ms4/trading/exploration/`. Work log: `docs/worklog/juyuanjuyuan/1130.md`.

Not investment advice. A guidance miss is not an accusation of bad faith.

**Status: design, written on 2026-11-30 before any strategy ran. Sections 1 to 6 are the rules; the results come after them.**

**Nothing in this document is evidence.** Every row is a development claim (issued before 2025-01-01). The evidence of the trading
test is the held-out result of V1 to V4 in `docs/experiments/ms4-trading.md`, and nothing here changes it or is tuned on it.

## 1. Why

The owner, 2026-11-30, after variants V5 and V6 (`docs/experiments/ms4-trading-addendum.md`): "6组不同概率确实无法统一用来预测额外
收益 但可能可以尝试用t0出现的多个概率来做线性回归或是更多样的方式来预测 你可以自主继续选择更多样的策略来实验". V5 and V6 use one
probability per claim. A guidance filing often carries claims of several families: of the 5,663 company-days with a scored
development claim, 2,241 hold claims of two or more families. This exploration asks whether the probabilities that appear together
at t0, combined in a regression or in other ways, say anything about later abnormal returns.

## 2. What it is and what it is not

- It is a search for strategies on development rows, with a part of those rows kept back to check what the search finds.
- It is not a variant of the registered test. A strategy that should be tested on evidence rows must first be appended to the
  addendum as a variant, before it runs there, and the held-out read it needs is the one ADR-0043 item 8 reserves for a team
  decision.
- No held-out row is read. The lab reads only the rows of the event table with `split == development` and stops on a claim issued
  from 2025-01-01. `ingest_outputs/heldout_access.jsonl` stays at 4 lines.
- A search over many strategies finds some that look good by chance. Sections 3 to 5 are there to make that visible: a
  confirmation period the search cannot see, one primary statistic per strategy, a count of everything tried, and a correction
  for the number of strategies confirmed.

## 3. Rows

The 18,159 development claims of the six families of M4-15 that carry `p_families`, the rolling-fold probability of M4-15's kept
model (`unified_tpfn35_platt`), each with its fold being its issue year. The registered probability `p` of the frozen candidate
(group A, revenue only) is a second column where a claim has it. Four other rolling-fold probabilities of the M4-15 run (the
base-rate baseline, the pooled model, the per-family model in two fits, the kept model before calibration) and the development
verdict of each claim with the day it could first be set are in the lab too; a verdict is an outcome and is used only after it
was public. The 10 claims without a resolving release are left out, which leaves 18,149.

| Part | Claims | What it is for |
|---|---:|---|
| Search rows: t0 on or before 2022-12-31 | 14,052 (11,517 resolved by that day, 2,533 still open, 2 without a release) | finding and tuning strategies |
| Confirmation rows: t0 from 2023-01-01 | 4,107 (238 companies, 1,394 company-days of issue, 1,237 company-days of release) | one run per strategy, at the end |

The cut is by t0 and by what was known at the cut, as the project's own split is: a search claim that resolves after 2022-12-31 has
no outcome in the search, and it is not a confirmation row.

## 4. Rules

1. **Search mode holds nothing after the cut.** In search mode the lab holds no return, no factor row and no release day after
   2022-12-31. A strategy cannot use what is not in memory.
2. **One file, one primary statistic.** A strategy is one Python file that states its full specification in words and returns one
   primary statistic (a slope or an alpha, section 5) and any number of secondary ones. It reads data only through the lab.
3. **Point in time.** A signal at t0 uses only what was public at t0. A fitted model is trained only on rows whose outcome was
   realised before the rows it scores. Breakpoints of a sort come from scores of earlier rows.
4. **The same code runs twice.** Search mode first, as often as needed. Then, once, confirmation mode: the same file, on the
   confirmation rows, with the earlier rows available for fitting.
5. **The confirmation ledger is closed until the search is over.** A confirmation run writes its result to the ledger and prints
   no number. Nobody (no agent, not the session that directs them) reads the ledger before all search rounds are finished. It is
   opened once, and every strategy in it is reported.
6. **Everything tried is counted.** Every search run is a line in the trial log (strategy, file hash, primary statistic). The
   report gives the number of trials per strategy family next to the confirmed strategies.
7. **Reading the confirmation.** p-values are two-sided. Over the primary statistics of the ledger, the Holm correction and the
   Benjamini-Hochberg rate at 5% are both reported next to the unadjusted values. A strategy **replicates** when its primary
   statistic has the same sign in search and in confirmation and its Holm-adjusted p-value is below 0.05. Anything else did not
   replicate, and is reported as such.
8. **Disclosed in advance.** V5 and V6 on all development rows, confirmation years included, were seen before this design was
   written: the slope of the pooled within-family test is slightly negative over 2019 to 2024. A strategy that only repeats V6b
   with its sign is therefore not a clean confirmation; the report says so where it applies.
9. **Licensed data.** CRSP returns stay local (ADR-0003). The trial log and the ledger hold statistics only.

## 5. The two standard measures

They follow Test 1 and Test 2 of the registered test, so that a number here can be read next to V1 to V6.

- **Slope.** Least squares of an abnormal return on a signal, errors clustered by company (the factor G/(G-1) x (N-1)/(N-K),
  Student's t with G-1 degrees of freedom). The abnormal return is the three-factor one of Test 1 (betas with an intercept on
  sessions -250 to -30 before the window), over the window the strategy names.
- **Alpha.** A calendar-time long-short portfolio: positions of a leg weighted equally, an empty leg earns the risk-free rate,
  trades at the close, costs on the sum of absolute weight changes. Alpha on the three factors plus momentum, Newey-West errors
  with 5 lags. Gross is the primary figure; net of 10 bps a side is always reported next to it.

## 6. Strategy families of the first round

Each is explored by its own agent in search mode. Later rounds are chosen from what the search shows, never from the ledger.

| Family | Idea |
|---|---|
| Linear regression on the probabilities of a t0 | the abnormal return at the resolving release regressed on the mean probability of each family present at t0, fitted on earlier years, scored forward |
| Regularised linear models | ridge, lasso and elastic net on the same columns and on within-family standardised ones |
| Non-linear models | gradient boosting and random forests on the probability vector, the counts and what is known at t0 |
| Composite without fitting | the average of within-family standardised probabilities of a t0, one position per company-day |
| Disagreement inside a t0 | spread, minimum and product of the probabilities of a t0; the number of low-probability claims |
| Revision | the change in a company's probability from its previous guidance to this one |
| Company-relative | the probability against the company's own earlier probabilities and against its family's earlier fulfilment rate |
| Holding window | the same sorts held for fixed spans after t0, only in the days before the release, or only over the release |
| Tails | quintiles and deciles, long leg alone and short leg alone |
| Interactions | the probability with the size of the company, the horizon of the claim, the width and boldness of the guidance |
| Company state | a monthly cross-section: each company scored by its open claims, sorted at each month end |
| Model against market | the probability against the market's own three-day reaction to the guidance filing |
| Verdict surprise | after a release, the verdict against the probability the claim had; the days after it, and the company's running record as a signal for its next release |
| Several models of one claim | the kept model against the base rate, the pooled and the per-family models of the same run: their spread and their average |

## 7. Results

To follow. The table of every confirmed strategy comes from `python -m src.eval.trading_lab report`.

## 8. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-11-30 | juyuanjuyuan (owner; agent session) | First version: the design, before any strategy ran | The owner's request to try combinations of the probabilities of a t0 and other strategies |
