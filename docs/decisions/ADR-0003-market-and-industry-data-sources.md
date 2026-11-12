# ADR-0003: Market and industry data sources (CRSP via WRDS, SEC SIC + Ken French, Fama-French factors)

- Status: accepted 2026-11-12
- Date: 2026-10-09
- Raised by: longtimenos, in `docs/worklog/longtimenos/1009.md#market-and-industry-data-into-raw-crsp-daily-prices-via-wrds-sec-sic--ken-french-industry-maps-fama-french-daily-factors`
- Decided by: longtimenos (Brian Fan), in chat on 2026-10-09; juyuanjuyuan agreed (relayed by longtimenos on 2026-11-12, `docs/worklog/longtimenos/1112.md`)

## Context
Several planned stages need data that is not in `raw/` today:
- the peer base rate shown next to every track record needs an industry (M3-05 assumption 3; the detailed proposal says "same-industry, same-period base rate");
- the IPW model of selection correction lists industry as a covariate (M4-03);
- the trading test (M4-04, decision D12) needs daily returns, delisting returns and Fama-French factors.

AGENTS.md section 6 makes adding a data source and anything licensing-related ask-first. M4-04.2 asks for an ADR that records source, license, access date and version,
and says no third-party price data may be republished.

Two properties matter more than convenience:
- **No survivorship bias.** 12 of the 50 universe companies left Nasdaq after 2015 (acquired, merged, moved exchange or taken private) (WBA, CELG, KHC, ESRX, FOXA, ALXN, YHOO, ATVI, DISH, EA, FISV, CERN; `data/universe/universe.csv`).
- **Key by CIK.** Tickers were reused: FOX/FOXA now belong to Fox Corp, and PCLN is a different security.

Probe of the free sources, 2026-10-09 (Yahoo chart API `query1.finance.yahoo.com/v8/finance/chart/{T}`, daily, 2016-01-01 onwards):
- AAPL, BKNG, FISV and KHC return about 2,700 days each.
- CELG, ALXN, ESRX, YHOO, AABA, ATVI, CERN, DISH, SATS and WBA return "Not Found"; EA returns no rows.
- FOXA returns data from 2019-03-12 only, which is Fox Corp, not 21st Century Fox. PCLN returns 242 days of an unrelated security.
- `stooq.com` answers every request with a JavaScript bot challenge.

So a free source would leave about 20% of the universe without prices, and two companies would silently get the wrong ones.

## Options
1. **Prices: CRSP daily stock file via WRDS (Harvard subscription).** Complete for listed and delisted securities, with delisting returns and a permanent
   security id (PERMNO), point-in-time ticker and SIC history. Costs: each user needs an approved WRDS account; licensed data, usable only by authorised users of
   the subscribing institution; never redistributed. CRSP moved to the CIZ format in 2024 (the legacy `dsf` stops at 2024-12-31), so the code reads the CIZ tables.
2. Prices: Yahoo chart API with a gap report. Free, no account. About 10 companies are missing, two get the wrong security, and the terms of use are unclear for stored copies.
3. Prices: Tiingo free API key. Coverage of these delisted tickers is unverified, and its terms are personal, non-redistributable use.
4. **Industry: SEC SIC** (already in `raw/edgar-index/submissions/` and in `data/universe/universe.csv`), **mapped to Fama-French 12/48 industries** with
   Ken French's free `Siccodes12`/`Siccodes48` definitions. CRSP adds the historical SIC per security for point-in-time use. Free, no license issue.
5. Industry: GICS. Proprietary (S&P/MSCI); only through a licensed product such as Compustat. Not needed for peer groups.
6. **Factors: Ken French Data Library daily files** (FF3, FF5 2x3, momentum). Free with citation; revised in place when CRSP updates, so stored as dated snapshots.

## Decision
- Prices from **CRSP via WRDS** (option 1); industry from **SEC SIC + Ken French FF12/FF48 maps** (option 4, with CRSP's SIC history once available);
  factors from the **Ken French Data Library** (option 6). Yahoo, Tiingo and GICS are not used (options 2, 3, 5).
- Storage: create-only, dated snapshots in `gs://claimledger/raw/` (paths in `src/ingest/README.md`), written by `src/ingest/ingest_market.py`. Every object
  carries `source_type`, `source_url`, `license`, `sha256`, `retrieved_at` and `fetcher`; the Ken French objects also carry the server's `Last-Modified`.
- **CRSP data never goes into git, a public artifact, a Docker image, HuggingFace or the app.** Published outputs (track records, trading-test tables) show
  only derived statistics. The bucket is private and readable only by teammates (all Harvard), which we take to be within the subscription's authorised users.
  If that is wrong, the library's answer overrides this ADR.
- CIK -> PERMNO links come from the CRSP/Compustat link table, are checked against the 2015 ticker at 2015-12-31, and are written to
  `src/ingest/config/crsp_links.csv` for human review before any price is fetched. PERMNO is an identifier, not price data, so it can be in git.
  Link validity is recorded per connected interval (inclusive dates): overlapping/adjacent segments merge, disjoint segments remain separate rows.
  Reviews identify `(cik10, permno, link_start, link_end)`; downstream joins must respect the accepted intervals rather than treating a PERMNO as always linked.

## Consequences
- Easier: industry peer groups (M3-05) and the industry covariate (M4-03) can be built now from SIC + FF12/48. The price part of M4-04.2 is unblocked once WRDS
  access exists, and the delisted companies keep their prices and delisting returns.
- Harder: only people with a WRDS account can refresh CRSP data, and the CRSP vintage (annual vs quarterly/daily update) decides whether 2026 prices
  exist at all. `crsp-probe` reports it.
- Stages affected: `src/ingest` (new module and objects, `RawStore` gets a `fetcher` argument, `rebuild_manifest.py` no longer requires `cik` on
  non-company objects). `src/process` is unaffected: it only builds tasks from `raw/edgar/`, though the raw inventory digest of the next processed run changes.
- The trading-test go/no-go (D12) still happens on 2026-11-17; this ADR only settles the data source condition of M4-04.1.

## Rollback plan
The new objects sit under their own prefixes (`raw/kenfrench/`, `raw/crsp/`) and nothing else reads them yet. Rolling back means not using them; deleting them is a
human's call (AGENTS.md section 5). A different price source would need a new ADR and its own prefix. CRSP objects would stay as they are; `raw/` is never overwritten.
