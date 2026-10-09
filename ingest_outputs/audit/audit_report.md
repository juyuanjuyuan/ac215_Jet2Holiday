# Claim Ledger — independent audit of `gs://claimledger` raw layer

Audit date 2026-09-29 (data snapshots dated 2026-09-29 UTC). Project `ac215-508218`, account `juyuanhuang@g.harvard.edu` (checked before every script that touched GCS). **Read-only**: no upload/delete/move/copy/metadata change; no change to bucket config, IAM, `src/`, `data/`, no commit. All outputs are in `ingest_outputs/audit/` (git-ignored via root `.gitignore` line 6 `ingest_outputs/`). Independence rule respected: `ingest_outputs/ingest_report.md` was opened only after Phases A–D were complete (I listed the names in the top of `ingest_outputs/` once, no contents, when checking `.gitignore`).

## 1. Verdict

**`raw/` is byte-faithful and complete for what it was scoped to (4,192 objects, all SHA-256-verified, 0 missing / 0 extra filings vs SEC, 43/43 spot-checks identical to live SEC bytes), so it is fit to build `processed/` from — but only if `processed/` (1) re-derives `published_at`/t0 for 9 CIKs (457 filings) as US-Eastern wall-clock, (2) strips the CDN-injected `<script>` from all 1,968 10-K/10-Q documents and parses MD&A/exhibits without relying on `Item 7` headings or `EX-99.1` strings, and (3) accepts two scope gaps that only a re-ingest can close: earnings releases filed under Item codes other than 2.02 (7 confirmed, DISH entirely) and gross margin that companyfacts cannot resolve for 16 of 50 companies.**

## 2. Requirement table

