# data/ingest/

Raw-layer ingest for Claim Ledger: pulls SEC filings into GCS as the immutable base for
everything downstream (claim extraction, XBRL-based resolution, training data).

## Scope

**Sources (for now):** SEC EDGAR only — 10-K, 10-Q, and 8-K filings with Item 2.02 (earnings
results). Forward-looking guidance is extracted from the 8-K press release (Exhibit 99.1) and
from MD&A sections in the 10-K/10-Q. Fulfillment is later judged against actual reported
numbers from the XBRL `companyfacts` API. Earnings calls and podcasts are out of scope for now —
mainly licensing risk, and free transcript sources don't allow scraping/redistribution.

**Companies:** the 50 largest Nasdaq-listed US companies by market cap as of 2015-12-31.
- Chosen as of the *start* of the window, not today — a list picked by current market cap would
  select on outcome (companies that beat their guidance are more likely to still be big today),
  which would bias every fulfillment-rate number upward. So companies later acquired, merged, or
  delisted are kept in the universe.
- Foreign-incorporated companies are skipped and the ranking moves down to the next eligible one,
  since EDGAR's 10-K/10-Q/8-K regime doesn't apply to 20-F/40-F filers.

**Time window:** 2016-01-01 to present.

## Storage layout

Everything lives in one GCS bucket, `claimledger`, split by prefix (this is a lightweight
medallion layout — bronze/silver/gold under different names):

| Prefix | Contents | Write rule |
|---|---|---|
| `raw/` | Filings and index/XBRL snapshots exactly as fetched from SEC | Append-only — create-only upload (`if_generation_match=0`), an object is never overwritten. This is the one thing in the whole pipeline that can't be regenerated if lost. |
| `processed/` | Derived tables (claims, XBRL facts, coverage stats) | Generated entirely by code from `raw/` + `annotations/`. Never hand-edited — if something's wrong, fix the code and rerun. No DB yet; this stage is currently just files (see below). |
| `annotations/` | Human-labeled data exports | Append-only, timestamped exports. This is the one other thing that can't be regenerated. |
| `runs/` | JSON run reports from each ingest run | One file per run, auto-uploaded by the ingest script. |

No database yet — data volume is small enough (order $10^5$ rows) that recomputing
`processed/` from scratch is cheap, so Parquet + DVC stands in for a DB for now. If we outgrow
that (start needing real joins/queries instead of reading a whole file into pandas), migrate
`processed/` to Postgres. HuggingFace is deferred to the end of the semester, for publishing a
public derived dataset (not raw filings, which may carry redistribution restrictions).

## Raw-layer object paths

```
raw/edgar-index/submissions/{cik10}/{YYYY-MM-DD}/{name}.json   # submissions snapshot (defines what SHOULD exist)
raw/edgar-xbrl/companyfacts/{cik10}/{YYYY-MM-DD}.json          # XBRL companyfacts snapshot (live view, so dated)
raw/edgar/{cik10}/{accession}/{primaryDocument}                # 10-K / 10-Q primary doc (contains MD&A)
raw/edgar/{cik10}/{accession}/{accession}.txt                  # 8-K full submission (contains EX-99.1 guidance)
raw/universe/...                                                # sources used to build the company list
```

Every object carries metadata: `source_type`, `source_url`, `cik`, `ticker`, `accession`,
`published_at` (SEC acceptance timestamp — this is $t_0$ for claims, not the filing date),
`sha256`, `retrieved_at`, `fetcher` (script version), `license`. The bucket is self-describing:
`rebuild_manifest.py` reconstructs a full manifest from object metadata alone, no external
record needed.

## Scripts

- `ingest_edgar.py` — the fetcher. Takes a company list (`--tickers`, `--tickers-file`, or
  `--universe-csv` for CIK-based input, needed for delisted companies not in SEC's current
  ticker map), pulls submissions + companyfacts + filings, writes to `raw/` under
  create-only semantics. Idempotent — rerunning skips anything already stored, so an
  interrupted run just needs to be restarted. Respects SEC fair-access limits (default 5
  req/s). `--dry-run` plans without writing.
- `rebuild_manifest.py` — read-only. Walks the bucket, checks every object has required
  metadata, and writes a manifest CSV. Used both to verify the raw layer and as the input to
  building `processed/` and coverage stats.

