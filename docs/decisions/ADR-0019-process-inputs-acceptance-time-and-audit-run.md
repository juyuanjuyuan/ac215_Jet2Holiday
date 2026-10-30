# ADR-0019: t0 from SEC's acceptance time per filing, gate D9 after ADR-0018, and `process` reads the audit run of its raw state

- Status: accepted (the owner's choices of 2026-10-27 and 2026-10-28; the `audit/` prefix name is confirmed by merging the PR that adds this
  file); part 1 built and run (PRs #72, #73); part 2 built in `process-0.2.0` (PR #79, 2026-10-29), verified locally on
  the raw state of `audit_20261029_r1`, no processed run published yet
- Date: 2026-10-28
- Raised by: juyuanjuyuan, in `docs/worklog/juyuanjuyuan/1027.md` (the audit stage's first run, PR #68) and STATUS open decision 15
- Decided by: juyuanjuyuan, owner of `src/ingest`, `src/process` and `src/audit`, in the agent session: (a) and (b) on 2026-10-27, (c) on
  2026-10-28 ("as recommended"). These are ask-first items under AGENTS.md 6.5 (gate code, a contract another stage reads) that the owner
  decides; the PR that adds this file is the record
- Related: ADR-0017 (build item 3, C1, D1, D2), ADR-0018, STATUS caveat 1

## Context

- `process` takes t0 from `published_at`, the submissions API's `acceptanceDateTime` as ingest stored it. For nine CIKs that string was
  Eastern wall-clock time labelled `Z`. The 2026-09-29 audit found this, and `config/t0_overrides.yaml` reads those CIKs as Eastern. For the
  4,059 filings of `proc_20261002_r2` this gives the right day for every filing.
- The audit stage's first run on the current raw state (`audit_20261027_r1`, PR #68) showed that the per-CIK rule no longer holds:
  - SEC has corrected the field since then. The SIRI and CELG release-scan 8-Ks stored on 2026-10-27 are true UTC, next to these CIKs'
    Eastern-as-`Z` filings, and `process` stops at A3 on them.
  - On 2026-10-10 the API served the COST 10-K and the REGN 8-K 4 hours late. For COST, `process` would give t0 2026-10-07 while SEC accepted
    it on 2026-10-06 at 21:13 ET, and no gate catches it.
  - `published_at` is therefore reliable per fetch, not per CIK.
- Gates `D9.f2_accessions` and `D9.aal_ir_updates` assert that the 7 F2 earnings 8-Ks and the 18 AAL "Investor Relations Update" 8-Ks
  are absent from `raw/`. ADR-0018 stored all 25: the 7 as `8-K-earnings`, the 18 as `8-K-guidance` (checked in `audit_20261027_r1`'s
  classification table). Any run on the current state fails both gates by construction.
- `process` reads the committed r2 audit tables in `ingest_outputs/audit/` and its own `config/expectations.yaml`. Those describe a raw
  state that no longer exists. The audit stage writes a run per raw state, but nothing says which run a `process` run uses. With D25
  (about 300 more companies) the per-filing tables grow about sevenfold per run, and there is one run per raw state.

## Options

- (a) Where t0 comes from:
  1. Keep `published_at` with a per-filing correction list. Rejected: a hand list again, from an audit.
  2. `process` reads the audit stage's `t0_acceptance.csv`. Rejected: the audit would become the source of t0 instead of its check (ADR-0017 D1).
  3. `process` computes it from SEC's own acceptance time in `raw/`: the SGML header for 8-Ks (already stored) and the EDGAR filing-index
     page for 10-K/10-Q, which ingest has to store. The audit checks it with its own SEC readings. **Chosen.**
- (b) D9: assert that the 25 filings are present with the right source type (**chosen**), or drop the two gates.
- (c) Which audit run `process` reads, and where it lives:
  1. All files in git: about 2.4 MB per run for 50 companies, roughly seven times that with D25, one run per raw state.
  2. All files in the bucket: the counts a version PR should show would not be reviewable in the PR.
  3. Small files in git, per-filing tables in the bucket; `process` picks the run by raw digest. **Chosen.**

## Decision

1. **t0 is the New York day of SEC's acceptance time, per filing.**
   - 8-K (all three source types): the date of the SGML header's `<ACCEPTANCE-DATETIME>`, which is Eastern wall-clock time.
   - 10-K / 10-Q: the date of the "Accepted" field (Eastern wall clock) of the filing's EDGAR filing-index page, as stored in `raw/`.
   - `published_at` stays in `raw/` and in `filings.parquet` verbatim, as a diagnostic. It no longer sets t0, and `config/t0_overrides.yaml`
     is retired.
   - A filing whose acceptance time cannot be read gets no t0, and the run stops. Once ADR-0017 D2 is built, it stops for that company only.
   - On the 4,059 r2 filings the rule gives the same day as today's rule for every filing. On the current 4,123 filings it differs for 2,
     the COST 10-K and the CELG 8-K `0001104659-16-088460`, both of which today's rule gets wrong (checked against `audit_20261027_r1`'s
     `t0_acceptance.csv`).
2. **Ingest stores the filing-index page** (`edgar-v0.5`):
   - Path: `raw/edgar-index/filing-index/{cik10}/{accession}-index.htm`, the bytes as fetched from
     `https://www.sec.gov/Archives/edgar/data/{cik}/{accession without dashes}/{accession}-index.htm`.
   - Metadata: source type `filing-index`, `accession`, `form`, `filing_date`.
   - Stored for every selected 10-K/10-Q, create-only, skipped when already stored.
   - `--filing-index-only` stores only these pages, with no snapshot and no other filing, so a backfill leaves everything `process` reads for
     existing filings unchanged.
3. **The audit checks it.** The audit stage keeps reading SEC's index pages itself (its referee cache).
   - New gate: the "Accepted" and "Filing Date" of every stored index page must equal its own reading.
   - `every_filing_class_a_or_b` and `no_company_with_mixed_classes` become evidence. They guarded the per-CIK `published_at` rule, which
     this ADR retires.
   - In `process`, gate A3 then compares every t0 with the audit run's `t0_acceptance.csv`.
4. **D9 asserts presence:** the 7 F2 accessions are in `raw/` as `8-K-earnings`, the 18 AAL updates as `8-K-guidance`. `known_gaps.csv`
   lists them as backfilled (ADR-0018).
5. **`process` reads the audit run of its raw state.**
   - **Which run:** the one whose manifest's raw digest (`inputs.raw`, over `raw/edgar/`, `raw/edgar-index/` and `raw/edgar-xbrl/`, the
     formula of `scripts/raw_digest.py`) equals the same digest of `process`'s own inventory. `--audit-run` may name a run, but it must still
     match. If no run matches, `process` stops.
   - **In git**, `ingest_outputs/audit/runs/<run_id>/`: `expectations.yaml`, `manifest.json`, `gates.json`, `comparison.json`,
     `audit_report.md`, and `upload.json` (each uploaded object's outcome and generation).
   - **In the bucket**, `gs://claimledger/audit/<run_id>/`: the per-filing tables (`c2_published_at_classification.csv`,
     `8k_exhibits.csv`, `d1_outliers_perdoc.csv`, `f2_sweep_results.csv`, `companyfacts_per_filing.csv`, `t0_acceptance.csv`) and a
     copy of `manifest.json`. They are uploaded create-only by `src/audit` (`upload`), after the run's gates pass. `process` checks each table's SHA-256 against the run's
     manifest.
   - **Expectations:** `process` takes its expected counts from the run's `expectations.yaml`. Every key the audit does not measure must equal
     `src/process/config/expectations.yaml`, which stays the template.
   - **ADR-0017 C1** gains `audit/`: create-only writes there by the pipeline are approved in advance, like `raw/`, `processed/`,
     `extractions/`, `labels/` and `runs/`.
   - The committed r2 tables in `ingest_outputs/audit/` and `audit_20261027_r1` stay in git as they are (history).

## Consequences

- **Two build PRs.** Part 1 (ingest, audit, this ADR) lets the owner backfill the index pages, run the audit on the new raw state and upload its
  tables. Part 2 changes `process`:
  - t0 and gates A3 and D9;
  - reading the audit run;
  - retiring `t0_overrides.yaml` and the reads of `ingest_outputs/audit/*.csv`;
  - a new processed run id.
- **Backfill cost:** one SEC request per stored 10-K/10-Q (1,969 today), plus each company's submissions pages, at 5 requests/second.
  The new objects change the raw/edgar* digest, so there is a new raw state, a new audit run and then a new processed run.
- **Backfill done** 2026-10-29 00:54 UTC (`edgar-v0.5 --filing-index-only`, create-only): 2,063 SEC requests, 1,980 pages created, 0
  failures, `runs/run_report_2026-10-29T005423Z_0abf0d.json`. 1,969 are the stored 10-K/10-Q; 11 are Q3-2026 10-Qs filed 2026-10-21
  to 2026-10-28 whose documents are not in `raw/` yet. A rerun skips all 1,980. `raw/edgar*` is 6,236 objects, digest `70fd9a28...`
  (`data_versions.yaml` `edgar-v0.5`), and the 4,256 earlier objects alone still give `3b83dcba...`. Audit run `audit_20261029_r1`:
  every gate passes, `stored_filing_index_matches_referee` 1969 of 1969, 0 SEC requests, tables identical to `audit_20261027_r1`;
  its tables are in `gs://claimledger/audit/audit_20261029_r1/` (7 objects created) (`docs/evidence/adr0019/`,
  `docs/worklog/juyuanjuyuan/1029.md`).
- **Contracts:**
  - New `raw/` object type (`src/ingest/README.md`).
  - A new GCS prefix (`docs/architecture.md`).
  - `process` reads audit runs instead of fixed files (`src/audit/README.md`, `src/process/README.md`, part 2).
  - All three stages have one owner. No other stage reads these files.
- **Easier:** t0 needs no per-company knowledge, which D25's new companies require. `process` can run on any raw state the audit has seen.
  **Harder:** a `process` run needs bucket read access to `audit/` as well as `raw/`, and an audit run must be uploaded before `process`
  can use it.

## Rollback plan

Stop at part 1: the index pages stay in `raw/` (write-once) and are harmless, and `process` keeps its current inputs. After part 2, return
`process` to `t0_overrides.yaml` and the committed tables in a reviewed PR under a new run id, and mark this ADR `superseded`.
