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
13. **Descriptions of the release are not strategies.** How the return of a release goes with the verdict it brings (and with
    the probability the claim had) is a question about the result day that no position can trade: the return and the verdict
    arrive together. Such a file has KIND `event` and a primary from `lab.reaction` (the slope's estimator, counting the rows a
    slope leaves out because their outcome is realised by the day their signal is complete; optionally on the size of the
    return). It is searched, reviewed, and confirmed in the same batch on what the search could not see, but outside the
    corrected family and without a verdict.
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

Nothing in this section is evidence. Not investment advice; a guidance miss is not an accusation of bad faith.

### 7.1 The search (search rows only: claims issued to 2022-12-31, nothing later than 2022-12-30)

Three rounds of researchers, one per strategy family (14 families in round 1, 12 in round 2, 4 in round 3, each briefed with
what the earlier rounds found), and a reviewer for every strategy its researcher kept. 141 strategy files (138 by the
researchers, the reference line and two placebos), 154 search runs by their authors, one failed run (a round-3 file whose id
column repeated; corrected and run again), every look-ahead check of a logged primary true. The trial log holds 171 runs and
1,586 statistics; those computed outside it are in `looks.md`.

| Round | Family | Files | Runs | Statistics | Largest primary |t| (file) | Primaries with \|t\| >= 2 |
|---|---|---:|---:|---:|---|---:|
| 1 | company_relative | 6 | 7 | 52 | -1.47 (`relative_own_excess_release`) | 0 |
| 1 | company_state | 3 | 4 | 38 | +0.65 (`state_monthly_live`) | 0 |
| 1 | composite_no_fit | 6 | 7 | 67 | -1.62 (`composite_fammean_release`, seen) | 0 |
| 1 | disagreement_within_t0 | 6 | 7 | 59 | -1.96 (`disagree_min_release`, seen) | 0 |
| 1 | holding_window | 6 | 7 | 56 | +1.98 (`window_day_z_d1_60`, seen) | 0 |
| 1 | interactions | 6 | 7 | 58 | +1.35 (`interact_width_car`) | 0 |
| 1 | linear_regression | 6 | 6 | 35 | -1.42 (`linreg_event_ols`, seen) | 0 |
| 1 | model_vs_market | 4 | 4 | 34 | +1.18 (`market_product_drift20`) | 0 |
| 1 | nonlinear_models | 6 | 7 | 42 | -2.36 (`nonlin_rf_event_drift20`) | 1 |
| 1 | regularised_linear | 6 | 7 | 91 | -1.53 (`reglin_claim_lasso_car`, seen) | 0 |
| 1 | revision | 5 | 6 | 43 | +0.75 (`revision_day_mean_drift20`) | 0 |
| 1 | several_models | 6 | 6 | 41 | +1.22 (`models_edge_b0_drift20`) | 0 |
| 1 | tails | 5 | 6 | 43 | -1.22 (`tails_low_quintile_drift20`) | 0 |
| 1 | verdict_surprise | 5 | 6 | 65 | -3.52 (`surprise_claim_drift20`) | 3 |
| - | placebo | 2 | 2 | 2 | -1.54 (`placebo_claim_random`) | 0 |
| - | reference | 1 | 1 | 2 | -1.18 (`ref_claim_p_within_family`, seen) | 0 |
| 2 | after_verdict | 4 | 5 | 107 | -3.29 (`verdict2_all_base_rate`) | 2 |
| 2 | announcement_history | 5 | 5 | 47 | -1.79 (`annhist_p_minus_record_release`) | 0 |
| 2 | attention | 5 | 5 | 55 | +1.87 (`attention_friday_drift`) | 0 |
| 2 | constrained_models | 4 | 4 | 42 | -1.75 (`constrained_bins_drift20`) | 0 |
| 2 | drift_clean | 3 | 3 | 28 | +0.68 (`drift_event_z_s1_20`) | 0 |
| 2 | fold_aware_release | 4 | 4 | 34 | -1.01 (`fold_claim_z_release`, seen) | 0 |
| 2 | guidance_revision | 5 | 5 | 61 | +2.32 (`guidrev_capex_sign_drift`) | 2 |
| 2 | initiation_and_horizon | 5 | 5 | 46 | -1.91 (`init_z_initrows_car`, seen) | 0 |
| 2 | market_state | 4 | 4 | 42 | +1.67 (`regime_vol_p_drift20`) | 0 |
| 2 | pre_release | 2 | 2 | 16 | -1.29 (`prerelease_p_minus_record`) | 0 |
| 2 | reaction_credibility | 3 | 3 | 35 | +0.81 (`reactcred_agree_drift20`) | 0 |
| 2 | size_neutral | 3 | 3 | 26 | +0.40 (`sizeneutral_monthly_in_size`, seen) | 0 |
| 3 | release_reaction (descriptions, rule 13) | 4 | 4 | 39 | -1.69 (`react_headline`, seen) | 0 |
| 3 | through_the_release | 3 | 3 | 33 | -1.01 (`lottery_lowp_record`) | 0 |
| 3 | after_the_release_return | 4 | 4 | 33 | -1.47 (`postrel_release_drift`) | 0 |
| 3 | after_the_verdict_extremes | 4 | 5 | 39 | +0.69 (`aftermiss_head_ext5`) | 0 |

