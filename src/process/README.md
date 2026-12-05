# src/process/ — the `processed/` layer

Builds `gs://claimledger/processed/<run_id>/` from `gs://claimledger/raw/` with code only (nothing is edited by hand).
Raw is never modified. Keys are **CIKs** (the `ticker_2015` column is a label copied from `data/universe/universe.csv`).

```
python -m src.process.run --stage {clean,text,xbrl,qc,all,upload} --run-id <id> [--workers 10] [--compare-with <other-run-id>]
```
Run from the repo root with the project environment: `uv run --project src/process python -m src.process.run ...`.
One-time prerequisite: `uv run --project src/process python -m src.process.fetch_raw` pulls raw/ into `ingest_outputs/raw_cache/`
(sha256-checked per object; about 8 GB for the 50 companies) and records every byte read in `_read_meter.json`. It is resumable: objects
already cached with the right size are skipped and do not count against the read budget of 80 GB, cumulative over the meter (ADR-0020;
15 GB before, and every listed object counted).
Inputs that must exist (the pipeline stops, it does not regenerate them):
- `data/universe/universe.csv` (the 50) and `data/universe/d25/added.csv` (the 300 of ADR-0020), tracked;
- `ingest_outputs/raw_cache/` with its `_inventory_raw.jsonl` (gitignored, built by `fetch_raw`);
- **the audit run of the raw state** (ADR-0019 Decision 5, `auditrun.py`): the passed `src/audit` run under `ingest_outputs/audit/runs/`
  whose manifest's raw digest (over `raw/edgar/`, `raw/edgar-index/`, `raw/edgar-xbrl/`, the formula of `scripts/raw_digest.py`) equals
  the inventory's. `--audit-run <id>` names one, which must match too; no match, or several without a name, stops the run. Its six tables
  (`c2_published_at_classification.csv`, `8k_exhibits.csv`, `d1_outliers_perdoc.csv`, `f2_sweep_results.csv`,
  `companyfacts_per_filing.csv`, `t0_acceptance.csv`) are read from the run directory when their SHA-256 equals the run's manifest,
  otherwise downloaded read-only from `gs://claimledger/audit/<run_id>/` at the generation in `upload.json` and checked. The expected counts
  are the run's `expectations.yaml`: the keys the audit measures must equal its manifest's `counts`, every other key must equal
  `config/expectations.yaml` (the template). The r2 tables in `ingest_outputs/audit/*.csv` are no longer read (history, ADR-0001).

| stage | reads | writes (in `ingest_outputs/processed_local/<run_id>/`) |
|---|---|---|
| clean (A) | raw cache | `text/<cik>/<accession>.txt`, `filings.parquet`, `dim_company.parquet`, `rejects.csv`, `_work/blocks/*` |
| text (B) | text + block index | `sentences.parquet` |
| xbrl (C) | companyfacts | `fin_periods.parquet`, `filing_context.parquet`, `dim_company.parquet` (gm_resolvable filled) |
| qc (D) | everything | `qc/*` (gates, coverage_report.md, known_gaps.csv, samples), `manifest.json`, `annotations/seed_v0/seed_candidates.jsonl` |
| upload | the run | create-only objects under `processed/<run_id>/` and `annotations/seed_v0/seed_candidates.jsonl` |

A failed gate stops the run (`qc/gates.json` has expected vs actual for every check), unless every failure belongs to companies' own
filings (ADR-0017 D2, next section). Nothing is relaxed to make a gate pass.
Expected counts come from the audit run of the raw state (its `expectations.yaml`, written by `src/audit`; `config/expectations.yaml` is the template for the keys the audit does not measure). When raw/ grows, run the audit stage on it; never edit gate code to pass.

## Cleaning (A1)
* 10-K/10-Q: strip the SGML `<DOCUMENT>` shell (667 docs), strip the SEC-CDN injected `<script>` (audit F7: exactly one per document), HTML → blocks.
  `cleaned_sha256` = SHA-256 of that stripped HTML (so a pilot/ and a raw/ copy of the same filing fetched on different days hash equal);
  `text_sha256` = SHA-256 of the cleaned text file. For an 8-K, `cleaned_sha256` is the SHA-256 of the `|`-joined SHA-256s of the payloads of the documents that were used.
