# MS4 trading test: exploration of strategies on development rows (M4-04.10)

Owner: juyuanjuyuan. Plan: `docs/plans/milestone4/04-trading-backtest.md` (M4-04.10). Code: `src/eval/trading_lab.py`. Strategies,
trial log and ledger: `docs/evidence/ms4/trading/exploration/`. Work log: `docs/worklog/juyuanjuyuan/1130.md`.

Not investment advice. A guidance miss is not an accusation of bad faith.

**Status: design, written on 2026-11-30 before any strategy ran, and revised the same day, still before any strategy ran, after an
independent review of the lab and of this design (change log). Sections 1 to 6 are the rules; the results come after them.**

**Nothing in this document is evidence.** Every row is a development claim (issued before 2025-01-01). The evidence of the trading
test is the held-out result of V1 to V4 in `docs/experiments/ms4-trading.md`, and nothing here changes it or is tuned on it.

## 1. Why

The owner, 2026-11-30, after variants V5 and V6 (`docs/experiments/ms4-trading-addendum.md`): "6组不同概率确实无法统一用来预测额外
收益 但可能可以尝试用t0出现的多个概率来做线性回归或是更多样的方式来预测 你可以自主继续选择更多样的策略来实验". V5 and V6 use one
probability per claim. A guidance filing often carries claims of several families: of the 5,663 company-days with a scored
development claim, 2,241 hold claims of two or more families. This exploration asks whether the probabilities that appear together
at t0, combined in a regression or in other ways, say anything about later abnormal returns.

## 2. What it is and what it is not

- It is a search for strategies on development rows, with a part of what those rows hold kept back to check what the search finds.
- It is not a variant of the registered test. A strategy that should be tested on evidence rows must first be appended to the
  addendum as a variant, before it runs there, and the held-out read it needs is the one ADR-0043 item 8 reserves for a team
  decision.
- No held-out row is read. The lab reads only the rows of the event table with `split == development`, stops on a claim issued
  from 2025-01-01, and holds no return, factor row or outcome dated from 2025-01-01 on. `ingest_outputs/heldout_access.jsonl`
  stays at 4 lines.
- A search over many strategies finds some that look good by chance. Sections 3 to 5 are there to make that visible: a
  confirmation the search cannot see, a mechanical look-ahead check, one primary statistic per strategy, a count of everything
  tried, a list of what to confirm that is fixed before any confirmation runs, and a correction for the length of that list.

**What no split removes.** These hold for every number of this document and are repeated with the results.

1. The same companies are in the search and in the confirmation, and 2019 to 2022 (the crash of 2020, the decline of 2022) is
   another market than 2023 to 2024. A strategy can fail to carry over for that reason alone.
2. A claim is a row only if it was later resolved (fulfilled or not) with its outcome public before 2025-01-01. Withdrawn and
   indeterminate claims are not rows, and a claim issued in 2024 is a row only if it resolved within the year. Being a row is
   therefore not known at t0: counts of claims, the presence of a family, and one-legged portfolios carry that later
   information. The registered test and V5 and V6 have the same property.
3. The kept model `unified_tpfn35_platt` was chosen among about twenty variants on development verdicts of 2019 to 2024. No
   label after t0 enters a claim's probability (the fold of year Y is trained on labels public before Y-1 and calibrated on
   those of Y-1), but the choice of the model saw the verdicts of the confirmation years.
4. Claims and the verdicts of non-numeric claims were read from old filings by language models in 2026, which may know what
   happened later.
5. Whoever writes a strategy knows the broad history of the market in 2023 and 2024. Only held-out or future rows are blind in
   that sense.

## 3. Rows

The 18,159 development claims of the six families of M4-15 that carry `p_families`, the rolling-fold probability of M4-15's kept
model (`unified_tpfn35_platt`), each with its fold being its issue year; the 10 without a resolving release are left out, which
leaves 18,149 claims of 300 companies. The registered probability `p` of the frozen candidate (group A, revenue only) is a second
column where a claim has it. Three other rolling-fold probabilities of the M4-15 run (the base-rate baseline, the pooled LightGBM
model, the per-family LightGBM model), the kept model before calibration, and the development verdict of each claim with the day
it could first be set are in the lab too; a verdict is an outcome and is used only after it was public.