Statistics counts per run are the larger of the measure calls and one plus the secondaries; a run repeated to read a lost record
counts twice. Seventeen further runs are in the trial log under their own authors and not in this table: five by reviewers
repeating a kept file, and twelve re-runs of the files that might be confirmed, six on the lab before round 3 and six on the
final lab.

**The owner's question.** A linear regression on the several probabilities of one t0 does not predict the abnormal return on the
search rows. The designated strategy (`linreg_event_ols`: per company-day, a yearly walk-forward least-squares fit of the first
release's return on the six family means of `p`) gives -0.32 pp per standard deviation of its prediction (t -1.42, n 2,509,
negative in both halves). Comparing each claim only with its own family and issue year (`fold_event_ols`) gives -0.18 pp (t
-0.68), and allowing only non-negative coefficients (`fold_event_nnls`) -0.09 pp (t -0.42). Ridge, lasso, elastic net, LightGBM,
random forests, monotone LightGBM and walk-forward bins on the probabilities with size, horizon and family give |t| below 1.8
and signs that change between learners and halves. No-fit composites of the claims of a day (mean, minimum, maximum,
dispersion, product, weakest link) give |t| below 2 on the release and on the 20 sessions after the filing.

**Everything else.** Of the 123 primaries of rounds 1 and 2 outside the placebos and the reference line, 8 have |t| of 2 or
more, against 5.6 expected if every one were noise; the standard deviation of the 123 t-statistics is 1.14. Round 3 added 14
primaries with a t (one alpha had too few positions), none with |t| of 2: 8 of 137 overall, about 6.2 expected. Three of the eight, and all three with |t|
above 3, are one idea: the verdict, once public, against the returns of the following 20 sessions.

**What the search learned about measurement** (rule 12). The three-factor return of a window longer than five sessions goes
with the stock's return of the year before whatever the signal, because the fitted intercept is subtracted on every session:
-4.5 pp per standard deviation of that return over 20 sessions (t -8.7), against -0.9 pp (t -1.7) market-adjusted. Every round-1
result on a 20-session three-factor window is read with this in mind; round 2 used the betas without the intercept, the
market-adjusted return, and the slope within the month.

**Closing review.** Every primary with |t| of 2 or more was read again by an independent reviewer and a refuter, against the
rules and against the keeping conditions its round's brief set before any run (round 1: the look-ahead check, |t| of 2, the same
sign in both halves, a reason; round 2 adds the slope within the month with |t| of 1.5 and the sign written down before the
statistic was first seen).

