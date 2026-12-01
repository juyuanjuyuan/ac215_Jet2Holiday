# M4-04.4 and M4-04.9: event table of the trading test

Written by `python -m src.eval.trading_events` (command in `src/eval/README.md`). Rules: protocol
`docs/experiments/ms4-heldout-protocol.md`, section 10. Plan: `docs/plans/milestone4/04-trading-backtest.md`. Work log:
`docs/worklog/juyuanjuyuan/1128.md`, entries "M4-04.4 event table of the trading test" and "M4-04.9 event rows for the development
claims of every scored family".

Not investment advice. A guidance miss is not an accusation of bad faith.

| Path | What |
|---|---|
| `events.parquet` | one row per claim (first issue), 18,720 rows: 18,159 development claims issued 2019 to 2024, of six families (the claims of M4-15's table, `src.predict.families.build_table`), and the 561 held-out claims of `../heldout/a0/claims.parquet` (revenue). Identifiers, dates and probabilities; no verdict, and no return, price or factor value |
| `manifest.json` | the inputs with their sha256, the code commit, the counts by split, family and reason, the check of the session rules against the price and factor files' dates, the held-out access log's line count before and after (equal: no held-out label row was read), and the tercile breakpoints |
| `families_heldout/` | M4-04.9 (c): the table V5 and V6 run on: every row of `events.parquet` unchanged, and the 928 held-out claims M4-15's bundle scored in its one held-out evaluation (PR #261; revenue 585, of which 561 are the A0 claims above, which gain `p_families`; gross margin 71; capex 216; directional 56), 19,087 rows. Their predicates come from one logged final-evaluation read of the label run (addendum section 5); its `manifest.json` records the read (access log 4 to 5 lines) and the checks |
| `tests/` | M4-04.5, M4-04.6: the results of Test 1 and Test 2 on this table (`tests/README.md`): the held-out result of V1 to V4, run once; the development results (V5 per family, V6 in the block `pooled`); and the held-out result of V5 and V6 on `families_heldout/` (`results_heldout_families.json`), run once |
| `exploration/` | M4-04.10: an exploration of strategies on development rows, not evidence (`exploration/README.md` is the authors' guide): the strategy files, the trial log of every search run (statistics only), the committed list of strategies to confirm, and the report of the one confirmation batch. Design and results: `docs/experiments/ms4-trading-exploration.md` |
| `calibrations.py`, `calibrations.txt` | which calibration of M4-15's unified model `p_families` is, checked against M4-15's records, and how the four calibrations in M4-15's file differ in rank and terciles (section "Calibration of `p_families`"). Aggregates over development claims; no outcome and no return is read |

## Use

- **`split` decides what a row may be used for.** `development` rows are for writing and testing the code of Test 1 and Test 2
  (M4-04.5, .6). They are never evidence. `heldout` rows are the only evidence rows; join returns to them once, with the finished code,
  and report every variant of section 10. Never use them to choose a specification (AGENTS.md section 5).
- **The registered tests (section 10, V1 to V4) use the rows with `p`:** the claims the frozen candidate (group A, revenue) scored,
  2,607 development and 561 held-out. These 3,168 rows are the first build's, unchanged in every column.
- **The other development rows** (41 revenue claims group A did not score, and gross margin, capex, non-GAAP, directional and
  non-numeric) are there so that the code can be written and tested on every family. They are not part of a registered test:
  - `p_families` is the rolling-fold probability of the model M4-15.10 kept (`unified_tpfn35_platt`: the unified TabPFN 3.5 model
    with one Platt map, column `p_uni_tpfn35_platt`), on all 18,159 development claims (the 2,607 of group A have both
    probabilities). It comes from `predictions.parquet` of M4-15's run `m415_unified_20261124_b`
    (`gs://claimledger/runs/m415/m415_unified_20261124_b/`, uploaded by longtimenos on 2026-11-28; sha256 `5b9d2fd1...`, the one in
    M4-15's run record). Only the claim id, family, fold and that column were read. Why this calibration and not another of the
    file's four: section "Calibration of `p_families`";
  - a non-numeric claim's event rule is not in section 10 (below);
  - **this table has no held-out row for these families; `families_heldout/` has.** The team decided the held-out read of
    ADR-0043 item 8 on 2026-11-30 (PR #261) and named V5 (each family on its own) as a use of its probabilities; V6 (all families in
    one test) uses the same probabilities on the owner's go-ahead (`docs/experiments/ms4-trading-addendum.md`, section 5 for the
    held-out rows).
- A development probability is out of sample: `p_source` and `p_families_source` are the fold of the claim's issue year (`fold_2019`
  .. `fold_2024`), a model fitted on outcomes public before that year. `p` is rounded to 4 decimals in the frozen run's file;
  `candidate_p` and `p_families` are not rounded.
- **The two probabilities are different models.** On the 2,607 claims that have both, their correlation is 0.53 (rank 0.56). Never
  mix them in one test.
- Rows with `status` other than `ok` have no event (section 10: counted and excluded): 10 development and 2 held-out claims, all
  `no_resolving_release` (the company stopped filing before the target period was reported; the 2 held-out claims are the 2 that the
  group B scorer excluded as `no_release_date`).
- Tercile breakpoints for Test 2, fixed from the 2,607 development probabilities `p` before any return is joined: low 0.742167, high
  0.8482 (`manifest.json`, `tercile_breakpoints`). The same terciles of `p_families` over the 18,159 development claims are 0.703506
  and 0.820027 (`tercile_breakpoints_families`): **pooled over families**, so they mostly sort by family (the mean `p_families` is
  0.36 for capex and 0.69 to 0.76 for the others; 99.9 % of the capex claims are in the lowest pooled tercile). Variant V5
  therefore uses each family's own terciles. The pooled breakpoints are the Test 2 sort of V6a (addendum section 3), and V6b uses
  each family's own.

## Calibration of `p_families`

M4-15's file holds four calibrations of the unified TabPFN 3.5 model, each fitted per rolling fold (`src/predict/families.py`,
`calibration_fit`): `raw`, the model's probability; `platt`, one Platt map for all families; `fint`, one slope with an intercept
per family; `fplatt`, one Platt map per family. **`p_families` is `platt`** (`p_uni_tpfn35_platt`), and M4-04 does not choose it:

