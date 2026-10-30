# src/audit/: the independent audit of a raw state

Writes, for any raw state and any CIK list, the per-filing tables and the expected counts that `src/process` checks
(ADR-0017 D1, build PR 2). It is the other side of every `process` gate that compares against "the audit": separate code, no
import from `src/process`, its own reading of the raw bytes and of SEC's EDGAR index pages. It replaces the one-off scripts of the
2026-09-29 raw audit (`ingest_outputs/audit/scripts/`), whose rules it ports unchanged (`parse.py` names the script each rule came from).
`run` only reads the bucket. `upload` is its one write: the tables of a run whose gates passed, create-only, to
`gs://claimledger/audit/<run_id>/` (ADR-0019).

```
python -m src.audit.run run --run-id audit_YYYYMMDD_rN (--inventory PATH | --list-bucket) [--ciks all|universe|FILE|CIK,...]
                            [--cache DIR ...] [--download-to DIR] [--offline] [--compare-with DIR] [--workers 8]
python -m src.audit.run upload --run-id audit_YYYYMMDD_rN [--dry-run]       # ADR-0019: tables -> gs://claimledger/audit/<run_id>/
python -m src.audit.run compare DIR_A DIR_B
python -m src.audit.run seed-referee --from <the 2026-09-29 audit's c2_referee_results.csv>    # one-time, done 2026-10-27
```
Run from the repo root with the stage environment: `uv run --project src/audit python -m src.audit.run ...`.
Tests: `uv run --project src/audit pytest tests/audit -q` (offline: synthetic objects, fakes for the bucket and SEC, and the
committed run checked against the committed r2 tables).

## Reads

| Input | Where | Notes |
|---|---|---|
| Raw state | `--inventory`: a saved inventory jsonl (`src/process/fetch_raw.py` writes `ingest_outputs/raw_cache/_inventory_raw.jsonl`), or `--list-bucket`: a metadata listing of `gs://claimledger/raw/edgar/`, `raw/edgar-index/`, `raw/edgar-xbrl/` under the operator's ADC (ADR-0017 B1), saved to `<run>/_work/inventory_raw.jsonl` (local) | identified in the manifest by the digest of `scripts/raw_digest.py` (comparable with `data_versions.yaml`) |
| CIKs | `--ciks`: `all` (default: every CIK under `raw/edgar/`, which is what `process` reads), `universe` (`data/universe/universe.csv` included rows), a file, or a list | |
| Raw bytes | the `--cache` roots in order (same layout as the `process` cache), else a read-only download pinned to the listed generation into `--download-to` | every object's SHA-256 is checked against its metadata; `--offline` stops on anything missing |
| Stored filing-index pages | `raw/edgar-index/filing-index/{cik10}/{accession}-index.htm` (ingest `edgar-v0.5`, ADR-0019), through the same cache or download as the raw bytes | what `process` reads as a 10-K/10-Q's acceptance time; each is compared with this stage's own reading (gate below). Missing pages are listed, not failed: the r2 state has none |
| SEC acceptance times | `ingest_outputs/audit/sec_cache/edgar_index_accepted.csv` (tracked): "Accepted" (US Eastern) and "Filing Date" of each filing's EDGAR index page; filings not in it are read from SEC | 5 requests/s, User-Agent from `$SEC_USER_AGENT` (ADR-0017 B2); seeded with the 4,059 readings of 2026-09-29/30 (`source` = `raw_audit_2026-09-30`), 64 added on 2026-10-27 (`source` = `audit_20261027_r1`) |
| Expectations template | `src/process/config/expectations.yaml` (`--expectations-template`) | only the derived keys are replaced (below) |
| Carried table | `ingest_outputs/audit/f2_sweep_results.csv` (`config/audit.yaml` `carried`) | copied unchanged: the 2026-09-30 SEC sweep of 644 non-2.02 8-Ks of the 50 companies; ingest's release scan now does its job (ADR-0018); `process` reads it only for gate D9 |
| Rules | `config/audit.yaml` | MD&A naive-span threshold (6,000 characters), carried files, derived keys, SEC rate |

## Writes: `ingest_outputs/audit/runs/<run_id>/`, and with `upload` `gs://claimledger/audit/<run_id>/`

