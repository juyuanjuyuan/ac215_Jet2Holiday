# Claim Ledger — EDGAR raw-layer ingest report

Run window: 2026-09-28 (pilot) and 2026-09-29 UTC (full). Bucket `claimledger`, project `ac215-508218`, SEC User-Agent as specified. Fetcher `edgar-v0.3` (see §1: the script on disk was v0.2 and I added `--universe-csv`). Everything below was produced from files in `ingest_outputs/`; the scripts that produced the derived tables are in `ingest_outputs/scripts/`.

## 0. Bottom line

- **Pilot (`pilot/`): all four Phase 1 checks passed.** 449 objects created (434 filings, 5 companyfacts, 10 submissions pages), 0 failures; the identical rerun created 0.
- **Full ingest (`raw/`): all Phase 2 checks passed.** 4,192 objects created (4,059 filings = 498 10-K + 1,470 10-Q + 2,091 8-K-2.02; 50 companyfacts; 83 submissions pages), 7.81 GB, **0 failures**, run time 46 min. The dry run predicted exactly 4,192. Rerun: `created` 0. All 50 CIKs present, 0 objects with missing required metadata, 150 of 150 (ticker, form) counts equal the run report's expected counts.
- **Nothing in the bucket was deleted, moved or overwritten.** `pilot/` is left in place for you. The bucket now holds `pilot/` (449 objects), `raw/` (4,192) and `runs/` (4 reports).
- **Things you should know before building on this (details in §8):**
  1. **The brief's "v0.3 with `--universe-csv`" did not exist in the repo** (it was v0.2). I implemented it (uncommitted working-tree change, §1).
  2. **`published_at` (the claim t0) is not uniformly UTC.** For 9 of the 50 companies (ALXN, ATVI, CELG, CERN, DISH, ESRX, FOXA, SIRI, WBA) the SEC API value is Eastern clock time carrying a `Z` suffix; for the other 41 it is true UTC. The raw layer stores what the API returned, so this has to be normalised downstream.
  3. **YHOO's CIK is now Altaba, a closed-end fund.** 18 of its 24 stored 8-K-2.02 filings are fund "Statement of Assets and Liabilities" exhibits from 2017-11 to 2026-05, not earnings releases.
  4. **Only 91.8% of 8-K-2.02 filings contain an exact `EX-99.1`;** most of the rest are the same press release typed `EX-99`, `EX-99.01`, or (ILMN) `EX-1`. 27 have no exhibit at all.
  5. **DISH furnishes earnings under Item 7.01/8.01, not 2.02,** so the 2.02 rule captures 1 DISH 8-K in ten years.