## Setup

- GCP project: `<PROJECT_ID>` — set with `gcloud config set project <PROJECT_ID>`
- Bucket: `claimledger` (single bucket, layered by prefix — see Storage layout above)
- Auth: `gcloud auth application-default login` (needed for the Python GCS client;
  separate from `gcloud auth login`, which is for the CLI itself)

## Status

- Ingest script pilot-tested (dry-run) on 5 companies (AAPL, MSFT, NVDA, META, GOOGL) —
  passed, expected filing counts matched EDGAR.
- Scripts are on GitHub.
- Next: build the 50-company universe list (2015-12-31 Nasdaq top 50), verify it, then run the
  full ingest into `raw/` for 2016-01-01–present.

## Constraints to keep in mind

- SEC fair access: max 10 req/s (we default to 5), always send a real contact User-Agent.
- Never hand-edit anything under `processed/`; never overwrite or delete anything under `raw/`
  or `annotations/`.
- Universe selection must stay ex-ante (as of 2015-12-31) — don't swap in a current-day list for
  convenience later.

## Universe

Output: `universe.csv` (135 companies examined, one row per CIK) and `universe_ingest.csv`
(`cik,ticker`, the 50 included companies; `cik` is zero-padded to 10 digits; `ticker` is the
2015 label only). Built 2026-09-25 (final run 22:20 UTC). Nothing else was saved: every source
below was read into memory and is recorded here.

### Method deviation (approved)
No archived Nasdaq company-list CSV exists within ±15 days of 2015-12-31. The closest are
2015-12-09 (−22 d) and 2016-01-29 (+29 d). We were asked before any fallback was used and chose the
**2015-12-09 snapshot as the primary ranking**. The 2016-01-29 snapshot is a sensitivity check,
and the boundary recompute (SEC shares × 2015-12-31 close) resolves the cutoff.

### Sources
| Source | URL | Capture / retrieval | Days from 2015-12-31 |
|---|---|---|---|
| Nasdaq company list, primary ranking | https://web.archive.org/web/20151209183746/http://www.nasdaq.com:80/screening/companies-by-name.aspx?exchange=NASDAQ&render=download | captured 2015-12-09 18:37:46 GMT (13:37 ET, so LastSale is an intraday price); 3,110 rows | −22 |
| Nasdaq company list, sensitivity | https://web.archive.org/web/20160129040414/http://www.nasdaq.com/screening/companies-by-name.aspx?letter=0&exchange=nasdaq&render=download | captured 2016-01-29 04:04:14 GMT; 3,114 rows | +29 |
| Wayback CDX search, used to find the above | `https://web.archive.org/cdx/search/cdx?url=nasdaq.com/screening/companies-by-name.aspx&matchType=prefix&...` (also `companies-by-industry.aspx`, `companies-by-region.aspx`) | queried 2026-09-25. Full-exchange CSVs exist only on 2015-12-03, -07, -09 and 2016-01-29, 02-02, … Near 12-31 there are only HTML pages, which are alphabetical or single pages with no ranking | n/a |
| Nasdaq-100 re-ranking press release ("Annual Changes to the NASDAQ-100 Index", 2015-12-11) | https://web.archive.org/web/20151215223507/http://www.nasdaq.com:80/press-release/annual-changes-to-the-nasdaq100-index-20151211-00657 | captured 2015-12-15. The ir.nasdaq.com original timed out | −16 (capture), −20 (release) |
| Wikipedia "Nasdaq-100", revision in effect at 2016-01-01 | https://en.wikipedia.org/w/index.php?oldid=697476162 (via MediaWiki API `rvstart=2016-01-01T00:00:00Z&rvdir=older&rvlimit=1`) | revision saved 2015-12-30T19:52:36Z; list states it is "current as of the close of trading on December 21, 2015" | −1 |
| SEC ticker map | https://www.sec.gov/files/company_tickers.json | retrieved 2026-09-25 | n/a |
| SEC company-name file | https://www.sec.gov/Archives/edgar/cik-lookup-data.txt | retrieved 2026-09-25 (Last-Modified 2026-09-25 03:10 GMT) | n/a |
| SEC submissions JSON (plus paginated `files`) | `https://data.sec.gov/submissions/CIK##########.json` | retrieved 2026-09-25 | n/a |
| SEC filing headers and 2016 10-K cover pages | `https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{acc}-index-headers.html` and primary docs | retrieved 2026-09-25 | n/a |
| SEC XBRL, share counts | `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, and XBRL instance docs (dimensional dei) for multi-class issuers | retrieved 2026-09-25 | n/a |
| 2015-12-31 closes (most boundary tickers) | `https://query1.finance.yahoo.com/v8/finance/chart/{T}?period1=1451260800&period2=1790000000&interval=1d&events=split` (close × post-2015 split factor, to undo split adjustment) | retrieved 2026-09-25 | 0 (price date) |
| 2015-12-31 closes, delisted tickers | EA https://web.archive.org/web/20160117041221/http://www.nasdaq.com:80/symbol/ea/historical ; CERN https://web.archive.org/web/20160201001833/http://www.nasdaq.com:80/symbol/cern/historical ; VIAB https://web.archive.org/web/20160313141212/http://www.nasdaq.com/symbol/viab/historical ; DISH https://web.archive.org/web/20160401075251/http://www.nasdaq.com/symbol/dish/historical | captures 2016-01-17 … 2016-04-01 | 0 (price date) |
| 2015-12-31 closes, QVCA/QVCB/LVNTA/LVNTB | Liberty Interactive DEF 14A (filed 2016-07-08) https://www.sec.gov/Archives/edgar/data/1355096/000104746916014238/a2229131zdef14a.htm ($27.32 / $27.16 / $45.11 / $45.31) | retrieved 2026-09-25 | 0 (price date) |

