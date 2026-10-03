---
title: Ingest EDGAR filings for the 50-company universe into the write-once GCS raw layer (ingest_edgar v0.3)
owner: juyuan
agent: claude-code
stage: ingest
status: done
branch: juyuan/infra-publish-unpushed-work (PR #2)
created: 2026-09-28
updated: 2026-10-03
retroactive: true
related: [docs/plans/2026-09-29-juyuan-raw-layer-audit.md, docs/plans/2026-10-02-juyuan-processed-layer.md]
---

# Ingest EDGAR filings into `raw/` (pilot 2026-09-28, full run 2026-09-29)

> **Retroactive record.** Written on 2026-10-03, after the work, because `docs/plans/` did not exist yet. Sources: the owner's local
> `ingest_outputs/ingest_report.md` (gitignored when this was written; shared since the 2026-10-03 whitelist), `git diff`, and `src/ingest/README.md`. Numbers are the report's; the bucket was not
> re-queried when this was written. The audit in `2026-09-29-juyuan-raw-layer-audit.md` independently confirmed the object counts and found the problems listed below.

## Goal
Pull every 10-K, 10-Q and 8-K (Item 2.02) filed from 2016-01-01 by the 50 companies in `data/universe/universe_ingest.csv`, plus each company's XBRL
`companyfacts` snapshot and EDGAR submissions index, into `gs://claimledger/raw/` exactly as served by SEC, create-only, with self-describing object metadata.

## Context read
- `src/ingest/README.md` (layout, write rules), `data/universe/README.md`, the earlier 2018-start dry run for 5 tickers.
- The task brief described `ingest_edgar.py` as "edgar-v0.3 with `--universe-csv`". The repo had **only v0.2** (`--tickers` / `--tickers-file`); no branch or commit had `--universe-csv`.
  It is required: YHOO, PCLN, FB, CELG, ESRX, ALXN, ATVI, DISH, EA, CERN and WBA are no longer in SEC's current ticker map, and FOXA now maps to a different company (Fox Corp).

## Scope and non-goals
- In: 10-K, 10-Q, 8-K filings whose items include 2.02; companyfacts; submissions pages; window 2016-01-01 to the run date.
- Not in: 8-K earnings releases filed under other item codes (a consequence of the item rule, found later by the audit), amendments (`/A`), earnings calls, any processing.

## Plan
Steps as actually carried out (retroactive):

1. **Code, uncommitted:** `src/ingest/ingest_edgar.py` v0.2 to **v0.3** (28 lines added, 5 removed; diff saved locally as `ingest_outputs/ingest_edgar_v0.3.diff`).
   `FETCHER_VERSION = "edgar-v0.3"`; new `load_universe(path)` reads a `cik,ticker` CSV, zero-pads CIKs to 10 digits, exits on a missing header or duplicate CIKs/tickers;
   new `--universe-csv` option, mutually exclusive with `--tickers`/`--tickers-file`, which skips the ticker-map download and looks companies up by CIK (the ticker is only a label).
   `RawStore.put` (create-only via `if_generation_match=0`), the skip-if-exists checks and the metadata dict were not changed.
2. **Environment checks** (Python via uv, ADC token, bucket reachable, universe CSV valid: 50 rows, 50 unique CIKs and tickers). `ingest_outputs/` added to `.gitignore`.
3. **[SIDE EFFECT] Pilot** into `gs://claimledger/pilot/`: AAPL, MSFT, NVDA, META, GOOGL, `--start 2016-01-01`, dry run, real run, identical rerun.
4. **[SIDE EFFECT] Full run** into `gs://claimledger/raw/`: `--universe-csv data/universe/universe_ingest.csv --start 2016-01-01`, dry run first, real run 2026-09-29 00:01-00:48 UTC, identical rerun 00:57.
   Run reports are uploaded to `gs://claimledger/runs/` by the script (4 files).
5. Verification checks on the result (manifest rebuild from object metadata, `gcloud storage objects describe` spot checks against EDGAR index pages, a streamed scan of all 8-K `.txt` objects).
6. "Phase 3" statistics for the proposal (company stats, 8-K exhibit typing, heuristic share of earnings releases containing outlook/guidance).

Operational note: the script fixes the snapshot date at launch. The full run was started just after 00:00 UTC so the run and its idempotency rerun shared the date 2026-09-29;
a rerun after UTC midnight creates a second set of dated snapshot objects (133).

## Verification
Results as reported at the time:

- Pilot: 449 objects created (434 filings, 5 companyfacts, 10 submissions pages), 0 failures; rerun created 0.
- Full: dry run predicted **4,192**; run created **4,192** (4,059 filings = 498 10-K + 1,470 10-Q + 2,091 8-K-2.02; 50 companyfacts; 83 submissions pages), 7.81 GB, 46 minutes, **0 failures**; rerun `created` 0 (`exists` 83, `skipped_existing` 4,109).
- Manifest rebuilt from object metadata alone: 4,192 objects, 0 with missing required metadata; 150 of 150 (ticker, form) counts equal the run report's expected counts; all 50 CIKs present.
- All 2,091 stored 8-K `.txt` objects: 0 SHA-256 mismatches against stored metadata.
- Two transient SEC 503s were retried by the script and recovered. Nothing in the bucket was deleted, moved or overwritten.

## Risks and open questions
- Findings the ingest produced that downstream work must handle (all in `docs/STATUS.md`): `published_at` timezone for 9 CIKs, YHOO/Altaba, DISH, exhibit typing, the 2.02 scope rule.
- `pilot/` (449 objects, 5 tickers, includes NVDA which is outside the universe, uses META/GOOGL labels) is stale. It was left in place for the owner to delete.
- The report's explanation for DISH ("furnishes earnings under Item 7.01/8.01") was **not reproduced** by the audit: DISH appears to have no earnings 8-Ks. The report's statement that "only DISH" hides earnings under other items was contradicted (SIRI, BIIB, CMCSA, ORLY, AMAT).

## Progress log
- 2026-09-28  Environment checks; pilot dry run, run, rerun (23:27-23:34 UTC).
- 2026-09-29  Full dry run, run (00:01-00:48 UTC), rerun; verification; Phase 3 statistics; report written.
- 2026-10-03  This retroactive record.
- 2026-10-03  Published the v0.3 ingest change in PR #2. Local verification: loading `data/universe/universe_ingest.csv` produced 50 unique CIK/ticker pairs with 10-digit CIKs; `ingest_edgar.py --help` lists `--universe-csv`. No GCS calls were made for this publication.

## Outcome
`gs://claimledger/raw/` holds 4,192 objects (7.81 GB) in three prefixes: `raw/edgar/` (4,059 filings), `raw/edgar-index/` (83 submissions pages), `raw/edgar-xbrl/` (50 companyfacts), all created by fetcher `edgar-v0.3`, each with
`source_type, source_url, cik, ticker, accession, published_at, sha256, retrieved_at, fetcher, license`. Per-company counts: roughly 1 10-K, 3 10-Q and 4 8-K per year of reporting life; outliers are explained
(TSLA 89 8-Ks: deliveries releases plus earnings; REGN, ILMN, CELG: January conference 8-Ks; DISH 1; YHOO 24 of which 18 are Altaba fund statements). Ten companies stopped reporting before the run
(ALXN, ATVI, CELG, CERN, DISH, EA, ESRX, FOXA, WBA, YHOO).

Heuristic statistic from Phase 3 (the owner's own hand-check, not independent labellers): 1,531 of 2,064 earnings-release exhibits (74.2%) contain an outlook/guidance section by the report's heuristic;
the report treats 74% as a lower bound (0 false positives in 20 hand-checked, 3 false negatives, one remaining on the final version). 152 8-K-2.02 filings fall within 45 days after another one.

Not verified here: the content of 10-K/10-Q primary documents (the audit did that); anything about the bucket after 2026-09-29.

## Handoff
- First read `docs/STATUS.md` (caveats 1-8), then `docs/plans/2026-09-29-juyuan-raw-layer-audit.md`.
- The v0.3 `src/ingest/ingest_edgar.py` change is included in PR #2; until it merges, `main` still has v0.2 and cannot reproduce `raw/` or ingest this universe.
- Reproduce or extend (a **[SIDE EFFECT]**; ask first, see AGENTS.md section 6): `uv run --project src/ingest python src/ingest/ingest_edgar.py --bucket claimledger --prefix raw/ --universe-csv data/universe/universe_ingest.csv --start 2016-01-01 --user-agent "<project name and a real contact email>" --dry-run`, then without `--dry-run`. Keep `--max-rps` at or below 5 per process (SEC limit is 10 across everything).
- Widening scope (the audit's fix for the missed earnings releases) means a re-ingest and a new processed run.
- The full ingest report with per-company tables is `ingest_outputs/ingest_report.md`, with its scripts in `ingest_outputs/scripts/`; both are shared through git by the 2026-10-03 whitelist. The `full/` and `pilot/` scratch tables stay local.
