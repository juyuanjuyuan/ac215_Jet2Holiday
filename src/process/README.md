# src/process/ — the `processed/` layer

Builds `gs://claimledger/processed/<run_id>/` from `gs://claimledger/raw/` with code only (nothing is edited by hand).
Raw is never modified. Keys are **CIKs** (the `ticker_2015` column is a label copied from `data/universe/universe.csv`).

```
python -m src.process.run --stage {clean,text,xbrl,qc,all,upload} --run-id <id> [--workers 10] [--compare-with <other-run-id>]
```
Run from the repo root with the project environment: `uv run --project src/process python -m src.process.run ...`.
One-time prerequisite: `uv run --project src/process python -m src.process.fetch_raw` pulls raw/ once (≈7.8 GB, sha256-checked
per object) into `ingest_outputs/raw_cache/` and records every byte read in `_read_meter.json`.
Inputs that must exist (the pipeline stops, it does not regenerate them): the six files listed as `AUDIT_FILES` in `common.py` under
`ingest_outputs/audit/` (selected for sharing under ADR-0001 and proposed in PR #4; available to teammates after merge), `data/universe/universe.csv` (tracked), and `ingest_outputs/raw_cache/` (gitignored, about 8 GB, built by `fetch_raw`).

| stage | reads | writes (in `ingest_outputs/processed_local/<run_id>/`) |
|---|---|---|
| clean (A) | raw cache | `text/<cik>/<accession>.txt`, `filings.parquet`, `dim_company.parquet`, `rejects.csv`, `_work/blocks/*` |
| text (B) | text + block index | `sentences.parquet` |
| xbrl (C) | companyfacts | `fin_periods.parquet`, `filing_context.parquet`, `dim_company.parquet` (gm_resolvable filled) |
| qc (D) | everything | `qc/*` (gates, coverage_report.md, known_gaps.csv, samples), `manifest.json`, `annotations/seed_v0/seed_candidates.jsonl` |
| upload | the run | create-only objects under `processed/<run_id>/` and `annotations/seed_v0/seed_candidates.jsonl` |

Any failed gate stops the run (`qc/gates.json` has expected vs actual for every check). Nothing is relaxed to make a gate pass.
Expected counts live in `config/expectations.yaml`; if raw/ grows, change that file, not the code.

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
flag `reduced_disclosure_format`) → `FAILED` (never silent; a gate requires zero). A span shorter than 15,000 chars is flagged `short`.
`mdna_char_start/end` are character offsets into the cleaned text file.

## t0 (A3)
`t0_date` = America/New_York calendar day of acceptance. The nine CIKs in `config/t0_overrides.yaml` carry Eastern wall-clock time wrongly
labelled `Z` (`t0_rule = et_labeled_z`: take the date as written); all others are true UTC (`t0_rule = utc`: convert, then take the date).
`published_at_raw` and the SEC `filing_date` are kept. `t0_date ≠ filing_date` happens when acceptance was after 17:30 ET (SEC dates it the next business day).
`t0_basis` names the independent evidence the date was checked against: `sgml_header_acceptance_datetime` (8-K: the SGML header time is Eastern wall clock and its date must equal `t0_date`)
or `audit_edgar_index_referee` (10-K/10-Q: the rule's class must equal the audit's per-filing class, which was verified against the EDGAR index page). Both checks are gates.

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
  The selection lives in `revenue_rules.py` (a frozen `RevenueRule`; `revenue_rules.PRODUCTION` is the rule stage C uses and is currently the baseline above). Candidate fixes (global reorder, a guard against the largest priority concept, per-company priority) can be simulated by passing `revenue_rule=` to `xbrl.build_company`, but none is wired in: choosing one is the owner's decision (STATUS open decision 1). A draft of the candidates is `config/revenue_concept_overrides.yaml` (not read by the pipeline).
  `qc_revenue_audit.py` is an offline QC tool, not a pipeline stage: `python -m src.process.qc_revenue_audit --step {a1,a2,show,a4,a5}` audits the selected concept against all name-matched revenue candidates, builds evidence cards from the cleaned text, reconciles a manual adjudication and simulates the rules. It writes to `ingest_outputs/qc/`, never into a run's `qc/` (the upload step publishes every file there). `tests/process/fixtures/revenue_adjudicated.csv` holds the 151 high-confidence readings (total revenue read from the filing text) as a regression fixture.
* Gross profit: `GrossProfit`, else revenue − (CostOfRevenue | CostOfGoodsAndServicesSold) from the same accession; else `gm_status = unresolvable` with `gm_reason` ∈ no_cost_concept | partial_cost_only | concept_discontinued_after_YYYY (+ gap_within_resolvable_range). No imputation.
* Periods come from the facts' start/end dates (Q 84–98 days, 6M YTD 176–191, 9M YTD 266–283, FY 363–372), never from companyfacts `fy`/`fp`. Q4 = FY − 9M YTD (`derived = true`); a directly reported Q4 fact is replaced by the derived row. Fiscal year is the calendar year in which the fiscal year ends. Unaligned periods → `period_status = ambiguous`.
* `*_first_reported` = value in the earliest-filed filing; `*_latest` and `restated_flag` (> 0.5 %) are diagnostics only.
* **Point in time**: `xbrl.as_of(fin_periods, cik, t0_date)` returns only rows whose revenue was first filed on or before `t0_date` (date resolution), blanks every derived field whose own `known_date_*` is later, and never returns `*_latest` / `restated_flag`.
  `filing_context` is built only through `as_of`. Windows need full length (4 quarters for the mean, 8 for the std; sample standard deviation, ddof = 1) or the feature is null.
  The same reporting period tagged with start dates a few days apart in different filings (≤ 7 days, end ≤ 3 days) is merged into one period before "first reported / latest" are taken.
* **Consumer contract (resolve, M2-06, ADR-0012):** `src/resolve/rule.py` imports `xbrl.as_of`, `xbrl.FUTURE_COLS` and `fiscal.add_months` / `month_end`, and reads these `fin_periods` columns:
  `cik`, `period_start`, `period_end`, `period_type`, `fiscal_year`, `fiscal_quarter`, `derived`, `period_status`, `revenue_concept_suspect`, `revenue_first_reported`,
  `revenue_first_filed_date`, `revenue_first_accn`, `revenue_yoy`, `revenue_qoq`, `known_date_revenue`, `known_date_yoy`, `known_date_qoq`. Changing them is a contract change: keep `tests/resolve` passing.

## Docker
`Dockerfile` (build from the repo root) was built on 2026-10-10 (`linux/arm64`, and once for `linux/amd64`) and rebuilt with `--no-cache` on 2026-10-18 (arm64, not run). `--stage all` ran in it once on the same day (`make run-full`, run id `proc_compose_dev`, about 2 min 20 s in an 8 GB VM, `gates_failed: []`): its five tables equal those of `proc_20261002_r2`, and its manifest has no git commit because the image has no `.git` (`docs/evidence/ms2/run_full_check.md`). State and sizes: `docs/pipeline.md`. Since M2-01 its entrypoint goes through `deploy/entrypoint.sh`, which prints the container's `DATA_VERSION` line first; `make run-full` runs it with `--stage all` under a new run id and never the `upload` stage. No DVC is configured in the repo, so none was initialised.