Since ADR-0019 git keeps a run's small files: `expectations.yaml`, `manifest.json`, `gates.json`, `comparison.json`,
`audit_report.md` and `upload.json`. The six tables below stay local until `upload` publishes them, with `manifest.json`, under
`gs://claimledger/audit/<run_id>/`. `upload` writes create-only (`if_generation_match=0`; ADR-0017 C1 as extended by ADR-0019).
It refuses a run with a failed gate, or one whose tables no longer hash to its manifest. Each object gets `sha256`, `run_id`,
`audit_code_sha256` and `raw_digest` metadata, and `upload.json` records each object's outcome (`created`, `exists`, `conflict`) and
generation. `audit_20261027_r1`, from before ADR-0019, keeps its tables in git.

The first five files carry the names and columns of `AUDIT_FILES` in `src/process/common.py` (with `audit_report.md`, the sixth), so
a run directory can stand in for `ingest_outputs/audit/`; `expectations.yaml` has every key of `src/process/config/expectations.yaml`.
**`src/process` does not read run directories yet**: it reads the committed r2 tables in `ingest_outputs/audit/` and its own
`config/expectations.yaml`. Since ADR-0019 it will read the run whose raw digest equals its input's; that is part 2 of ADR-0017 build PR 3.

| File | Rows (one per) | Order | Columns `process` uses |
|---|---|---|---|
| `c2_published_at_classification.csv` | filing (10-K, 10-Q, `8-K-2.02`, `8-K-earnings`, `8-K-guidance`) | object name | `accession`, `class` (gate A3) |
| `8k_exhibits.csv` | 8-K of any of the three types | object name | `accession`, `types` (gate D5) |
| `d1_outliers_perdoc.csv` | 10-K/10-Q whose naive MD&A span is < 6,000 characters (audit F4) | ticker, filing date | `name` (gate D4) |
| `companyfacts_per_filing.csv` | 10-K/10-Q, revenue / gross profit / cost concepts tagged with its accession in the latest companyfacts snapshot | ticker, object name | none (must exist) |
| `f2_sweep_results.csv` | carried, see above | as committed | `ticker`, `accession`, `items`, `filing_date`, `opening_text` (gate D9) |
| `t0_acceptance.csv` | filing: `acceptance_et` (SGML header for an 8-K, index page otherwise), `t0_date` (its New York day), `class`, `published_minus_acceptance_hours` | object name | not read yet; under ADR-0019 gate A3 compares every `process` t0 with `t0_date` |
| `expectations.yaml` | the template with `filings_total`, `filings_by_form`, `periodic_total`, `n_companies`, `sgml_shell_docs`, `source_used`, `mdna_regression_total`, `mdna_regression_by_ticker` measured on this state (gates D1, D2, D4, D5); every other key copied | template order | all |
| `audit_report.md` | generated summary: raw state, t0 classes, tables, counts, gates, comparison | | none (must exist) |
| `gates.json`, `manifest.json`, `comparison.json` | the gates below; inputs (raw digest, CIK hash, template and carried hashes), code hash, git commit, output hashes, counts, acquisition (downloads, SEC requests); `--compare-with` result | | |

`class` in `c2_published_at_classification.csv`: `(a) correct UTC` when `published_at` is the true UTC instant of SEC's Eastern
acceptance time, `(b) ET wall-clock labelled Z` when it is that Eastern wall clock with a `Z`, `(c) other` otherwise. The acceptance
time is the 8-K's SGML header (`basis` = `header(ET) vs published_at, all 8-Ks`; the header is checked against the index page) or the
10-K/10-Q's index page (`basis` = `EDGAR index page (referee)`).

Determinism: rerunning a state gives byte-identical tables and `expectations.yaml` (tested); `manifest.json` also records what the run
had to fetch, which differs between a first run and a rerun.

## Gates (`gates.json`; a failure that is not contained makes the run exit 1)

Held companies (ADR-0017 D2, `audit-0.3.0`): every gate below except the evidence rows names the companies its failures belong to
(`held` in `gates.json`: CIK -> accessions or objects). When every failure of a gate belongs to a company, the failure is *contained*:
those companies are held, left out of all six tables and of the measured counts, and listed in the manifest as `held_ciks`
(`{cik: {ticker, gates}}`) and in the report; the run passes for the other companies, and `upload` and `process` accept it
(`gates_failed` lists only failures that are not contained). Gate `held_companies_within_limit` (written only when a company is held)
fails when more than `max_held_share` (10%, `config/audit.yaml`) of the companies with filings are held. `process` leaves the raw objects
of a held company out (rejects.csv, reason `held_by_audit`). Tested in `tests/audit/test_run.py`; on real data, a scratch run with one
AAPL referee date changed held AAPL alone (`docs/worklog/juyuanjuyuan/1029.md`, D2 entry).

