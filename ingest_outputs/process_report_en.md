# Claim Ledger `processed/` layer — build report (English detail)

Run `proc_20261002_r2`; code `process-0.1.0` (git base `f206be6cb5`, `src/process` and `tests/process` uncommitted, tree sha256 `c862c09901b7d5717b9420004b3ca65335a09adb7f8eac9a55cee06a769043e2`).
Published: `gs://claimledger/processed/proc_20261002_r2/` (4,193 objects, create-only) and `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl`.
Chinese summary with the conclusions first: `ingest_outputs/process_report_zh.md`.

## 1. Outcome

All 34 automated gates passed (0 failed); the upload-consistency gate passed; 68 pytest tests pass; a second run on the same input produced byte-identical tables and 4,059 text files.
Nothing was relaxed to pass a gate. Five items need your decision (not gate failures):

1. **Revenue concept priority picks a partial concept for CHTR** (FY2022–FY2025 10-Ks: `RevenueFromContractWithCustomerIncludingAssessedTax` ≈ $0.9–1.1B vs `Revenues` ≈ $54B in the same accession, 49–62× larger). Values follow the rule you gave; 8 rows carry `revenue_concept_suspect = true`, derived Q4 = FY − 9M becomes ≈ −$39B, and `as_of()` never returns these rows, so `filing_context` is unaffected. Proposed rule fix: if another revenue concept in the same accession is > 1.5× larger, use the larger one.
2. **Gross-margin "overall unresolvable" set differs from audit F3 by one company on each side.** With "< 50% of the quarters disclosed since 2016 are resolvable" we get 16 companies, 15 shared with the audit. SIRI: audit says unresolvable, but `GrossProfit` exists 2019Q1–2026Q2 (resolvable 69.8%). DISH: audit says resolvable, but from 2021 only a cost concept that excludes D&A exists (resolvable 47.5%).
3. **Numeric level/range guidance without a direction word is `pre_tier = 0` under the literal rule** (e.g. "Fiscal 2016 revenue expected to be in the range of $13.47 billion to $13.53 billion"). 2,051 sentences (1.4% of candidate-FLS sentences) are flagged `level_guidance_flag`; the tier was not changed.
4. **D7 numeric checks are hard gates only inside the study window** (periods first reported on/after 2016-01-01). Pre-2016 look-back rows (used only as year-over-year bases) have 17 quarter-sum vs YTD exceedances of 0.5 % (15 involve restatements; the other 2 are WBA FY2015, where the new holding company's Q1 (Sep–Nov 2014) is reported as 0 in XBRL while the 6M/9M YTD figures include that quarter's revenue) and one gross margin outside [−1, 1] (ALXN 2012Q3: XBRL `CostOfRevenue` is negative, −$20.2M, giving 106.9 %). They are listed in `qc/d7_*.csv`, not counted as gate failures. In window: 5 exceedances, all restatements; 0 gross margins out of range.
5. **YHOO**: with `valid_until = 2017-04-18` the Q1'17 10-Q filed 2017-05-09 is also `in_scope = false` (plus 18 Altaba 8-Ks; 19 filings in total).

Not verified: semantic accuracy of the heuristic features (no human evaluation; 200-sentence and 500-sentence samples provided); Docker image (written, not built: no Docker on this machine); DVC (not configured in the repo, not initialised); anything against live SEC data; quality of pre-2016 XBRL look-back data. The `gcloud` CLI login was expired ("Reauthentication failed"); per §0.5 all GCS access used the Python client with Application Default Credentials and nothing was worked around — the upload was verified with the Python client (object list + per-object md5), not with `gcloud storage`.

**r1 superseded.** `proc_20261002_r1` was published first; I then found that one reporting period tagged with start dates 1–7 days apart in different filings was split into two `ambiguous` periods (38 rows, e.g. MSFT 2016Q3), fixed it and published `proc_20261002_r2`. r1's `sentences`, `filings` and seed are identical to r2; `fin_periods`, `filing_context`, `dim_company` differ. r1 is still in the bucket (I may not delete); use r2.

## 2. Universe as stated in `universe.csv` (recorded verbatim in `manifest.json`)