| Part | What it holds | What it is for |
|---|---|---|
| Search | the 14,050 claims issued to 2022-12-31, and what was public on 2022-12-30: 11,517 of them released, 11,392 with an abnormal return, 2,533 still open; returns and factors to 2022-12-30 | finding and tuning strategies |
| Confirmation | what the search could not see: the outcomes realised from 2023-01-03 to 2024-12-31 (of claims issued in 2023 and 2024, and of the claims issued earlier and released in those two years), and the returns of those two years | one run per strategy, in one batch, after the search is closed |

The cut is by what was public on 2022-12-30, as the project's own split is. A claim issued in 2022 and released in 2023 has its
signal in the search and its outcome in the confirmation. The two parts are not built alike near their ends: an open claim of the
search is one that will be resolved by 2024, and the confirmation holds no claim that resolves after 2024, so it has fewer
long-horizon claims (the 2024 claims have a median holding period of 66 sessions against about 130 in earlier years).

## 4. Rules

1. **Search mode holds nothing after the cut.** The search runs from a cache that is cut on disk at 2022-12-30: no later return,
   factor row, release day, outcome, verdict or change of security. The full cache is not on disk while the search runs.
2. **One file, one primary statistic.** A strategy is one Python file that states its full specification in words and returns one
   primary statistic (a slope or an alpha, section 5) and any number of secondary ones. It reads data only through the lab. A
   primary slope explains an abnormal return, nothing else, with errors clustered by company; a primary alpha is the gross
   alpha of the lab's long-short measure on its standard factors and minimum of positions. A file returns every result of a
   measure it called, exactly as the lab returned it: a measure whose result is not returned, or a result that was changed,
   stops the run, so that every statistic a file computes is in the trial log.
3. **Point in time.** A signal at t0 uses only what was public at t0. A fitted model is trained only on rows whose outcome was
   realised before the rows it scores. Breakpoints of a sort come from scores of earlier rows (for a strategy formed on a
   schedule, the cross-section of one formation day is public at its close). A history of outcomes is ordered by the day each
   outcome became public, not by issue date: the lab knows that day for each of its outcome columns and accepts no other. An
   outcome column is used as the lab gives it; a measure stops when its values were changed.
4. **A mechanical look-ahead check.** Every search run also runs the file on labs cut at 2021-08-17 and at 2020-10-13 (on purpose
   not the end of a year, a quarter, a month or a week: a statistic over a calendar block of issue must be seen to change).
   For every row dated on or before a cut, what the file handed to a measure must be the same in both runs: the signal of a
   slope; the leg, the entry day and the last day (as far as the cut) of a position. The same rows must be handed over (a frame
   filtered on an outcome is not), the same measure calls must be made, and the same call must be the primary. A file that
   fails cannot be confirmed; a file the check could not compare needs its reviewer's written reason. The confirmation batch
   repeats the check three times per strategy: between the search run and the confirmation run on the rows the search saw, and
   between the confirmation run and two labs cut inside the confirmation period (2024-03-13 and 2023-08-16), where a strategy
   that behaves differently once the data is longer shows. A strategy for which any of these finds a change is reported as
   such and never as replicated. Each kept file is also read by a reviewer, for what the check cannot see.
5. **The same code runs twice.** Search mode first, as often as needed. Then, once, confirmation mode: the same file, with
   everything to 2024-12-31. The two measures then count only what the search could not see: a slope the rows whose outcome
   was realised after 2022-12-30, an alpha the sessions from 2023-01-03 to 2024-12-31 (with every position open on them).
6. **No confirmation run before the search is closed.** When the search is over, the list of strategies to confirm
   (`submissions.json`: name, file hash, family, search statistic, why it was kept) is committed. Then all of them run in one
   batch into a sealed ledger, and no number is shown. Before anything of the confirmation period is read, the batch repeats
   the search run of every listed file; if one does not give its logged result, nothing is confirmed and nothing is written.
   Then the ledger is opened, once; after that no confirmation can run. A confirmation run that fails or is interrupted is a
   ledger row too.
