---
title: Independent read-only audit of the GCS raw layer (verdicts R1-R10, findings F1-F8)
owner: juyuan
agent: claude-code
stage: ingest
status: done
branch: (no repo changes; outputs are in ingest_outputs/audit/, selectively shared by the .gitignore whitelist added 2026-10-03; bulky evidence stays local)
created: 2026-09-29
updated: 2026-10-03
retroactive: true
related: [docs/plans/2026-09-28-juyuan-raw-layer-ingest.md, docs/plans/2026-10-02-juyuan-processed-layer.md]
---

# Independent audit of `gs://claimledger/raw/`

> **Retroactive record.** Written on 2026-10-03 from the owner's local `ingest_outputs/audit/audit_report.md` (it was gitignored when this was written; shared since the 2026-10-03 whitelist, see `2026-10-03-juyuan-share-ingest-outputs.md`). The audit
> itself ran 2026-09-29 to 2026-10-01. The bucket was not re-queried when this was written.

## Goal
Decide whether the raw layer is complete, byte-faithful and usable as the base for `processed/`, without relying on the ingest report. The audit was kept independent: the ingest report was opened only after the checks were done.

## Context read
`src/ingest/README.md`, `data/universe/`, the bucket itself, SEC (EDGAR index pages, `form.gz`, live submissions and companyfacts API). Nothing from `ingest_outputs/ingest_report.md` until reconciliation (the last phase).

## Scope and non-goals
- In: universe, window, scope rule, completeness against SEC, integrity and metadata, self-description, point-in-time correctness of `published_at`, content sanity, XBRL suitability, bucket hygiene.
- Read-only: no upload, delete, move, copy or metadata change; no change to bucket configuration, IAM, `src/` or `data/`; no commit.
- Not in: universe selection (Nasdaq top 50 at 2015-12-31), whether each 8-K is semantically an earnings release, SEC dissemination latency, Cloud Audit Log review.

## Plan
Steps as actually carried out (retroactive):

Phases A (inventory and integrity), B (completeness against SEC), C (sampling, point-in-time referee), D (content and XBRL), E (reconciliation with the ingest report), plus follow-up sweeps for earnings releases filed under other items (finding F2).
All scripts are in `ingest_outputs/audit/scripts/` (about 30 files, shared). Seeds: 20260929 (sample and referee), 20260930 (byte-fidelity sample).
No GCS writes. Cost: 9.17 GB read from GCS, 5,622 SEC requests at no more than 5 per second.

## Verification
Verdicts as reported at the time:

| Req | Verdict | Headline |
|---|---|---|
| R1 Universe | PASS | 50 CIKs in each raw prefix, no missing, extra or duplicate; metadata ticker equals the CSV label on all 4,192 |
| R2 Window | PASS | `filing_date` 2016-01-04 to 2026-09-24 |
| R3 Scope | PASS | 498 10-K + 1,470 10-Q + 2,091 8-K-2.02; no amendments |
| R4 Completeness | PARTIAL | set check against SEC: 4,059 expected = 4,059 stored, 0 missing, 0 extra, 0 field mismatches; but the item-2.02 rule leaves real earnings releases out (F2) |
| R5 Integrity | PASS | metageneration 1 on all objects; SHA-256 and size equal metadata for all 4,192; 43 of 43 sampled objects byte-identical to live SEC |
| R6 Self-description | PASS | no missing or malformed required metadata |
| R7 Point-in-time | **FAIL** | `published_at` is not uniformly UTC (F1) |
| R8 Content sanity | PARTIAL | 27 8-Ks have no EX-99.x; every 10-K/10-Q has an injected script (F7) |
| R9 XBRL suitability | PARTIAL | revenue resolvable for 50 of 50; gross margin not for 16 (F3) |
| R10 Hygiene | PASS | no public access; STANDARD class; soft delete 30 days; versioning off |