| Req | Verdict | Evidence (all reproduced by me; file links are in `ingest_outputs/audit/`) |
|---|---|---|
| **R1 Universe** | **PASS** | 50 CIKs under each of `raw/edgar`, `raw/edgar-index`, `raw/edgar-xbrl`; 0 missing, 0 extra, 0 duplicate rows in `universe_ingest.csv`; metadata `ticker` = CSV label on 4,192/4,192 raw objects; metadata `cik` = path CIK on all. Pilot-only CIK 1045810 (NVDA) is not in `raw/`; pilot labels `META`/`GOOGL` never appear in `raw/` (raw uses the CSV labels `FB`/`GOOG` for the same CIKs). [phaseA_summary.json](phaseA_summary.json) |
| **R2 Window** | **PASS** | `filing_date` min 2016-01-04, max 2026-09-24 (run date 2026-09-29); 0 before 2016-01-01, 0 after the run date. |
| **R3 Scope** | **PASS** | `raw/edgar/` = 498 10-K + 1,470 10-Q + 2,091 8-K (`8-K-2.02`) = 4,059; every 8-K has `2.02` in `items` (0 exceptions); 0 forms ending `/A`; exactly 1 companyfacts per CIK (all dated 2026-09-29); submissions: 1 snapshot date per CIK (2026-09-29), 83 files (19 CIKs 1 file, 29 CIKs 2, 2 CIKs 3); 1 object per accession folder. |
| **R4 Completeness** | **PARTIAL** | *PASS on the two set clauses:* from the stored submissions snapshots I built the expected set (10-K, 10-Q, 8-K with `2.02`, filed ≥ 2016-01-01, primary doc present) = 4,059; stored = 4,059; **0 missing, 0 extra**, 0 field mismatches (form, filing/report date, items, primary-doc filename, `published_at` = `acceptanceDateTime`) [b1_missing_extra.csv](b1_missing_extra.csv). Independent SEC check (`form.gz`, 8 quarters 2016Q1…2026Q2): 10-K/10-Q counts equal for every CIK in every quarter (97 10-K + 275 10-Q), all 395 stored 8-Ks appear as 8-K rows, and the submissions API and `form.gz` agree exactly on 8-K/10-K/10-Q accession sets [b3_sec_quarterly.csv](b3_sec_quarterly.csv). The 37 unstored submissions pages hold only pre-2016 history (0 pages reach 2016; no holes). Every company has a filing in Jan–Apr 2016; first/last stored 10-K/10-Q dates equal `universe.csv` for 50/50; 0 periodic gaps > 130 d, 0 fiscal years without exactly one 10-K, 0 intervals between 10-Ks with ≠ 3 10-Qs. *Fails the "no unexplained gaps" clause in substance:* the `2.02` rule leaves quarters with no earnings 8-K; 7 real earnings releases confirmed against SEC (F2), DISH has none. [b2_cadence_flags.csv](b2_cadence_flags.csv), [b2b_periodic_without_202.csv](b2b_periodic_without_202.csv) |
| **R5 Integrity** | **PASS** | Metadata level: `metageneration` = 1 and `updated` = `time_created` for all 4,645 objects; 0 noncurrent generations, 0 soft-deleted objects; every `raw/` object created 2026-09-29T00:01:41.7Z–00:48:01.6Z, i.e. inside the full run and before its report (00:48:01.7Z); no `raw/` object created in the pilot windows or after run 4. Content level: **SHA-256 and size equal metadata for all 4,192 raw objects** (4,109 streamed + 83 submissions; the seeded 300-object C1 sample is a strict subset: 0 mismatches). Fidelity to source: 43/43 raw objects byte-identical to live SEC bytes (3 hand-picked AAPL 10-K/10-Q + 40 seeded). Limit: no Cloud Audit Log review (see §6). |
| **R6 Self-description** | **PASS** (note) | 0 objects missing any required key; 0 malformed values (cik 10 digits, accession `##########-YY-######`, ISO dates, `license`, 64-hex sha); `accession`/`cik` match the path and `source_url` contains the same accession and unpadded CIK for 4,059/4,059 filings; `fetcher` = `edgar-v0.3` on 4,641; for all 2,091 8-Ks `filing_date` = header `FILED AS OF DATE` and `report_date` = header `CONFORMED PERIOD OF REPORT`. Notes: `items` is empty on all 1,968 10-K/10-Q (SEC's index gives none for periodic reports); the 4 `runs/` objects carry no custom metadata. |
| **R7 Point-in-time** | **FAIL** | `published_at` is not uniformly a UTC instant. Referee = EDGAR filing-index page "Accepted" (US Eastern), fetched for **all 4,059** stored filings (0 errors, no sampling, no inference): index Filing Date = stored `filing_date` 4,059/4,059; header `ACCEPTANCE-DATETIME` = Eastern on 2,091/2,091 8-Ks. Classes over the whole population: **(a) correct UTC 3,602, (b) Eastern wall-clock labelled `Z` 457 (215 8-K + 181 10-Q + 61 10-K), (c) other 0**. Every (b) belongs to 9 companies (ALXN, ATVI, CELG, CERN, DISH, ESRX, FOXA, SIRI, WBA); all 41 others are entirely (a); no company is mixed. (b) stamps are **4 h (EDT) / 5 h (EST) earlier** than the true instant = look-ahead. Source is SEC-side: the live SEC API returns identical strings (0 differences on 2,005 overlapping rows for DISH and FISV). C3: 0 filings with `published_at` date > 4 days from `filing_date` (max 4). [c2_published_at_classification.csv](c2_published_at_classification.csv), [c2_referee_classified.csv](c2_referee_classified.csv) |
| **R8 Content sanity** | **PARTIAL** | 10-K/10-Q (1,968, full stream): size 598,633 B min / 2.28 MB median / 11.9 MB max (all > 50 KB); 0 SEC error strings; all close with `</html>`; cover marker (`FORM 10-K/Q`) or `ix:` tags on 1,967/1,968 (1 regex miss: INCY 2016-02-12 prints "FORM 10‑K" with a non-breaking hyphen; it is a genuine 10-K); MD&A present in all 1,968 (1,871 by heading; the 97 heuristic-flagged non-standard layouts each checked individually — 0 lacking MD&A); **0 with MD&A incorporated from an outside exhibit**. 8-K (2,091, full stream): all start `<SEC-DOCUMENT>`, end `</SEC-DOCUMENT>`, header type 8-K, header accession/CIK = path; 0 error strings; **2,064 (98.7%) carry an `EX-99.x`** (1,919 `EX-99.1`, 145 other variants); **27 carry none** (3 typed `EX-1`, 24 body-only) → partial vs the stated rule. Caveat: every 10-K/10-Q contains an injected CDN `<script>` (F7). [8k_exhibits.csv](8k_exhibits.csv), [d1_periodic_docs.csv](d1_periodic_docs.csv) |
| **R9 XBRL suitability** | **PARTIAL** | All 50 companyfacts: `filed` and `accn` on 100.000% of facts (min over companies 1.0); revenue growth as originally reported (revenue facts tagged with each stored filing's accession for the current **and** prior-year period) resolvable for **50/50** (lowest 97.7% of filings; `filed` = stored `filing_date` in 100%); gross margin resolvable for **34/50** (17 via `GrossProfit`, 17 via revenue − cost of revenue), **not** for 16 (F3); 31 companies have no single revenue concept across the 2018 standard change (stitching needed). [companyfacts_coverage.csv](companyfacts_coverage.csv), [companyfacts_per_filing.csv](companyfacts_per_filing.csv) |
| **R10 Hygiene** | **PASS** | Prefixes only `raw/` `pilot/` `runs/`; 0 zero-byte and 0 trailing-slash objects; STANDARD on 4,645/4,645, bucket default STANDARD, region US-CENTRAL1; public access prevention `enforced`, UBLA on; soft delete 2,592,000 s (30 d); versioning off (field absent; 0 noncurrent versions); no retention policy, holds, lifecycle or labels; IAM = only `projectOwner/Editor/Viewer` legacy bindings, **no** `allUsers`/`allAuthenticatedUsers`; `license` = `sec_public` on 4,641/4,641 raw+pilot; `source_url` hosts `www.sec.gov` 4,059 + `data.sec.gov` 133 (raw), 434 + 15 (pilot). [bucket_api.json](bucket_api.json), [bucket_iam.json](bucket_iam.json) |

Inventory (A.3): [inventory.csv](inventory.csv) — 4,645 objects.

| prefix | source_type | objects | bytes |
|---|---|---:|---:|
| raw/ | 10-K | 498 | 1,784,906,480 |
| raw/ | 10-Q | 1,470 | 3,207,372,319 |
| raw/ | 8-K-2.02 | 2,091 | 2,614,013,511 |
| raw/ | companyfacts | 50 | 182,793,539 |
| raw/ | submissions | 83 | 17,199,855 |
| **raw/ total** | | **4,192** | **7,806,285,704** |
| pilot/ | 10-K | 54 | 181,034,647 |
| pilot/ | 10-Q | 161 | 368,457,940 |
| pilot/ | 8-K-2.02 | 219 | 140,964,180 |
| pilot/ | companyfacts | 5 | 18,674,458 |
| pilot/ | submissions | 10 | 2,131,791 |
| **pilot/ total** | | **449** | **711,263,016** |
| runs/ | (no metadata) | 4 | 10,577 |

## 3. Findings, ranked by downstream damage

### F1 — t0 leakage: 457 filings in 9 companies carry Eastern wall-clock time labelled `Z` (R7) — **critical**

- **What:** `published_at` = SEC `acceptanceDateTime` copied verbatim (0 differences vs the SEC index in B1; live API identical). For **ALXN 0000899866, ATVI 0000718877, CELG 0000816284, CERN 0000804753, DISH 0001001082, ESRX 0001532063, FOXA 0001308161, SIRI 0000908937, WBA 0001618921** the SEC value is the Eastern clock time with a `Z`; for the other 41 it is true UTC. Example (DISH 10-Q 0001558370-24-012076, filed 2024-08-13): stored `17:13:57Z`, EDGAR "Accepted 17:13:57" (ET) → true instant `21:13:57Z`; DISH 10-K 0001558370-18-000826 (2018-02-21): stored `06:24:28Z`, Accepted 06:24:28 ET → true `11:24:28Z`.
- **Damage:** these stamps are **4 h (EDT) or 5 h (EST) too early**, so a claim from e.g. a 16:05 ET release appears public at 12:05 ET (before the close): future information inside the t0 window for any intraday/pre-close cutoff. At calendar-date resolution the date is unchanged for acceptances before 20:00 ET.
- **Affected objects:** 215 8-K (SIRI 46, WBA 40, ATVI 31, ALXN 26, CERN 26, CELG 20, FOXA 13, ESRX 12, DISH 1) + 242 10-K/10-Q (181 10-Q + 61 10-K); per-filing class in [c2_published_at_classification.csv](c2_published_at_classification.csv); per-company 8-K table [c2_8k_by_company.csv](c2_8k_by_company.csv); referee rows [c2_referee_classified.csv](c2_referee_classified.csv).
- **Timezone finding (Phase C2):** the 8-K SGML header `<ACCEPTANCE-DATETIME>` is **US Eastern wall-clock** (equal to the index-page "Accepted" on 2,091/2,091 8-Ks, all 50 companies, both DST seasons, every year). `published_at − header` is exactly +4 h on 1,285 8-Ks, +5 h on 591, **0 h on 215** (the 9 companies).
- **Suggested rule for `processed/` (do not repair raw):** `t0_utc = to_utc(America/New_York, published_at.rstrip('Z'))` if `cik` ∈ the 9 CIKs above, else `published_at` as UTC. For every 8-K additionally re-derive from the header (`ACCEPTANCE-DATETIME`, ET → UTC) and assert equality with the rule (holds for 2,091/2,091). The rule was checked against EDGAR for all 4,059 filings (0 exceptions). Keep the original `published_at` plus columns `t0_rule` and `t0_basis` ∈ {header, edgar_index}.
- **Assumptions / remaining uncertainty:** (i) the rule is empirical: it matches EDGAR on every stored filing today, but SEC could correct the API or change behaviour, so a future re-fetch may return different values — keep the header assertion (8-Ks) and re-run the EDGAR-index check on new filings instead of hard-coding the 9 CIKs forever; (ii) acceptance time ≈ public availability: under the rule every one of the 4,059 filings was accepted 06:00–22:00 ET on a weekday (0 outside), and 0 nine-company stamps fall in a DST-ambiguous hour, but dissemination latency itself was not measured; (iii) the SEC-side cause is unknown (the previous report's Form-15/successor hypothesis does not explain EA and YHOO, which are both UTC, and I have no better one).

### F2 — Earnings releases missing from `raw/` because the scope rule is item-based (R4/R3) — **high**

- 48 of 1,968 10-K/10-Q have no stored 8-K-2.02 within [filing −60 d, +2 d] ([b2b_periodic_without_202.csv](b2b_periodic_without_202.csv)): DISH 39, SIRI 3, AMAT, EA, ADBE, BIIB, ORLY, CMCSA 1 each. I fetched the candidates from SEC: **7 are real earnings releases (EX-99.1 "…Reports … Results") filed under other Item codes and therefore not stored** ([b2c_non202_earnings_check.csv](b2c_non202_earnings_check.csv)):

| Company | accession | filed | index `items` |
|---|---|---|---|
| SIRI Q1'21 | 0000908937-21-000019 | 2021-04-28 | 9.01 |
| SIRI Q2'21 | 0000908937-21-000027 | 2021-07-27 | 9.01 |
| SIRI Q3'21 | 0000908937-21-000033 | 2021-10-28 | 9.01 |
| BIIB Q3'19 | 0000875045-19-000038 | 2019-10-22 | 9.01 |
| CMCSA Q2'18 | 0001104659-18-047181 | 2018-07-26 | 9.01 |
| ORLY Q3'19 | 0000898173-19-000146 | 2019-10-23 | 8.01,9.01 |
| AMAT Q2'24 | 0000006951-24-000017 | 2024-05-16 | 2.01,9.01 |

- **DISH:** 98 8-Ks in the index, exactly 1 with Item 2.02 (2023-01-17); for 29 of its 40 10-K/10-Q there is no 8-K of any kind within ±3 days, and the 7.01 8-Ks I opened (2016-06-08, 2020-12-15) are debt/convertible-note offerings; the sweep also covered its 2022-11-02 and 2025-05-13 windows (not earnings-like) — DISH has effectively **no earnings 8-K in ten years**. EA's 2026-Q2 quarter (10-Q 2026-08-03) has no 2.02 8-K; its 2026-07-30 `8.01` 8-K was in the sweep (not earnings-like); the 2026-08-04 multi-item 8-K was not opened. ADBE's gap is the pre-window Dec-2015 release.
- **Wider sweep (follow-up, [f2_sweep_results.csv](f2_sweep_results.csv), [f2_recheck.json](f2_recheck.json)):** all 644 non-2.02 8-Ks whose items ⊆ {7.01, 8.01, 9.01, 2.01} and that were filed within [filing −45 d, +3 d] of a stored 10-K/10-Q (of the 4,127 non-2.02 8-K rows in the index) were fetched from SEC (index page + first `EX-99.x`, or the 8-K body). A regex flagged 70 as earnings-like; I read all 70 plus 71 more that a looser keyword test surfaced, and re-fetched 100 whose first fetch was unusable: **exactly the same 7 full earnings releases, no others** (the rest are earnings-call date notices — ORLY ×31, dividend/debt-exchange/clinical-trial "results", non-GAAP reconciliations, segment recasts, AAL traffic/investor updates). Limits: only that item/date space was tested; the multi-item 8-Ks (e.g. EA 2026-08-04, DISH 2019-07-26, 2023-08-08, 2024-11-14) fall outside the item filter and were not opened; classification is by opening text. So **7 is a lower bound for the whole index, but no further case exists in the tested space.**
- **Forward-looking but not earnings (also absent from `raw/`, informational):** AAL files a quarterly "Investor Relations Update" with pre-tax-margin/capacity guidance under Item 7.01 (18 in the sweep, 2016-01-12 … 2023-04-12; AAL has 51 stored 8-K-2.02); SIRI 2021-01-07 "Beats 2020 Subscriber Guidance and Issues 2021 Guidance" (`9.01` only); the TMUS 2019-01-09, INTC 2016-09-16 and CTSH 2016-01-12 openings also mention guidance. Relevant if guidance outside earnings releases is in scope for claim extraction.
- **Fix (re-ingest of raw, not processed):** add the 7 accessions now; extend the rule to "8-K with an `EX-99.x`/`EX-1` press release whose exhibit text is an earnings release, or any 8-K filed ±3 d of a 10-Q/10-K carrying `EX-99.x`"; treat DISH/EA quarters as no-8-K in `processed/`.

### F3 — Companies whose gross margin cannot be resolved from companyfacts (R9) — **high**

- Revenue: resolvable for all 50. **Gross margin not resolvable for 16:** AAL, ATVI, CHTR, CMCSA, CME, CTSH, FISV, FOXA, INTU, PCLN, PYPL, REGN, SBUX, SIRI, TMUS, YHOO. Reasons visible in the data: no cost-of-revenue/`GrossProfit` concept at all (AAL, CHTR, CMCSA, CME, FOXA, PYPL), or the standard concept stops mid-window (YHOO 2011, PCLN 2017, TMUS 2018, ATVI/FISV/REGN 2019, INTU/SBUX/SIRI 2020; CTSH's only cost concept excludes D&A and covers 28/43 filings) — later years presumably use company-extension elements, which companyfacts does not contain (inference).
- **2018 break:** 31 companies (AAL AAPL ALXN AMAT AMZN ATVI CELG CSCO CTSH DISH EA EBAY FB GILD ILMN INTC INTU KHC MNST MSFT ORLY PCLN PYPL REGN ROST SBUX SIRI TMUS TXN VRTX WBA) use different revenue concepts for filings before 2018 and after 2019 (`SalesRevenueNet`/`Revenues` → `RevenueFromContractWithCustomer…`) — resolve per filing by accession, priority list, not by one concept name ([companyfacts_per_filing.csv](companyfacts_per_filing.csv)).
- **Fix (processed):** resolve revenue per filing via the accession-matched concept list; for the 16 gross-margin-N companies mark `gm_resolvable=false` or read the filing's own XBRL (`Financial_Report`/R-files, inside 8-K `.txt` for 8-Ks; not in the 10-K/10-Q primary doc) — a re-ingest of filing XBRL would be needed for full coverage.

### F4 — MD&A location is heterogeneous (R8) — **medium (parsing risk, not a data gap)**

- **0 of 1,968 10-K/10-Q lack MD&A in the primary document and none incorporates it from an outside exhibit** (the 15 docs whose Item 2 text contains an "incorporated by reference" phrase — PCLN 12 10-Qs 2022–25, ESRX 3 10-Qs 2016 — each still has a 35–82 KB MD&A span).
- A naive `Item 7`/`Item 2` heading splitter fails on **97 documents** (heuristic false negatives, resolved document by document: each of the 97 has a body-level MD&A title (at 33–74% of the document; MSFT 2016 at 1–33%) followed by ≥ 15 KB of text and ≥ 13 comparative phrases before the market-risk heading [d1_outliers_perdoc.csv](d1_outliers_perdoc.csv); INCY 2016 was re-streamed as well for its cover marker only): **INTC 35** (2018–2026: topic-organised 10-K with a cross-reference index at the end), **ILMN 27** (2020–2026: same), **TSLA 17** (2016–2020: `I tem 7` drop-cap split), **DISH 7** (2024–25: title is "Management's Narrative Analysis of Results of Operations"; the cover of all 7 carries the reduced-disclosure-format statement, so there is no liquidity/guidance discussion), TXN 3, CHTR 3, MNST 2, MSFT 1, MDLZ 1, CMCSA 1 ([d1_mdna_suspects.csv](d1_mdna_suspects.csv), [d1_recheck.csv](d1_recheck.csv)). By-eye inspection covered 1–3 documents per company; the remaining filings passed the positional/volume measure only.
- **Format split:** 667 of 1,968 primary docs begin with an SGML `<DOCUMENT><TYPE>…<TEXT>` wrapper (by filing year: 2016: 199, 2017: 195, 2018: 189, 2019: 84) and end `…</html>\n</TEXT>\n</DOCUMENT>`; the other 1,301 are bare HTML/iXBRL and end `</html>` ([tail_scan.csv](tail_scan.csv)). Both forms are what SEC served (raw = live SEC bytes).
- **Fix (processed):** strip the SGML wrapper and injected script (F7), then locate MD&A by title/cross-reference index, with a fallback to "Management's Narrative Analysis".

### F5 — 8-K exhibit typing varies; `EX-99.1` matching loses 8.2% of releases (R8) — **medium**

- Of 2,091 8-K-2.02 `.txt` ([8k_exhibits.csv](8k_exhibits.csv)): `EX-99.1` 1,919 (91.77%); other variants **145** — bare `EX-99` 87 (TXN 41, ADP 40, PCLN 2, ORLY/ROST/SIRI/TSLA 1), `EX-99.01` 49 + `EX-99.01`+`EX-99.02` 7 (INTU 52, EBAY, GOOG, PYPL, TSLA), malformed `EX-99.` (TXN 2020-01-22) and `EX-99..1` (BIIB 2017-04-25); **no EX-99 at all: 27**.
- The 27: **3 carry the release as `EX-1`** (ILMN 2016-05-03 and 2016-07-26, KHC 2019-06-07 — the release text is there); **24 are body-only** Item 2.02 disclosures I read: results/guidance/pre-announcement text in the body (AAL 2021-04-13, ALXN 2021-07-20, BIIB ×5, REGN ×7, TXN 2018-07-18, ILMN 2016-07-27 Q&A = 16) plus PYPL ×3 pre-announcements of investment gains/losses and their EPS effect (2019-07-09, 2019-10-08, 2020-01-09) = 19 with results-type content; and other 2.02 content = 5 (GILD 2022-02-01 litigation settlement, KHC 2019-05-06 restatement, PYPL ×3 expense-reclassification/presentation-change notices 2016-04-12, 2019-04-09, 2020-04-09) — all 24 bodies were read. My keyword test (`results|outlook|guidance|expects`) is true for 27/27 but is uninformative because the Item 2.02 heading itself contains "results"; the reading above is the real evidence.
- **Fix (processed):** parse every `<DOCUMENT>`; treat `EX-99*` and `EX-1` as the release and keep body-only 2.02 filings in scope; drop `GRAPHIC/ZIP/XML/EXCEL/JSON/EX-101` payloads (the 8-K `.txt` total 2.6 GB; largest object 38.2 MB, ALXN 0001140361-21-000872 filed 2021-01-12 — [largest_10_objects.csv](largest_10_objects.csv)).

### F6 — Entity continuity (R4 information) — **medium**

- **YHOO (CIK 1011006) → Altaba Inc. (closed-end fund) on 2017-06-15:** before: 2 10-K, 4 10-Q, 6 8-K-2.02 (Yahoo earnings 2016-02-02 … 2017-04-18); after: 0 10-K, 0 10-Q, **18 8-K-2.02** (semi-annual, 2017-11-20 … 2026-05-07; all 18 exhibits opened: every one is an Altaba statement of assets and liabilities, none contains revenue/earnings/guidance wording). The universe's `stopped_sec_reporting` 2017-05-09 covers 10-K/10-Q only. Restrict to filings ≤ 2017-04-18 for claims. It is the only CIK with investment-company forms (N-CSR 10, N-CSRS 9, N-CEN 8, …) ([b4_entity_continuity.csv](b4_entity_continuity.csv)).
- Other `formerNames` inside the window (15 CIKs total): substantive renames without a business change — ADBE (Adobe Systems → Adobe Inc., 2018-10-03), PCLN (Priceline Group → Booking Holdings, 2018-02-16), TSLA (Tesla Motors → Tesla, 2017-01-27), FB (Facebook → Meta, 2021-10-27); 10 cosmetic case/punctuation changes (AAPL, ROST, CERN, CSCO, REGN, GILD, INTU, ALXN, SIRI, ILMN). Stored `ticker` is the 2015 label (FB, PCLN, YHOO, CELG…): key everything on CIK.

### F7 — Every 10-K/10-Q primary document contains a CDN-injected `<script>` (R8/R5 reproducibility) — **low/medium**

- All **1,968** 10-K/10-Q objects contain `\t<script type="text/javascript"  src="/_wPxOk28cEV9nzCHB4rN9sbjkGs/ENfEmwfpt48hfXG5/GzM7GGwHGgM/ES/JHClNELCo"></script>` immediately before `</body>` (133–155 bytes from the end; one identical 70-character path in all; 0 in the tails of the 8-K `.txt`; the JSON objects parse cleanly). It is SEC-edge bot-management markup, not filing content, and it is served to the ingest client: raw bytes = live SEC bytes (43/43), and the stored SHA-256 includes it.
- **Consequence:** the same filing hashes differently on different fetch days. Evidence: 172 of the 346 pilot objects that share a relative path with `raw/` differ from their raw twin by exactly +8 bytes (all 129 10-Q + 43 10-K; the 174 8-Ks are identical); on the one pair I diffed the only difference is that script path (pilot `/KSRe0AD3p8…`, raw `/_wPxOk28c…`). Do not dedupe or compare filings by raw SHA-256; strip the element (`<script[^>]*src="/[A-Za-z0-9_/=-]{30,}"[^>]*></script>`) and hash the cleaned text at `processed/`.

### F8 — Lower-priority observations

- **Cadence flags** ([b2_cadence_flags.csv](b2_cadence_flags.csv)): 24 gaps > 130 d between 8-K-2.02 (YHOO 18 semi-annual Altaba; AMAT 2024-02→08, BIIB 2019-07→2020-01, CMCSA 2018-04→10, ORLY 2019-07→2020-02, SIRI 2021-02→2022-02 = F2; COST 2017-05→10 = 132 d, normal 16-week Q4); DISH head gap 2016→2023 and tail gap. 152 8-K-2.02 filings fall within 45 days after another (27 companies) — listed, not judged: [b2_8k_within45d.csv](b2_8k_within45d.csv).
- `universe.csv` vs data: `stopped_sec_reporting_date` is earlier than the last stored filing only for YHOO (Altaba 8-Ks to 2026-05-07; F6). EA (stopped 2026-08-14) has 10-Qs through 2026-08-03.
- Pilot labels: `META`/`GOOGL` vs raw `FB`/`GOOG` for the same CIKs; NVDA (CIK 1045810) exists only in `pilot/` (§5).

## 4. Phase E — reconciliation with `ingest_outputs/ingest_report.md`

| # | Previous claim | My independent value | Match? |
|---|---|---|---|
| 1 | `raw/` = 4,192 objects: 498 10-K, 1,470 10-Q, 2,091 8-K-2.02, 50 companyfacts, 83 submissions | 4,192: 498 / 1,470 / 2,091 / 50 / 83 | ✅ exact |
| 2 | `raw/` totals 7.81 GB | 7,806,285,704 B = 7.806 GB decimal (7.27 GiB) | ✅ (decimal GB) |
| 3 | `pilot/` has 449 | 449 = 434 filings (54 10-K, 161 10-Q, 219 8-K) + 5 companyfacts + 10 submissions; 711,263,016 B | ✅ |
| 4 | `runs/` has 4 | 4 (2 pilot, 2 raw; 10,577 B) | ✅ |
| 5 | All 50 CIKs present; ticker = CSV label | 50/50, 0 extra/missing; 4,192/4,192 tickers equal the CSV | ✅ |
| 6 | 9 tickers (ALXN ATVI CELG CERN DISH ESRX FOXA SIRI WBA) have `published_at` = ET wall clock labelled `Z`; other 41 true UTC | Same nine, derived from header vs `published_at` (215 8-Ks: SIRI 46, WBA 40, ATVI 31, ALXN 26, CERN 26, CELG 20, FOXA 13, ESRX 12, DISH 1 — identical counts) and confirmed against EDGAR for **all 4,059 filings** incl. 10-K/10-Q of all nine (they checked 7 of the 9 companies' 10-K/10-Q); 0 exceptions among the other 41 | ✅ (extended) |
| 7 | "the raw layer stores what the API returned" | Live SEC API returns identical `acceptanceDateTime` strings (2,005/2,005 overlap rows for DISH, FISV); `published_at` = stored index value on 4,059/4,059 | ✅ |
| 8 | 91.8% of 8-Ks have a standard `EX-99.1` | 1,919/2,091 = 91.77% | ✅ |
| 9 | 27 have no attachment | 27 have no `EX-99.x`; but 3 of them (ILMN ×2, KHC) do have the press release attached as `EX-1`; 24 have no non-XBRL attachment | ⚠️ numerically yes, wording imprecise (their §8.3 has it right) |
| 10 | EX-99 variants: 87 bare `EX-99`, 56 `EX-99.01`-style, 2 malformed | 87 / 56 (49 + 7 with `EX-99.02`) / 2 (`EX-99.`, `EX-99..1`) = 145; +27 = 172 | ✅ |
| 11 | YHOO CIK has 24 8-K-2.02, only 6 are Yahoo earnings | 24 total: 6 (≤ 2017-04-18) Yahoo earnings; 18 (2017-11-20 → 2026-05-07) Altaba fund statements (all 18 exhibits read); 2 10-K + 4 10-Q before the change | ✅ |
| 12 | DISH has a single 8-K-2.02 in ten years | 1 (2023-01-17, items `2.02,7.01,9.01`) of 98 DISH 8-Ks | ✅ count |
| 13 | …because "DISH furnishes earnings under Item 7.01/8.01" | **Not reproduced.** 29/40 DISH 10-K/10-Q have no 8-K of any kind within ±3 d; the two 7.01 8-Ks I opened are debt-offering releases; only 5 windows contain an 8-K with Item 7.01 and/or 8.01 (2019-07-26, 2022-11-02, 2023-08-08, 2024-11-14, 2025-05-13; not opened). Conclusion for the raw layer (no DISH earnings 8-Ks) is the same | ❌ mechanism unsupported |
| 14 | §8.4: "only DISH showed up" as a company whose earnings hide under other Items | **Contradicted:** SIRI (3 quarters), BIIB, CMCSA, ORLY, AMAT have confirmed earnings releases under 9.01 / 8.01,9.01 / 2.01,9.01 (F2) | ❌ finding |
| 15 | 0 sha256 mismatches (all 2,091 8-K `.txt`) | 0 mismatches on all 4,192 raw objects (adds 1,968 10-K/10-Q, 50 companyfacts, 83 submissions) | ✅ (extended) |
| 16 | Run time 46 min; `created` 4,192; failures 0 | raw objects created 00:01:41.7–00:48:01.6Z (46.3 min); 4 run reports all `failures: []`; stats 449 / 10+439 / 4,192 / 83+4,109 | ✅ |
| 17 | Expected = stored in 150/150 (ticker, form) cells | My own expected set from the SEC index (not the run report's) = stored: 4,059 = 4,059, 0 missing / 0 extra | ✅ (independent) |
| 18 | No 10-K/10-Q gap > ~130 d except four explained late-filing cases | 0 gaps > 130 d by `report_date` (late filings stretch filing-date gaps, not period gaps) | ✅ consistent |
| 19 | YHOO: restrict to ≤ 2017-04-18 (6 8-K, 2 10-K, 4 10-Q) | 6 / 2 / 4 before 2017-06-15; last Yahoo 8-K 2017-04-18 | ✅ |
| 20 | "I did not verify content of 10-K/10-Q primary documents" | Verified here (F4, F7) — found the injected script and 97 MD&A-heuristic outliers, none missing MD&A | new finding |
| 21 | Guidance share 74.2% (1,531/2,064), hand-check FP 0 / FN 3, 152 off-cadence 8-Ks | Not tested (labelling task, out of audit scope). Their "152 off-cadence" is the same number as my count of 8-K-2.02 filed within 45 d after another (152); definitions not compared | ➖ NOT RUN (152 coincides) |

## 5. State of `pilot/` and `runs/` (untouched)

**`pilot/`** — 449 objects, 711,263,016 B (0.71 GB): 54 10-K, 161 10-Q, 219 8-K-2.02, 5 companyfacts (dated 2026-09-28), 10 submissions; created 2026-09-28T23:27:05.7Z–23:31:05.3Z; STANDARD; `license` `sec_public`; hosts `www.sec.gov` 434 / `data.sec.gov` 15. Five CIKs: AAPL, MSFT, NVDA (CIK 1045810 — **not** in the universe), META (= raw `FB`), GOOGL (= raw `GOOG`).
- 346 pilot objects share a relative path with `raw/`; 174 (all 8-Ks) are byte-identical, 172 (10-K/10-Q) differ by +8 bytes because of the injected script path (F7); 103 pilot-only paths = 91 NVDA objects (88 filings + companyfacts + 2 submissions) + 12 snapshot files dated 2026-09-28 for the other four companies.
- **Nothing under `pilot/` is referenced by `raw/`:** 0 `raw/` metadata values contain `pilot` or `gs://`; `raw/` objects were created by a different run (`args.prefix` = `raw/`, created after the pilot window) with no dependency on pilot paths; 0 raw objects created inside a pilot window.

**`runs/`** — 4 objects, 10,577 B, no custom metadata; `run_at` equals the report object's creation time to the second (i.e. report-write = run end):

| report | scope (`args.prefix`) | run_at (UTC) | stats | SEC requests | failures |
|---|---|---|---|---:|---|
| `run_report_2026-09-28T233105Z_86f4eb.json` | **pilot/** (5 tickers) | 2026-09-28 23:31:05 | created 449 | 451 | [] |
| `run_report_2026-09-28T233401Z_8ed375.json` | **pilot/** rerun | 2026-09-28 23:34:01 | exists 10, skipped 439 | 11 | [] |
| `run_report_2026-09-29T004801Z_21902d.json` | **raw/** (50, `universe_ingest.csv`) | 2026-09-29 00:48:01 | created 4,192 | 4,193 | [] |
| `run_report_2026-09-29T005712Z_aead9a.json` | **raw/** rerun | 2026-09-29 00:57:12 | exists 83, skipped 4,109 | 83 | [] |

The reports' `expected` blocks are the run's own claims and were **not** used as evidence; only their timestamps/prefix (R5, §5).

## 6. Commands, seeds, resources, checks not run

**Totals:** GCS bytes read **9.171 GB** (9.155 GB object content, 16.1 MB listings, ~1 KB metadata) in 21,191 GET requests (below the 10 GB stop threshold but close to it; the main pass streamed each object once — SHA, D1, D2, D3 folded together: 4,109 objects = 7.789 GB, of which the seeded C1 sample is a subset — the rest is re-reads of the 97 MD&A outliers, the 50 companyfacts (three times) and small range reads; no further large reads were made). **SEC requests: 5,622** (≤ 5 req/s via `SecClient`, User-Agent `ClaimLedger AC215 juyuanhuang@g.harvard.edu`; incl. retries: 4,060 EDGAR index pages for the full R7 referee, 1,488 for the F2 sweep and recheck, 8 `form.gz`, 18 for the first non-2.02 check, 43 for byte fidelity, 5 misc). Meter log: [usage_log.jsonl](usage_log.jsonl). Objects were never written to disk; only aggregates/CSVs under `ingest_outputs/audit/`.

**Seeds:** C1 sample and the initial referee sample `20260929` (the referee was later extended to all 4,059 filings, so no sampling remains in R7) ([c1_sample.csv](c1_sample.csv): 113 8-K, 81 10-Q, 31 10-K, 50 companyfacts, 25 submissions = 300 — minimums 100/100/50/25 then 25 topped up uniformly from the rest of `raw/`); byte-fidelity sample `20260930` ([raw_vs_sec_byte_fidelity.csv](raw_vs_sec_byte_fidelity.csv), 20 10-K/10-Q + 20 8-K); referee also adds each company's earliest/latest filing (deterministic). Smoke-test seed 7 and a spot-check seed 1 were used only for debugging, not for any reported number.

**Commands** (scripts in [scripts/](scripts/), run as `uv run --project src/ingest python <file>` from `ingest_outputs/audit/scripts`): `gcloud auth list`, `gcloud storage buckets describe gs://claimledger --format=json`, `gcloud storage buckets get-iam-policy gs://claimledger --format=json`; `a_inventory.py` (bucket API + full listing + `versions=true` + `softDeleted=true`), `a_runs.py`, `a_analyze.py` (A.3–A.7), `b1_b4_index.py`, `b2_cadence.py`, `b3_quarterly.py`, `b2c_verify.py`, `c1_sample.py`, `cd_fullpass.py` (SHA + D1 + D2 + D3 first pass), `cd_analyze.py`, `d1_recheck.py`, `d1_spot.py`, `d2_inspect.py`, `d3_facts.py` (accession-matched coverage), `c2_referee.py`, `c2_population.py`, `misc_checks.py` (live API, DST, pilot/raw, hosts), `raw_vs_sec.py`, `raw_vs_sec_sample.py`, `pilot_diff.py`, `tail_scan.py`, `yhoo_check.py`, `final_numbers.py`, `c2_referee_full.py`, `f2_sweep.py`, `f2_recheck.py`, `open_rest.py`, `seven.py`, `relist.py` (written, not run — login expired), `make_report.py` (this report).

**Checks not run / limits:**
- **Final re-listing not run:** on 2026-10-01 the Harvard gcloud login had expired ("Reauthentication failed"); per the rules I did not work around it. The inventory is therefore a 2026-09-29 snapshot and I did not re-verify that no object changed since. `scripts/relist.py` (read-only: lists the bucket and compares generation/metageneration/updated/size/sha256 with `inventory.csv`) is ready to run after a re-login (~16 MB of listings).
- No Cloud Audit Log or IAM-policy history review (not requested/possible read-only through the given tools): "unmodified since creation" rests on metageneration/generation/`updated`/no noncurrent+soft-deleted objects/SHA.
- Byte fidelity vs live SEC on 43 objects (+ all 4,192 against their own metadata SHA); companyfacts/submissions not re-compared beyond DISH/FISV `acceptanceDateTime`.
- MD&A: by-eye inspection for 1–3 documents per outlier company; every one of the 97 passed a positional/volume measure individually.
- F2 sweep limits: item-filtered (⊆ {7.01, 8.01, 9.01, 2.01}) and date-windowed (644 of 4,127 non-2.02 8-Ks); multi-item 8-Ks (EA 2026-08-04, DISH 2019-07-26 / 2023-08-08 / 2024-11-14) not opened; earnings-like judged from opening text.
- Previous report's guidance-share statistics, `runs/` create-only claim, 503-retry claims: NOT RUN (no evidence available read-only).
- `pilot/` content was read for exactly one object pair (to diff the +8 bytes); everything else about `pilot/` is metadata.
- Universe selection (Nasdaq top-50 at 2015-12-31), the semantic content of every 8-K as an earnings release, and SEC dissemination latency were out of scope / not measured.

## Appendix A — per-company summary

`t0` = class of stored `published_at` (a = UTC correct, b = ET labelled `Z`); 8-K columns are exact (header-based, all 2,091); 10-K/10-Q shows referee-verified n/total. Rev/GM = R9 verdict; GM route in parentheses. `Flags` lists non-standard findings.

| Ticker | CIK | 10-K | 10-Q | 8-K-2.02 | 8-K t0 a/b | 10-K/Q t0 verified | Rev | GM | Flags |
|---|---|---:|---:|---:|---|---|---|---|---|
| AAL | 0000006201 | 11 | 32 | 51 | 51/0 | 43/43 a | Y | N | no-EX-99 ×1; 2018 concept switch |
| AAPL | 0000320193 | 10 | 33 | 44 | 44/0 | 43/43 a | Y | Y (GrossProfit) | 2018 concept switch |
| ADBE | 0000796343 | 11 | 33 | 43 | 43/0 | 44/44 a | Y | Y (GrossProfit) |  |
| ADP | 0000008670 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (Revenue-Cost) | EX-99 variant ×40 |
| ALXN | 0000899866 | 6 | 16 | 26 | 0/26 | 22/22 b | Y | Y (Revenue-Cost) | t0 (b); no-EX-99 ×1; 2018 concept switch |
| AMAT | 0000006951 | 10 | 33 | 42 | 42/0 | 43/43 a | Y | Y (GrossProfit) | earnings 8-K not in 2.02 scope; 2018 concept switch |
| AMGN | 0000318154 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (Revenue-Cost) |  |
| AMZN | 0001018724 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (Revenue-Cost) | 2018 concept switch |
| ATVI | 0000718877 | 8 | 23 | 31 | 0/31 | 31/31 b | Y | N | t0 (b); 2018 concept switch |
| BIIB | 0000875045 | 11 | 32 | 47 | 47/0 | 43/43 a | Y | Y (Revenue-Cost) | no-EX-99 ×5; EX-99 variant ×1; earnings 8-K not in 2.02 scope |
| CELG | 0000816284 | 4 | 12 | 20 | 0/20 | 16/16 b | Y | Y (Revenue-Cost) | t0 (b); 2018 concept switch |
| CERN | 0000804753 | 7 | 19 | 26 | 0/26 | 26/26 b | Y | Y (Revenue-Cost) | t0 (b) |
| CHTR | 0001091667 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | N | MD&A layout ×3 |
| CMCSA | 0001166691 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | N | MD&A layout ×1; earnings 8-K not in 2.02 scope |
| CME | 0001156375 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | N |  |
| COST | 0000909832 | 10 | 32 | 43 | 43/0 | 42/42 a | Y | Y (Revenue-Cost) |  |
| CSCO | 0000858877 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (GrossProfit) | 2018 concept switch |
| CTSH | 0001058290 | 11 | 32 | 45 | 45/0 | 43/43 a | Y | N | 2018 concept switch |
| DISH | 0001001082 | 10 | 30 | 1 | 0/1 | 40/40 b | Y | Y (Revenue-Cost) | t0 (b); MD&A layout ×7; no earnings 8-Ks; 2018 concept switch |
| EA | 0000712515 | 11 | 32 | 44 | 44/0 | 43/43 a | Y | Y (GrossProfit) | 2026Q2 no earnings 8-K; 2018 concept switch |
| EBAY | 0001065088 | 11 | 32 | 44 | 44/0 | 43/43 a | Y | Y (GrossProfit) | EX-99 variant ×1; 2018 concept switch |
| ESRX | 0001532063 | 3 | 9 | 12 | 0/12 | 12/12 b | Y | Y (GrossProfit) | t0 (b) |
| FB | 0001326801 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (Revenue-Cost) | 2018 concept switch |
| FISV | 0000798354 | 11 | 32 | 48 | 48/0 | 43/43 a | Y | N |  |
| FOXA | 0001308161 | 3 | 10 | 13 | 0/13 | 13/13 b | Y | N | t0 (b) |
| GILD | 0000882095 | 11 | 32 | 45 | 45/0 | 43/43 a | Y | Y (Revenue-Cost) | no-EX-99 ×1; 2018 concept switch |
| GOOG | 0001652044 | 11 | 32 | 44 | 44/0 | 43/43 a | Y | Y (Revenue-Cost) | EX-99 variant ×1 |
| ILMN | 0001110803 | 11 | 32 | 60 | 60/0 | 43/43 a | Y | Y (GrossProfit) | MD&A layout ×27; no-EX-99 ×3; 2018 concept switch |
| INCY | 0000879169 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (Revenue-Cost) |  |
| INTC | 0000050863 | 11 | 32 | 44 | 44/0 | 43/43 a | Y | Y (GrossProfit) | MD&A layout ×35; 2018 concept switch |
| INTU | 0000896878 | 11 | 32 | 52 | 52/0 | 43/43 a | Y | N | EX-99 variant ×52; 2018 concept switch |
| KHC | 0001637459 | 11 | 32 | 46 | 46/0 | 43/43 a | Y | Y (GrossProfit) | no-EX-99 ×2; 2018 concept switch |
| MDLZ | 0001103982 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (GrossProfit) | MD&A layout ×1 |
| MNST | 0000865752 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (GrossProfit) | MD&A layout ×2; 2018 concept switch |
| MSFT | 0000789019 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (GrossProfit) | MD&A layout ×1; 2018 concept switch |
| NFLX | 0001065280 | 11 | 32 | 45 | 45/0 | 43/43 a | Y | Y (Revenue-Cost) |  |
| ORLY | 0000898173 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (GrossProfit) | EX-99 variant ×1; earnings 8-K not in 2.02 scope; 2018 concept switch |
| PCLN | 0001075531 | 11 | 32 | 44 | 44/0 | 43/43 a | Y | N | EX-99 variant ×2; 2018 concept switch |
| PYPL | 0001633917 | 11 | 32 | 49 | 49/0 | 43/43 a | Y | N | no-EX-99 ×6; EX-99 variant ×1; 2018 concept switch |
| QCOM | 0000804328 | 10 | 33 | 43 | 43/0 | 43/43 a | Y | Y (Revenue-Cost) |  |
| REGN | 0000872589 | 11 | 32 | 61 | 61/0 | 43/43 a | Y | N | no-EX-99 ×7; 2018 concept switch |
| ROST | 0000745732 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | Y (Revenue-Cost) | EX-99 variant ×1; 2018 concept switch |
| SBUX | 0000829224 | 10 | 33 | 45 | 45/0 | 43/43 a | Y | N | 2018 concept switch |
| SIRI | 0000908937 | 11 | 32 | 46 | 0/46 | 43/43 b | Y | N | t0 (b); EX-99 variant ×1; earnings 8-K not in 2.02 scope; 2018 concept switch |
| TMUS | 0001283699 | 11 | 32 | 43 | 43/0 | 43/43 a | Y | N | 2018 concept switch |
| TSLA | 0001318605 | 11 | 32 | 89 | 89/0 | 43/43 a | Y | Y (GrossProfit) | MD&A layout ×17; EX-99 variant ×2 |
| TXN | 0000097476 | 11 | 32 | 44 | 44/0 | 43/43 a | Y | Y (GrossProfit) | MD&A layout ×3; no-EX-99 ×1; EX-99 variant ×42; 2018 concept switch |
| VRTX | 0000875320 | 11 | 32 | 45 | 45/0 | 43/43 a | Y | Y (Revenue-Cost) | 2018 concept switch |
| WBA | 0001618921 | 9 | 30 | 40 | 0/40 | 39/39 b | Y | Y (GrossProfit) | t0 (b); 2018 concept switch |
| YHOO | 0001011006 | 2 | 4 | 24 | 24/0 | 6/6 a | Y | N | Altaba after 2017-06-15 |

## Appendix B — supporting files (all in `ingest_outputs/audit/`)

`inventory.csv` (A.2), `inventory_raw.jsonl.gz`, `phaseA_summary.json`, `phaseA_anomalies.csv` (empty = 0 anomalies), `runs_reports.json`, `bucket_api.json`, `bucket_describe.json`, `bucket_iam.json`; B: `b1_missing_extra.csv`, `b1_field_mismatches.csv`, `b1_index_coverage.csv`, `b1_index_pages.csv`, `b1_index_rows_8k_10x.csv`, `b2_cadence_flags.csv`, `b2_cadence_by_company.csv`, `b2_8k_within45d.csv`, `b2b_periodic_without_202.csv`, `b2c_non202_earnings_check.csv`, `b3_sec_quarterly.csv`, `b4_entity_continuity.csv`, `b4_submissions_entities.json`; C: `c1_sample.csv`, `fullpass_results.jsonl` (per-object SHA/size/markers), `c2_referee_results.csv` (all 4,059 filings), `c2_referee_classified.csv`, `c2_referee_full.log`, `f2_candidates.json`, `f2_sweep_results.csv`, `f2_recheck.json`, `d1_outliers_perdoc.csv`, `c2_published_at_classification.csv`, `c2_8k_by_company.csv`, `c3_published_at_drift_gt4d.csv` (header only = 0 rows), `raw_vs_sec_byte_fidelity.csv`; D: `d1_periodic_docs.csv`, `d1_mdna_suspects.csv`, `d1_recheck.csv`, `8k_exhibits.csv`, `companyfacts_coverage.csv`, `companyfacts_concepts.csv`, `companyfacts_per_filing.csv`, `largest_10_objects.csv`, `tail_scan.csv`, `cd_summary.json`, `misc_checks.json`.

Largest 10 objects (information only): all 8-K `.txt` — ALXN 0001140361-21-000872 38.2 MB; TSLA 0001564590-20-047108 24.5 MB, -22-002476 23.3 MB, -19-037581 22.6 MB, -20-033069 21.2 MB, -23-000799 19.1 MB, -21-020558 18.9 MB, -20-002489 18.9 MB, -20-019776 17.9 MB; TMUS 0001283699-21-000142 18.5 MB (embedded exhibits/XBRL payloads).