### Counts (135 companies examined, snapshot company ranks 1–135, down to about $8.7B)
- **Included: 50.** The 50th included company (INCY) is at snapshot rank 66.
- `below_cutoff`: 56. These are eligible US companies ranked below the 50th, not exclusions. This value is not in the specified reason list; it was added to tell these rows apart.
- `no_10k_10q_in_2016`: 19.
  - 20-F filers, ADRs and foreign issuers: VOD, BIDU, AMOV, JD, ASML, ERIC, WPPGY, NTES, ARMH, RYAAY, NXPI (filed 20-F until 2019), CHKP, CTRP, GRFS, and AVGO (Singapore; the Avago Ltd CIK stopped when Broadcom Ltd took over on 2016-02-01).
  - The ETF QQQ.
  - Three **US companies acquired before filing any 2016 10-K/10-Q**: BRCM (rank 39, Avago deal closed 2016-02-01), ALTR (rank 83, Intel), TW (rank 127, Willis merger in Jan 2016).
- `foreign_incorporated`: 9. SHPG (Jersey), LBTYK (Liberty Global, England), MYL (Netherlands), NCLH (Bermuda), ENDP / ALKS / STX / JAZZ (Ireland), ACGL (Bermuda). All of them file 10-Ks but are not US-incorporated.
- `no_cik`: 1. VCSH, a Vanguard bond ETF series.
- `cik_unverified`: 0.

State of incorporation comes from the SEC header of each company's first 2016 10-K/10-Q. The
2016 10-K cover page was read instead where the header was blank, where it disagreed with the
current record, or where it held an implausible code.

### CIK mapping
- **Mapped via `company_tickers.json` (`ticker_map`):** candidates were accepted only if the 2015-era SEC name (`formerNames` in effect on 2015-12-09) matched the snapshot name.
- **Mapped via `cik-lookup-data.txt` name search (`name_match`):** used for the rest. Ties were broken by which candidate filed periodic reports in 2015 and 2016.
- **Ticker reuse caught this way:**
  - FOX/FOXA now belong to Fox Corp (CIK 1754301), not 21st Century Fox (1308161).
  - VIA now belongs to Via Transportation.
  - SNDK now belongs to the new Sandisk.
  - AVGO now belongs to Broadcom Inc.
  - LILA/LILAK now belong to Liberty Latin America.
  - TW now belongs to Tradeweb.
  - MYL, ERIC and TROW had sibling or predecessor CIKs that were rejected.