| Gate | Fails when |
|---|---|
| `raw_objects_usable` | an object under `raw/edgar/` of an audited CIK has an unsupported source type or lacks `cik`, `accession`, `filing_date`, `published_at` or `sha256` |
| `sha256_matches_metadata` | an object's bytes do not hash to its metadata (filings and companyfacts) |
| `no_sec_error_pages` | a stored object is an SEC error page |
| `8k_sgml_header_parsed` | an 8-K lacks a 14-digit acceptance time, or its header accession / CIK / SGML wrapper differ from the object |
| `referee_present_every_filing`, `referee_filing_date_equals_stored` | a filing has no index-page reading, or SEC's filing date differs from the stored one |
| `8k_header_is_eastern_per_referee` | an 8-K's SGML header time differs from its index page "Accepted" time |
| `stored_filing_index_matches_referee` | a stored filing-index page does not name its accession, does not hash to its metadata, or its "Accepted" or "Filing Date" differs from this stage's reading (ADR-0019) |
| `accession_unique` | two objects share an accession |
| evidence only: `companyfacts_snapshot_per_company`, `ciks_without_filings`, `periodic_ends_with_html`, `periodic_filings_with_stored_filing_index`, `filing_index_pages_without_periodic_filing` | listed, never fail |
| evidence only since ADR-0019: `every_filing_class_a_or_b`, `no_company_with_mixed_classes` | listed, never fail. They guarded `process`'s per-CIK `published_at` rule (`config/t0_overrides.yaml`), which ADR-0019 retires: t0 comes from SEC's acceptance time. They still show what the submissions API served on each fetch (class (c): 4 hours late; mixed: a CIK whose fetches differ) |

## Runs so far (2026-10-27, `docs/worklog/juyuanjuyuan/1027.md`, evidence `docs/evidence/audit/`; 2026-10-29, `docs/worklog/juyuanjuyuan/1029.md`, evidence `docs/evidence/adr0019/`; 2026-10-30, `docs/worklog/juyuanjuyuan/1030.md`, evidence `docs/evidence/d25_run/`)

The first two ran with `audit-0.1.0`, under the gates of that version (the two t0-class gates still failed runs). `audit-0.2.0`
(ADR-0019) adds the filing-index check and `upload`; its first run is `audit_20261029_r1` (last item).

- **r2 state** (the 4,192 objects `proc_20261002_r2` read; local cache, `--offline`, no SEC request): all five tables are
  **byte-identical** to the committed `ingest_outputs/audit/` files and `expectations.yaml` to `src/process/config/expectations.yaml`;
  raw digest `bc87d4c2d6a7` = `raw_edgar_r2`; 13 of 13 gates pass (3 evidence only). Not committed as a run (it equals the committed
  tables). The same run inside the image gives the same files.
- **`audit_20261027_r1`**, the current state (4,256 objects, digest `3b83dcba079e` = `raw_edgar`): the 64 filings with no audit rows
  get rows (`c2` 4,059 -> 4,123, `8k_exhibits` 2,091 -> 2,154, `companyfacts_per_filing` 1,968 -> 1,969; the 97 MD&A outliers
  unchanged), 0 earlier rows changed, earlier rows in the same order. Expected counts: 4,123 filings (10-K 499, 10-Q 1,470, 8-K 2,154),
  periodic 1,969, `source_used` ex99 2,126 / ex1 3 / body_only 25. **Two gates fail** (the stage did its job):
  - `every_filing_class_a_or_b`: the COST 10-K `0000909832-26-000093` and the REGN 8-K `0001104659-26-113895` (both stored 2026-10-10)
    carry a `published_at` 4 hours after the true UTC instant (class (c)). For COST the `process` rule would give t0 2026-10-07; SEC
    accepted it on 2026-10-06 at 21:13 ET.
  - `no_company_with_mixed_classes`: SIRI and CELG (two of the nine override CIKs) have release-scan 8-Ks (stored 2026-10-27) whose
    `published_at` is true UTC, next to their older Eastern-as-`Z` filings; COST and REGN through the (c) filings.
  - Cause, checked against SEC's submissions API on 2026-10-27 (4 requests): it now returns true UTC for every SIRI and CELG filing,
    including the ones stored as Eastern-as-`Z`, and the true value for the COST and REGN filings. SEC has corrected the field since
    2026-09-29; `raw/` keeps the strings as fetched. So `published_at` is reliable per fetch date, not per CIK.