- **Phase 3 headline numbers (§7):** 1,531 of 2,064 earnings-release exhibits (74.2%) are flagged as containing an outlook/guidance section by my heuristic; two 10-filing hand-checks (my own reading) found 0 false positives in 20 and 3 false negatives (2 on the first version, since fixed; 1 remaining on the final version), so treat 74% as a lower bound. 152 8-K-2.02 filings are off-cadence (108 excluding Tesla's routine quarterly deliveries reports).

## 1. Code change

The brief describes `ingest_edgar.py` as edgar-v0.3 with `--universe-csv`. The repo has only v0.2 with `--tickers` / `--tickers-file` (checked: no other branch on `origin`, no commit touching `universe-csv`; `data/universe/README.md` open issue 7 says the same). Phase 2 cannot run without it: YHOO, PCLN, FB, CELG, ESRX, ALXN, ATVI, DISH, EA, CERN and WBA are no longer in SEC's ticker map, and FOXA now maps to a different company (Fox Corp). So I changed the script; the change is uncommitted in the working tree (`git diff` saved as `ingest_outputs/ingest_edgar_v0.3.diff`).

What changed (28 added / 5 removed lines, one file):
- `FETCHER_VERSION` `edgar-v0.2` → `edgar-v0.3` (every object written in this task carries `fetcher=edgar-v0.3`).
- New `load_universe(path)`: reads a `cik,ticker` csv, zero-pads the CIK to 10 digits, exits on a missing header or on duplicate CIKs or tickers.
- New `--universe-csv` option, mutually exclusive with `--tickers` / `--tickers-file`. With it the ticker-map download is skipped and each company is looked up by CIK; the ticker in the csv is only the metadata label.
- The `--tickers` / `--tickers-file` path behaves as before.

The three guarantees are untouched: `RawStore.put` (create-only via `if_generation_match=0`), the `store.exists(...)` skip-before-fetch checks, and the per-object metadata dict were not edited. Object paths and metadata field names are unchanged (verified: all 4,192 + 449 objects have the same paths/fields the docstring specifies). Tested offline before any network use (real CSV parses to 50 pairs; missing header, duplicate CIK and duplicate ticker are rejected; argument-group exclusivity), then exercised for real in the Phase 2 dry run and run.

Consequence to be aware of: the pilot's earlier dry run (2018) was v0.2; the pilot in this task ran v0.3 with `--tickers`, so the new `--universe-csv` path was first exercised by the Phase 2 dry run.

## 2. Commands run

Shorthand as in the brief: `INGEST` = `uv run --project src/ingest python src/ingest/ingest_edgar.py`, `MANIFEST` = `uv run --project src/ingest python src/ingest/rebuild_manifest.py`, `UA` = `"ClaimLedger AC215 juyuanhuang@g.harvard.edu"`. All run from the repo root.

```
# Phase 0
gcloud config get-value project ; gcloud auth application-default print-access-token ; gcloud storage ls gs://claimledger/
pgrep -f ingest_edgar.py ; uv sync --project src/ingest ; (csv validation with python3)
echo 'ingest_outputs/' >> .gitignore   # run_report_*.json was already ignored ; mkdir -p ingest_outputs/{pilot,full}

# Phase 1 (pilot)
INGEST --bucket claimledger --prefix pilot/ --tickers AAPL MSFT NVDA META GOOGL --start 2016-01-01 --user-agent "$UA" --dry-run   > pilot/dryrun.log
nohup caffeinate -i INGEST ... (same, no --dry-run)  > pilot/run1.log      # 23:27-23:31 UTC 2026-09-28
MANIFEST --bucket claimledger --prefix pilot/ --out ingest_outputs/pilot/manifest.csv
gcloud storage objects describe gs://claimledger/pilot/... (x3) ; curl EDGAR -index.htm pages (x2) ; scan_ex99.py (all 8-K .txt, streamed)
INGEST ... (identical to run1)                                             > pilot/run2.log
gcloud storage ls -l gs://claimledger/runs/ ; gcloud storage cat runs/<report> (x2)

# Phase 2 (full)
INGEST --bucket claimledger --prefix raw/ --universe-csv data/universe/universe_ingest.csv --start 2016-01-01 --user-agent "$UA" --dry-run > full/dryrun.log
PYTHONUNBUFFERED=1 nohup caffeinate -i INGEST ... (same, no --dry-run)     > full/run1.log      # 00:01-00:48 UTC 2026-09-29
MANIFEST --bucket claimledger --prefix raw/edgar --out ingest_outputs/full/manifest.csv
scan_ex99.py (2,091 8-K .txt, streamed) ; gcloud storage objects describe (x4) ; curl EDGAR index pages (x13) ; check_acceptance_tz.py (4 KB ranged reads)
PYTHONUNBUFFERED=1 nohup caffeinate -i INGEST ... (identical to run1)      > full/run2.log
gcloud storage ls -l gs://claimledger/runs/ ; gcloud storage cat runs/<report> (x4) ; gcloud storage ls -r raw/** pilot/** | count
```
Also: one read-only probe of live SEC submissions for DISH, YHOO, TSLA, REGN, CELG (`explain_8k_deviations.py`, ~15 requests at 5 rps, no ingest process running) and `curl` of 15 EDGAR filing-index pages in total (User-Agent as above, 1 s apart). Phase 3 scripts: `analyze_8k_exhibits.py`, `candidate_revisions.py`, `describe_candidates.py`, `classify_candidates.py`, `company_stats.py`, `phase3_stats.py`.

Operational notes (not failures): the first real full run was deliberately started at 00:01 UTC so that run1 and the idempotency rerun share one snapshot date (2026-09-29): the script fixes the snapshot date at launch, and a rerun after UTC midnight would have created a second set of 133 snapshot objects. A first launcher attempt refused to start because its `pgrep -f ingest_edgar.py` guard matched my own polling shell (no ingest process was running); I then started the identical command directly.

## 3. Phase 0 — environment

| Check | Result | Evidence |
|---|---|---|
| Python ≥ 3.9 | pass | uv env: Python 3.13.15 (system python3 is 3.14.7) |
| `gcloud config get-value project` = ac215-508218 | pass | `ac215-508218` |
| ADC token | pass | `gcloud auth application-default print-access-token` succeeded |
| `gcloud storage ls gs://claimledger/` | pass after re-login | First two attempts failed (CLI login expired: 'Reauthentication failed'; then the Gmail account was active and got `storage.objects.list` denied). I did not work around it; you ran `gcloud auth login juyuanhuang@g.harvard.edu`; then `ls` returned exit 0 and an empty bucket. |
| Scripts exist | pass | `src/ingest/ingest_edgar.py`, `src/ingest/rebuild_manifest.py` |
| `universe_ingest.csv` | pass | header `cik,ticker`; 50 data rows; 50 unique CIKs (10-digit), 50 unique tickers |
| No ingest process running before each start | pass | `pgrep -f ingest_edgar.py` empty before every launch |

`.gitignore` was missing `ingest_outputs/` (added); `run_report_*.json` was already present. `git status` shows only `.gitignore` and `src/ingest/ingest_edgar.py` modified.

## 4. Phase 1 — pilot (`pilot/`)

### 4.1 Dry run vs the earlier 2018 dry run

| Ticker | 10-K expected (2018 dry → 2016 dry) | 10-Q | 8-K-2.02 | Filings | Stored 10-K / 10-Q / 8-K (= 2016 expected) |
|---|---|---|---|---|---|
| AAPL | 8 → 10 | 27 → 33 | 36 → 44 | 71 → 87 | 10 / 33 / 44 |
| MSFT | 9 → 11 | 26 → 32 | 35 → 43 | 70 → 86 | 11 / 32 / 43 |
| NVDA | 9 → 11 | 26 → 32 | 37 → 45 | 72 → 88 | 11 / 32 / 45 |
| META | 9 → 11 | 26 → 32 | 35 → 43 | 70 → 86 | 11 / 32 / 43 |
| GOOGL | 9 → 11 | 26 → 32 | 36 → 44 | 71 → 87 | 11 / 32 / 44 |

Deviation: every company/form is exactly **+2 10-K, +6 10-Q, +8 8-K-2.02 (= +16)** relative to the 2018 numbers, which is what two extra years (1 + 3 + 4 per year) predict; there is no unexplained per-ticker or per-form difference. Totals: 368 → 449 would_create = 80 extra filings + 1 extra paged submissions-history file that overlaps 2016 (`sec_requests` 10 → 11). Composition of 449: 434 filings + 5 companyfacts + 10 submissions pages. Dry-run failures: 0.

### 4.2 Real run and rerun

| Run | Report (also in `runs/`) | stats | failures | SEC requests |
|---|---|---|---|---|
| run1 | run_report_2026-09-28T233105Z_86f4eb.json | {"created": 449} | 0 | 451 |
| run2 (identical command) | run_report_2026-09-28T233401Z_8ed375.json | {"exists": 10, "skipped_existing": 439} | 0 | 11 |

run1 hit one transient SEC `503` (GOOGL 0001652044-22-000068.txt) and recovered by the script's own retry (1/6, 5 s). run2: `exists` 10 = the 10 same-day submissions snapshots (identical content), `skipped_existing` 439 = 434 filings + 5 companyfacts.

### 4.3 Checks

| Check | Result | Evidence |
|---|---|---|
| 3a manifest | **pass** | `MANIFEST --prefix pilot/`: 449 objects, **0 with missing required metadata**. Per-(ticker, source_type) filing counts equal the run report's `expected` in 15/15 cells; `sum(created)` 449 = manifest rows 449; all fetcher=`edgar-v0.3`, license=`sec_public`; every filing has non-empty `accession` and `published_at`. |
| 3b describe + timestamp | **pass** (see caveat) | Described AAPL 10-K `0000320193-21-000105`, 10-Q `0000320193-21-000056`, 8-K `.txt` `0000320193-21-000055`: all metadata fields present (`accession, cik, fetcher, filing_date, form, items, license, published_at, report_date, retrieved_at, sha256, source_type, source_url, ticker`). Cross-check vs EDGAR: 8-K stored `2021-04-28T20:30:33.000Z`, index page 'Accepted 2021-04-28 16:30:33' (Eastern, EDT = UTC-4) and SGML header `<ACCEPTANCE-DATETIME>20210428163033`: consistent. 10-K stored `2021-10-28T22:04:28.000Z`, index 'Accepted 2021-10-28 18:04:28', filing date 2021-10-29 (after-hours filing): consistent. **Caveat:** the five pilot companies are all active filers, where the API value is true UTC. This does *not* hold for 9 companies in the full set (§8 item 1). |
| 3b 8-K scan | done | All **219** stored 8-K `.txt` streamed; 0 read errors; **0 sha256 mismatches** vs stored metadata. **217 contain `<TYPE>EX-99.1`; 2 do not:** GOOGL `0001652044-21-000054` (2021-10-26) has `EX-99.01` (Alphabet's earnings release); NVDA `0001045810-19-000168` (2019-11-14) has `EX-95.1` ('Q3FY20 PRESS RELEASE') plus `EX-99.2` (CFO commentary), i.e. NVIDIA mistyped its press release. Per-filing table: `pilot/ex99_types.csv`. |
| 3c idempotency | **pass** | run2: filing-level `created` 0; overall `created` 0; `exists` 10 (snapshots), `skipped_existing` 439; failures 0; object count unchanged (449). |
| 3d runs/ reports | **pass** | Both pilot reports are in `gs://claimledger/runs/`, byte-identical to the local copies (`cmp`), and each has `args.prefix == "pilot/"`. |

## 5. Phase 2 — full ingest (`raw/`)

### 5.1 Dry run (all 50 companies)

`would_create` **4,192** = 4,059 filings + 50 companyfacts + 83 submissions pages; 0 failures; 83 SEC requests; every one of the 50 CIKs resolved through `--universe-csv`. Expected ≈ 1 10-K, 3 10-Q, 4 8-K per year from 2016-01-01 to the earlier of today or the company's last report. The `per yr` column is filings per year of reporting life (expected ≈ 8).

| Ticker (2015) | CIK | 10-K (expected = stored) | 10-Q (expected = stored) | 8-K-2.02 (expected = stored) | Total | per yr | First → last 10-K/10-Q | Form 15 date | Status |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 0000320193 | 10 | 33 | 44 | 87 | 8.1 | 2016-01-27 → 2026-07-31 |  |  |
| GOOG | 0001652044 | 11 | 32 | 44 | 87 | 8.1 | 2016-02-11 → 2026-07-23 |  |  |
| MSFT | 0000789019 | 11 | 32 | 43 | 86 | 8.0 | 2016-01-28 → 2026-07-29 |  |  |
| AMZN | 0001018724 | 11 | 32 | 43 | 86 | 8.0 | 2016-01-29 → 2026-07-31 |  |  |
| FB | 0001326801 | 11 | 32 | 43 | 86 | 8.0 | 2016-01-28 → 2026-07-30 |  |  |
| INTC | 0000050863 | 11 | 32 | 44 | 87 | 8.1 | 2016-02-12 → 2026-07-24 |  |  |
| GILD | 0000882095 | 11 | 32 | 45 | 88 | 8.2 | 2016-02-24 → 2026-08-06 |  |  |
| CMCSA | 0001166691 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-05 → 2026-07-23 |  |  |
| CSCO | 0000858877 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-18 → 2026-09-02 |  |  |
| AMGN | 0000318154 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-16 → 2026-08-05 |  |  |
| SBUX | 0000829224 | 10 | 33 | 45 | 88 | 8.2 | 2016-01-26 → 2026-07-29 |  |  |
| WBA | 0001618921 | 9 | 30 | 40 | 79 | 8.2 | 2016-01-07 → 2025-06-26 | 2025-09-08 | stopped |
| CELG | 0000816284 | 4 | 12 | 20 | 36 | 9.1 | 2016-02-11 → 2019-10-31 | 2019-12-13 | stopped |
| KHC | 0001637459 | 11 | 32 | 46 | 89 | 8.3 | 2016-03-03 → 2026-08-05 |  |  |
| QCOM | 0000804328 | 10 | 33 | 43 | 86 | 8.0 | 2016-01-27 → 2026-07-29 |  |  |
| COST | 0000909832 | 10 | 32 | 43 | 85 | 7.9 | 2016-03-09 → 2026-06-03 |  |  |
| MDLZ | 0001103982 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-19 → 2026-07-28 |  |  |
| PCLN | 0001075531 | 11 | 32 | 44 | 87 | 8.1 | 2016-02-17 → 2026-08-04 |  |  |
| BIIB | 0000875045 | 11 | 32 | 47 | 90 | 8.4 | 2016-02-03 → 2026-07-29 |  |  |
| TXN | 0000097476 | 11 | 32 | 44 | 87 | 8.1 | 2016-02-24 → 2026-07-24 |  |  |
| ESRX | 0001532063 | 3 | 9 | 12 | 24 | 8.0 | 2016-02-16 → 2018-10-31 | 2018-12-31 | stopped |
| REGN | 0000872589 | 11 | 32 | 61 | 104 | 9.7 | 2016-02-11 → 2026-07-30 |  |  |
| FOXA | 0001308161 | 3 | 10 | 13 | 26 | 8.0 | 2016-02-09 → 2019-02-06 | 2019-04-01 | stopped |
| NFLX | 0001065280 | 11 | 32 | 45 | 88 | 8.2 | 2016-01-28 → 2026-07-17 |  |  |
| ADBE | 0000796343 | 11 | 33 | 43 | 87 | 8.1 | 2016-01-19 → 2026-09-22 |  |  |
| PYPL | 0001633917 | 11 | 32 | 49 | 92 | 8.6 | 2016-02-11 → 2026-07-28 |  |  |
| ALXN | 0000899866 | 6 | 16 | 26 | 48 | 8.6 | 2016-02-08 → 2021-04-30 | 2021-08-02 | stopped |
| ADP | 0000008670 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-03 → 2026-08-05 |  |  |
| CTSH | 0001058290 | 11 | 32 | 45 | 88 | 8.2 | 2016-02-25 → 2026-07-29 |  |  |
| EBAY | 0001065088 | 11 | 32 | 44 | 87 | 8.1 | 2016-02-01 → 2026-08-06 |  |  |
| CME | 0001156375 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-26 → 2026-07-24 |  |  |
| YHOO | 0001011006 | 2 | 4 | 24 | 30 | 22.2 | 2016-02-29 → 2017-05-09 | 2017-05-09 | stopped |
| MNST | 0000865752 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-29 → 2026-08-07 |  |  |
| VRTX | 0000875320 | 11 | 32 | 45 | 88 | 8.2 | 2016-02-16 → 2026-08-04 |  |  |
| TMUS | 0001283699 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-17 → 2026-07-23 |  |  |
| TSLA | 0001318605 | 11 | 32 | 89 | 132 | 12.3 | 2016-02-24 → 2026-07-23 |  |  |
| ATVI | 0000718877 | 8 | 23 | 31 | 62 | 7.9 | 2016-02-29 → 2023-07-31 | 2023-10-23 | stopped |
| AAL | 0000006201 | 11 | 32 | 51 | 94 | 8.8 | 2016-02-24 → 2026-07-23 |  |  |
| DISH | 0001001082 | 10 | 30 | 1 | 41 | 4.0 | 2016-02-18 → 2025-11-14 | 2026-03-31 | stopped |
| ILMN | 0001110803 | 11 | 32 | 60 | 103 | 9.6 | 2016-03-02 → 2026-07-31 |  |  |
| INTU | 0000896878 | 11 | 32 | 52 | 95 | 8.8 | 2016-02-25 → 2026-09-09 |  |  |
| ORLY | 0000898173 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-26 → 2026-08-07 |  |  |
| AMAT | 0000006951 | 10 | 33 | 42 | 85 | 7.9 | 2016-02-25 → 2026-08-20 |  |  |
| ROST | 0000745732 | 11 | 32 | 43 | 86 | 8.0 | 2016-03-29 → 2026-09-01 |  |  |
| EA | 0000712515 | 11 | 32 | 44 | 87 | 8.2 | 2016-02-08 → 2026-08-03 | 2026-08-14 | stopped |
| FISV | 0000798354 | 11 | 32 | 48 | 91 | 8.5 | 2016-02-19 → 2026-08-07 |  |  |
| CHTR | 0001091667 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-10 → 2026-07-24 |  |  |
| SIRI | 0000908937 | 11 | 32 | 46 | 89 | 8.3 | 2016-02-02 → 2026-07-30 |  |  |
| CERN | 0000804753 | 7 | 19 | 26 | 52 | 8.0 | 2016-02-17 → 2022-05-03 | 2022-06-23 | stopped |
| INCY | 0000879169 | 11 | 32 | 43 | 86 | 8.0 | 2016-02-12 → 2026-07-28 |  |  |

**Every company/form is within ±20% of the model except the seven below; none has zero of any form** (DISH has one 8-K-2.02, see below). Expected (dry run) equals stored for all 150 (ticker, form) cells.

Companies with a shorter history all stopped reporting, matching `data/universe/universe.csv` (`last_10k_10q` equals the last stored 10-K/10-Q for all 50): ESRX (Form 15 2018-12-31), FOXA (2019-04-01), CELG (2019-12-13), ALXN (2021-08-02), CERN (2022-06-23), ATVI (2023-10-23), WBA (2025-09-08), DISH (2026-03-31), YHOO (last 10-Q 2017-05-09). EA filed Form 15 on 2026-08-14, 11 days after its last 10-Q, so its counts are essentially full. None of these is an error.

Deviations > ~20% (sources: live SEC submissions probe for DISH/YHOO/TSLA/REGN/CELG before the real run, then the stored manifests and the exhibits):

| Company / form | Stored vs model | Explanation |
|---|---|---|
| **DISH 8-K-2.02** | 1 vs ~41 (−98%) | Genuine. DISH furnishes earnings under Item 7.01/8.01 (98 8-Ks since 2016; exactly 1 has Item 2.02, in 2023). The 2.02 rule does not select them. DISH is effectively absent from the 8-K path. |
| **YHOO 8-K-2.02** | 24 vs ~5 (+344%); 10-K 2 vs 1.4 | 6 are Yahoo earnings releases (2016-02 to 2017-04). The other **18 are Altaba Inc. (registered fund) "Statement of Assets and Liabilities" exhibits, 2017-11 to 2026-05**, filed under the same CIK. The 10-K figure is a short-window artefact of the 1-per-year model (FY2015 and FY2016 10-Ks both filed inside 1.4 years). |
| **TSLA 8-K-2.02** | 89 vs ~43 (+107%) | Tesla files two 2.02 8-Ks every quarter: a production/deliveries release in the first days of the quarter and the earnings update about 3 weeks later (plus 2 Musk employee emails in 2018/2019 and a July 2017 clarification). |
| **REGN 8-K-2.02** | 61 vs ~43 (+42%) | Annual JPM Healthcare Conference deck (January, Item 2.02) each year, plus, since 2023, a quarterly early 8-K pre-announcing an acquired-IPR&D charge. |
| **ILMN 8-K-2.02** | 60 vs ~43 (+40%) | JPM-conference transcripts/updates in January most years, 'preliminary revenue' pre-announcements (2016–2021) and January preliminary full-year results (2024–2026). |
| **CELG 8-K-2.02** | 20 vs ~16 (+27%) | One extra 2.02 every January (2016–2019): preliminary results and/or next-year guidance in JPM week, before the Q4 release. |
| **INTU 8-K-2.02** | 52 vs ~43 (+21%) | Off-cycle outlook adjustments (e.g. late tax season 2017/2018/2021, COVID 2020, Credit Karma close 2020). |

Other companies within ±20% but above the model (BIIB 47, PYPL 49, AAL 51, FISV 48) have similar mid-quarter 2.02s (§7.3). Per-filing detail is in `full/candidate_revisions_final.csv`.

### 5.2 Real run and rerun

| Run | Report (also in `runs/`) | stats | failures | SEC requests |
|---|---|---|---|---|
| run1 (00:01–00:48 UTC, 46 min) | run_report_2026-09-29T004801Z_21902d.json | {"created": 4192} | 0 | 4193 |
| run2 (identical command) | run_report_2026-09-29T005712Z_aead9a.json | {"exists": 83, "skipped_existing": 4109} | 0 | 83 |

run1 did not stop early (no run1b needed); one transient SEC `503` (CHTR 0001091667-16-000390.txt) was retried by the script and recovered. `created` 4,192 equals the dry run's `would_create`. run2: `exists` 83 (same-day snapshots), `skipped_existing` 4,109 = 4,059 filings + 50 companyfacts. No `conflict` or `snapshot_kept_first` occurred in any run.

### 5.3 Checks

| Check | Result | Evidence |
|---|---|---|
| 3a manifest | **pass** | `MANIFEST --prefix raw/edgar` (covers `raw/edgar/`, `raw/edgar-index/`, `raw/edgar-xbrl/`): **4,192 objects, 0 with missing required metadata**. Per-(ticker, source_type) filing counts equal the report's `expected` in 150/150 cells; `sum(created)` 4,192 = manifest rows 4,192; exactly 1 companyfacts object per company (50) and 83 submissions pages (19 companies with 1, 29 with 2, 2 with 3); prefixes `raw/edgar` 4,059, `raw/edgar-index` 83, `raw/edgar-xbrl` 50; all snapshot paths carry date 2026-09-29. **All 50 CIKs in `universe_ingest.csv` are present and each row's ticker equals the csv label.** No accession folder holds more than one object. |
| 3b spot-check (describe) | **pass** | Described `raw/edgar/0001532063/0001532063-18-000004/esrx-12312017x10k.htm` (ESRX 10-K; stopped reporting 2018-12), `raw/edgar/0000816284/0001104659-19-058070/0001104659-19-058070.txt` (CELG 8-K; stopped 2019-12), `raw/edgar/0000804753/0000804753-22-000024/cern-20220331.htm` (CERN 10-Q; stopped 2022-06), and `raw/edgar-xbrl/companyfacts/0001011006/2026-09-29.json` (YHOO). All required metadata present, `fetcher=edgar-v0.3`, `retrieved_at` 2026-09-29. This spot-check is what led to §8 item 1: for ESRX, CELG and CERN the stored `published_at` equals EDGAR's Eastern clock time (e.g. CELG stored `07:37:04Z`, index page 'Accepted 07:37:04'), unlike the active companies. |
| 3b 8-K scan | done | All **2,091** stored 8-K-2.02 `.txt` streamed (2.6 GB, bytes discarded): 0 read errors, **0 sha256 mismatches**. **1,919 (91.8%) contain `<TYPE>EX-99.1`; 172 do not** (89 other-typed EX-99.x, 56 `EX-99.01`-style, 27 no EX-99.x). Per-filing table: `full/ex99_types.csv`; what they contain instead is in Appendix A. |
| 3c idempotency | **pass** | run2: `created` 0 (filing-level and overall), `exists` 83, `skipped_existing` 4,109, failures 0; object counts unchanged (raw 4,192, pilot 449). |
| 3d runs/ reports | **pass** | `runs/` holds 4 reports. The two full-run reports have `args.prefix == "raw/"` and `universe_csv == data/universe/universe_ingest.csv`, and are byte-identical to the local copies. (The two pilot reports have `prefix == "pilot/"`.) |

## 6. Failures (every `failures` entry in every run report)

| Report | dry_run | failures |
|---|---|---|
| pilot/dry | True | [] |
| pilot/run1 | False | [] |
| pilot/run2 | False | [] |
| raw/dry | True | [] |
| raw/run1 | False | [] |
| raw/run2 | False | [] |

**No `failures` entries in any of the six reports** (no `not_found`, `missing_primary_doc`, `ticker_not_in_sec_map`, `company_level_error`, or per-filing errors). The only transient events were the two retried `503`s noted above.

## 7. Phase 3 — statistics for the MS1 proposal

All from `full/manifest.csv` and streamed reads of `raw/`; nothing was written to `raw/`. Tables/CSVs: `full/company_stats.csv`, `full/ex99_analysis.csv`, `full/guidance_share_by_company.csv`, `full/candidate_revisions_final.csv`.

### 7.1 Per company: stored filings, years, reporting status

| Ticker | 10-K | 10-Q | 8-K-2.02 | Total | Years | Last 10-K/10-Q | Status as of 2026-09-28 |
|---|---|---|---|---|---|---|---|
| AAPL | 10 | 33 | 44 | 87 | 2016-2026 | 2026-07-31 | reporting |
| GOOG | 11 | 32 | 44 | 87 | 2016-2026 | 2026-07-23 | reporting |
| MSFT | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-29 | reporting |
| AMZN | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-31 | reporting |
| FB | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-30 | reporting |
| INTC | 11 | 32 | 44 | 87 | 2016-2026 | 2026-07-24 | reporting |
| GILD | 11 | 32 | 45 | 88 | 2016-2026 | 2026-08-06 | reporting |
| CMCSA | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-23 | reporting |
| CSCO | 11 | 32 | 43 | 86 | 2016-2026 | 2026-09-02 | reporting |
| AMGN | 11 | 32 | 43 | 86 | 2016-2026 | 2026-08-05 | reporting |
| SBUX | 10 | 33 | 45 | 88 | 2016-2026 | 2026-07-29 | reporting |
| WBA | 9 | 30 | 40 | 79 | 2016-2025 | 2025-06-26 | stopped 2025-09-08 |
| CELG | 4 | 12 | 20 | 36 | 2016-2019 | 2019-10-31 | stopped 2019-12-13 |
| KHC | 11 | 32 | 46 | 89 | 2016-2026 | 2026-08-05 | reporting |
| QCOM | 10 | 33 | 43 | 86 | 2016-2026 | 2026-07-29 | reporting |
| COST | 10 | 32 | 43 | 85 | 2016-2026 | 2026-06-03 | reporting |
| MDLZ | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-28 | reporting |
| PCLN | 11 | 32 | 44 | 87 | 2016-2026 | 2026-08-04 | reporting |
| BIIB | 11 | 32 | 47 | 90 | 2016-2026 | 2026-07-29 | reporting |
| TXN | 11 | 32 | 44 | 87 | 2016-2026 | 2026-07-24 | reporting |
| ESRX | 3 | 9 | 12 | 24 | 2016-2018 | 2018-10-31 | stopped 2018-12-31 |
| REGN | 11 | 32 | 61 | 104 | 2016-2026 | 2026-07-30 | reporting |
| FOXA | 3 | 10 | 13 | 26 | 2016-2019 | 2019-02-06 | stopped 2019-04-01 |
| NFLX | 11 | 32 | 45 | 88 | 2016-2026 | 2026-07-17 | reporting |
| ADBE | 11 | 33 | 43 | 87 | 2016-2026 | 2026-09-22 | reporting |
| PYPL | 11 | 32 | 49 | 92 | 2016-2026 | 2026-07-28 | reporting |
| ALXN | 6 | 16 | 26 | 48 | 2016-2021 | 2021-04-30 | stopped 2021-08-02 |
| ADP | 11 | 32 | 43 | 86 | 2016-2026 | 2026-08-05 | reporting |
| CTSH | 11 | 32 | 45 | 88 | 2016-2026 | 2026-07-29 | reporting |
| EBAY | 11 | 32 | 44 | 87 | 2016-2026 | 2026-08-06 | reporting |
| CME | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-24 | reporting |
| YHOO | 2 | 4 | 24 | 30 | 2016-2026 | 2017-05-09 | stopped 2017-05-09 (CIK now Altaba fund; 6 real Yahoo earnings 8-Ks) |
| MNST | 11 | 32 | 43 | 86 | 2016-2026 | 2026-08-07 | reporting |
| VRTX | 11 | 32 | 45 | 88 | 2016-2026 | 2026-08-04 | reporting |
| TMUS | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-23 | reporting |
| TSLA | 11 | 32 | 89 | 132 | 2016-2026 | 2026-07-23 | reporting |
| ATVI | 8 | 23 | 31 | 62 | 2016-2023 | 2023-07-31 | stopped 2023-10-23 |
| AAL | 11 | 32 | 51 | 94 | 2016-2026 | 2026-07-23 | reporting |
| DISH | 10 | 30 | 1 | 41 | 2016-2025 | 2025-11-14 | stopped 2026-03-31 |
| ILMN | 11 | 32 | 60 | 103 | 2016-2026 | 2026-07-31 | reporting |
| INTU | 11 | 32 | 52 | 95 | 2016-2026 | 2026-09-09 | reporting |
| ORLY | 11 | 32 | 43 | 86 | 2016-2026 | 2026-08-07 | reporting |
| AMAT | 10 | 33 | 42 | 85 | 2016-2026 | 2026-08-20 | reporting |
| ROST | 11 | 32 | 43 | 86 | 2016-2026 | 2026-09-01 | reporting |
| EA | 11 | 32 | 44 | 87 | 2016-2026 | 2026-08-03 | stopped 2026-08-14 (Form 15 2026-08-14) |
| FISV | 11 | 32 | 48 | 91 | 2016-2026 | 2026-08-07 | reporting |
| CHTR | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-24 | reporting |
| SIRI | 11 | 32 | 46 | 89 | 2016-2026 | 2026-07-30 | reporting |
| CERN | 7 | 19 | 26 | 52 | 2016-2022 | 2022-05-03 | stopped 2022-06-23 |
| INCY | 11 | 32 | 43 | 86 | 2016-2026 | 2026-07-28 | reporting |

Totals: 498 10-K, 1,470 10-Q, 2,091 8-K-2.02 = 4,059. 10 companies stopped reporting before today (ALXN, ATVI, CELG, CERN, DISH, EA, ESRX, FOXA, WBA, YHOO), 40 are still reporting. Delisted from Nasdaq but still reporting: FISV, KHC (per the universe README). No gap of more than ~130 days between consecutive 10-K/10-Q filings suggests a missing filing except four explained cases: KHC 2018-11→2019-06 (217 d, FY2018 10-K delayed by the accounting investigation and restatement, Item 4.02 8-K on 2019-05-06), ALXN 2016-07→2017-01 (159 d, late Q3 2016 10-Q during an audit-committee review), DISH 2023-11→2024-03 (144 d), COST ~135 d each year (10-K → next 10-Q; normal for its fiscal calendar).

### 7.2 Share of 8-K earnings releases with a forward-looking outlook/guidance section

**Result: 1,531 of 2,064 8-K-2.02 filings that carry an EX-99.x exhibit (74.2%) are flagged as containing an outlook/guidance section** (1,531/2,046 = 74.8% if YHOO's 18 Altaba fund filings are excluded). The 27 filings with no EX-99.x are outside the denominator. Company median share is 93%. By filing year the share is flat at 71–79% (2016: 72%, 2019: 79%, 2020: 71%, 2025: 75%). **The true share is probably higher than 74%:** the hand-check below found no false positives but three false negatives in 20.

**Heuristic (v2, `analyze_8k_exhibits.py`).** For each EX-99.x exhibit, strip HTML, drop lines containing cautionary-statement boilerplate ('forward-looking statement', 'safe harbor', 'risks and uncertainties', 'actual results may differ'). The exhibit is *positive* if either:
1. a **forward sentence** has all of: a cue (`guidance|outlook|expects|expected to|anticipates|forecasts`, or 'providing/raising/updating … targets'); a financial noun (revenue, EPS, margin, cash flow, capex, bookings …; not needed when the cue is guidance/outlook/targets); a forward period marker ('first/second/third/fourth/next/coming quarter|year|half', 'full-year', 'fiscal YYYY', 'Qn', or a year ≥ the filing year); and a number ($, %, million/billion, a range, or 'single/double-digit') in the sentence or the next 300 characters. Sentences that only compare results with prior guidance ('compared to our guidance', 'previously provided', 'missed guidance', 'accounting guidance') are excluded; or
2. a **heading** line (≤ 90 chars) containing 'outlook', 'guidance' or 'financial targets' (not 'forward-looking'/'accounting') followed within 800 characters by a number.

Development: tuned on the pilot's 219 filings (positives by company looked right: NVDA every quarter, Apple until 2019, MSFT never), v1 → v2 fixed two false-negative classes found by the first hand-check.  1,303 positives come via a heading, 228 via forward sentences only.

**Hand-check (my own reading of the exhibit text; not independent labellers).** For each sampled filing I read the exhibit's headings and the first 22 (round 1) / 14 (round 2) non-boilerplate lines containing a forward-looking keyword (not every line of the exhibit), and judged from that text whether it contains an outlook/guidance section. I could see the heuristic's flag when the sample was drawn, so this is not a blind labelling. Samples were seeded random draws (companies not used for tuning, one filing per company, positives and negatives), files `full/handcheck_round1_*.csv`, `full/handcheck_round2_*.csv`.

**Round 1 — heuristic v1** (5 positives, 5 negatives, 10 companies):

| Company / date | v1 | My label | Verdict | Basis |
|---|---|---|---|---|
| EA 2021-05-11 | True | True | TP | 'Fiscal Year 2022 Expectations' and 'First Quarter FY22 Expectations' sections with revenue/net income/EPS/cash-flow numbers |
| PYPL 2017-04-26 | True | True | TP | 'Full Year 2017 Revenue and Earnings Raised' plus Q2 2017 ranges for revenue and EPS |
| WBA 2019-10-28 | True | True | TP | 'Company Outlook' introduces FY2020 adjusted EPS guidance (roughly flat, +/-3%) |
| AMAT 2016-11-17 | True | True | TP | Q1 FY2017 net sales range $3.20-3.34B and non-GAAP EPS range $0.62-0.70 |
| CERN 2021-07-30 | True | True | TP | 'Future Period Guidance': Q3 and full-year 2021 revenue, EPS, free cash flow |
| TSLA 2025-01-02 | False | False | TN | Production/deliveries release; only states the Q4 earnings date |
| KHC 2021-04-29 | False | True | FN | Explicit Q2 2021 guidance: 'expects a mid-single-digit percentage increase in Organic Net Sales and Constant Currency Adjusted EBITDA' - missed because the magnitude has no digit |
| CMCSA 2022-04-28 | False | False | TN | Results only; no outlook or guidance |
| ADBE 2024-06-13 | False | True | FN | 'Financial Targets' tables: Q3 and updated FY2024 revenue/EPS targets - missed because 'targets' was not a cue |
| PCLN 2023-02-23 | False | False | TN | Results only; the outlook is given on the call, not in the release |

Round 1: **FP 0, FN 2** (TP 5, TN 3). Both FNs are systematic and were fixed in v2 (word-form magnitudes such as 'mid-single-digit'; 'targets' as a guidance cue). The v2 change flipped 45 filings, all False → True (ADBE 29, SBUX 8, KHC 4, WBA 2, ATVI 1, MDLZ 1), moving the overall share from 72.0% to 74.2%; the pilot set was unchanged.

**Round 2 — heuristic v2** on a fresh sample (seed differs; excludes round-1 filings; 1 filing drawn from the v2-newly-flagged set, 4 other positives, 5 negatives restricted to full-size earnings releases ≥15,000 chars):

| Company / date | v2 | My label | Verdict | Basis |
|---|---|---|---|---|
| ADBE 2018-12-13 | True | True | TP | 'Adobe Updates Financial Targets for Fiscal Year 2019' with an annual FY2019 targets table (newly flagged by v2) |
| INTC 2020-01-23 | True | True | TP | 'Business Outlook': 2020 revenue ~$73.5B and Q1 ~$19.0B, plus GAAP/non-GAAP guidance reconciliation |
| AMGN 2020-01-30 | True | True | TP | '2020 Guidance' and 'For the full year 2020, the Company expects': revenue, EPS, tax-rate ranges |
| EBAY 2023-11-07 | True | True | TP | 'Business Outlook' table: Q4 and FY2023 revenue and EPS guidance |
| CTSH 2016-08-05 | True | True | TP | 'The Company is providing the following guidance': Q3 and FY2016 revenue and EPS |
| TSLA 2025-07-23 | False | True | FN | The update letter has an 'OUTLOOK' section (volume, cost, capex commentary) but the heading is letter-spaced ('O U T L O O K') and the text is qualitative, so v2 missed it |
| CMCSA 2017-07-27 | False | False | TN | Results only; no outlook |
| PCLN 2020-11-05 | False | False | TN | Results only; no outlook |
| CHTR 2018-10-26 | False | False | TN | Results only; no guidance lines found |
| SBUX 2022-08-02 | False | False | TN | Only says guidance 'remains suspended'; no forward-looking numbers |

Round 2: **FP 0, FN 1** (TP 5, TN 4). The remaining known false-negative class is letter-spaced headings with qualitative outlook text (Tesla's update letters: 'O U T L O O K'); I did not fix it, so Tesla's 27% share is likely understated. **Combined 20 hand-checked filings: FP 0, FN 3** (v1: 2 fixed; 1 open). With n = 20 this only supports 'precision is high, recall is imperfect', not a rate. Caveats: exhibits that state guidance only on the call (MSFT, COST, MNST, CME, FOXA, CMCSA) are correctly negative; Apple's release guidance stops around 2020; DISH (1 filing) is not meaningful.

### 7.3 Candidate guidance revisions (8-K Item 2.02 off the quarterly cadence)

**Rules as specified:** (A) filed ≤ 45 days after another 8-K-2.02 of the same company; (B) a 5th (or later) 8-K-2.02 in the company's fiscal year (fiscal year = year of the latest fiscal-quarter-end before the filing; fiscal-year-end month taken from each company's 10-Ks). Literal application flags **215** filings (A: 152, B: 138, both: 75). But the rules flag the *later* member of a close pair, which is usually the ordinary earnings release; the off-cadence filing is usually the earlier one. So I also grouped filings into ≤ 45-day chains (147 chains of ≥ 2 filings, 299 filings), identified the regular quarterly release in each, and classified the rest.

| | Filings |
|---|---|
| Rule-flagged (A or B) | 215: 165 are ordinary earnings releases flagged only because of an adjacent off-cadence filing or fiscal-year count; **50 are themselves off-cadence** |
| Off-cadence but not flagged by A/B (the earlier member of a pair) | 102 |
| **Off-cadence total** | **152** (44 are Tesla's routine quarterly production/deliveries 8-Ks, so **108 excluding those**) |
| Ordinary releases inside these chains | 172 |

Off-cadence filings by type: operational release (production/deliveries) 44, preliminary results 32, guidance update 28, conference presentation/transcript 20, accounting / presentation change 12, business/IR update 4, corporate event 3, non-earnings: CEO email to employees 2, guidance revision 1, accounting review + guidance reaffirmed 1, presentation change 1, disclosure update 1, supplemental Q&A 1, restatement 1, preliminary results + corporate event 1.

**How to read this list.** The full list (company, date, days since the previous 2.02, type, one-line description) is Appendix B and `full/candidate_revisions_final.csv`. Types and descriptions are derived from the exhibit headline and lead text (streamed, not stored), and for filings whose extracted headline was uninformative (49 hand-written entries in `classify_candidates.py`, some of them ordinary releases) I wrote the description from the exhibit's opening text; the rest use the extracted headline verbatim, so a few are terse. Limits: an off-cadence 2.02 that is > 45 days from any other 2.02 and not the 5th in its fiscal year is not caught; JPM-conference decks (REGN, ILMN, ALXN) are furnished under 2.02 but are not guidance revisions; the strongest genuine guidance changes are the AAPL 2019-01-02 revision, the AAL quarterly Investor Relations Updates, INTU's outlook adjustments, GILD 2021-01-11, INTC 2021-01-14, CTSH 2023-01-12 and EA 2018-08-30.

## 8. Open issues and surprises

1. **`published_at` timezone is inconsistent across companies (highest priority for t0).** Comparing the stored value with the SGML header `<ACCEPTANCE-DATETIME>` (Eastern) in all 2,091 stored 8-K `.txt` files: 1,876 filings differ by exactly 4 h (EDT) or 5 h (EST), i.e. the API value is UTC; **215 filings have offset 0, and they belong to exactly 9 companies, each all-or-nothing:** SIRI 46, WBA 40, ATVI 31, ALXN 26, CERN 26, CELG 20, FOXA 13, ESRX 12, DISH 1. For those, `published_at` is Eastern wall-clock time with a `Z` suffix (e.g. CELG `2019-10-31T07:37:04.000Z` = EDGAR 'Accepted 07:37:04'; true UTC would be 11:37:04Z). I confirmed the same for 10-K/10-Q filings of WBA, SIRI, ATVI, ALXN, FOXA, CERN and ESRX against their EDGAR index pages, and confirmed UTC for MSFT, EA and YHOO/Altaba. The affected set is companies that filed Form 15 or went through a deregistration/successor event (8 of 10 stopped filers plus SIRI); EA (Form 15 on 2026-08-14) is still UTC, so I cannot state the cause. The raw layer keeps the API value (correct for a create-only raw layer). **Recommendation:** in `processed/`, derive t0 from the header `ACCEPTANCE-DATETIME` (Eastern) for 8-Ks and, for 10-K/10-Q, treat `published_at` as America/New_York local time for these 9 CIKs; the per-filing offsets are in `full/acceptance_tz_check.csv`.
2. **YHOO (CIK 1011006) is Altaba after mid-2017.** 18 of 24 stored 8-K-2.02 filings are fund statements (2017-11-20 → 2026-05-07), not earnings releases; the universe's 'stopped reporting 2017-05-09' refers only to 10-K/10-Q. Restrict YHOO to filings ≤ 2017-04-18 (6 earnings 8-Ks, 2 10-Ks, 4 10-Qs) for claim extraction. I did not touch the universe file.
3. **Exhibit typing varies, so `EX-99.1` string matching is not enough.** Of 172 8-K-2.02 filings without an exact `EX-99.1`: bare `EX-99` 87 (TXN 41, ADP 40, PCLN 2, ORLY, ROST, SIRI, TSLA 1 each), `EX-99.01`-style 56 (INTU 52, EBAY, GOOG, PYPL, TSLA 1 each), 2 malformed (`EX-99..1` BIIB 2017-04-25, `EX-99.` TXN 2020-01-22), and 27 with no EX-99.x at all. Of those 27, 3 carry the release as `EX-1` (ILMN 2016-05-03 and 2016-07-26, KHC 2019-06-07; I verified ILMN against EDGAR's document list, which shows the same `EX-1` documents, so our `.txt` files are complete) and 24 are short 8-K bodies with the content in the body (REGN 7, PYPL 6, BIIB 5, AAL, ALXN, GILD, ILMN, KHC, TXN 1 each). In the pilot NVDA typed its press release `EX-95.1`. Downstream should treat any `EX-99*` (and `EX-1`) as the release and keep the body-only filings in scope.
4. **DISH earnings are not 2.02 filings** (§5.1), so DISH contributes 1 8-K and 0% guidance share. Other companies furnishing earnings under 7.01 would be invisible in the same way; only DISH showed up here (all other companies have ≥ 12 2.02 filings).
5. **Amendments (10-K/A, 10-Q/A, 8-K/A) are excluded by design** (`classify()`); I did not count them (a few 8-K/A were seen in the probes: YHOO 2, TSLA 2, REGN 3, CELG 5).
6. **CIK continuity across successors** (already in the universe README): CHTR and SIRI filings under one CIK can come from a legal successor; FOXA is 21st Century Fox (CIK 1308161), not Fox Corp.
7. **Repo/doc drift.** `data/universe/README.md` open issue 7 ('`--universe-csv` does not exist yet') is now stale (I did not edit `data/`). The script's `--start` default is still 2018-01-01 while the study window starts 2016-01-01; I always passed it explicitly. `src/ingest/` still holds a stale local report from your earlier dry run (`run_report_2026-09-25T140818Z_b5fcf6.json`, gitignored); I left it, and I removed a `__pycache__` my helper scripts created there.
8. **`runs/` upload is not create-only.** `store.bucket.blob(f"runs/{out}").upload_from_filename(...)` has no `if_generation_match=0`; the filename contains a UUID so an overwrite is practically impossible. I did not change it (not one of the three guarantees), but it is the one write path in the script that is not create-only.
9. **Snapshots.** The submissions/companyfacts snapshots are dated 2026-09-29 (raw) and 2026-09-28 (pilot) by UTC launch date; companyfacts is a live view, so the raw copy is as of 2026-09-29. A later rerun on another day will add new dated snapshots (by design); the ~7.6 GB of filing objects are never re-fetched.
10. **Companies whose history looks incomplete:** none unexpectedly. Short histories are all explained by deregistration (§5.1); KHC and ALXN have late-filing gaps that are real (§7.1).
11. **Universe is unchanged.** I did not regenerate, edit or re-derive it; nothing in it looked wrong or incomplete to me. INCY (rank 50, boundary case vs ISRG) and the 2015-12-09 ranking date remain the open judgement calls recorded in its README.
12. **Not done / limits.** Phase 3 guidance heuristic is regex-based with a 20-filing hand-check by me; a proper estimate needs an independent labeller and a larger sample. I did not verify content of 10-K/10-Q primary documents (only their metadata and, for a few, timestamps).

## Appendix A — 8-K-2.02 filings without an exact `EX-99.1` (172): what they contain instead

Pilot: 2 of 219 (GOOGL `EX-99.01`, NVDA `EX-95.1` + `EX-99.2`, §4.3). Full: 172 of 2,091, grouped below (`ticker`, exhibit types present, number of filings, date range). Per-filing detail: `full/ex99_types.csv` (column `doc_types` lists every document in the submission).

| Ticker | EX-99.x types present (or non-XBRL documents if none) | Filings | Dates |
|---|---|---|---|
| AAL | (none) 8-K | 1 | 2021-04-13 → 2021-04-13 |
| ADP | EX-99 | 40 | 2016-02-03 → 2026-07-29 |
| ALXN | (none) 8-K | 1 | 2021-07-20 → 2021-07-20 |
| BIIB | (none) 8-K | 5 | 2025-07-07 → 2026-07-01 |
| BIIB | EX-99..1 | 1 | 2017-04-25 → 2017-04-25 |
| EBAY | EX-99.01 | 1 | 2025-02-26 → 2025-02-26 |
| GILD | (none) 8-K | 1 | 2022-02-01 → 2022-02-01 |
| GOOG | EX-99.01 | 1 | 2021-10-26 → 2021-10-26 |
| ILMN | (none) 8-K | 1 | 2016-07-27 → 2016-07-27 |
| ILMN | (none) 8-K/EX-1 | 2 | 2016-05-03 → 2016-07-26 |
| INTU | EX-99.01 | 45 | 2016-02-25 → 2026-08-25 |
| INTU | EX-99.01/EX-99.02 | 7 | 2017-02-23 → 2026-05-20 |
| KHC | (none) 8-K | 1 | 2019-05-06 → 2019-05-06 |
| KHC | (none) 8-K/EX-1 | 1 | 2019-06-07 → 2019-06-07 |
| ORLY | EX-99 | 1 | 2023-02-08 → 2023-02-08 |
| PCLN | EX-99 | 2 | 2019-02-27 → 2022-08-03 |
| PYPL | (none) 8-K | 6 | 2016-04-12 → 2020-04-09 |
| PYPL | EX-99.01 | 1 | 2016-07-21 → 2016-07-21 |
| REGN | (none) 8-K | 7 | 2023-04-10 → 2026-07-06 |
| ROST | EX-99 | 1 | 2022-05-19 → 2022-05-19 |
| SIRI | EX-99 | 1 | 2020-10-22 → 2020-10-22 |
| TSLA | EX-99 | 1 | 2021-04-26 → 2021-04-26 |
| TSLA | EX-99.01 | 1 | 2020-04-29 → 2020-04-29 |
| TXN | (none) 8-K | 1 | 2018-07-18 → 2018-07-18 |
| TXN | EX-99 | 41 | 2016-01-27 → 2026-07-22 |
| TXN | EX-99. | 1 | 2020-01-22 → 2020-01-22 |

## Appendix B — off-cadence 8-K Item 2.02 filings (candidate guidance revisions)

152 filings. `gap` = days since the same company's previous 8-K-2.02 (blank for the first in the window). Tesla's routine deliveries reports are listed last as a group. Full table incl. rule flags and extracted headline: `full/candidate_revisions_final.csv`.

| Company | Date | gap | Type | What the exhibit announces |
|---|---|---|---|---|
| AAL | 2020-07-02 | 63 | business/IR update | Liquidity update: new $4.5B financing, bridge-loan refinancing, term sheet for $4.75B Treasury loan |
| AAL | 2021-04-13 | 75 | guidance update | Q1 2021 investor update with revised outlook (COVID-era capacity/cost/liquidity) |
| AAL | 2021-07-13 | 82 | guidance update | Second Quarter Investor Relations Update: pre-earnings update to the quarter's outlook |
| AAL | 2021-10-12 | 82 | guidance update | Third Quarter Investor Relations Update: pre-earnings update to the quarter's outlook |
| AAL | 2022-01-11 | 82 | guidance update | Fourth Quarter Investor Relations Update: pre-earnings update to the quarter's outlook |
| AAL | 2022-04-12 | 82 | guidance update | First Quarter Investor Relations Update: pre-earnings update to the quarter's outlook |
| AAL | 2022-07-12 | 82 | guidance update | Second Quarter Investor Relations Update: pre-earnings update to the quarter's outlook |
| AAL | 2022-10-11 | 82 | guidance update | Third Quarter Investor Relations Update: pre-earnings update to the quarter's outlook |
| AAPL | 2019-01-02 | 62 | guidance revision | Apple cuts fiscal Q1 2019 revenue guidance (about $84B) citing China/iPhone weakness; 8-K carries the CEO investor letter |
| ALXN | 2017-01-05 | 70 | accounting review + guidance reaffirmed | Audit committee concludes prior results need no restatement; FY2016 revenue/EPS expected within guided ranges; JPM conference and earnings dates |
| ALXN | 2020-01-13 | 82 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2020) |
| ALXN | 2021-01-12 | 75 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2021) |
| BIIB | 2025-07-07 | 67 | preliminary results | Pre-announces acquired IPR&D / upfront / milestone expense for the quarter (GAAP and non-GAAP impact) |
| BIIB | 2025-10-14 | 75 | preliminary results | Pre-announces acquired IPR&D / upfront / milestone expense for the quarter (GAAP and non-GAAP impact) |
| BIIB | 2026-01-14 | 76 | preliminary results | Pre-announces acquired IPR&D / upfront / milestone expense for the quarter (GAAP and non-GAAP impact) |
| BIIB | 2026-04-06 | 59 | preliminary results | Pre-announces acquired IPR&D / upfront / milestone expense for the quarter (GAAP and non-GAAP impact) |
| BIIB | 2026-07-01 | 63 | preliminary results | Pre-announces acquired IPR&D / upfront / milestone expense for the quarter (GAAP and non-GAAP impact) |
| CELG | 2016-01-11 |  | preliminary results | CELGENE CORPORATION ANNOUNCES 2016 FINANCIAL OUTLOOK AND PRELIMINARY 2015 RESULTS |
| CELG | 2017-01-09 | 74 | preliminary results | Celgene announces preliminary 2016 unaudited results (JPM week, before the Q4 release) |
| CELG | 2018-01-08 | 74 | preliminary results | CELGENE CORPORATION ANNOUNCES PRELIMINARY 2017 UNAUDITED RESULTS AND 2018 FINANCIAL GUIDANCE |
| CELG | 2019-01-07 | 74 | guidance update | Celgene issues 2019 financial guidance and key milestones (JPM-week, ahead of Q4 earnings) |
| CMCSA | 2019-02-04 | 12 | presentation change | Non-GAAP reconciliation: Comcast will now present Adjusted EPS |
| CTSH | 2020-04-09 | 64 | business/IR update | COGNIZANT PROVIDES COVID-19 BUSINESS UPDATE |
| CTSH | 2023-01-12 | 71 | guidance update | Cognizant updates Q4 and full-year 2022 guidance (the same 8-K also carries an Item 5.02 officer change) |
| EA | 2018-08-30 | 35 | guidance update | Battlefield V launch date set (Nov 20); FY2019 outlook revised for launch timing, FX and mobile |
| EA | 2025-01-22 | 85 | preliminary results | EA pre-announces preliminary Q3 FY25 results ahead of the 2025-02-04 earnings release |
| EBAY | 2024-01-24 | 78 | corporate event | eBay announces cutting about 1,000 roles (~9% of workforce) plus contractor reductions |
| FISV | 2019-01-16 | 77 | preliminary results | Preliminary Q4 2018 results and 2019 outlook (announced ahead of the earnings release) |
| FISV | 2019-10-03 | 70 | accounting / presentation change | Combined adjusted supplemental financials for the First Data acquisition (closed 2019-07-29) |
| FISV | 2020-04-01 | 57 | accounting / presentation change | Segment realignment effective Q1 2020, with recast segment financials |
| FISV | 2023-11-15 | 22 | accounting / presentation change | Plan to realign three reportable segments into two (Merchant Solutions, Financial Solutions) |
| FISV | 2024-03-26 | 49 | accounting / presentation change | Segment realignment effective Q1 2024, with recast segment financials |
| GILD | 2021-01-11 | 75 | guidance update | Gilead announces updated 2020 guidance (JPM-week pre-announcement) |
| GILD | 2022-02-01 | 96 | corporate event | Same-day 8-K on the ViiV settlement: $1.25B payment and ongoing royalty, booked in Q1 2022 |
| GOOG | 2023-04-20 | 77 | disclosure update | Blog post ahead of Q1 2023 earnings on reporting/disclosure changes (workforce charges, useful-life change, segments) |
| ILMN | 2016-01-14 |  | conference presentation/transcript | Transcript of Illumina's investor call around the January 2016 JPM conference |
| ILMN | 2016-04-18 | 76 | preliminary results | Illumina Announces Preliminary Revenue for First Quarter of Fiscal Year 2016 |
| ILMN | 2016-07-27 | 1 | supplemental Q&A | Next-day 8-K furnishing a Q&A on Q2 2016 results (sequencing instrument decline) |
| ILMN | 2016-10-11 | 76 | preliminary results | Illumina Announces Preliminary Revenue for Third Quarter of Fiscal Year 2016 |
| ILMN | 2017-01-11 | 71 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2017) |
| ILMN | 2018-01-11 | 79 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2018) |
| ILMN | 2019-01-09 | 78 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2019) |
| ILMN | 2019-07-11 | 77 | preliminary results | Illumina Reports Preliminary Revenue for Second Quarter of Fiscal Year 2019 |
| ILMN | 2020-01-16 | 84 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2020) |
| ILMN | 2020-04-14 | 76 | preliminary results | Illumina Reports Preliminary Revenue for First Quarter of Fiscal Year 2020 |
| ILMN | 2021-01-12 | 75 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2021) |
| ILMN | 2021-04-05 | 53 | preliminary results | Illumina Announces Preliminary Revenue for First Quarter Fiscal Year 2021 |
| ILMN | 2022-01-11 | 68 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2022) |
| ILMN | 2023-01-11 | 69 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2023) |
| ILMN | 2024-01-09 | 61 | preliminary results | Illumina Announces Preliminary Financial Results for Fourth Quarter and Fiscal Year 2023 |
| ILMN | 2025-01-14 | 71 | preliminary results | Illumina Announces Preliminary Unaudited Financial Results for Fourth Quarter and Fiscal Year 2024 and Provides Preliminary Outlook for Fiscal Year 20 |
| ILMN | 2026-01-13 | 75 | preliminary results | Illumina Announces Preliminary Unaudited Financial Results |
| INTC | 2021-01-14 | 84 | guidance update | Intel expects to exceed prior Q4 2020 revenue and EPS guidance; CEO succession (Item 5.02) |
| INTU | 2017-02-08 | 83 | guidance update | Intuit Adjusts Second Quarter Outlook Reflecting |
| INTU | 2018-02-09 | 81 | guidance update | Intuit Shifts Quarterly Outlook Citing Late Opening to the Tax Season; Raises Full Year Earnings Per Share Guidance due to New U.S. Tax Legislation |
| INTU | 2018-07-18 | 57 | guidance update | Intuit sells its data center / accelerates cloud strategy; revises Q4 and FY2018 GAAP operating income guidance |
| INTU | 2020-05-07 | 73 | guidance update | Updating Fiscal Third Quarter Guidance for Impact of COVID-19 |
| INTU | 2020-12-07 | 18 | guidance update | Intuit Updates Full Fiscal Year and Second Quarter Outlook Reflecting the Close of the Credit Karma Acquisition |
| INTU | 2021-02-09 | 64 | guidance update | Intuit Adjusts Second Quarter Outlook Reflecting the Impact of a Late Opening to the Tax Season; |
| INTU | 2021-05-11 | 77 | guidance update | Intuit Expects to Exceed Full Fiscal Year 2021 Guidance; |
| INTU | 2022-02-14 | 88 | guidance update | Intuit reiterates FY2022 revenue guidance; pre-announces Q2 revenue expectation |
| INTU | 2022-11-01 | 70 | guidance update | Intuit reiterates FY2023 operating income/EPS guidance; expects Q1 results (pre-announcement) |
| KHC | 2018-03-27 | 39 | accounting / presentation change | Supplemental recast of prior-period results for the new EMEA segment structure |
| KHC | 2019-05-06 | 74 | restatement | Non-reliance (Item 4.02): Kraft Heinz to restate prior results (procurement accounting investigation); 10-K delayed |
| KHC | 2019-06-07 | 32 | corporate event | Announces 10-K filing with restatement; director retirement (Item 5.02) |
| KHC | 2020-04-06 | 53 | business/IR update | COVID-19 business update: demand trends and liquidity |
| NFLX | 2019-01-03 | 79 | accounting / presentation change | Reclassification of streaming personnel expenses; recast prior quarters (effective Q4 2018) |
| NFLX | 2019-12-16 | 61 | accounting / presentation change | Supplemental streaming revenue and membership tables by region |
| ORLY | 2017-07-05 | 70 | preliminary results | Q2 2017 comparable store sales (+1.7%) and the earnings date announcement |
| PCLN | 2016-10-06 | 63 | accounting / presentation change | Recast of certain prior-period non-GAAP results |
| PYPL | 2016-04-12 | 76 | accounting / presentation change | Reclassification of operating expenses from Q1 2016, with recast prior periods |
| PYPL | 2019-04-09 | 69 | accounting / presentation change | Presentation change from Q1 2019 (non-GAAP treatment of strategic investment gains/losses) |
| PYPL | 2019-07-09 | 76 | preliminary results | Expects Q2 2019 pre-tax gain of $218M on strategic investments (about +$0.14 EPS) |
| PYPL | 2019-10-08 | 76 | preliminary results | Expects Q3 2019 pre-tax loss of $228M on strategic investments |
| PYPL | 2020-01-09 | 78 | preliminary results | Expects Q4 2019 pre-tax gain of $38M on strategic investments |
| PYPL | 2020-04-09 | 71 | accounting / presentation change | Non-GAAP results to exclude all strategic investment gains/losses from Q1 2020 |
| REGN | 2016-01-12 |  | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2016) |
| REGN | 2017-01-09 | 66 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2017) |
| REGN | 2018-01-08 | 61 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2018) |
| REGN | 2019-01-07 | 62 | conference presentation/transcript | Regeneron Provides Update on Commercial and Pipeline Progress at J.P. Morgan Healthcare Conference |
| REGN | 2020-01-13 | 69 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2020) |
| REGN | 2021-01-11 | 67 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2021) |
| REGN | 2022-01-10 | 67 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2022) |
| REGN | 2023-01-09 | 67 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2023) |
| REGN | 2023-04-10 | 66 | preliminary results | Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact) |
| REGN | 2023-10-05 | 63 | preliminary results | Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact) |
| REGN | 2024-01-08 | 67 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2024) |
| REGN | 2024-07-08 | 67 | preliminary results | Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact) |
| REGN | 2024-10-07 | 67 | preliminary results | Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact) |
| REGN | 2025-01-13 | 74 | preliminary results | JPM Healthcare Conference business update, including preliminary FY2024 figures |
| REGN | 2025-10-06 | 66 | preliminary results | Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact) |
| REGN | 2026-01-12 | 76 | conference presentation/transcript | J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January 2026) |
| REGN | 2026-04-08 | 68 | preliminary results | Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact) |
| REGN | 2026-07-06 | 68 | preliminary results | Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact) |
| SBUX | 2020-04-08 | 71 | business/IR update | COVID-19 letter to investors: store closures and business impact |
| SBUX | 2024-10-22 | 84 | preliminary results | Starbucks Reports Preliminary Q4 and Full Fiscal Year 2024 Results |
| SIRI | 2016-01-05 |  | guidance update | SiriusXM exceeds 2015 subscriber guidance (29.6M subs, +2.3M net adds); issues 2016 guidance |
| SIRI | 2016-04-11 | 69 | preliminary results | Preliminary Q1 2016 subscriber results (30.1M subscribers, +465K net adds) |
| SIRI | 2017-01-05 | 70 | guidance update | SiriusXM Exceeds 2016 Subscriber Guidance; Issues 2017 Subscriber and Financial Guidance |
| SIRI | 2018-01-10 | 77 | guidance update | SiriusXM Beats 2017 Subscriber Guidance; Issues 2018 Subscriber and Financial Guidance |
| SIRI | 2019-01-08 | 76 | guidance update | SiriusXM Beats 2018 Subscriber Guidance and Issues 2019 Guidance |
| SIRI | 2020-01-07 | 68 | guidance update | SiriusXM Beats 2019 Subscriber Guidance and Issues 2020 Guidance |
| TSLA | 2018-10-01 | 61 | non-earnings: CEO email to employees | Musk email to all employees (The following e-mail was sent by Elon Musk to all employees of Tesla, Inc. on September 30) |
| TSLA | 2019-01-18 | 16 | non-earnings: CEO email to employees | Musk email to all employees (This morning, the following email was sent to all Tesla employees:) |
| TXN | 2018-07-18 | 85 | preliminary results + corporate event | Q2 2018 results reported early (revenue $4.02B, EPS $1.40) alongside CEO resignation |
| VRTX | 2016-01-11 |  | guidance update | -Vertex provides 2016 financial guidance for KALYDECO net product revenues of $670 to $690 million and for non-GAAP operating expenses, excluding cost |
| VRTX | 2017-01-09 | 76 | guidance update | Vertex Provides Update on Business and Financial Performance and Research and Development Programs |
| WBA | 2021-03-31 | 0 | accounting / presentation change | Same-day recast of prior periods for the pending sale of Alliance Healthcare |

Tesla routine quarterly production/deliveries 8-Ks (Item 2.02): 44 filings, 2016-01-04 → 2026-07-02 (first days of Jan/Apr/Jul/Oct each quarter; about 3 weeks before the quarterly update letter).

## Appendix C — files

`ingest_outputs/` (gitignored): `pilot/` and `full/` each hold `dryrun.log`, `run1.log`, `run2.log`, the six run reports (dry, run1, run2 per phase), `manifest.csv`, `ex99_types.csv`; `full/` also `company_stats.csv`, `ex99_analysis.csv` (+ `_v1`), `guidance_share_by_company.csv`, `acceptance_tz_check.csv`, `candidate_revisions_{raw,described,final}.csv`, `handcheck_round{1,2}_{sample,labels}.csv`, `dryrun_deviation_probe.log`. `scripts/` holds every helper script. `ingest_edgar_v0.3.diff` is the code change.
