# src/ingest/

Raw-layer ingest for Claim Ledger: pulls SEC filings into GCS as the immutable base for
everything downstream (claim extraction, XBRL-based resolution, training data).

Code only. The company list it reads lives in `data/universe/`.

## Scope

**Claim filing source:** SEC EDGAR — 10-K, 10-Q, and 8-K filings with Item 2.02 (earnings
results), plus (since `edgar-v0.4`, D14, ADR-0018) 8-Ks without Item 2.02 whose press release is an
earnings release or a guidance update. Forward-looking guidance is extracted from the 8-K press release (Exhibit 99.1) and
from MD&A sections in the 10-K/10-Q. Fulfillment is later judged against actual reported
numbers from the XBRL `companyfacts` API. Earnings calls and podcasts are out of scope for now —
mainly licensing risk, and free transcript sources don't allow scraping/redistribution.

Additional approved raw sources are described in the market/industry and macro sections below.

**Companies:** the 50 largest Nasdaq-listed US companies by market cap as of 2015-12-31, plus 300 companies drawn by the D25
rule since 2026-10-29 (ADR-0020). Pass `--universe-csv data/universe/universe_ingest_all.csv` (all 350; `universe_ingest.csv` is the 50
only); method and provenance in `data/universe/README.md` and `data/universe/d25/README.md`.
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
raw/edgar-index/filing-index/{cik10}/{accession}-index.htm     # EDGAR filing-index page of a 10-K / 10-Q (edgar-v0.5, ADR-0019)
raw/edgar-xbrl/companyfacts/{cik10}/{YYYY-MM-DD}.json          # XBRL companyfacts snapshot (live view, so dated)
raw/edgar/{cik10}/{accession}/{primaryDocument}                # 10-K / 10-Q primary doc (contains MD&A)
raw/edgar/{cik10}/{accession}/{accession}.txt                  # 8-K full submission (contains EX-99.1 guidance); see 8-K source types
raw/universe/...                                                # sources used to build the company list
raw/kenfrench/{dataset}/{YYYY-MM-DD}/{file}.zip                 # Ken French Data Library file (ingest_market.py, ADR-0003)
raw/crsp/{cik10}/{YYYY-MM-DD}/{daily,secinfo,delist}.csv       # CRSP rows for the CIK's PERMNOs (ingest_market.py; licensed, see below)
raw/crsp/_links/{YYYY-MM-DD}/crsp_links.csv                     # the reviewed CIK -> PERMNO table a CRSP fetch used
```

Every object carries metadata: `source_type`, `source_url`, `cik`, `ticker`, `accession`,
`published_at` (SEC acceptance timestamp — this is $t_0$ for claims, not the filing date),
`sha256`, `retrieved_at`, `fetcher` (script version), `license`. The bucket is self-describing:
`rebuild_manifest.py` reconstructs a full manifest from object metadata alone, no external
record needed.

### 8-K source types (contract read by `src/process`)

| `source_type` | Selected by | Extra metadata |
|---|---|---|
| `8-K-2.02` | the submissions index: form `8-K` with Item 2.02 (all fetchers) | none |
| `8-K-earnings` | `edgar-v0.4` release scan: no Item 2.02, Item 7.01, 8.01 or 9.01, and the title of the first press-release exhibit (EX-99*, then EX-1*, else the 8-K body) reports results for a period | `release_rule` (`release-title-v1`), `release_doc` (the document type read), `release_match` (the title words that matched) |
| `8-K-guidance` | the same scan: the title issues, raises, lowers, reaffirms or updates guidance or an outlook, or is an "Investor (Relations) Update" (AAL) | as above |

The classifier is `releases.py`; its measured behaviour on the audit's hand-read data is in its docstring and in
`tests/ingest/test_releases.py`. Every candidate the scan read is listed in the run report under `release_scan` (accession, items,
kept source type or `not_a_release`, outcome), so a reviewer or the audit stage can check the decisions from the stored bytes.
A stored object keeps the decision and rule it was stored with; a later rule version only adds objects.

### Filing-index pages (contract read by `src/process` and `src/audit`, ADR-0019)

`published_at` is the submissions API's `acceptanceDateTime` as fetched. It was Eastern wall-clock time labelled `Z` for nine companies
until SEC corrected the field (STATUS caveat 1), so it is no longer the t0 source. SEC's acceptance time is:
- 8-Ks: the `<ACCEPTANCE-DATETIME>` of the stored full submission's SGML header;
- 10-K / 10-Q: the "Accepted" field of the filing's EDGAR filing-index page, which `edgar-v0.5` stores for every selected 10-K / 10-Q.

| Field | Value |
|---|---|
| path | `raw/edgar-index/filing-index/{cik10}/{accession}-index.htm`, the bytes of `https://www.sec.gov/Archives/edgar/data/{cik}/{accession without dashes}/{accession}-index.htm` |
| `source_type` | `filing-index` |
| other metadata | `accession`, `form` (`10-K` / `10-Q`), `filing_date`, plus the common fields (no `published_at`) |
| stored when | the 10-K / 10-Q is selected, whether or not its document is already stored; skipped when the page is stored |
| checked before storing | the page names the accession and has an "Accepted" time `YYYY-MM-DD HH:MM:SS` (US Eastern); anything else is a `filing_index_unreadable` failure in the run report, not an object |