- **`audit_20261029_r1`** (`audit-0.2.0`, commit `47a4861`), the state after the ADR-0019 filing-index backfill (6,236 objects,
  digest `70fd9a284900` = `raw_edgar` `edgar-v0.5`): **all 9 gates pass**. `stored_filing_index_matches_referee` 1969 of 1969;
  evidence `periodic_filings_with_stored_filing_index` 1969 of 1969 and `filing_index_pages_without_periodic_filing` 11 (Q3-2026
  10-Qs filed 2026-10-21..28 whose documents are not stored yet; their pages are not compared until the filings are stored). The
  six tables and `expectations.yaml` are byte-identical to `audit_20261027_r1`'s (only pages were added). 0 SEC requests; 2,044
  objects (54.8 MB) not in the local cache were downloaded read-only by the run, because `fetch_raw` stopped on its read budget
  (STATUS, reproducibility gaps). Uploaded with `upload`: 7 objects `created` under `gs://claimledger/audit/audit_20261029_r1/`;
  git keeps the small files and `upload.json`.
- **`audit_20261030_r1`** (`audit-0.3.0`, commit `9b2ac12`, `docs/worklog/juyuanjuyuan/1030.md`, evidence `docs/evidence/d25_run/`),
  the state after the ingest of the 350 of ADR-0020 (37,883 objects, digest `e4523131c2cd` = `raw_edgar`): **all 16 gates pass**
  (6 evidence only), no company held (`held_ciks` empty). 350 CIKs, 24,964 filings, 11,979 of 11,979 periodic filings with their
  filing-index page. 20,841 SEC requests at 5/s for the acceptance times the tracked cache lacked (the rows added to
  `sec_cache/edgar_index_accepted.csv`), 0 objects downloaded. Against `audit_20261029_r1`: 0 changed rows in `c2`, `8k_exhibits`,
  `t0_acceptance`, `d1_outliers`, `f2_sweep` identical; 6 changed rows in `companyfacts_per_filing` (2026 filings of the 50 tagged in
  their new 2026-10-30 companyfacts snapshot). 5 of them are rows of the committed r2 table: the Q2-2026 10-Qs of BIIB, CTSH, INCY,
  MDLZ and PYPL (filed 2026-07-28/29), which their 2026-09-29 snapshots did not contain yet (STATUS data caveat 14); their empty
  fields are now filled. `test_committed_run_extends_the_r2_tables` allows that in this table only (empty -> filled; a value never changes). Uploaded: 7 objects `created` under `gs://claimledger/audit/audit_20261030_r1/`, read
  back. `proc_20261030_r2` read it.

## Limits

- `f2_sweep_results.csv` is carried, not recomputed, and covers only the 50 companies (see Reads).
- The MD&A outlier set is the naive splitter's measure plus the per-document metrics of `open_rest.py`; the original audit's reading of
  each of the 97 documents by an agent is not repeated for new documents (a new outlier is listed with its metrics, not judged).
- `companyfacts_per_filing.csv` uses the latest companyfacts snapshot in the inventory (2026-09-29 for all 50): a filing accepted later
  (the COST 10-K) has no concepts until ingest stores a newer snapshot.
- The 4,059 r2 index-page readings come from the 2026-09-29/30 audit and are not re-read.

## Docker

`Dockerfile` (build from the repo root): the stage's code, `data/universe/`, and `src/process/config/expectations.yaml` as the default
template; mount `ingest_outputs/` and the raw cache (header of the Dockerfile). Built on 2026-10-27 (`linux/arm64`, owner's Mac, Docker
29.7.2) and run once: the r2 reproduction above, offline, 11 s. Not built for `amd64`; not part of `docker-compose.yml` or `make run`.
`make test` runs `tests/audit`.
