# Withdrawal candidates in `proc_20261030_r2` (M3-01.5)

Task M3-01.5, ADR-0022 (accepted 2026-11-12). Work log: `docs/worklog/ewu18/1104.md` on branch `ewu18/resolve-m3-01-withdrawn-adr`
(PR #99), entry "withdrawal candidate scan". Run on 2026-11-04 by ewu18 on a local, read-only copy of `processed/proc_20261030_r2/`
(copied 2026-10-31).

**A candidate is not a withdrawal.** These are sentences a phrase list flagged. Only candidates that the classifier
(`withdrawal_classify.py`, ADR-0022) answers `yes` with a grounded quote reach the resolver. Nothing here changes a verdict. The first
label run with withdrawals scans `proc_20261104_r1` (339 companies) again; its counts are in that run's evidence.

## What was run
```bash
uv run --project src/resolve python -m src.resolve.withdrawal_scan \
    --processed-dir ingest_outputs/extract_cache/proc_20261030_r2 --out-dir ingest_outputs/withdrawal_scan/v2
```
- Code: `src/resolve/withdrawal_scan.py`. Phrase list: `src/resolve/config/withdrawal_lexicon_v2.yaml` (sha256 `4626a6684f4a...`).
- Input: `sentences.parquet` sha256 `a1f05ec6a921...`, 9,090,345 sentences of 10-K, 10-Q and 8-K text.
- A sentence is a candidate when a withdrawal verb (withdraw, suspend, rescind, retract, discontinue, pull, "no longer reaffirm/provide/...",
  "should not rely") occurs within 12 words of guidance / outlook / forecast(s) / projections / financial targets / financial goals.
  "We are not providing guidance" alone is counted but never a candidate (ADR-0022 item 1).
- Reproducible: a second run wrote byte-identical outputs (`cmp` on all four files). Runtime 18 s.

## Phrase list versions
| | v1 | v2 (used) |
|---|---|---|
| candidates | 485 | **312** |
| distinct sentence texts per company | 350 | **277** |
| companies / filings | 116 / 360 | **99 / 216** |
| `discontinue` class | 179 | 6 |
| other classes | withdraw 192, suspend 67, no_longer 25, rescind 11, pull 9, should_not_rely 2 | identical |

v2 masks three fixed terms before matching: "discontinued operation(s)", "discontinued reference rate(s)" (LIBOR) and "discontinued
merchandise/product(s)". In v1 they made up nearly all of the 179 `discontinue` candidates (aggregate count of the words after
"discontinu...", no row judged). Masking removes only the term, so a sentence that also withdraws guidance still matches; the other classes
are unchanged between v1 and v2. v1 is kept in `src/resolve/config/` for the record.

## v2 counts
| Year (t0) | 2016 | 2017 | 2018 | 2019 | **2020** | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| candidates | 15 | 11 | 9 | 4 | **210** | 14 | 12 | 3 | 8 | 16 | 10 |

- By form: 8-K 262, 10-Q 39, 10-K 11. By section: press-release outlook 153, press release 108, MD&A 50, safe harbor 1.
- Count-only "not providing guidance" sentences: 745 (34-46 a year in 2016-2019, 56-99 a year from 2020 on, in v1).
- 2020 holds two thirds of the candidates, as expected from the COVID-19 withdrawals; this is a count of candidates, not of withdrawals.

## Checking sheet (not used)
The 2026-11-04 run also wrote a blind checking sheet for a person (ADR-0022 draft, item 7). The team decided on 2026-11-12 that the data
part has no human checks, so the sheet was never filled and is not kept in `main`; the counts stay in
`docs/evidence/ms3/withdrawal_candidates_v2_counts.json`. The scan no longer writes a sheet: `candidates.csv` carries the `candidate_id`
and a link to the filing.

## Limits
- Recall is bounded by the phrase list and by `raw/`: an 8-K under Item 7.01 or 8.01 whose title is not an earnings release or a guidance
  update is not stored (ADR-0018), so a withdrawal announced only there is missed.
- The 52 companies held by `proc_20261030_r2` (STATUS caveat 13) are not in this run; PR #97 lets 41 of them through in a later run, which
  needs its own scan.