| Strategy | Search primary | Review / refuter | Round conditions | Outcome |
|---|---|---|---|---|
| `surprise_claim_drift20` | -0.79 pp, t -3.52 | reject / reject | not met (no reason for the sign found) | three-factor 20-session window (rule 12); market-adjusted t -1.23 |
| `verdict2_all_base_rate` | -0.81 pp, t -3.29 | reject / pass | not met (sign taken from a statistic already seen) | market-adjusted t -1.11; verdict-day alpha t -0.17 |
| `verdict2_nonheadline_base_rate` | -0.99 pp, t -3.17 | pass / pass | met | **kept**: market-adjusted t -2.46, within the month t -3.05, both halves negative; alphas weak (t -1.80 per claim, -0.38 per verdict day) |
| `surprise_claim_drift20_prior` | -0.59 pp, t -2.72 | reject / reject | not met | three-factor 20-session window (rule 12) |
| `surprise_nonheadline_drift20` | -0.70 pp, t -2.44 | pass / reject | not met (its written sign was positive) | the same signal as the kept verdict file; one secondary on a three-factor 20-session window, which the lab now refuses |
| `nonlin_rf_event_drift20` | -0.70 pp, t -2.36 | reject / reject | not met | three-factor 20-session window (rule 12); the boosted model on the same inputs t +0.11 |
| `guidrev_capex_sign_drift` | +1.57 pp, t +2.32 | pass / pass | met by the letter, not by the intent (its sign was written after the same statistic had been seen as a secondary of its parent) | **the owner's call**: within the month t +2.28, market-adjusted t +2.37; 211 company-days of 73 companies; no alpha (too few positions) |
| `guidrev_dp_with_dmid_drift` | +0.85 pp, t +2.09 | pass / pass | not met (within the month t +1.30) | not kept |

The kept verdict strategy is about the project's verdicts, not about `p`: on the same rows the model's probability adds nothing
to the verdict (`verdict2_model_contribution`: t +0.43).

**Round 3: the owner's result-day hypothesis** (added after the closing review and before the batch; rule 13). The hypothesis:
a claim that is near certain to be met moves the price little when the result is released, because its good news is already
in the price; so bet on unlikely outcomes, and study the result day and the days after it (for example, short a near-certain
claim that missed). The release return happens with the verdict, so no position can be taken on it: the first part is a
description of the release (`lab.reaction`, KIND `event`), never a strategy, and outside the corrected family. The designated
description `react_priced_in` (given the verdict, the release return against the claim's probability standardised in its family
and issue year) gives -0.30 pp per standard deviation (t -1.14, n 10,637 claims): the predicted sign, both halves negative, not
significant; at one row per release t -1.47, on revenue and non-GAAP claims alone t -1.69. That a near-certain claim moves the
price less in size (|release return| against `p`, given the verdict: t -2.77) is company size and past volatility: with both as
controls t +0.08.
The strategies of the round are nulls: holding through the release on a low or high `p` (alphas t -1.01 to +0.70), the release
return times the model's surprise against the 20 sessions after it (|t| below 1.5), shorting a near-certain claim that missed
or buying an unlikely one that was met over the following 5 or 20 sessions (|t| below 0.7). Two-legged alphas on rare
outcomes have few positions at search size (28 sessions with both legs for the headline long-short); no primary of the round
has |t| of 2, so the round added nothing to the corrected family.

### 7.2 The confirmation

**How it ran.** The list (`submissions.json`, committed before the batch) held one strategy in the corrected family,
`verdict2_nonheadline_base_rate`, and outside it the owner's two designated questions (`linreg_event_ols`, `react_priced_in`),
the reference line and the two placebos. The capex guidance file (`guidrev_capex_sign_drift`) was left out: the owner gave no
instruction to add it, and its sign had been written after the same statistic was seen. Before the batch the six files were
searched once more on the final lab (`rerun_before_batch`): each gave its logged primary to every printed digit; the full cache was
rebuilt in place and `check` reproduced V6b (as it had, slope and standard error to ten digits and alpha to nine, on the lab
before round 3). The batch ran once on 2026-11-30 (`confirm`; six ledger rows, none failed): every search run reproduced before it,
and for every file the signals of the search rows and the look-ahead check at 2023-08-16 and 2024-03-13 found no change. The
ledger was opened once (`report --open-ledger`: `report.md` and `ledger_opened.json` in `docs/evidence/ms4/trading/exploration/`).