### Share-class merges
The snapshot's `MarketCap` for multi-class issuers is **not** a class-level figure. It is roughly
each class's price times the company's total shares, so it repeats a company-level number across
tickers: GOOGL $533.1B vs GOOG $524.3B, the LBTYA/B/K ≈ $36B trio, and QVCA/QVCB ≈ $17.3B each.
For Liberty's tracking stocks it overstates badly: LVNTA shows $27.6B, LILA $32.2B. The
"identical figure" rule would not have caught these because the numbers differ slightly.

So for every multi-class issuer the company cap is Σ(class LastSale × class shares outstanding).
The share counts come from the dimensional `dei:EntityCommonStockSharesOutstanding` in the last
10-Q/10-K filed on or before 2015-12-09, with cover dates from 2015-09-30 to 2015-11-04. The label
is the higher-cap class.
- **Alphabet:** GOOG label (+GOOGL). Unlisted class B is valued at the GOOGL price. $528.0B.
- **Comcast:** CMCSA (+CMCSK). Unlisted class B is valued at the CMCSA price. $146.3B.
- **21st Century Fox:** FOXA (+FOX). $57.2B.
- **Liberty Interactive:** QVCA (+QVCB, LVNTA, LVNTB). $19.6B. The naive max-class figure would have been $28.0B.
- **Viacom:** VIAB (+VIA). $17.9B.
- **Liberty Media:** LMCK (+LMCA, LMCB). $12.8B.
- **Discovery:** DISCK (+DISCA, DISCB). $12.3B.
- **Liberty Global (foreign):** LBTYK (+LBTYA, LBTYB, LILA, LILAK). LILAB is not in the snapshot and is valued at the LBTYK price.
- **Not affected:** News Corp (NWSA/NWS) is below the examined range. The AGNCB preferred was ignored.

Single-listed companies with an unlisted class (e.g. DISH) keep the snapshot figure.

### Nasdaq-100 cross-check
- The Wikipedia revision lists 106 securities from 100 issuers.
- All 7 additions in Nasdaq's 2015-12-11 release are present (CTRP, ENDP, EXPE, MXIM, NCLH, TMUS, ULTA). None of the 9 removed securities is (CHRW, EXPD, GMCR, GRMN, SPLS, VIP, WYNN, LILA, LILAK). The two sources agree.
- All 100 issuers are in the 2015-12-09 snapshot. Every US-incorporated member ranks within the top 150 of the full company-level snapshot ranking; the lowest is MAT at #140, and nothing needs explaining.
- 49 of our 50 are Nasdaq-100 members. The exception is CME, which is a financial and so ineligible for the NDX by construction.

### Boundary check (eligible ranks 40–60)
Recomputed = SEC `dei:EntityCommonStockSharesOutstanding` nearest 2015-12-31 (all classes) × the
2015-12-31 close.

| Elig. rank | Ticker | Snapshot cap ($B) | Recomputed ($B) | Share date | Price source |
|---|---|---|---|---|---|
| 40 | ILMN | 26.61 | 28.22 | 2016-02-19 | Yahoo |
| 41 | INTU | 25.96 | 25.48 | 2015-11-16 | Yahoo |
| 42 | ORLY | 25.52 | 24.63 | 2016-02-22 | Yahoo |
| 43 | AMAT | 22.75 | 21.45 | 2015-12-03 | Yahoo |
| 44 | ROST | 22.23 | 21.79 | 2015-11-17 | Yahoo |
| 45 | EA | 22.06 | 21.26 | 2016-02-04 | nasdaq.com archive |
| 46 | FISV | 21.64 | 20.39 | 2016-02-12 | Yahoo |
| 47 | CHTR | 20.94 | 20.59 | 2015-12-31 | Yahoo |
| 48 | SIRI | 20.85 | 20.74 | 2016-01-29 | Yahoo |
| 49 | CERN | 20.62 | 20.46 | 2016-02-12 | nasdaq.com archive |
| **50** | **INCY** | **20.48** | **20.30** | 2016-02-05 | Yahoo |
| 51 | QVCA | 19.58 | 19.72 | 2016-01-31 | Liberty DEF 14A |
| 52 | PAYX | 19.28 | 19.09 | 2015-11-30 | Yahoo |
| **53** | **ISRG** | **19.17** | **20.42** | 2016-01-19 | Yahoo |
| 54 | DLTR | 18.66 | 18.13 | 2015-11-19 | Yahoo |
| 55 | TROW | 18.61 | 17.74 | 2016-02-03 | Yahoo |
| 56 | ADI | 18.11 | 17.15 | 2016-01-30 | Yahoo |
| 57 | NVDA | 18.06 | 17.75 | 2015-11-13 | Yahoo |
| 58 | IBKR | 17.91 | 2.79 | 2016-02-24 | Yahoo |
| 59 | MAR | 17.89 | 16.99 | 2016-02-05 | Yahoo |
| 60 | VIAB | 17.85 | 16.40 | 2016-01-29 | nasdaq.com archive; VIA estimated |

