# Task: beat the analysts' consensus at predicting whether a company meets its own revenue guidance

## Setting (a research project; development data only)
- Units: forward-looking **revenue guidance claims** made by US companies in SEC filings (8-K earnings releases, 10-K/10-Q),
  2016-2024. A claim is e.g. "FY2019 revenue between $100m and $110m" or "Q3 revenue growth of at least 5%". Each claim is either
  fulfilled or not, judged against the first-reported XBRL actual (fulfilled = actual >= low end of the range, roughly).
- ~3,900 development claims from ~340 companies (the 50 largest Nasdaq companies of 2015 plus 300 smaller/more volatile ones),
  about 80% fulfilled; about half full-year targets, half single-quarter targets.
- **Snapshots:** each claim is predicted at many dates tau between its issue date (t0) and the day before the company's earnings
  release for the target period (weekly, plus 180/90/60/30/14/7/1 days before the release). Every feature must be known by tau
  (point in time). ~119k snapshots.
- **Target:** P(fulfilled) at each snapshot. Metric: Brier score (also AUC, ECE), compared at fixed points before the release, with
  company-clustered bootstrap 95% intervals. Evaluation: rolling yearly folds, test years 2019-2024 (train on claims resolved
  before year Y-1, calibrate on those resolved in Y-1, test on claims issued in Y).

## Current models
- **Dynamic model** (no analyst data): LightGBM classifiers (full-year: monotone constraints, beta calibration; single-quarter:
  Platt calibration), each claim's snapshots weighted to 1 in total, 3 seeds averaged. Features known by tau:
  - time: days since issue, days to period end, share of the period elapsed;
  - later guidance mentions of the same target by the company: reaffirmations, updates (raised/cut), latest midpoint vs threshold;
  - the company's own first-reported quarterly revenue from XBRL (known from the 10-Q/10-K filing date): latest YoY growth,
    quarters of the target year reported, growth still needed, a naive full-year nowcast vs the threshold;
  - other companies' revenue shocks (YoY growth vs own trend) for the same calendar quarter, by SIC2 / SIC division / market;
  - at-issue features: range width, horizon, hedge words, revenue history/volatility, gross margin, size, the company's track
    record of meeting guidance.
- **Consensus-only model:** the same model on time + I/B/E/S revenue consensus features (median relative to the threshold, vs the
  latest guidance, dispersion, number of analysts, net revisions, 1-month change, age).
- **Both:** dynamic + consensus features.

## Results so far (development; Brier difference vs consensus-only; negative = better than the analysts)
| Days before release | dynamic (no analyst data) | dynamic + consensus |
|---|---|---|
| 180 | +0.006 (tie) | -0.012 [-0.022, -0.003] (beats) |
| 90 | -0.002 (tie) | -0.008 [-0.015, -0.002] (beats) |
| 30 | +0.008 [+0.003, +0.014] (analysts better) | -0.003 [-0.007, +0.002] (tie) |
| 7 | +0.012 (analysts better) | tie |
- The consensus is strongest near the release, for single-quarter claims, and for guidance not yet revised.
- At issue (t0) nothing beats the base rate (~0.80 fulfilled).
- Consensus coverage is ~98% of snapshots, so "companies analysts do not cover" is not a big lever in this sample.

## Goal, in priority order
1. A model that does **not** use analyst data and beats the consensus (especially near the release, 30 days).
2. A model that uses analyst data and beats the consensus alone.
3. The scenarios (claim kinds, horizons, company and coverage conditions) where our model beats the analysts.

## Data available (point in time)
- SEC filings: 8-K earnings releases, 10-K, 10-Q full text (sentences with section labels), filing acceptance times.
- XBRL first-reported facts: quarterly revenue, gross margin, etc., with the date each became public.
- The company's guidance history (all guidance mentions extracted by an LLM, with dates).
- SIC codes; real-time macro vintages (Philadelphia Fed). No price data in the model (licensed CRSP exists locally for research).
- I/B/E/S monthly summary (consensus median/mean, stdev, high, low, number of estimates, up/down revisions, actuals) — licensed,
  research only.

## Constraints
- Never use outcomes after tau; never use the 2025+ held-out claims for model work; report every variant tried.
- Pretrained LLMs have seen 2016-2024 outcomes: any LLM used to predict outcomes on development data is contaminated (look-ahead
  bias); LLM feature extraction from text is less exposed but still a risk to state.
- CPU only (a laptop); LightGBM-scale models are fine; small neural models are fine.