| Strategy | Role | Search | Confirmation (outcomes of 2023 and 2024) | n | p, one-sided | Reading |
|---|---|---|---|---:|---:|---|
| `verdict2_nonheadline_base_rate` | the corrected family (1 test) | -0.99 pp, t -3.17 | -0.07 pp (95% -0.72 to +0.58), t -0.20 | 3,610 | 0.42 (Holm 0.42) | not replicated (labelled contradicted, see below) |
| `linreg_event_ols` | designated: the owner's regression | -0.32 pp, t -1.42 | +0.005 pp (95% -0.42 to +0.43), t +0.02 | 1,893 | 0.51 | no verdict |
| `react_priced_in` | designated: the owner's result-day hypothesis (a description) | -0.30 pp, t -1.14 | -0.23 pp (95% -0.60 to +0.15), t -1.19 | 6,102 | 0.12 | no verdict |
| `ref_claim_p_within_family` | reference line (seen) | -0.26 pp, t -1.18 | -0.36 pp (95% -0.74 to +0.03), t -1.82 | 6,545 | 0.03 | no verdict |
| `placebo_claim_random` | placebo | -0.13 pp, t -1.54 | +0.20 pp (95% -0.02 to +0.42), t +1.81 | 6,545 | 0.96 | no verdict |
| `placebo_event_random_alpha` | placebo | alpha -2.1% a year, t -0.85 | +0.7% a year (95% -7.8% to +9.3%), t +0.17 | 480 sessions | 0.57 | no verdict |

Slopes are per standard deviation of the signal; one-sided p-values are in the direction of the search estimate (rule 8).

**Reading.** Nothing replicated. The one strategy in the corrected family, the verdict minus the family base rate on the
non-headline families against the 20 sessions after the verdict, went from -0.99 pp (t -3.17) in the search to -0.07 pp (t
-0.20) on outcomes the search could not see. The report labels it "contradicted" by the second clause of rule 8 alone (the estimates
further apart than 1.96 standard errors of their difference), and only just: the difference is +0.92 pp with a standard error of
0.45 pp, a ratio of 2.03; a 3.5% larger standard error, or a confirmation estimate 0.03 pp more negative, would read
"inconclusive". The confirmation has the same sign and is near zero, so the honest reading is that the search effect did not
reproduce, not that there is an effect of the opposite sign. A shrinking estimate is what a selected result does: it was picked
from 215 statistics in its family (107 by its researcher; 1,586 in all), in which the all-families version had a larger primary
(t -3.29). The pure-noise slope placebo crosses the same clause 2 between its two periods
(ratio 2.37; the report shows no reading for a placebo).

The owner's two questions: a linear regression on the six probabilities of a company-day shows no sign of predicting the first
release's abnormal return (t +0.02, 95% interval -0.42 to +0.43 pp per standard deviation, after -0.32 pp, t -1.42, in the
search); the interval still holds an effect as large as the search's, so a small one is not excluded. On the result-day hypothesis, a higher probability goes with a lower
release return given the verdict in both periods (t -1.14 and -1.19), the sign the hypothesis predicts, but neither is
significant; the data neither show that the good news of a near-certain claim is priced in nor rule it out. The reference line,
Test 1's within-family slope, has the same negative sign as V6b (t -1.82, one-sided p 0.03, outside the family); V6b was seen
on these rows, so this is not a blind confirmation.