7. **What is kept.** A strategy enters the list when it passed the look-ahead check and its review and its primary statistic
   has |t| of 2 or more in the search; within a strategy family the largest |t| goes first, and of strategies that are the same
   signal in other words only one is kept. At most 12 strategies enter the corrected family. Three kinds are confirmed outside
   it, without a correction and without a verdict: the designated regression on the probabilities of a t0 (the owner's
   question, confirmed whatever its search statistic), strategies that relate to a seen result (rule 9), and two placebo
   strategies with random signals as a check of the machinery. The choice of what to keep does not use section 8 of
   `docs/experiments/ms4-trading.md` or `results_development.json`.
8. **Reading the confirmation.** In the corrected family a p-value is one-sided, in the direction of the strategy's search
   estimate; a confirmation that did not run counts with p = 1. Holm's correction over the family decides. A strategy is
   **replicated** when its Holm-adjusted p is below 0.05; **contradicted** when its confirmation estimate has the opposite sign
   with a two-sided p below 0.05, or lies further from its search estimate than 1.96 standard errors of the difference;
   **inconclusive** otherwise. The Benjamini-Hochberg values are reported next to Holm's and decide nothing. Every strategy is
   reported with its confirmation estimate and 95% interval.
9. **Seen results.** Before this design was written, these were seen on all development rows, 2023 and 2024 included
   (`docs/experiments/ms4-trading.md`, section 8): the slope of Test 1 and the alpha of Test 2 for each of the six families
   (V5), for the six together in one sort (V6a) and within family (V6b), and for the registered probability on revenue. Once
   the same specification is run on the search rows, its result on the other rows follows roughly by subtraction. A strategy
   **relates to a seen result** when both hold. (1) Its signal is built from nothing but probability columns: of the claim, of
   the other claims of its company-day, and, for standardising, sorting or fitting weights, of earlier claims of its family or
   of all companies; counts of claims, missing-family indicators and a fill for a missing family are still nothing but
   probability columns. (2) Its outcome holds the release: the abnormal return at the release (three-factor or
   market-adjusted), or any window or position that includes day 0 to day +2 of the release, wherever it starts. Such a
   strategy says so in its file (`SEEN`), and is confirmed outside the corrected family. A signal that also uses the same
   company's earlier rows, returns, or a feature of the claim or the company is not of this kind; in doubt a file names the
   seen result, the side that cannot enlarge the corrected family.
10. **Everything tried is counted.** Every search run is a line of the trial log, failed runs included, with the file's hash, the
    lab's version, who ran it, the primary and secondary statistics, the number of measure calls and the look-ahead check; a
    copy of every searched file is kept by its hash. Nothing a file prints during a search run reaches the screen. Statistics
    computed on search rows outside the `search` command (by the reviewers of the lab, for example) are listed in `looks.md`.
    The report gives, per strategy family, the runs and the statistics examined. A change of the lab's code after a search run
    means one new search run of each kept file before the batch; such re-runs are noted in `looks.md` as re-runs.
12. **The outcome of a window longer than five sessions** is not the three-factor return of Test 1 as it stands. That model
    subtracts, on each session, the stock's mean abnormal return of the year before; over 20 sessions the result goes with the
    past year's return whatever the signal (found in round 1: -4.5 pp per standard deviation of that return, t -8.7). Such a
    window uses the same betas without the intercept, or the market-adjusted return; the lab refuses the other. A slope may
    also be taken within the calendar month of its outcomes, against shocks common to bunched outcome days.
11. **Licensed data.** CRSP returns stay local (ADR-0003). The trial log and the ledger hold statistics only.

## 5. The two standard measures, and what the confirmation can show

They follow Test 1 and Test 2 of the registered test, so that a number here can be read next to V1 to V6. `check` reproduces
V6b's slope, standard error and alpha from the lab.