## Scripts

- `ingest_edgar.py` — the fetcher. Takes a company list (`--tickers`, `--tickers-file`, or
  `--universe-csv` for CIK-based input, needed for delisted companies not in SEC's current
  ticker map), pulls submissions + companyfacts + filings, writes to `raw/` under
  create-only semantics. Idempotent — rerunning skips anything already stored, so an
  interrupted run just needs to be restarted. Respects SEC fair-access limits (default 5
  req/s). `--dry-run` plans without writing (it still reads the release-scan candidates from SEC).
  The SEC contact comes from `--user-agent` or `$SEC_USER_AGENT` (ADR-0017 B2); since 2026-11-23 the run report records it as
  `<not recorded>`. The release scan reads every candidate on
  every run (about 3,100 SEC requests for the 50 companies since 2016); `--release-scan-since YYYY-MM-DD` limits it for
  incremental runs, `--no-release-scan` gives the `edgar-v0.3` selection, and `--release-scan-only` runs the scan alone
  (no snapshots, no other filings; the D14 backfill, so what `process` reads for existing filings does not change).
  `edgar-v0.5` also stores the filing-index page of every selected 10-K / 10-Q (one SEC request per page not yet stored), and
  `--filing-index-only` stores only these pages (no snapshots, no filings, no release scan: the ADR-0019 backfill).
- `ingest_market.py` — market and industry data (ADR-0003); see "Market and industry data" below.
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
- 50-company universe list built and reviewed: `data/universe/`.
- Next: run the full ingest into `raw/` for 2016-01-01–present. (Done 2026-09-29; see `docs/STATUS.md`.)
- 2026-10-09: `ingest_market.py` added (ADR-0003). Ken French files are in `raw/kenfrench/`; the CRSP commands are written and unit-tested
  (`tests/ingest/`, fake WRDS and GCS). 2026-10-14: first WRDS run (probe, link, fetch) by longtimenos; see `docs/worklog/longtimenos/1014.md`.
- 2026-10-29 UTC: `edgar-v0.5 --filing-index-only` backfill (ADR-0019): 1,980 filing-index pages stored, 0 failures, 2,063 SEC
  requests; a rerun skips all of them. `raw/edgar*` is 6,236 objects (`data_versions.yaml`); see `docs/worklog/juyuanjuyuan/1029.md`.