The task text says "Nasdaq-100 constituents on 2015-12-09, top 50 by market cap, window from 2015". `universe.csv`/README say: the 50 largest **Nasdaq-listed US companies** (not limited to the Nasdaq-100; 49 of the 50 are Nasdaq-100 members, CME is not) from the 2015-12-09 Nasdaq company list (intraday prices), with the stated target date 2015-12-31 used for a boundary recompute (INCY and ISRG swap; INCY kept by reviewer decision); 135 companies examined; window starts **2016-01-01** (earliest 10-K/10-Q filing 2016-01-07). No 2015 filings exist and none were added.

## 3. Gates

| group | gates | passed | failed |
|---|---|---|---|
| A3 t0 | 2 | 2 | 0 |
| B1 sentence stage | 1 | 1 | 0 |
| D1 reconciliation | 7 | 7 | 0 |
| D2 F7 / pilot pairs / rerun | 7 | 7 | 0 |
| D3 t0 vs filing_date | 1 | 1 | 0 |
| D4 MD&A | 6 | 6 | 0 |
| D5 8-K sources | 3 | 3 | 0 |
| D6 sentence offsets | 2 | 2 | 0 |
| D7 XBRL | 3 | 3 | 0 |
| D9 known gaps | 2 | 2 | 0 |