**Are the standard errors right?** An independent check drew 200 random signals per claim on the same rows and measured each with
the lab's estimator (standardised signal, standard errors clustered by company): the t-statistics have a standard deviation of
0.98 on the search rows and 1.03 on the confirmation rows, and |t| exceeds 1.96 in 5.5% of draws in both. The clustered standard
errors are not too small, and the slope placebo's t of -1.54 (search) and +1.81 (confirmation) are ordinary draws. Limits: 200
draws rule out an understatement of about 9% or more on the search rows and about 14% or more on the confirmation rows (upper 95%
bounds of the standard deviation of t: 1.09 and 1.14), not a smaller one; signals shared across companies on one outcome day gave a standard
deviation of 1.10 on the confirmation rows (not significant), a hint that dependence across companies on a date could matter
for such signals. The check is listed in `looks.md`. The search and confirmation estimates of the kept strategy and the reference
line, recomputed from the full cache with separate code, agreed to ten significant digits (the slope placebo's to nine); every
other cell was checked against the ledger.

**Notes.** The two halves of a strategy split at 2020-12-31, so in the confirmation the early half has no rows (two, too few to run, for
`linreg_event_ols`) and the late half is the primary or nearly so: they are not independent support. A verdict made public in December 2022 whose 20-session window ends in 2023
is a confirmation row, because its outcome was not visible to the search (rule 5). The capex guidance file stays a search result
(t +2.32 on 211 company-days of 73 companies) that was never confirmed.

**What follows.** No strategy of the exploration reached the bar of rule 7 and replicated, so none is proposed as a variant for
the addendum and nothing here asks for the held-out read of ADR-0043 item 8. The search, its trial log and this ledger stay as
the record of what was tried.

## 8. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-11-30 | juyuanjuyuan (owner; agent session) | First version: the design, before any strategy ran | The owner's request to try combinations of the probabilities of a t0 and other strategies |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Sections 2 to 5 rewritten before any strategy ran: the confirmation is what the search could not see (outcomes and sessions of 2023 and 2024) instead of the claims issued in those years; a mechanical look-ahead check; one batch of confirmation runs from a committed list of at most 12, after the search is closed; one-sided Holm; three readings (replicated, contradicted, inconclusive); seen results named in full and confirmed outside the corrected family; two placebo strategies; what no split removes; what the confirmation can show | Five independent reviewers of the lab and the design (look-ahead, numbers, the probabilities, a dry run as an author, the statistical design) found that a fit on every row would have passed as a replication, that the first split wasted a fifth of the search claims and half of the precision, and that rule 8 named only one of the results already seen |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Rules 2, 3, 4, 6, 9 and 10 tightened after a second review of the lab (three reviewers; 40 findings, 3 blockers), before any strategy ran: look-ahead cuts inside a year, a quarter and a month; rows, measure calls, the primary and a position's last day compared as well as signals; the check repeated inside the confirmation period; an outcome accepted only on its public day and with the lab's values; every measure result returned and counted; no confirmation unless every search run reproduces; the definition of a seen result made exact | The reviewers showed, on the search rows and on a synthetic world, files that passed both mechanical checks and would have been read as replicated: a statistic over the issue year, a frame filtered on its own outcome, an in-file sweep that returns its best statistic |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Rule 12 added after round 1 and before round 2: a window longer than five sessions uses the betas-only three-factor return or the market-adjusted one; a slope within the month of its outcomes is available. Round 1's 20-session results stay in the trial log as they were run | The verdict-surprise researcher found that every |t| above 2 of round 1 on a 20-session three-factor return came with the return model: the fitted intercept of the year before, charged 20 times |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Rule 13 and a round 3 added after the closing review and before the confirmation batch: descriptions of the release (KIND `event`, `lab.reaction`), confirmed outside the corrected family; strategies held through the release or entered after the verdict | The owner's hypothesis that a near-certain claim moves the price little on the result day, and the request to study the result day and positions such as shorting a near-certain claim that missed. Run before the batch so that the batch confirms what round 3 keeps |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | Section 7 completed: round 3 in 7.1; 7.2 the one confirmation batch, the opened ledger, its reading and an independent check of the numbers and the standard errors | The batch ran and the ledger was opened once; two independent agents recomputed the estimates of the kept strategy and the reference line from the cache and every p, flag and report cell from the ledger |