- 2026-10-30: CRSP for the 300 companies of ADR-0020 in `raw/crsp/` (901 objects, 0 failures); `raw/crsp/` is 1,052 objects. See `docs/worklog/longtimenos/1030.md`.
- 2026-10-30 UTC: EDGAR ingest of the 350 companies of ADR-0020 (`--universe-csv data/universe/universe_ingest_all.csv --start 2016-01-01`,
  release scan on, 8 requests/s): 31,647 objects added, 0 failures; `raw/edgar*` is 37,883 objects for 350 CIKs (`data_versions.yaml`).
  HTZ and ASH are listed under their 2016 successor CIK (`docs/STATUS.md` data caveat 12). See `docs/worklog/juyuanjuyuan/1030.md`.

## Market and industry data (ADR-0003)

`ingest_market.py` adds data that is not from SEC. Sources, license and why the free price sources fail are in
`docs/decisions/ADR-0003-market-and-industry-data-sources.md`; table names and URLs are in `config/market.yaml`.
Run every command from the repository root. Each one writes a `run_report_market_*.json` locally and, unless it is a dry run, to `runs/`.

| Command | Reads | Writes | State (2026-10-09) |
|---|---|---|---|
| `kenfrench --bucket claimledger [--dry-run]` | `mba.tuck.dartmouth.edu/.../ftp/{file}` | `raw/kenfrench/siccodes/` (Siccodes12/48/49) and `raw/kenfrench/factors-daily/` (FF3, FF5 2x3, momentum, daily) | **run 2026-10-09**: 6 objects, 433,764 bytes; factors end 2026-08-31 (CRSP 202608 vintage) |
| `crsp-probe [--wrds-user U] [--out f.json]` | WRDS `information_schema`, the CRSP daily table | nothing (read-only) | **run 2026-10-14** (user brianfan_fbl): all five tables and configured columns readable; daily ends 2025-12-31 in `crsp`, 2026-06-30 in `crsp_q_stock`, `crsp_m_stock` not subscribed. **Run 2026-11-18:** `crsp_q_stock` ends 2026-09-30; `crsp_m_stock` still not subscribed |
| `crsp-link [--wrds-user U]` | `comp.company` (CIK) + `crsp.ccmxpf_lnkhist` (gvkey -> PERMNO, `LU`/`LC` links) + CRSP security-info history | `src/ingest/config/crsp_links.csv` (in git; identifiers only, no prices) | **run 2026-10-14**: 55 rows, 50 companies; reviewed 53 yes, 2 no (YHOO Altaba, CMCSK) |
| `crsp-fetch --bucket claimledger [--wrds-user U] [--dry-run]` | the reviewed links, CRSP CIZ daily / security-info / delisting tables | `raw/crsp/{cik10}/{date}/*.csv`, `raw/crsp/_links/{date}/crsp_links.csv` | **run 2026-10-14**: 151 objects created, 0 failures, daily to 2026-06-30 (`crsp_q_stock`). **Run 2026-11-18** (the 50, then the 300): 83 + 354 created, 68 + 547 unchanged, 0 failures, daily to 2026-09-30 |

Run `uv run --project src/ingest python src/ingest/ingest_market.py <command> ...`. Tests (offline: fake GCS, fake WRDS, no network): `uv run --project src/ingest pytest tests/ingest -q`.

**Rules specific to these objects**
- Dated snapshots. The date is the UTC retrieval day. A file whose sha256 equals the newest earlier snapshot is not stored again (`unchanged`). The same day reruns as `exists`.
  Ken French revises its files in place when CRSP updates; use a snapshot by date, never "whatever is latest".