- **Flips: INCY (in on the snapshot, out on the recomputed figure) ↔ ISRG (out → in).** The 2016-01-29 snapshot gives the same swap. No other company's inclusion depends on the measure. The primary snapshot ranking is kept, so **INCY is included and ISRG is not**. Reviewer decision (2026-09-27): keep INCY. At the cutoff, CERN, ISRG, FISV and INCY are within 0.8% of each other on the recomputed figure (20.46 / 20.42 / 20.39 / 20.30 $B). Using 2015-12-31 balance-sheet share counts instead gives ISRG 20.43 vs INCY 20.24.
- **IBKR:** the snapshot figure appears to count the IBG LLC interests held by insiders. Only about 64M class A shares are public. IBKR is out either way.

### Coarse industry (current SEC SIC) of the 50
| Group | Count | Companies |
|---|---|---|
| Software & internet services (737x) | 10 | GOOG, MSFT, FB, ADBE, ADP, CTSH, ATVI, INTU, EA, CERN |
| Pharma & biotech (283x) | 8 | GILD, AMGN, CELG, BIIB, REGN, ALXN, VRTX, INCY |
| Computers, semiconductors, electronics & instruments (357x/366x/367x/382x) | 7 | AAPL, INTC, CSCO, QCOM, TXN, AMAT, ILMN |
| Retail incl. e-commerce, restaurants, pharmacy benefits | 7 | AMZN, SBUX, WBA, COST, ESRX, ORLY, ROST |
| Telecom, cable & media distribution (48xx) | 6 | CMCSA, FOXA, TMUS, DISH, CHTR, SIRI |
| Food & beverage (20xx) | 3 | KHC, MDLZ, MNST |
| Business / payment services (7389) | 3 | PYPL, EBAY, FISV |
| Travel (4700) | 1 | PCLN |
| Video streaming (7841) | 1 | NFLX |
| Airlines | 1 | AAL |
| Autos | 1 | TSLA |
| Finance (exchange) | 1 | CME |
| No SIC in current record | 1 | YHOO (now Altaba, a registered investment company) |

### Incorporation differences among the 50 (2015/2016 value used)
- **Current SEC record differs from the 2016 10-K cover:**
  - CSCO: California in 2016, Delaware now.
  - TSLA: Delaware in 2016, Texas now.
  - MDLZ: Virginia on the 2016 cover and header, IL in the current record.
  - AMAT: EDGAR shows "DC" in both the 2016 header and now, but the cover page says Delaware, so this is an EDGAR record error.
- **Current SEC record is blank; the 2016 cover was used:** FOXA, CTSH, MNST, ORLY (Missouri), SIRI, PYPL, CHTR.
- **Eligibility:** none of these changes affect it. All 50 were US-incorporated in 2016.

### Delisting and deregistration (the 50)
- **Method:**
  - Delisting uses SEC Form 25 / 25-NSE filed on or after 2016-01-01 whose text names Nasdaq and the common stock. The date is the Form 25 **filing** date; a Form 25 takes effect 10 days later. For voluntary exchange transfers (FISV, KHC), the date is instead the last Nasdaq trading day given in the company's 8-K.
  - Otherwise delisting falls back to the current `exchanges` field in the submissions JSON.
  - Stopped reporting means a Form 15 filed on or after the last 10-K/10-Q (date = Form 15), or no 10-K/10-Q since 2025-08-01 (date = last 10-K/10-Q).
  - No later Wayback listing or news source was needed.
- **12 of the 50 left Nasdaq; 10 of the 50 stopped SEC reporting.**

