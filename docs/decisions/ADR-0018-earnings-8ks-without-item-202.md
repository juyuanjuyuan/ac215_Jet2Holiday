# ADR-0018: Store earnings releases and guidance updates filed as 8-Ks without Item 2.02 (D14)

- Status: accepted
- Date: 2026-10-25
- Raised by: juyuan, in the raw audit (`docs/worklog/juyuan/0929.md#independent-audit-of-gsclaimledgerraw`, finding F2); built by
  juyuanjuyuan in `docs/worklog/juyuanjuyuan/1025.md`
- Decided by: the team, 2026-10-25 (backfill, not "document the gap"), relayed by juyuanjuyuan in the agent session; the PR that adds
  this file is the record

## Context

- `raw/` keeps an 8-K only if its index row lists Item 2.02 (`ingest_edgar.py` up to `edgar-v0.3`). Item 2.02 is where SEC rules put
  an earnings release, but some companies file theirs under Items 7.01, 8.01 or 9.01 only. The raw audit (F2) found 7 real earnings
  releases missing this way (SIRI x3, BIIB, CMCSA, ORLY, AMAT) and 18 AAL "Investor Relations Update" 8-Ks (Item 7.01) with guidance
  (`docs/STATUS.md` caveat 2). Its sweep opened 644 of the 4,127 non-2.02 8-Ks of the 50 companies; the rest were never read, so 7 is
  a lower bound.
- The roadmap's D14 default was to document the gap until the first incremental ingest (M5-04.1). Two things make that too weak now:
  companies added under D25 cannot be covered by a hand list from an audit that never saw them, and ADR-0017 wants the pipeline to
  run without a person reading 8-Ks.
- Every missed release is a set of claims (and resolved verdicts) that silently never enter the ledger, concentrated in a few
  companies and quarters (SIRI has no earnings release in raw/ for Q1-Q3 2021).

## Options

1. Document the gap (the D14 default). Rejected by the team on 2026-10-25.
2. Backfill only the accessions the audit listed. Exact for the 50 companies as far as the audit looked, but it says nothing about
   the 3,483 unread non-2.02 8-Ks, new companies or new filings.
3. Store every non-2.02 8-K with an exhibit and let `process` decide. About 3 GB more in `raw/` for the 50 companies, mostly
   officer changes, debt offerings and dividend notices, and the decision still has to be made downstream before extraction spend.
4. Decide at ingest from the filing's own bytes, store only earnings releases and guidance updates, and record every decision.

## Decision

Option 4, from fetcher `edgar-v0.4` on:

- **Candidates:** form `8-K` (not `/A`), filed on or after `--start`, without Item 2.02, with Item 7.01, 8.01 or 9.01.
- **Rule** (`src/ingest/releases.py`, `release-title-v1`): read the title area (first 700 visible characters) of the press-release
  exhibits (EX-99*, then EX-1*; up to three) or else the 8-K body. An earnings release reports results for a period and is not a
  notice of a coming release, a recast of earlier results, or tender-offer / clinical-trial results. A guidance update issues,
  raises, lowers, reaffirms or updates guidance or an outlook, or is an "Investor (Relations) Update".
- **Storage:** same path and create-only rule as Item 2.02 8-Ks (`raw/edgar/{cik10}/{accession}/{accession}.txt`), source type
  `8-K-earnings` or `8-K-guidance`, with `release_rule`, `release_doc` and `release_match` metadata. Item 2.02 selection is
  unchanged; Item 2.02 filings are not content-checked.
- **Record:** the run report lists every candidate read under `release_scan`, kept or not, so the decisions can be re-checked
  from the stored bytes (by a person, or by the audit stage of ADR-0017 D1).
- **Backfill:** one `edgar-v0.4` run over the 50 companies with `--start 2016-01-01`, create-only. Companies added under D25 get
  the same rule in their first run. Done 2026-10-27 01:51 UTC: 3,089 candidates read (one filed after the dry run, not kept), 61
  created (exactly the dry-run list), 0 failures, `runs/run_report_2026-10-27T015125Z_b2e78b.json`; `raw/edgar*` is 4,256 objects,
  digest `3b83dcba...` (`data_versions.yaml`), and the 4,195 earlier objects alone still give `d71655d8...`
  (`docs/evidence/d14/backfill_upload.log`, `docs/worklog/juyuanjuyuan/1026.md`).