- Metadata on every object: `source_type` (`kenfrench-siccodes`, `kenfrench-factors-daily`, `crsp-daily`, `crsp-secinfo`, `crsp-delist`, `crsp-links`),
  `source_url`, `license`, `sha256`, `retrieved_at`, `fetcher` (`market-v0.1`). Ken French objects add `http_last_modified` and `zip_members`.
  CRSP objects add `cik`, `ticker` (2015 label), `permnos`, `rows`, `date_min`/`date_max`, `crsp_daily_max_date` and `query_sha256`.
  The interval-gap fix uses fetcher `market-v0.2`; the 6 Ken French objects already stored on 2026-10-09 remain labelled `market-v0.1`.
  `rebuild_manifest.py` requires `cik` on everything except `kenfrench-*` and `crsp-links`.
- **CRSP is licensed** (Harvard's WRDS subscription): never copy CRSP rows into git, a Docker image, a public artifact, HuggingFace or the app. Publish derived statistics only.
- WRDS login: username from `--wrds-user` or `$WRDS_USERNAME`; password from `~/.pgpass`, which libpq reads. Create it once with
  `uv run --with wrds python -c "import wrds; db = wrds.Connection(wrds_username='ID'); db.create_pgpass_file(); db.close()"` in your own terminal (Duo push).
- `src/process` is unaffected: it builds tasks only from `raw/edgar/`. The raw inventory digest in the next processed manifest will include these objects.

**CRSP procedure (first time)**
1. `crsp-probe --out probe.json`. Check that `crsp.dsf_v2`, `crsp.stksecurityinfohist`, `crsp.stkdelists`, `crsp.ccmxpf_lnkhist` and `comp.company` are readable,
   and how far `daily_date_range` reaches. An annual-only subscription has the tables under `crsp_a_stock`, ending at the last year end.
   Fix `config/market.yaml` if names differ, and record the probe in your work log.
2. `crsp-link`. Every company gets one row per connected validity interval of each linked PERMNO, with a status:
   - `ok`: the CRSP ticker at 2015-12-31 is a 2015 ticker of the company;
   - `ticker_mismatch`, `no_secinfo_at_asof` or `no_link`: needs a look.

   Set `reviewed=yes|no` on every row and write a `review_note` for any non-`ok` row you accept. Expected special cases:
   - share classes: GOOG/GOOGL, CMCSA/CMCSK, FOXA/FOX;
   - YHOO -> Altaba (the CIK continues; its stock after 2017-06 is a fund);
   - FISV -> FI (moved exchange in 2023);
   - DISH merged into EchoStar (2023-12-31).

   Link dates are inclusive. Overlapping or immediately adjacent segments merge; gaps stay separate, even if the PERMNO is the same.
   For example, 2004-08-19–2016-12-31 and 2020-01-01–present produce two rows, with no valid link for 2017–2019.
   A blank start is unbounded in the past; a blank end is still open. All historical segments of a PERMNO selected into the claim window are retained.

   Rerunning `crsp-link` keeps reviews only for unchanged rows keyed by `(cik10, permno, link_start, link_end)`.
   Each interval has its own review. Regenerate a table produced by `market-v0.1` before fetching; an old approval of a collapsed interval is not
   transferred to newly split intervals. CSV columns and object paths are unchanged.
3. `crsp-fetch --dry-run`, then `crsp-fetch`. It refuses to run unless every company has at least one `reviewed=yes` row.
   Record the per-company row counts, date ranges and `crsp_daily_max_date` from the report.
   Repeated PERMNOs are fetched only once per company, while the reviewed intervals remain separate in `crsp_links.csv`.
   The raw stock files contain the full downloaded history; downstream joins must use the accepted link intervals to filter by date.

**D25 companies (ADR-0020, uploaded 2026-10-30).**
- **Input:** `--universe data/universe/d25/added.csv --links src/ingest/config/crsp_links_d25.csv`. `load_universe` reads the D25 list, where every row is included.
- **Links snapshot:** stored under the links file's name (`raw/crsp/_links/2026-10-30/crsp_links_d25.csv`), so it never shadows the 50's `crsp_links.csv`.
- **Review rules** (`docs/worklog/longtimenos/1029.md`): the drawn PERMNO of `added.csv` is always `yes`. If the CIK -> gvkey route misses it
  (DCOM) or reaches another company (TCB -> Chemical Financial after the CIK correction of the ADR-0020 amendment), that row is `no` and the drawn
  PERMNO is added by hand. Other share classes of the same permco are `yes` (MKC).
- **HTZ** (CIK 0001657853, the new Hertz Global of the 2016-07-01 spin-off): PERMNO 91575 to 2016-06-30 (it then became Herc Holdings) and
  16086 from 2016-07-01. Both files hold full histories, so join by the link dates.
- **Refresh 2026-11-18:** both sets fetched again from the 2026-09-30 vintage; only changed files are stored (`{cik10}/2026-11-18/`). Returns, prices and
  dates to 2026-06-30 equal the earlier snapshots (311 market-cap values revised), so the price features of earlier snapshots do not change.
- **Result:** 300 companies, 901 objects created (300 x daily/secinfo/delist + the links file), 0 failures, 689,776 daily rows to 2026-06-30;
  123 of the 300 have a delisting record (kept).

**Industry.** The SEC SIC code is in `raw/edgar-index/submissions/` and in `data/universe/universe.csv` (current SIC; YHOO's CIK, now Altaba, has none).
Mapped with `Siccodes12`/`Siccodes49` on 2026-10-09, it gives 49 of 50 companies an FF industry: FF12 BusEq 17, Shops 7, Hlth 7, Other 7, Telcm 6, NoDur 3, Durbl 1, Money 1.
CRSP's security-info history adds a point-in-time SIC per security once fetched.

## Macro snapshots (ADR-0009)

`ingest_macro.py` collects the owner-selected **22 first-tier indicators** from BEA, BLS, Census, Federal Reserve Board, Treasury and DOL. Configuration/mappings/native units are in `config/macro.yaml`; no FRED/ALFRED calls or new API keys. The other 5 first-tier series remain deferred. The code was committed at `ad1dfd3` before publication. No dependency was added.

Run from the repository root (local execution; this macro path has **not been built/run in Docker**):

```sh
uv run --project src/ingest python src/ingest/ingest_macro.py fetch --out ingest_outputs/macro_runs/macro_20261015_r1 --snapshot macro_20261015_r1
uv run --project src/ingest python src/ingest/ingest_macro.py check --out ingest_outputs/macro_runs/macro_20261015_r1 --snapshot macro_20261015_r1
uv run --project src/ingest python src/ingest/ingest_macro.py upload --out ingest_outputs/macro_runs/macro_20261015_r1 --dry-run
uv run --project src/ingest python src/ingest/ingest_macro.py upload --out ingest_outputs/macro_runs/macro_20261015_r1
uv run --project src/ingest python src/ingest/ingest_macro.py verify --out ingest_outputs/macro_runs/macro_20261015_r1
```

`fetch` downloads only and caches exact original bytes; `check` replays cached inputs offline and compares the manifest byte-for-byte. `upload` separately verifies required inputs/hashes and writes create-only (`if_generation_match=0`); changed existing content fails without overwrite. Every upload attempt adds a unique create-only run report. A published snapshot is frozen: a code/config/source change needs a new snapshot id; do not reuse this run id for future live refreshes.

| Artifact | Path / fields |
|---|---|
| Original responses | `raw/macro/<provider>/<dataset>/<snapshot>/<file>`; entire original packages retained, incidental series are not selected model inputs |
| Snapshot manifest | `raw/macro/_manifests/<snapshot>/manifest.json`: exact requests/HTTP retrieval metadata, artifact paths/size/SHA-256, collector/config SHA-256, 22 native-unit indicator mappings, counts/ranges, missing monthly periods, gates, failures and gaps |
| Derived 5Y breakeven | `processed/<snapshot>/macro/t5yie.csv`: `observation_date,nominal_5y,real_5y,breakeven_pp,source_snapshot`; exact decimal BC_5YEAR − TC_5YEAR on matching dates only; no imputation. Raw Treasury curves retained |
| Run reports | `runs/macro_<snapshot>_<unique>.json`; no credentials in requests, URLs or metadata |

Gates: all 22 indicators have numeric observations; zero required-source failures; every series starts in 2011 and reaches 2026; unique observation periods; cached and uploaded bytes match SHA-256. Invalid source responses, missing BLS series, wrong Treasury years or conflicting stored objects stop publication. Optional release-index fetch failures remain explicit `gaps`; they do not imply the numerical history failed. `rebuild_manifest.py` recognizes `macro-*` as non-company sources.

2026-10-15: `macro_20261015_r1` published **52 raw objects, 30,323,837 bytes**, plus **1 derived CSV, 175,448 bytes / 3,947 rows**. **53/53 content hashes verified**; rerun reported `exists: 53`, raw digest/generations unchanged. Tests: **51 passed, 0 skipped**. Full [coverage and gaps](../../docs/macro-data.md), [evidence](../../docs/evidence/macro/macro_20261015_r1.json), versions in `data_versions.yaml` (`raw_macro`, `macro_derived`).

**Align by release date, not by the month the data describe.** March CPI is released in mid-April and can become a feature only after its release. Observation periods, source releases/revisions and retrieval times are distinct; H.10 daily FX observations are released weekly. **D23 remains TBD** for revised values as model columns. These snapshots are latest revised histories plus limited GDP growth-vintage evidence, **not a complete historical PIT feature table**. CPI/core CPI/UNRATE lack 2025-10 in source responses; ICSA portal ends 2026-09-19; retail monthly history ends 2026-08; 3 BLS archive indexes returned 403. No feature joins/training/held-out access.

## Constraints to keep in mind


- SEC fair access: max 10 req/s (we default to 5), always send a real contact User-Agent.
- Never hand-edit anything under `processed/`; never overwrite or delete anything under `raw/`
  or `annotations/`.
- Universe selection must stay ex-ante (as of 2015-12-31) — don't swap in a current-day list for
  convenience later.

## Docker (M2-01)

`src/ingest/Dockerfile` (build from the repo root) serves both scripts from one image; `docker-compose.yml` runs them only with `--dry-run` (`make run-full`), so a container never writes to the bucket.
Run them as scripts (`python src/ingest/ingest_edgar.py ...`, `python src/ingest/ingest_market.py kenfrench ...`): `ingest_market.py` imports its sibling `ingest_edgar`, so `python -m src.ingest.ingest_market` fails.
The SEC contact comes from `SEC_USER_AGENT`; credentials are mounted at run time, never baked into the image. Build state: `docs/pipeline.md`.
Built on 2026-10-10 (`linux/arm64`, and once for `linux/amd64`); rebuilt with `--no-cache` on 2026-10-18 (arm64, not run). Ran in `make run-full` on 2026-10-10 with `--dry-run` only (`ingest_edgar.py`: 50 companies, 0 failures, `would_create` 130, nothing written: 127 of the 130 are the daily `companyfacts`/`submissions` snapshots, 3 are filings accepted after the raw run (COST, REGN, TSLA); the same dry run with `--start 2016-01-01` reported `would_create` 136 and `skipped_existing` 4059, and the 3 filings were then added to `raw/` (create-only, filings only, `docs/evidence/ms2/add_missing_filings.py`); see `docs/evidence/ms2/run_full_check.md`; `ingest_market.py kenfrench`: 6 files unchanged). Compose passes `--start 2016-01-01` (the raw layer's window; the script's default is 2018-01-01). `ingest_edgar.py` calls `storage.Client()` without a project, so compose sets `GOOGLE_CLOUD_PROJECT` (the image has no gcloud to infer it). **No real (non-dry) ingest has run in the container.** Log: `docs/evidence/ms2/run_full.log`.