* 8-K: every `<DOCUMENT>` is parsed; release = all `EX-99*` documents, else `EX-1`, else the 8-K body (`source_used` = ex99 / ex1 / body_only).
  This holds for all three raw 8-K source types (`8-K-2.02`, and since `edgar-v0.4` `8-K-earnings` / `8-K-guidance`, ADR-0018); they all get
  `form` = `8-K`, and `filings.parquet` keeps the raw `source_type`. No processed run has read the two new types yet (audit tables first, ADR-0017).
  GRAPHIC / ZIP / XML / EXCEL / JSON / EX-101.* payloads are never decoded. `report_date` of an 8-K is the event date, not a fiscal period end;
  its `period_end` / `fiscal_*` come from the periodic filing that reports that quarter (`period_basis` = periodic_match, else fye_rule).
* One block per line. `para` = paragraph (block-level tags and `<br>` end it). `table` = one row of a data table, cells joined `a | b | c`,
  `$` `(` `)` `%` fragments re-attached. A table with no row of two non-empty cells, a table containing a table, and a row with a cell
  longer than 300 chars (prose in a label/value layout) flow as paragraphs. Lone page numbers and "Table of Contents" back-links are dropped.
* Hidden content (`display:none`, `ix:header`), `script`, `style`, `head`, comments are dropped.

## MD&A location (A2) — `mdna_method`
`item_heading` (Item 7 / Item 2 + "Management's Discussion", tolerant of `I tem` drop caps and of the number and title in separate blocks)
→ `crossref_index` (topic-organised filings with a "Form 10-K Cross-Reference Index": INTC, ILMN; the body-level "Management's Discussion
and Analysis" title, ended by the market-risk heading) → `narrative_analysis` ("Management's Narrative Analysis", reduced-disclosure format: DISH,
flag `reduced_disclosure_format`) → `relaxed_heading` → `incorporated_by_reference` / `document_too_short` (no span; the filing is out of scope) → `FAILED` (never silent; a gate requires zero). A span shorter than 15,000 chars is flagged `short`.
`mdna_char_start/end` are character offsets into the cleaned text file.

`relaxed_heading` (2026-11-04, longtimenos) runs only when the three methods before it fail, so it cannot change a filing they locate (checked
on the 619 10-K/10-Q of the 18 companies `proc_20261030_r2` held for D4: 476 located before, 0 changed). It covers the layouts those
companies use: a heading split over several blocks or one word per block, a stray glyph before ITEM (`0ITEM 7`, `fITEM 2.`), `ITEM. 2`,
`Items 2. and 3.`, a heading longer than 200 chars, `Item 7` in a 10-Q, and a 10-Q body titled "Financial Review" ended by the first
statement (PNC); item-numbered ends are tried before title ends, and cross-reference rows near the heading are not ends. It locates 108 of
those 143 FAILED filings. Flag `word_per_block_layout`: the filing is laid out a few words per block (CALM 10-Qs from 2021, ORC 10-Qs);
the MD&A is located but about 90% of its sentences have three words or fewer. Not located by it: 34 10-Ks whose MD&A is incorporated by
reference from Exhibit 13, which `raw/` does not store, and one ORC 10-K whose stored document is its Exhibit 21.1: since the same day they get `incorporated_by_reference` (a body MD&A heading followed, before the next item, by less than 1,500 chars that name the Annual Report) and `document_too_short` (the whole document is under 1,500 chars).

