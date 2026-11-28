# M4-04.4 event table of the trading test

Written by `python -m src.eval.trading_events` (command in `src/eval/README.md`). Rules: protocol
`docs/experiments/ms4-heldout-protocol.md`, section 10. Plan: `docs/plans/milestone4/04-trading-backtest.md`. Work log:
`docs/worklog/juyuanjuyuan/1128.md`, entry "M4-04.4 event table of the trading test".

Not investment advice. A guidance miss is not an accusation of bad faith.

| Path | What |
|---|---|
| `events.parquet` | one row per claim (first issue) with a probability at t0: 2,607 development claims (issued 2019 to 2024, the rolling-fold probability of the frozen A0 run) and the 561 held-out claims of `../heldout/a0/claims.parquet` (`candidate_p`). Identifiers, dates and probabilities; no outcome, and no return, price or factor value |
| `manifest.json` | the inputs with their sha256, the code commit, the counts by split and reason, the check of the session rules against the price and factor files' dates, the held-out access log's line count before and after (equal: no held-out label row was read), and the tercile breakpoints |

## Use

- **`split` decides what a row may be used for.** `development` rows are for writing and testing the code of Test 1 and Test 2
  (M4-04.5, .6). They are never evidence. `heldout` rows are the only evidence rows; join returns to them once, with the finished code,
  and report every variant of section 10. Never use them to choose a specification (AGENTS.md section 5).
- A development probability is out of sample: `p_source` is the fold of the claim's issue year (`fold_2019` .. `fold_2024`), a model
  fitted on outcomes public before that year. It is rounded to 4 decimals in the frozen run's file; `candidate_p` is not rounded.
- Rows with `status` other than `ok` have no event (section 10: counted and excluded): 4 development and 2 held-out claims, all
  `no_resolving_release` (the company stopped filing before the target period was reported; the 2 held-out claims are the 2 that the
  group B scorer excluded as `no_release_date`).
- Tercile breakpoints for Test 2, fixed from the 2,607 development probabilities before any return is joined: low 0.742167, high 0.8482
  (`manifest.json`, `tercile_breakpoints`).

## Columns

| Column | Meaning |
|---|---|
| `claim_id`, `split`, `cik`, `company_group`, `inclusion_prob`, `quantity`, `target_label`, `guided_low`, `guided_high` | the claim (its first issue); `inclusion_prob` and `company_group` for the three ADR-0020 columns |
| `guidance_accession`, `t0_at`, `t0_date` | the guidance filing and its EDGAR acceptance time (naive US/Eastern) |
| `entry_day` | the first NYSE session that opens (09:30) after `t0_at`; Test 2 enters at its close |
| `target_fy`, `target_fq`, `target_is_fy`, `period_end` | the target fiscal period (`target_fq` is 4 for a full year) and its nominal end |
| `release_accession`, `release_at`, `release_basis`, `release_source_type` | the resolving release: `earnings_8k` (the first earnings 8-K of the target period accepted after `t0_at` and after `period_end`) or `fact_filing` (the filing that first reported the fact, when there is no such 8-K) |
| `day0`, `day1`, `day2` | the first session that opens after `release_at`, and the next two: the window of Test 1; Test 2 exits at the close of `day2` |
| `est_first`, `est_last` | sessions -250 and -30 from `day0` (the beta window of Test 1) |
| `hold_sessions` | daily returns Test 2 holds: the sessions after `entry_day` up to `day2` |
| `p`, `p_source` | the probability that the guidance is met, at t0, and its source (`fold_<year>` or `heldout_a0`) |
| `status` | `ok`, or why the claim has no event |
| `permno` | the company's primary CRSP PERMNO on `day0` (`src/ingest/config/crsp_links*.csv`) |
| `t1_cov`, `t1_model`, `n_est` | Test 1: `covered`, or why not (`after_price_end`: day +2 is after the last price date, 2026-09-30; `no_permno`); for a covered event, `ff3` when the beta window has at least 120 returns (`n_est`), else `market_adjusted` |
| `t2_cov` | Test 2: `covered`, or why not (`after_price_end`; `missing_return_in_window`: a day without a return inside the holding period; `series_ends_in_or_before_window`: a delisting inside it, where Test 2 uses the delisting return) |

## Counts (this build)

| | development | held-out |
|---|---:|---:|
| claims | 2,607 | 561 |
| companies | 136 | 96 |
| with an event (`status` ok) | 2,603 | 559 |
| event from an earnings 8-K / from the fact's filing | 2,601 / 2 | 559 / 0 |
| company x event day | 1,245 | 278 |
| Test 1 covered, claims | 2,602 | 550 |
| Test 1 covered, company x event day | 1,244 | 272 |
| Test 1 not covered | 1 `no_permno` | 9 `after_price_end` |
| Test 2 covered, claims | 2,599 | 550 |
| Test 2 not covered | 3 `missing_return_in_window`, 1 `series_ends_in_or_before_window` | 9 `after_price_end` |

Every covered event of Test 1 has at least 120 returns in its beta window (`t1_model` is `ff3` for all).

## Market data

Coverage was computed from the dates of `raw/crsp/` (the newest file per company; daily data to 2026-09-30, layer
`market-v0.2/2026-11-18`) and of `raw/kenfrench/factors-daily/2026-11-24/` (to 2026-09-30), copied to the local cache. CRSP rows are
licensed (ADR-0003): none is in this directory or anywhere in git. The session rules of `src/eval/sessions.py` equal the dates of the
factor files (3,457 sessions, 2013-01-02 to 2026-09-30) and of the price files (2,953 sessions, 2015-01-02 to 2026-09-30).