- **Slope.** Least squares of an abnormal return on a signal, errors clustered by company (the factor G/(G-1) x (N-1)/(N-K),
  Student's t with G-1 degrees of freedom). The abnormal return is the three-factor one of Test 1 (betas with an intercept on
  sessions -250 to -30 before the window), over the window the strategy names. Reported per standard deviation of the signal.
- **Alpha.** A calendar-time long-short portfolio: positions of a leg weighted equally, an empty leg earns the risk-free rate,
  trades at the close, costs on the sum of absolute weight changes. Alpha on the three factors plus momentum, Newey-West errors
  with 5 lags. Gross is the primary figure; net of 10 bps a side is always reported next to it. Two rules differ from Test 2
  and are the same in search and confirmation: a session counts only when each leg in use holds at least 10 positions, and a
  position that is rolled into the next one of the same company and leg pays no cost at the roll.

An independent review measured on search rows, before any strategy ran, that company clustering and 5 lags are adequate
(placebo signals reject at 4 to 6%; longer lags do not raise the error), and how precise a confirmation of this size is. Its
figures, from two-year windows of the search rows thinned to the confirmation's size under a cut by issue date:

| Measure | Standard error | Found with a probability of 80%, one test | With Holm over 12 to 20 tests |
|---|---|---|---|
| Slope, claim-level signal | 0.30 to 0.37 pp per standard deviation | 0.8 to 1.0 pp | 1.1 to 1.4 pp |
| Slope, company-day signal | 0.33 to 0.34 pp | 0.9 pp | 1.3 pp |
| Alpha held to the release | 7 to 11% a year | 21 to 32% | 29 to 44% |
| Alpha held 20 sessions | 14 to 43% a year | 38 to 121% | 53 to 167% |

The rule of this design (outcomes and sessions of 2023 and 2024, whenever the claim was issued) has about half again as many
rows and gave 15 to 19% smaller errors for slopes and 22 to 48% smaller ones for alphas held to the release in the same
review; one-sided tests lower the thresholds further (2.5 standard errors for one test, 3.4 to 3.7 under Holm over 12 to 20).
Against that, the reference slope in the search is about 0.26 pp per standard deviation. **The confirmation can therefore
confirm only effects several times larger than what the search is likely to show. "Inconclusive" means not shown, in either
direction; the intervals are the result.**

## 6. Strategy families of the first round

Each is explored by its own agent in search mode. Later rounds are chosen from what the search shows. No confirmation runs before the search is closed, so there is no ledger to choose from.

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
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Sections 2 to 5 rewritten before any strategy ran: the confirmation is what the search could not see (outcomes and sessions of 2023 and 2024) instead of the claims issued in those years; a mechanical look-ahead check; one batch of confirmation runs from a committed list of at most 12, after the search is closed; one-sided Holm; three readings (replicated, contradicted, inconclusive); seen results named in full and confirmed outside the corrected family; two placebo strategies; what no split removes; what the confirmation can show | Five independent reviewers of the lab and the design (look-ahead, numbers, the probabilities, a dry run as an author, the statistical design) found that a fit on every row would have passed as a replication, that the first split wasted a fifth of the search claims and half of the precision, and that rule 8 named only one of the results already seen |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Rules 2, 3, 4, 6, 9 and 10 tightened after a second review of the lab (three reviewers; 40 findings, 3 blockers), before any strategy ran: look-ahead cuts inside a year, a quarter and a month; rows, measure calls, the primary and a position's last day compared as well as signals; the check repeated inside the confirmation period; an outcome accepted only on its public day and with the lab's values; every measure result returned and counted; no confirmation unless every search run reproduces; the definition of a seen result made exact | The reviewers showed, on the search rows and on a synthetic world, files that passed both mechanical checks and would have been read as replicated: a statistic over the issue year, a frame filtered on its own outcome, an in-file sweep that returns its best statistic |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Rule 12 added after round 1 and before round 2: a window longer than five sessions uses the betas-only three-factor return or the market-adjusted one; a slope within the month of its outcomes is available. Round 1's 20-session results stay in the trial log as they were run | The verdict-surprise researcher found that every |t| above 2 of round 1 on a 20-session three-factor return came with the return model: the fitted intercept of the year before, charged 20 times |