## t0 (A3)
`t0_date` = America/New_York calendar day of SEC's acceptance time, per filing (ADR-0019 Decision 1, since `process-0.2.0`):
- 8-K (all three raw source types): the SGML header's `<ACCEPTANCE-DATETIME>` (`t0_rule = sgml_header`);
- 10-K / 10-Q: the "Accepted" field of the filing's EDGAR filing-index page stored by ingest `edgar-v0.5`
  (`t0_rule = filing_index`; the page's object name is in `t0_source_object`, and its SHA-256 is checked against the inventory).

Both are Eastern wall clock, so nothing is converted; `acceptance_et` holds the full time. `published_at_raw` and the SEC `filing_date`
are kept as diagnostics; `published_at` no longer sets t0, and the per-CIK override list (`config/t0_overrides.yaml`, audit F1) is retired
(SEC corrected the field for later fetches and served two values late, STATUS caveat 1). `t0_date ≠ filing_date` happens when acceptance was
after 17:30 ET (SEC dates it the next business day; gate D3). Gates: `A3.every_filing_has_acceptance_time` (a filing without one stops the
run) and `A3.acceptance_time_equals_audit` (every acceptance time and t0 equals the audit run's `t0_acceptance.csv`, the audit's own
reading, with the same set of filings; `t0_basis = audit_t0_acceptance`). On the raw state of 2026-10-29 (`audit_20261029_r1`) every t0
of the 4,059 r2 filings is unchanged.

## Append-only check of an incremental run (M5-04.3)
`append_only.py` compares a new run with the previous one: every old row of `filings`, `filing_context`, `sentences` and `fin_periods` must
come back with every column equal, except `xbrl.FUTURE_COLS` (`revenue_latest`, `revenue_latest_filed_date`, `revenue_n_reports`,
`restated_flag`); no first-reported value that existed may change; every new filing's acceptance time and t0 must equal the audit run's
`t0_acceptance.csv`, and no old t0 may move. `tests/process/test_append_only.py` runs it offline on a synthetic company and, with
`APPEND_ONLY_OLD_RUN`, `APPEND_ONLY_NEW_RUN` and `APPEND_ONLY_AUDIT_T0` set, on two real runs
(`docs/evidence/m5/proc_20261123_r1/append_only.json`). Differences SEC's newer snapshots legitimately cause (a fact the older snapshot
lacked; an 8-K's period matched once its 10-Q arrives) are listed, not failed.

## Held companies (ADR-0017 D2, `process-0.3.0`)
A gate may name the companies its failures belong to (`held` in `qc/gates.json`). When every failure of a gate belongs to a company, the
failure is *contained*: those companies are **held** and the run goes on; a failure that belongs to no company stops the run as before,
and so do holds of more than `max_held_share` (`config/holds.yaml`: 10% when D2 was built, 15% since 2026-10-30) of the run's companies.
- Held by the audit run (its manifest's `held_ciks`): stage A leaves their raw objects out (rejects.csv, `held_by_audit:<run>:<gates>`);
  gate `A4.companies_held_by_audit` lists them. The audit's tables and counts leave them out too, so every count still compares exactly.
- Held by a `process` gate: at the end of stage D, before coverage, seed and manifest, `holds.py` removes their rows from the five
  published tables and deletes their text files; their raw objects go to rejects.csv (`held_by_process:<gates>`). The qc evidence files
  keep their rows (they show why). Contained gates: A3 and A4; B1 (sentence errors); C1 (a company whose XBRL facts make stage C raise);
  D1 (counts by form, compared company by company with the audit's `t0_acceptance.csv`: the kept companies must equal the audit's counts
  exactly), D2 F7 checks and the pilot comparison (the pilot pairs of a company the audit held are subtracted from the expected 172), D3, D4 (MD&A; the DISH
  literal counts DISH's documents, none of the other 50 may have narrative-analysis documents, an added company's must be flagged), D5
  (release sources, company by company with the audit's `8k_exhibits.csv`), D6, D7, D9 (the named 8-Ks of a company the audit held).
  Not contained: `D1.rejects_have_reason`, `D2.sgml_shell_docs` (no per-filing audit table), the rerun comparison, the upload check.
- `qc/held_companies.csv` (cik, ticker_2015, universe_source, held_by, gates, what_failed) and the manifest's `held_companies` and
  `gates.contained` list them; `upload` accepts a run whose failures are all contained.
- Verified on today's raw state (`docs/worklog/juyuanjuyuan/1029.md`, D2 entry): with no hold the tables and text files equal
  `process-0.2.0`'s byte for byte; a forced audit hold (AAPL) and a forced `process` hold (MSFT) each leave the other 49 companies equal.
- **First run with holds, the 350 (2026-10-30, `docs/worklog/juyuanjuyuan/1030.md`, PR #87).** `proc_20261030_r1` held 52 of 350
  companies, more than 10%, and stopped at qc. The owner raised `max_held_share` to 0.15 (AGENTS.md 6.5), and `proc_20261030_r2`
  (commit `bb329a1`) passed with the same 52 held and was published: 298 companies, 21,150 filings. All 52 are added companies. By gate:
  D4 MD&A not found, 18 (most file the MD&A as an Exhibit 13 annual report, which stage A does not read); D7 XBRL range checks, 28;
  C1 `KeyError: 'start'`, 3; D3, 3; A3/D1/D5 empty 8-Ks, 2; D2 F7, 1 (STATUS data caveat 13). Two of these are code bugs that holds
  hide: C1's `KeyError`, and B1's `TypeError` in `stage_text._rows_for_filing` when a 10-K has no MD&A span.
- **The seed (owner's decision 2026-10-30).** `annotations/seed_v0/seed_candidates.jsonl` is the seed of the 50. `upload` writes it
  (create-only) only for a run whose companies are exactly the 50 of `universe_ingest.csv` (`upload.seed_applies`). A run over other
  companies (the 350, or the 50 with one held) draws another seed: the upload records `not_written_other_companies` and gate `U`
  passes on that item. Its local copy and `qc/seed_strata.json` stay with the run. A seed over other companies needs its own
  annotation id. `proc_20261030_r2` was uploaded before this rule: its gate `U` failed on the seed alone (`exists_DIFFERENT`, the
  object not overwritten), and `test_all_recorded_gates_passed` accepts exactly that failure.
- A held company's filing that stage A rejected keeps its own reason in `rejects.csv` (`proc_20261030_r2`: the 4 `empty_text` 8-Ks of
  FMBI and FWRD, the filings their holds are about). `test_reconciliation` counts every reject of a company held by `process` as held.
- **The 52 held by `proc_20261030_r2`, revisited (2026-11-04, longtimenos, `docs/worklog/longtimenos/1104.md`; run by the operator as
  `proc_20261104_r1`, 339 companies, 11 held, the 298 identical to r2: `docs/worklog/juyuanjuyuan/1104.md`).** Changes that let 41 of them through; none changes a table of the 298 published companies (`fin_periods` of the 298
  rebuilt with them is identical to r2's; on the 619 periodic filings of the 18 MD&A companies no located MD&A moved):
  - C1: a company with none of the revenue concepts gets no revenue rows instead of `KeyError: 'start'` (CFNB, IRC, ORC).
  - D4/B1: `relaxed_heading` and the no-MD&A methods `incorporated_by_reference` / `document_too_short` (section A2). A 10-K with a
    no-MD&A method is kept, out of scope (`scope_note` "no MD&A in the stored document ...").
  - A3/D1/D5: an 8-K release made only of images (`<img>` tags, no text) is kept as a filing with an empty text file, out of scope
    ("release has no text (images only)"), so it matches the audit's tables (FMBI, FWRD); an 8-K without text or images is still rejected.
  - D3: SEC acceptance 1-5 days after the filing date is explained (t0 later than the filing date is conservative; CINF, PRFT, FFNW);
    evidence item `D3.t0_accepted_after_filing_date`.
  - D7 gross margin: a gross loss larger than revenue on positive revenue is a real number of a small company, listed as evidence
    (`D7.gross_loss_larger_than_revenue_in_window`). Gross profit above revenue, or revenue <= 0, is unusable: since `process-0.5.0`
    (ADR-0046) stage C gives such a period (first reported from 2016) period_status `gross_margin_out_of_range`, and `as_of`, the
    resolvers and the growth rates skip it (evidence item `C1.gross_margin_periods_quarantined`); one left `ok` still fails.
  - D2.f7 (`process-0.5.0`, ADR-0046): a 10-K / 10-Q cleaned with no injected script and no residual one is evidence
    (`D2.f7_periodic_docs_without_the_script`), not a hold; FF's 10-Q 0001437749-16-036891 has no `</body>`, where EDGAR puts it.
  - D7 sums: stage C gives a fiscal year whose unrestated quarters disagree with its YTD (first reported from 2016) period_status
    `sum_check_failed` on its Q, H1_YTD and M9_YTD rows (FY kept), before any growth rate is built on them; `as_of` and the resolver
    skip them. Evidence item `C1.sum_check_years_quarantined` (AVP 2020, UTL 2017, HIG 2026, ZIOP 2024, TBNK 2017, AMRK 2026, HTZ 2019,
    ASH 2016).
  - Still held (11): gross profit above revenue or negative revenue, i.e. the revenue concept rule picks a subtotal (ESS, FCFS, FF, GNE,
    IPAR, KNDI, MANH, MGPI, NPO, PDLI, SRNE), until open decision D7. D7 decided 2026-11-12 (ADR-0030, the R2 guard); whether the guard brings any of them back is checked in the next run (ADR-0030 gate 2).
  - `proc_20261120_r1` (M4-14.1, 2026-11-20, the R2 guard): ESS, FCFS, IPAR, KNDI, MANH and NPO come back; FF, GNE, MGPI, PDLI and SRNE stay
    held (gross margin out of range). Checks: `docs/evidence/m4/proc_20261120_r1/checks.md`.
  - `proc_20261122_r1` (M4-14.7, `process-0.5.0`, ADR-0046): all 350 companies, none held; the 5 companies' 7 out-of-range
    periods are quarantined and FF's 10-Q is evidence. Checks: `docs/evidence/m4/proc_20261122_r1/checks.md`.

## Companies (A4) — `dim_company`, and the contract change of `process-0.2.0`
One row per company of the universe that the raw state holds: the 50 of `data/universe/universe.csv` (`universe_source = top50_2015`,
ordered by rank) and the 300 of `data/universe/d25/added.csv` (`universe_source = d25`, ADR-0020, in file order). A CIK under `raw/edgar/`
that neither list names fails gate `A4.every_raw_cik_in_universe`; listed companies without raw objects yet are counted in the clean
evidence, not rows.
Changes for consumers (`extract`, `resolve`, `api`; the columns `extract` reads, `cik`, `ticker_2015` and `fye_month`, are unchanged):
- `dim_company`: new `universe_source`, `ff12` and `inclusion_prob` (the last two only for the 300); `universe_rank`,
  `market_cap_usd_snapshot`, `state_of_incorporation`, `delisted_from_nasdaq(_date)` and `stopped_sec_reporting(_date)` are null for the
  300 (facts of the 2015 Nasdaq list they were not on). `name_universe` is the Compustat name for the 300.
- `filings`: new `acceptance_et` and `t0_source_object`; `t0_rule` is `sgml_header` / `filing_index` (was `utc` / `et_labeled_z`);
  `t0_basis` is `audit_t0_acceptance`.

## Sentences (B)
Rule-based and deterministic; lexicons are versioned YAML in `lexicons/` (versions and file hashes are in `manifest.json`).
`sent_id` = first 20 hex chars of SHA-256(`cik|accession|char_start|char_end`); `cleaned_text[char_start:char_end] == text` is asserted for every row.
`section`: `mdna` | `press_release` | `press_release_outlook` (after an Outlook/Guidance/Investor-Update heading, or in a table whose header says so) |
`body_only` | `safe_harbor` (a paragraph with ≥ 2 distinct boilerplate markers, or ≥ 1 right after a safe-harbor heading; kept wherever it occurs).
`block_type`: `para` or `table_row` (a table row is never split).

Feature definitions
* `fls_cues`, `future_time_cue`, `conditional_cues`, `hedge_cues`, `booster_cues`, `direction_hits`, `metric_candidates[].hits`, `horizon_cue_text`: the matched words.
* `is_candidate_fls` = `fls_cues` non-empty and not safe harbor.
* `boilerplate_score` = min(1, distinct boilerplate markers / 3).
* `hedge_proxy` = H / (H + B + 1), H = number of hedge hits, B = number of booster hits (`n_hedge_hits`, `n_booster_hits`). It is a proxy in [0, 1), not a measured strength.
* `direction_cue`: the direction (increase / decrease / flat) whose nearest hit is closest to the first metric mention, ties by position.
* `numbers`: `{text, value, unit ∈ pct|usd|bps|x|count, is_range, low, high, is_band}`; usd in dollars, pct in percent; ranges give the midpoint as `value`.
  `is_band` marks "mid-single-digit"-style words converted to a conventional range. `has_quantified_magnitude` = any pct/usd/bps/x/band, or a count with a scale word.
* `horizon_kind` ∈ explicit | relative | vague | none; `horizon_quarters_heuristic` = whole quarters from the end of the reference period to the end of the horizon. A heuristic baseline, not truth.
* `in_scope_metric`: gross_margin if a gross-margin/gross-profit term is present; revenue_growth if a revenue term is present together with a direction cue, a growth word, or a numeric magnitude (for a table row: a direction cue or a rate); else none. High recall by design.
* `pre_tier` (specificity only, independent of `in_scope_metric`): 0 = safe harbor / no forward-looking cue / cue without both a metric and a direction; 1 = cue + metric + direction, horizon vague or absent; 2 = + explicit or relative horizon; 3 = + quantified magnitude.
* `level_guidance_flag` (diagnostic, not part of the tier rule): forward-looking sentence with a metric, a quantified magnitude and a clear horizon but no direction word ("revenue expected to be $1.3–1.4 billion in Q2"). By the literal tier rule these are tier 0.

## XBRL (C)
* Revenue concept is chosen **per accession**: the first of RevenueFromContractWithCustomerExcludingAssessedTax, …IncludingAssessedTax, Revenues, SalesRevenueNet, SalesRevenueGoodsNet, SalesRevenueServicesNet that has a value in that accession.
  `revenue_concept_suspect` is set when another revenue concept in the same accession is > 1.5× larger (the rule picked a partial concept); such rows are never returned by `as_of`.
  The selection lives in `revenue_rules.py` (a frozen `RevenueRule`; `revenue_rules.PRODUCTION` is the rule stage C uses). **Since D7 (ADR-0030) it is `R2_GUARD90`:** the baseline above, except that when the chosen concept is below 90 % of the largest priority concept of the same accession and period, that largest concept is used; `revenue_concept_suspect` still flags what the guard cannot replace. No published run uses it yet: the next processed run (M3-01.1) is the first. Other candidates (global reorder, per-company priority) can still be simulated by passing `revenue_rule=` to `xbrl.build_company`; they are listed in `config/revenue_concept_overrides.yaml` (not read by the pipeline).
  `qc_revenue_audit.py` is an offline QC tool, not a pipeline stage: `python -m src.process.qc_revenue_audit --step {a1,a2,show,a4,a5}` audits the selected concept against all name-matched revenue candidates, builds evidence cards from the cleaned text, reconciles a manual adjudication and simulates the rules. It writes to `ingest_outputs/qc/`, never into a run's `qc/` (the upload step publishes every file there). `tests/process/fixtures/revenue_adjudicated.csv` holds the 151 high-confidence readings (total revenue read from the filing text) as a regression fixture.
* Gross profit: `GrossProfit`, else revenue − (CostOfRevenue | CostOfGoodsAndServicesSold) from the same accession; else `gm_status = unresolvable` with `gm_reason` ∈ no_cost_concept | partial_cost_only | concept_discontinued_after_YYYY (+ gap_within_resolvable_range). No imputation.
* **Capex (`process-0.4.0`, ADR-0044; `capex.py`):** first-reported cash-flow capex on every `fin_periods` row. Concept per accession and
  period: the first of `PaymentsToAcquirePropertyPlantAndEquipment`, `PaymentsToAcquireProductiveAssets`, `PaymentsForCapitalImprovements`,
  `PaymentsToAcquireOtherPropertyPlantAndEquipment`; never `CapitalExpendituresIncurredButNotYetPaid`, sums or extension concepts. Q1 is
  reported; Q2 and Q3 are a reported single quarter, else H1 − Q1 and 9M − H1; Q4 = FY − 9M (`capex_source` = `reported` |
  `ytd_difference`; a difference needs one concept in both parts). A 12-month value counts as FY only in a 10-K / 20-F / 40-F (a 10-Q's
  12-month column is trailing twelve months). Columns: `capex_first_reported` (USD, payments positive), `capex_concept`,
  `capex_first_accn`, `capex_first_filed_date`, `capex_source`, `capex_concept_suspect`, `capex_status` (`resolved` | `unresolvable` |
  null unless `period_status = ok`), `capex_reason` ∈ no_capex_concept | negative_value | negative_derived_quarter |
  concept_changed_within_year | ytd_part_missing (no value, never imputed), `known_date_capex`, `capex_yoy` (null across a concept change
  or a suspect year), `known_date_capex_yoy`. `capex_concept_suspect` is set when a concept of `capex.CAPEX_SUSPECT_CONCEPTS` (oil and
  gas, real estate, construction in process) in the same accession and period is ≥ 0.10 × the pick; the value is kept, `as_of` blanks it.
  Gates in `qc` (uncontained, the run stops): G1, ≥ 92 % of the companies with an FY revenue row have a resolved FY capex value first
  filed from 2016 (`qc/capex_g1_coverage.json`); G2, ≤ 2 % of the ok periods with a capex fact are negative_value,
  negative_derived_quarter or concept_changed_within_year (`qc/capex_reasons.csv`, `qc/capex_unresolvable_periods.csv`,
  `qc/capex_suspect_periods.csv`). The revenue and gross-margin columns are not changed by this step.
  Offline QC tools: `qc_capex_survey.py` (which capex concepts the companyfacts carry) and `qc_fin_diff.py` (column-by-column diff of two
  runs' `fin_periods`: ADR-0030 gate 2's list of revenue and hold changes, ADR-0044 G3; exit 1 on a G3 violation).
* Periods come from the facts' start/end dates (Q 84–98 days, 6M YTD 176–191, 9M YTD 266–283, FY 363–372), never from companyfacts `fy`/`fp`. Q4 = FY − 9M YTD (`derived = true`); a directly reported Q4 fact is replaced by the derived row. Fiscal year is the calendar year in which the fiscal year ends. Unaligned periods → `period_status = ambiguous`.
* `*_first_reported` = value in the earliest-filed filing; `*_latest` and `restated_flag` (> 0.5 %) are diagnostics only.
* **Point in time**: `xbrl.as_of(fin_periods, cik, t0_date)` returns only rows whose revenue was first filed on or before `t0_date` (date resolution), blanks every derived field whose own `known_date_*` is later, and never returns `*_latest` / `restated_flag`. It also blanks the capex
  fields of a row whose `capex_concept_suspect` is set (the row stays: rows are keyed by revenue), and skips a field group whose
  `known_date_*` column the table lacks (runs built before `process-0.4.0` have no capex columns).
  `filing_context` is built only through `as_of`. Windows need full length (4 quarters for the mean, 8 for the std; sample standard deviation, ddof = 1) or the feature is null.
  The same reporting period tagged with start dates a few days apart in different filings (≤ 7 days, end ≤ 3 days) is merged into one period before "first reported / latest" are taken.
* **Consumer contract (resolve, M2-06, ADR-0012):** `src/resolve/rule.py` imports `xbrl.as_of`, `xbrl.FUTURE_COLS` and `fiscal.add_months` / `month_end`, and reads these `fin_periods` columns:
  `cik`, `period_start`, `period_end`, `period_type`, `fiscal_year`, `fiscal_quarter`, `derived`, `period_status`, `revenue_concept_suspect`, `revenue_first_reported`,
  `revenue_first_filed_date`, `revenue_first_accn`, `revenue_yoy`, `revenue_qoq`, `known_date_revenue`, `known_date_yoy`, `known_date_qoq`. Changing them is a contract change: keep `tests/resolve` passing.

## Docker
`Dockerfile` (build from the repo root) was built on 2026-10-10 (`linux/arm64`, and once for `linux/amd64`) and rebuilt with `--no-cache` on 2026-10-18 (arm64, not run). `--stage all` ran in it once on the same day (`make run-full`, run id `proc_compose_dev`, about 2 min 20 s in an 8 GB VM, `gates_failed: []`): its five tables equal those of `proc_20261002_r2`, and its manifest has no git commit because the image has no `.git` (`docs/evidence/ms2/run_full_check.md`). State and sizes: `docs/pipeline.md`. Since M2-01 its entrypoint goes through `deploy/entrypoint.sh`, which prints the container's `DATA_VERSION` line first; `make run-full` runs it with `--stage all` under a new run id and never the `upload` stage. No DVC is configured in the repo, so none was initialised.