Measured before adoption (`tests/ingest/test_releases.py`, `docs/worklog/juyuanjuyuan/1025.md`):

| Check | Result |
|---|---|
| The audit's 644 hand-read non-2.02 8-Ks | 30 flagged: all 7 confirmed releases, all 18 AAL IR updates, 5 other guidance releases (SIRI 2021 guidance, INTC 2016 revenue outlook raise, CTSH and MDLZ reaffirmations, TMUS 2026 multi-year outlook). No release the audit found is missed; no flag is a non-release by its title |
| The 2,091 stored 8-K-2.02 release exhibits (recall proxy) | 1,915 flagged (91.6 %). Misses are mostly not releases (TSLA delivery reports, Altaba statements, REGN conference decks, ILMN transcripts) or titles without a period or result word (NFLX letters, some TMUS releases) |
| SEC-only dry run over all non-2.02 candidates of the 50 companies (2026-10-25) | 3,088 candidates read (2016-01-01 to 2026-10-25), 3,171 SEC requests, 0 errors. 61 kept: 10 `8-K-earnings`, 51 `8-K-guidance` (AAL 23, SIRI 7, MDLZ 5, INTC 3, TMUS 3; CELG, EBAY, ILMN, INTU, AMAT 2 each; PCLN, AAPL, MSFT, CMCSA, KHC, QCOM, BIIB, PYPL, CTSH, ORLY 1 each); every kept title is listed in `docs/evidence/d14/release_scan_dryrun.md`. A first version of the rule kept 83; the 22 dropped were AAL monthly traffic results, notices of a coming release or call, a divestiture's historical results, a merger's accretion estimate and a "Press Release" heading. Labels known to be imperfect, kept: QCOM 2018 (NXP deal, EPS target) and ILMN 2025 (EPS guidance) are guidance-like but labelled earnings; TMUS 2023-01-04 is a preliminary customer-results release |

## Consequences

- `raw/` contract (`src/ingest/README.md`, "8-K source types"): two new `source_type` values. `src/process` accepts them and treats
  them like `8-K-2.02` (same cleaning, `form` = `8-K`); `filings.parquet` keeps the raw `source_type`, so downstream stages that read
  `form` (extract, resolve) need no change.
- No processed run reads the new filings yet. A run that does needs a new run id and audit rows for the new accessions (gate A3
  compares against the audit's t0 classes, `expectations.yaml` has exact counts): the same blocker as the 3 filings added on
  2026-10-10, removed by ADR-0017 build PRs 2 and 3.
- Extraction: the new filings join the next extraction run (about $0.21 per filing at list price, ADR-0017 A3/A4).
- AAL IR updates mostly guide pre-tax margin excluding special items, capacity and unit revenue: non-GAAP or operational, so they
  are logged and not scored (AGENTS.md section 5). They are stored because the rule cannot tell scorable guidance from the title.
- t0 of the new 8-Ks comes from the SGML header like any 8-K; SIRI is one of the nine Eastern-as-`Z` CIKs and is covered by its
  CIK-level override.
- Cost per run: one SEC request per candidate, also in `--dry-run` (about 3,100 for the 50 companies since 2016).
  `--release-scan-since` limits incremental runs (M5-04.2).
- Known limits of a title rule: a release whose title has no period or result word is missed (measured above); an acquisition press
  release that quotes the target's annual revenue in dollars can be kept as `8-K-earnings`. Changing the rule means a new
  `RULE_VERSION`; objects already stored keep the decision they were stored with (raw is write-once), so a later rule only adds.

## Rollback plan

`--no-release-scan` restores the `edgar-v0.3` selection for new runs. Objects already stored stay in `raw/` (deleting is a human's
call); `process` can drop them by `source_type` in a new run id. Cost: the claims from those filings leave the ledger again.