## Risks and open questions (the findings, ranked by downstream damage)
- **F1 (critical) t0 leakage.** For ALXN, ATVI, CELG, CERN, DISH, ESRX, FOXA, SIRI, WBA, `published_at` is Eastern wall-clock time labelled `Z` (457 filings: 215 8-K, 181 10-Q, 61 10-K); the other 41 are true UTC; no company is mixed. Stamps are 4 or 5 hours too early. Verified against the EDGAR "Accepted" time for **all 4,059** filings; the live SEC API returns the same strings, so it is source-side. 8-K SGML header `ACCEPTANCE-DATETIME` is Eastern. Fix in `processed/`, never in `raw/`.
- **F2 (high) missing earnings releases.** 7 confirmed earnings releases filed under other item codes are not in `raw/`: SIRI 0000908937-21-000019, -000027, -000033; BIIB 0000875045-19-000038; CMCSA 0001104659-18-047181; ORLY 0000898173-19-000146; AMAT 0000006951-24-000017. A wider sweep of 644 non-2.02 8-Ks found no others; 7 is a lower bound (multi-item 8-Ks were not opened). DISH has effectively no earnings 8-K in ten years. AAL files guidance "Investor Relations Update" 8-Ks under Item 7.01 (18 in the sweep) that are not stored. Fixing needs a re-ingest.
- **F3 (high) gross margin.** Not resolvable from companyfacts for 16 companies: AAL ATVI CHTR CMCSA CME CTSH FISV FOXA INTU PCLN PYPL REGN SBUX SIRI TMUS YHOO. 31 companies switch revenue concepts at the 2018 standard; resolve revenue per accession.
- **F4 (medium) MD&A layout.** Every 10-K/10-Q has MD&A in the primary document, but a naive "Item 7" splitter fails on 97 documents (INTC 35, ILMN 27, TSLA 17, DISH 7 reduced-format, TXN 3, CHTR 3, MNST 2, MSFT 1, MDLZ 1, CMCSA 1). 667 of 1,968 documents are wrapped in an SGML `<DOCUMENT>` shell.
- **F5 (medium) exhibit typing.** 1,919 of 2,091 8-Ks (91.77%) have `EX-99.1`; 145 use other EX-99 variants (`EX-99`, `EX-99.01`, malformed `EX-99.`, `EX-99..1`); 27 have none (3 carry the release as `EX-1`, 24 are body-only).
- **F6 (medium) entity continuity.** YHOO's CIK becomes Altaba (a fund) on 2017-06-15: 6 Yahoo earnings 8-Ks up to 2017-04-18, then 18 fund statements. Use filings up to 2017-04-18 for claims. Tickers in metadata are 2015 labels; key by CIK.
- **F7 (low/medium) injected script.** All 1,968 10-K/10-Q contain a CDN-injected `<script>` before `</body>` with a daily-rotating path, so the same filing's SHA-256 differs by fetch day (172 of 346 pilot/raw pairs differ by 8 bytes). Strip it and hash cleaned text.
- **F8** cadence flags and observations (24 gaps over 130 days between 8-K-2.02, 152 8-Ks within 45 days of another).
- **Reconciliation with the ingest report (21 claims compared):** 16 matched or were extended by the audit; 1 was numerically right but imprecise in wording (of the 27 8-Ks without an `EX-99.x`, 3 carry the release as `EX-1`); 2 were not supported (the DISH mechanism "furnishes under 7.01/8.01", and "only DISH" hides earnings under other items); 1 ("content of 10-K/10-Q not verified") became new findings F4 and F7; 1 (guidance-share statistics) was not tested.

## Progress log
- 2026-09-29  Inventory and integrity checks, index and referee checks, byte-fidelity sample against live SEC, F2 sweep (local file times: inventory 09:22, fidelity 09:46, sweep 11:07). Seed `20260930` is only a seed value, not a date.
- 2026-10-01  Report finalised (00:20 local). Final re-listing (`relist.py`) written but **not run**: the gcloud CLI login had expired and was not worked around.
- 2026-10-03  This retroactive record.

## Outcome
Verdict as reported: `raw/` is byte-faithful and complete for what it was scoped to, and fit to build `processed/` from, provided `processed/` re-derives t0 for the 9 CIKs, strips the injected script, finds MD&A and exhibits without relying on `Item 7` headings or the string `EX-99.1`, and accepts two scope gaps that only a re-ingest can close
(earnings releases under other item codes; gross margin unresolvable for 16 companies).
The findings are in `docs/STATUS.md` (caveats 1-8) and drove the design of `src/process/` (see `2026-10-02-juyuan-processed-layer.md`).

Not verified: bucket state after 2026-09-29 (final re-listing not run); Cloud Audit Logs; companyfacts and submissions content beyond DISH and FISV `acceptanceDateTime`; multi-item 8-Ks in the F2 sweep.

## Handoff
- The audit report, the audit scripts and the six CSVs `src/process` reads (t0 class from F1, 8-K exhibit table, F2 sweep, companyfacts per filing, MD&A outliers) are shared through git by the 2026-10-03 whitelist (`docs/plans/2026-10-03-juyuan-share-ingest-outputs.md`). The other per-filing CSVs, the bucket inventory and the usage log (12 MB) stay local; rerun `scripts/` to regenerate them.
- To close the open audit item: after `gcloud auth login` with the account that owns the bucket, run `ingest_outputs/audit/scripts/relist.py` (read-only, about 16 MB of listings) and compare against `inventory.csv`.
- Decisions this audit leaves to the team: whether to re-ingest to add the 7 earnings releases (and widen the rule), and whether guidance outside earnings releases (AAL updates) is in scope for extraction.