- it is the variant M4-15's rule kept (M4-15.10, 2026-11-24: the lowest claim-weighted development Brier over all families among
  the variants a bundle can serve) and the one the served bundle `m415_bundle_20261124_r1` is fitted with, so a test on it is a test
  of the probability the product shows. `tests/eval/test_trading_events.py` checks the code's constant against both records;
- it was fixed in `src/eval/trading_events.py` on 2026-11-28, before any return was joined to a row. `calibrations.py` reads no
  return and no outcome.

The choice is not neutral, which is why it is stated (`calibrations.txt`; 18,159 development claims):

| | `raw` | `platt` | `fint` | `fplatt` |
|---|---:|---:|---:|---:|
| Brier, all families (M4-15's `metrics.json`) | 0.172785 | 0.172181 | 0.177321 | 0.177937 |
| ECE | 0.0450 | 0.0150 | 0.0284 | 0.0321 |
| rank correlation with `platt` | 0.9664 | 1 | 0.8401 | 0.8065 |
| claims in the same pooled tercile as under `platt` | 86.3 % | | 68.3 % | 66.9 % |
| claims in the same within-family tercile as under `platt` | 83.9 % | | 70.2 % | 68.6 % |
| pooled tercile breakpoints | 0.746235, 0.871689 | 0.703506, 0.820027 | 0.714228, 0.830202 | 0.717418, 0.837425 |

Inside a fold a Platt map keeps the order of the raw probabilities (6 of 6 folds); each fold has its own map, so across folds the
order changes, and with it one claim in seven changes tercile between `raw` and `platt`. The per-family calibrations move more
claims and have the higher Brier. A result on another calibration is therefore another variant: appended in the addendum
(`docs/experiments/ms4-trading-addendum.md`) before it runs and reported next to this one, never in its place.

## The event of a claim

| Family | Resolving release (`release_basis`) |
|---|---|
| revenue, gross margin, capex, non-GAAP, directional | Section 10's rule on the claim's target fiscal period: the first earnings 8-K of the period accepted after `t0_at` and after `period_end` (`earnings_8k`). Without one: the filing that first reported the fact (`fact_filing`), or for a non-GAAP claim the release M4-12 read (`company_release`; none in this build). A directional claim's period is its window; a four-quarter window (`FY2022Q1-FY2022Q4`) ends with its last quarter |
| non-numeric | The evidence its verdict cites. An SEC filing of the processed run: its acceptance time (`evidence_filing`). A web page, or a filing the processed run does not hold: only its date is known (`evidence_date`, `release_at` at 00:00), and day 0 is that date when it is a session, else the next session |

The event does not depend on the verdict for a claim with a target period (a withdrawn claim keeps its period's release). For a
non-numeric claim the event is found by the reader that set the verdict, so its date is in the table and its verdict is not.

Caveats that matter for a test on these rows:
- **Capex is often first reported in the 10-Q or 10-K**, not in the earnings release; the event is the release all the same (the
  period's results became public then). The median gap from the release to the filing with the fact is 6 days.
- **Non-GAAP:** the earnings 8-K of the rule is the release M4-12 read for 4,213 of the 4,542 claims; for 329 the rule takes an
  earlier 8-K of the same period (a preliminary-results release, for example).
- **Non-numeric claims often resolve around a delisting** (a merger that closes): 199 of the 210 development events without Test 1
  coverage are theirs.
- A company has several claims on one event day: 18,149 development events fall on 4,935 company x event days. Cluster by company.

## Columns

| Column | Meaning |
|---|---|
| `claim_id`, `split`, `family`, `cik`, `company_group`, `inclusion_prob` | the claim (the proposition id of its first issue), its family (`revenue`, `gross_margin`, `capex`, `nongaap`, `directional`, `non_numeric`); `inclusion_prob` and `company_group` for the three ADR-0020 columns |
| `quantity`, `target_label`, `guided_low`, `guided_high` | the claim's predicate: for a non-GAAP claim M4-12's quantity and bounds; for a directional claim the directional quantity and its window, no bounds; empty for a non-numeric claim (its `target_label`, when it has one, is kept) |
| `guidance_accession`, `t0_at`, `t0_date` | the guidance filing and its EDGAR acceptance time (naive US/Eastern) |
| `entry_day` | the first NYSE session that opens (09:30) after `t0_at`; Test 2 enters at its close |
| `target_fy`, `target_fq`, `target_is_fy`, `period_end` | the target fiscal period (`target_fq` is 4 for a full year) and its nominal end; empty for a claim without one |
| `release_accession`, `release_at`, `release_basis`, `release_source_type` | the resolving release (table above) |
| `day0`, `day1`, `day2` | the first session that opens after `release_at`, and the next two: the window of Test 1; Test 2 exits at the close of `day2` |
| `est_first`, `est_last` | sessions -250 and -30 from `day0` (the beta window of Test 1) |
| `hold_sessions` | daily returns Test 2 holds: the sessions after `entry_day` up to `day2` |
| `p`, `p_source` | the registered probability that the guidance is met, at t0 (group A), and its source (`fold_<year>` or `heldout_a0`); empty for a claim group A did not score |
| `p_families`, `p_families_source` | the rolling-fold probability of M4-15's kept model (`unified_tpfn35_platt`) and its fold (`fold_<year>`): every development row, no held-out row; in `families_heldout/` also the 928 held-out rows, source `heldout_m415` (the bundle's held-out probability) |
| `status` | `ok`, or why the claim has no event |
| `permno` | the company's primary CRSP PERMNO on `day0` (`src/ingest/config/crsp_links*.csv`) |
| `t1_cov`, `t1_model`, `n_est` | Test 1: `covered`, or why not (`after_price_end`: day +2 is after the last price date, 2026-09-30; `no_permno`; `series_ends_in_or_before_window`); for a covered event, `ff3` when the beta window has at least 120 returns (`n_est`), else `market_adjusted` |
| `t2_cov` | Test 2: `covered`, or why not (`after_price_end`; `no_permno`; `no_price_rows`; `missing_return_in_window`: a day without a return inside the holding period; `series_ends_in_or_before_window`: a delisting inside it, where Test 2 uses the delisting return) |

## Counts (this build)

The rows of the registered tests (`p` is set):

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

Every development row, by family (the six counts are `evaluated_by_family` of M4-15's run `m415_unified_20261124_r1`):

| Family | Claims | Companies | With an event | Event basis | Company x event day | Test 1 covered | Test 2 covered |
|---|---:|---:|---:|---|---:|---:|---:|
| revenue | 2,648 | 136 | 2,644 | 2,642 `earnings_8k`, 2 `fact_filing` | 1,254 | 2,643 | 2,640 |
| gross margin | 268 | 29 | 267 | 267 `earnings_8k` | 191 | 267 | 267 |
| capex | 1,104 | 132 | 1,100 | 1,086 `earnings_8k`, 14 `fact_filing` | 523 | 1,091 | 1,091 |
| non-GAAP | 4,542 | 178 | 4,542 | 4,542 `earnings_8k` | 1,321 | 4,542 | 4,537 |
| directional | 320 | 102 | 319 | 308 `earnings_8k`, 11 `fact_filing` | 291 | 318 | 318 |
| non-numeric | 9,277 | 293 | 9,277 | 8,695 `evidence_filing`, 582 `evidence_date` | 3,468 | 9,078 | 9,073 |
| **all** | **18,159** | **300** | **18,149** | | **4,935** | **17,939** | **17,926** |

Test 1 not covered, development: 126 `no_permno` (no CIK-PERMNO link covers the event day), 84 `series_ends_in_or_before_window`.
Test 2 not covered: 139 `series_ends_in_or_before_window`, 68 `no_permno`, 11 `missing_return_in_window`, 5 `no_price_rows`. Of the
covered Test 1 events, 5 development events have fewer than 120 returns in the beta window (`market_adjusted`); every held-out and
every registered development event is `ff3`.

## Market data

Coverage was computed from the dates of `raw/crsp/` (the newest file per company; daily data to 2026-09-30, layer
`market-v0.2/2026-11-18`) and of `raw/kenfrench/factors-daily/2026-11-24/` (to 2026-09-30), copied to the local cache. CRSP rows are
licensed (ADR-0003): none is in this directory or anywhere in git. The session rules of `src/eval/sessions.py` equal the dates of the
factor files (3,457 sessions, 2013-01-02 to 2026-09-30) and of the price files (2,953 sessions, 2015-01-02 to 2026-09-30).