| gate | expected | actual | result |
|---|---|---|---|
| A3.8k_t0_equals_sgml_header_date | 2091 of 2091 | 2091 of 2091 | PASS |
| A3.class_matches_audit_c2 | 4059 of 4059 | 4059 of 4059 | PASS |
| B1.sentence_stage_errors | 0 | 0 | PASS |
| D1.accession_unique | true | true | PASS |
| D1.filings_by_form | {"10-K": 498, "10-Q": 1470, "8-K": 2091} | {"10-K": 498, "10-Q": 1470, "8-K": 2091} | PASS |
| D1.filings_rows | 4059 | 4059 | PASS |
| D1.n_companies | 50 | 50 | PASS |
| D1.periodic_rows | 1968 | 1968 | PASS |
| D1.raw_files_unexplained | 0 | 0 | PASS |
| D1.rejects_have_reason | all rejects carry a reason | 0 rejects | PASS |
| D2.f7_every_periodic_doc_had_one | 1968 | 1968 | PASS |
| D2.f7_files_with_injected_script | 0 | 0 | PASS |
| D2.f7_residual_cdn_script_in_cleaned_html | 0 | 0 | PASS |
| D2.pilot_raw_cleaned_sha256_equal | 172 of 172 | 172 of 172 | PASS |
| D2.pilot_raw_pairs_count | 172 | 172 | PASS |
| D2.rerun_all_table_and_text_hashes_identical | identical | {"dim_company": true, "filing_context": true, "filings": true, "fin_periods": true, "rejects.c… | PASS |
| D2.sgml_shell_docs | 667 | 667 | PASS |
| D3.t0_ne_filing_date_explained_by_cutoff | all differences are after-17:30-ET acceptances | 0 unexplained of 416 | PASS |
| D4.mdna_failed | 0 | 0 | PASS |
| D4.reduced_format_flagged | 7 narrative-analysis docs, all flagged | 7 docs, 7 flagged | PASS |
| D4.regression_by_ticker | {"CHTR": 3, "CMCSA": 1, "DISH": 7, "ILMN": 27, "INTC": 35, "MDLZ": 1, "MNST": 2, "MSFT": 1, "T… | {"CHTR": 3, "CMCSA": 1, "DISH": 7, "ILMN": 27, "INTC": 35, "MDLZ": 1, "MNST": 2, "MSFT": 1, "T… | PASS |
| D4.regression_expected_method | {"DISH": "narrative_analysis", "ILMN": "crossref_index", "INTC": "crossref_index", "TSLA": "it… | 0 mismatches | PASS |
| D4.regression_failed | 0 | 0 | PASS |
| D4.regression_set_found | 97 | 97 | PASS |
| D5.every_8k_has_source_used | all | 0 missing | PASS |
| D5.source_used_counts_vs_audit | {"body_only": 24, "ex1": 3, "ex99": 2064} | {"body_only": 24, "ex1": 3, "ex99": 2064} | PASS |
| D5.source_used_per_accession_vs_audit | 0 differences | 0 differences, 0 not in audit table | PASS |
| D6.offsets_roundtrip | 1673158 of 1673158 | 1673158 of 1673158 | PASS |
| D6.sent_id_unique | true | true | PASS |
| D7.filing_context_no_future_rows | 0 | 0 | PASS |
| D7.gross_margin_in_range_in_window | 0 | 0 | PASS |
| D7.sum_checks_in_window_unrestated_exceedances | 0 | 0 | PASS |
| D9.aal_ir_updates | 18, none in raw/ | 18 found | PASS |
| D9.f2_accessions | 7 accessions, none in raw/ | 7 listed, 0 present in raw/ | PASS |

## 4. Tables

| table | rows | columns | size_MB | sha256 |
|---|---|---|---|---|
| dim_company | 50 | 34 | 0.03 | 54768a368097 |
| filing_context | 4,059 | 18 | 0.16 | 3172e9de67ac |
| filings | 4,059 | 47 | 0.71 | 6c7d5dbe0657 |
| fin_periods | 5,739 | 40 | 0.49 | d70aae5899a7 |
| sentences | 1,673,158 | 48 | 87.87 | b377e79e927d |
| text/<cik>/<accession>.txt | 4,059 |  | 560.1 | 42c80d6ec66e |

Inputs: 4,192 raw objects (7.806 GB), each downloaded once and checked against its own sha256 metadata; digest of (name|generation|sha256|size) = `bc87d4c2d6a756f9f67f7e57d2b2a3ce47904683951ece05be812a1aa31b32f9`. Also 172 `pilot/` objects (477 MB) for the D2 pair check. **Total GCS bytes read: 8,290,121,215 (8.29 GB incl. listings; budget 15 GB).**

Environment: Python 3.13.15, pandas 3.0.6, pyarrow 25.0.1, lxml 6.1.3 / libxml2 2.14.6, numpy 2.5.3. Random seed 20261002 (used only for the seed-set draw and QC samples).

## 5. Stage A — cleaning, t0, MD&A

t0 rule counts: {'et_labeled_z': 457, 'utc': 3602}. Differences `t0_date ≠ filing_date`: 416 (10.2%); by form {'10-K': 91, '10-Q': 310, '8-K': 15}; all after 17:30 ET.

| t0_date - filing_date (days) | filings |
|---|---|
| -4 | 1 |
| -3 | 14 |
| -1 | 401 |
| 0 | 3,643 |

MD&A method by form:

| form | crossref_index | item_heading | narrative_analysis |
|---|---|---|---|
| 10-K | 16 | 480 | 2 |
| 10-Q | 46 | 1,419 | 5 |

MD&A length (chars): min 11,950, p5 26,334, median 56,102, p95 116,450, max 194,982; flags {'': 1949, 'reduced_disclosure_format': 7, 'short': 12}; cover mentions "reduced disclosure format" in 26 documents (CMCSA 17 and GOOG 1 are co-registrant statements — their MD&A is complete; the 8 DISH documents include the 7 narrative-analysis ones).

8-K release source: {'body_only': 24, 'ex1': 3, 'ex99': 2064} (identical to the audit per accession). Fiscal-period basis for all filings: {'periodic_match': np.int64(2061), 'report_date': np.int64(1968), 'fye_rule': np.int64(30)}.

## 6. Stage B — sentences

| form | body_only | mdna | press_release | press_release_outlook | safe_harbor | total |
|---|---|---|---|---|---|---|
| 10-K | 0 | 266,961 | 0 | 0 | 6,631 | 273,592 |
| 10-Q | 0 | 633,946 | 0 | 0 | 16,127 | 650,073 |
| 8-K | 1,541 | 0 | 698,873 | 31,835 | 17,244 | 749,493 |
| TOTAL | 1,541 | 900,907 | 698,873 | 31,835 | 40,002 | 1,673,158 |

| pre_tier | all sentences | candidate FLS only |
|---|---|---|
| 0 | 1,655,274 | 127,662 |
| 1 | 13,602 | 13,602 |
| 2 | 2,072 | 2,072 |
| 3 | 2,210 | 2,210 |

Candidate FLS sentences 145,546; safe-harbor sentences 40,002; `level_guidance_flag` 2,051. Full coverage tables by year / company / form / section: `qc/coverage_report.md` and `qc/coverage_*.csv`.

Lexicons (all versioned, file hashes in the manifest): abbreviations v1.0.0, boilerplate v1.0.0, conditional v1.0.0, direction v1.0.0, fls_cues v1.0.1, future_time v1.0.0, horizon v1.0.0, metrics v1.0.0, tone v1.0.0.

## 7. Stage C — XBRL

Period rows: {'Q': 3267, 'FY': 857, 'H1_YTD': 819, 'M9_YTD': 796}; derived Q4 787; restated (> 0.5 %) 274; ambiguous 2 (COST, pre-2016). Gross-margin resolvability (companies below 100 %):

| ticker | n_quarters_in_window | n_gm_resolved | gm_resolvable | gm_reasons |
|---|---|---|---|---|
| AAL | 43 | 0 | 0 | {"partial_cost_only": 43} |
| TMUS | 43 | 0 | 0 | {"concept_discontinued_after_2013": 43} |
| CMCSA | 43 | 0 | 0 | {"no_cost_concept": 43} |
| CME | 43 | 0 | 0 | {"no_cost_concept": 43} |
| CHTR | 43 | 0 | 0 | {"no_cost_concept": 43} |
| CTSH | 42 | 0 | 0 | {"partial_cost_only": 42} |
| YHOO | 6 | 0 | 0 | {"concept_discontinued_after_2012": 6} |
| FOXA | 13 | 0 | 0 | {"no_cost_concept": 13} |
| PYPL | 45 | 0 | 0 | {"no_cost_concept": 45} |
| FISV | 43 | 0 | 0 | {"partial_cost_only": 43} |
| REGN | 43 | 0 | 0 | {"concept_discontinued_after_2021": 22, "gap_within_resolvable_range": 1, "partial_cost_only": 20} |
| PCLN | 43 | 9 | 0.209 | {"concept_discontinued_after_2018": 34} |
| INTU | 43 | 14 | 0.326 | {"concept_discontinued_after_2020": 24, "gap_within_resolvable_range": 5} |
| ATVI | 31 | 12 | 0.387 | {"concept_discontinued_after_2020": 14, "gap_within_resolvable_range": 5} |
| SBUX | 43 | 18 | 0.419 | {"concept_discontinued_after_2020": 25} |
| DISH | 40 | 19 | 0.475 | {"concept_discontinued_after_2020": 21} |
| SIRI | 43 | 30 | 0.698 | {"partial_cost_only": 13} |
| ALXN | 22 | 16 | 0.727 | {"gap_within_resolvable_range": 6} |
| INCY | 42 | 33 | 0.786 | {"partial_cost_only": 9} |
| AMGN | 43 | 37 | 0.86 | {"partial_cost_only": 6} |
| CELG | 16 | 14 | 0.875 | {"gap_within_resolvable_range": 2} |
| ROST | 43 | 38 | 0.884 | {"partial_cost_only": 5} |
| VRTX | 43 | 38 | 0.884 | {"partial_cost_only": 5} |
| ADP | 43 | 40 | 0.93 | {"gap_within_resolvable_range": 3} |
| COST | 32 | 30 | 0.938 | {"partial_cost_only": 2} |
| BIIB | 42 | 40 | 0.952 | {"gap_within_resolvable_range": 2} |
| GILD | 43 | 41 | 0.953 | {"gap_within_resolvable_range": 2} |

Revenue YoY above 200 % (in window):

| ticker | period_type | period_end | derived | revenue_first_reported | revenue_yoy | revenue_concept_suspect |
|---|---|---|---|---|---|---|
| AAL | Q | 2021-06-30 | False | 7,478,000,000 | +361% | False |
| CHTR | Q | 2016-09-30 | False | 10,037,000,000 | +310% | False |
| CHTR | Q | 2016-12-31 | True | 10,275,000,000 | +309% | False |
| CHTR | Q | 2017-03-31 | False | 10,164,000,000 | +302% | False |
| CHTR | Q | 2022-12-31 | True | -39,248,000,000 | -397% | True |
| PCLN | Q | 2021-06-30 | False | 2,160,000,000 | +243% | False |

Null shares of `filing_context` features (in-scope filings):

| feature | null share (in-scope filings) |
|---|---|
| last_rev_yoy | 0 |
| rev_yoy_mean_last4 | 0.002 |
| rev_yoy_std_last8 | 0.009 |
| last_gm | 0.221 |
| gm_yoy_delta_last | 0.225 |
| gm_std_last8 | 0.233 |
| days_since_prev_periodic_filing | 0.026 |
| sic2 | 0.003 |

## 8. Known gaps

| gap_id | category | rows |
|---|---|---|
| C1-SUSPECT | revenue_priority_rule_picked_partial_concept | 8 |
| F2 | earnings_8k_not_in_raw | 7 |
| F2-AAL | ir_update_8k_not_in_raw | 18 |
| F2-DISH | no_earnings_8k | 1 |
| F3 | gross_margin_unresolvable | 16 |
| F3-DIFF | gm_unresolvable_set_differs_from_audit | 2 |
| F6-YHOO | yhoo_truncation | 19 |

## 9. Schemas

### dim_company
| column | type |
|---|---|
| cik | large_string |
| ticker_2015 | large_string |
| universe_rank | int64 |
| name_sec_now | large_string |
| name_universe | large_string |
| market_cap_usd_snapshot | double |
| state_of_incorporation | large_string |
| sic | large_string |
| sic_description | large_string |
| sic2 | large_string |
| fiscal_year_end | large_string |
| fye_month | int64 |
| former_names | large_string |
| exchanges | large_string |
| tickers_now | large_string |
| entity_type | large_string |
| filer_category | large_string |
| delisted_from_nasdaq | bool |
| delisted_from_nasdaq_date | date32[day] |
| stopped_sec_reporting | bool |
| stopped_sec_reporting_date | date32[day] |
| valid_until | date32[day] |
| earnings_8k_available | bool |
| n_10k | int64 |
| n_10q | int64 |
| n_8k | int64 |
| first_filing_date | date32[day] |
| last_filing_date | date32[day] |
| n_out_of_scope | int64 |
| gm_n_quarters | int64 |
| gm_n_resolved | int64 |
| gm_resolvable | double |
| gm_unresolvable_reasons | large_string |
| gm_unresolvable_overall | bool |

### filings
| column | type |
|---|---|
| cik | large_string |
| accession | large_string |
| ticker_2015 | large_string |
| form | large_string |
| source_type | large_string |
| filing_date | date32[day] |
| report_date | date32[day] |
| items_raw | large_string |
| published_at_raw | large_string |
| t0_date | date32[day] |
| t0_rule | large_string |
| t0_basis | large_string |
| t0_ne_filing_date | bool |
| hdr_acceptance_date | date32[day] |
| fiscal_year | int64 |
| fiscal_quarter | int64 |
| fy_end | date32[day] |
| period_end | date32[day] |
| period_basis | large_string |
| in_scope | bool |
| scope_note | large_string |
| raw_object | large_string |
| raw_size | int64 |
| raw_generation | int64 |
| raw_sha256 | large_string |
| has_sgml_shell | bool |
| script_stripped | bool |
| n_cdn_scripts | double |
| n_residual_cdn_scripts | double |
| cleaned_sha256 | large_string |
| text_sha256 | large_string |
| text_path | large_string |
| n_blocks | int64 |
| n_table_blocks | int64 |
| n_chars | int64 |
| mdna_method | large_string |
| mdna_char_start | double |
| mdna_char_end | double |
| mdna_char_len | double |
| mdna_flag | large_string |
| cover_reduced_disclosure | bool |
| mdna_note | large_string |
| source_used | large_string |
| source_doc_types | large_string |
| n_docs_total | double |
| n_docs_used | double |
| dropped_types | large_string |

### sentences
| column | type |
|---|---|
| sent_id | string |
| cik | string |
| accession | string |
| form | string |
| t0_date | date32[day] |
| fiscal_year | int16 |
| fiscal_quarter | int8 |
| para_id | int32 |
| sent_idx | int16 |
| block_type | string |
| section | string |
| source_doc | string |
| is_heading | bool |
| heading_text | string |
| char_start | int32 |
| char_end | int32 |
| text | string |
| n_words | int16 |
| fls_cues | list<element: string> |
| future_time_cue | list<element: string> |
| is_safe_harbor | bool |
| boilerplate_score | float |
| is_candidate_fls | bool |
| metric_candidates | list<element: struct<family: string, hits: list<element: string>>> |
| in_scope_metric | string |
| direction_cue | string |
| direction_hits | list<element: string> |
| numbers | list<element: struct<text: string, value: double, unit: string, is_range: bool, low: double, high: double, is_band: bool>> |
| has_quantified_magnitude | bool |
| horizon_cue_text | string |
| horizon_kind | string |
| horizon_quarters_heuristic | int16 |
| hedge_cues | list<element: string> |
| booster_cues | list<element: string> |
| n_hedge_hits | int16 |
| n_booster_hits | int16 |
| hedge_proxy | float |
| conditional_cues | list<element: string> |
| is_conditional_heuristic | bool |
| pre_tier | int8 |
| level_guidance_flag | bool |

### fin_periods
| column | type |
|---|---|
| cik | large_string |
| period_start | date32[day] |
| period_end | date32[day] |
| period_type | large_string |
| days | int64 |
| fiscal_year | int64 |
| fiscal_quarter | int64 |
| derived | bool |
| period_status | large_string |
| period_note | string |
| revenue_concept | large_string |
| revenue_first_reported | double |
| revenue_first_filed_date | date32[day] |
| revenue_first_accn | large_string |
| revenue_latest | double |
| revenue_latest_filed_date | date32[day] |
| revenue_n_reports | int64 |
| restated_flag | bool |
| gp_first_reported | double |
| gm_source | string |
| gm_concept | string |
| gm_first_accn | string |
| gm_first_filed_date | date32[day] |
| gross_margin | double |
| gm_status | large_string |
| gm_reason | string |
| revenue_yoy | double |
| revenue_qoq | double |
| gm_yoy_delta | double |
| gm_qoq_delta | double |
| prior_year_value_in_same_filing | double |
| revenue_yoy_as_presented | double |
| revenue_alt_ratio | double |
| revenue_concept_suspect | bool |
| known_date_revenue | date32[day] |
| known_date_yoy | date32[day] |
| known_date_qoq | date32[day] |
| known_date_gm | date32[day] |
| known_date_gm_yoy | date32[day] |
| known_date_gm_qoq | date32[day] |

### filing_context
| column | type |
|---|---|
| cik | large_string |
| accession | large_string |
| form | large_string |
| t0_date | date32[day] |
| in_scope | bool |
| fiscal_year | int64 |
| fiscal_quarter | int64 |
| sic2 | large_string |
| days_since_prev_periodic_filing | double |
| last_rev_yoy | double |
| rev_yoy_mean_last4 | double |
| rev_yoy_std_last8 | double |
| last_gm | double |
| gm_yoy_delta_last | double |
| gm_std_last8 | double |
| n_quarters_history | int32 |
| last_period_end | date32[day] |
| asof_max_known_date | date32[day] |

## 10. Reproduction

```
uv run --project src/process python -m src.process.fetch_raw          # once: raw/ -> ingest_outputs/raw_cache/ (sha256-checked)
uv run --project src/process python -m src.process.run --stage all --run-id proc_20261002_r2
uv run --project src/process python -m src.process.run --stage upload --run-id proc_20261002_r2   # create-only, only when all gates pass
PROCESS_RUN_ID=proc_20261002_r2 uv run --project src/process pytest tests/process
```
Definitions of every feature and formula: `src/process/README.md`.