| Ticker | Left Nasdaq | Stopped reporting | Event |
|---|---|---|---|
| CELG | 2019-11-20 | 2019-12-13 (15-12B) | acquired (BMS) |
| ESRX | 2018-12-21 | 2018-12-31 (15-12B) | acquired (Cigna) |
| FOXA | 2019-03-20 | 2019-04-01 (15-12B) | acquired (Disney) |
| ALXN | 2021-07-21 | 2021-08-02 (15-12G) | acquired (AstraZeneca) |
| CERN | 2022-06-08 | 2022-06-23 (15-12G) | acquired (Oracle) |
| ATVI | 2023-10-13 | 2023-10-23 (15-12G) | acquired (Microsoft) |
| WBA | 2025-08-28 | 2025-09-08 (15-12G) | taken private |
| EA | 2026-08-04 | 2026-08-14 (15-12G) | taken private (SEC `exchanges` field still says Nasdaq, which is stale) |
| **YHOO** | 2019-10-07 | **2017-05-09** (last 10-Q) | became Altaba, a registered fund filing N-CSR, in 2017; liquidated and delisted in 2019 |
| **DISH** | 2023-12-29 | **2026-03-31** (15-12G) | merged into EchoStar; kept filing 10-K/10-Q (debt) until its 2026 Form 15 |
| **FISV** | 2023-06-06 | still reporting | moved to NYSE (ticker FI) in 2023; its 2025-11-10 Form 25 removes it from NYSE, and the current SEC record shows Nasdaq/FISV again. Counts as delisted per the definition |
| **KHC** | 2026-09-11 | still reporting | 8-K of 2026-08-26 announces a listing transfer to NYSE, with Nasdaq trading ending at the close on 2026-09-11; Form 25 filed 2026-09-08 (SEC `exchanges` field not yet updated) |

- **Dates differ by more than ~30 days (the unusual cases): YHOO, DISH, FISV, KHC.**
- **Not flagged:** SIRI shows a 15-12G on 2024-09-10. It is the predecessor's deregistration in the Liberty Sirius XM merger. The successor files under the same CIK (8-K12B, same file number) and SIRI never left Nasdaq, so SIRI is counted as neither delisted nor stopped.

### Checks actually run
- **CSV structure:** 135 rows in `universe.csv`, CIKs unique; `universe_ingest.csv` has 50 rows, 50 unique CIKs, identical to the `included=true` rows in the same order.
- **Mapping and eligibility:** every included company has an SEC name match for 2015, a 2016 10-K/10-Q, and a US state from its 2016 filing.
- **Nasdaq-100 consistency:** the announcement and the Wikipedia list agree.
- **Sensitivity:** Jan-29 re-ranking and boundary recompute, as above.

### Open issues / uncertainties
1. **The ranking date is 2015-12-09, 22 days early, and the prices are intraday.** The only inclusion that depends on the date or measure is **INCY vs ISRG** (see above).
2. **Three US companies are excluded only because a pending acquisition closed before they filed a 2016 10-K/10-Q:** BRCM ($35.1B, rank 39), ALTR and TW. This follows the definition, and they have no 2016+ filings to study anyway. The universe therefore under-represents targets of deals pending at year-end 2015.
3. **The VIA (Viacom class A) 2015-12-31 close is an estimate** (VIAB close × the Dec-9 VIA/VIAB price ratio). It does not change any inclusion.
4. **Recomputed shares are the nearest cover-page count,** which can be up to about 7 weeks from 12-31. ILMN's count is rounded (147.0M).
5. **CIK continuity spans successor issuers in at least two cases: CHTR (8-K12B 2016-05-20, New Charter after the TWC merger) and SIRI (2024).** Downstream, filings under one CIK may come from a legal successor.
6. **Ticker labels are 2015 tickers, not lookup keys.** FOXA now maps to Fox Corp in SEC's ticker map, and FB, PCLN, WBA, CELG, ESRX, ALXN, YHOO, ATVI, DISH, EA and CERN are no longer in it. The ingest must key on `cik`.
7. **`ingest_edgar.py` currently accepts only `--tickers` / `--tickers-file`.** The `--universe-csv` option described above in this README does not exist yet. Its default `--start` is 2018-01-01, but the study window starts 2016-01-01.
8. **SIC codes and descriptions are the *current* SEC record,** not 2015. For example, YHOO's is blank because Altaba is now an investment company.
