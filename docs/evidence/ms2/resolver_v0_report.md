# Resolver v0 on ext_doc_v1: first run (M2-06.4)

2026-10-16, paranxia919. Rule `resolve_v0` (ADR-0012, proposed), code on branch `paranxia919/resolve-m2-06-resolver-v0`. Work log: `docs/worklog/paranxia919/1016.md`.

Not investment advice. A guidance miss is not an accusation of bad faith: guidance is an estimate made under uncertainty.

## Inputs
| Input | Identity |
|---|---|
| Propositions | `extractions/ext_doc_v1/shard_1..5/shard_K.records.jsonl`, 43,236 records; each file's sha256 equals its manifest's `records_sha256` (shard 4: `dbf8bd01…`) |
| XBRL | `processed/proc_20261002_r2/fin_periods.parquet` (sha256 `d70aae58…`), `dim_company.parquet` (`54768a36…`) |
| Output | `resolved_v0.parquet`, sha256 `3e4e2b8f1bc1885211de6531301dfb345551a2bae8289d239cf36e0b3b306652`, identical on a rerun; local only, not in the bucket |

## Held-out split
Splitting by claim issue date (AGENTS.md section 5): **development** = t0 before 2025-01-01 (37,060 records), **held-out test** = t0 from 2025-01-01 (6,176 records, of which 290 get a verdict).
All distributions below are on the **development** rows only. The test rows were resolved by the same code but their verdict mix is not reported and was not used for any choice.

## Development split: why records are or are not scored
| Verdict / reason | Rows |
|---|---|
| **scored** (`fulfilled` + `not_fulfilled`) | **1,998** (1,192 distinct claims, 33 companies) |
| `out_of_scope_metric` (not revenue) | 33,959 |
| `non_gaap_basis` | 639 |
| `tier_below_3` | 282 |
| `unscorable_by_extractor` (revenue, GAAP, tier 3 but the extractor gave a reason, e.g. no comparison base) | 80 |
| `target_period_ended_before_t0` (preliminary results, pre-announcements in 8-Ks) | 62 |
| `company_stopped_reporting` (CELG, ESRX, ATVI, ALXN, WBA after acquisition / going private) | 24 |
| `basis_unclear` | 15 |
| `unit_not_supported_v0` (one revenue claim in bps) | 1 |
| `not_yet_reported`, `fact_missing`, `revenue_concept_suspect`, `base_fact_missing`, `target_period_ambiguous`, `outcome_known_at_t0` | 0 |

Of the 2,490 revenue / GAAP / tier-3 records in all splits, 2,288 get a verdict; the other 202 are 101 `not_yet_reported` (open claims, all with t0 in 2025-26),
76 `target_period_ended_before_t0`, 24 `company_stopped_reporting` and 1 `unit_not_supported_v0`.

## Development split: verdicts
| Quantity | fulfilled | not_fulfilled |
|---|---|---|
| level (dollars) | 1,206 | 141 |
| yoy growth (%) | 520 | 126 |
| qoq / sequential growth (%) | 3 | 0 |
| yoy change (dollars) | 1 | 1 |
| **all** | **1,730** | **268** |

| Guidance form | fulfilled | not_fulfilled |
|---|---|---|
| range (`between`) | 1,273 | 155 |
| point ("approximately", `=`) | 446 | 111 |
| at least (`>=`) | 10 | 1 |
| at most (`<=`) | 1 | 1 |

- Of the 1,998 scored rows, 530 land inside the stated range or on the point and 1,201 above the high end; 242 are fourth quarters (derived FY - 9M YTD).
- Distinct claims (same company, period, quantity and bounds, e.g. a headline sentence and its outlook-table row): 1,029 fulfilled, 163 not fulfilled.
- Source documents: 8-K 1,906 rows, 10-Q 73, 10-K 19. Conditional claims (stated assumptions such as exchange rates): 341 rows, 31 not fulfilled.
- These are naive rates over the claims companies chose to make and the extractor found; selection-corrected estimates (IPW, bounds) are later work (M3/M4).

## Sensitivity: point guidance ("approximately X")
Under ADR-0012 a point is met only if the realized number is at least the stated number. Of the 111 development point claims judged `not_fulfilled`, **52 are within rounding**:
32 of 59 level claims are within 1 % of the stated amount, 20 of 51 growth claims within 0.5 percentage point. A rounding tolerance (ADR-0012 option 3) would turn these into `fulfilled`
and raise the development fulfillment rate of point claims from 80 % to 89 %. This is the open choice in ADR-0012; it must be decided on development rows.

## Checks made on the output
- Run-time gates passed: verdict and reason sets; every scored row has `period_end > t0_date` and `resolved_at > t0_date` (the realized number became public after the claim).
- Horizons: scored quarter targets end 13-85 days after t0, year targets 13-612 days after (CELG's 2017 range given in April 2016). No sign of fiscal labels off by a year.
- The largest misses (realized below 90 % of the low end) were read against the record text: all are real (INTC FY2022 guided $76 billion in April 2022, reported $63.1 billion;
  INTU FY2021 Q2 and FY2020 Q3 after the tax-season moves; EA FY2019; ILMN FY2022), and their revenue concept is the same as for other periods (`revenue_alt_ratio` 1.0).
- D7 (literal revenue rule): the 8 suspect CHTR periods (FY2022-25) have no in-scope revenue guidance in `ext_doc_v1`, so D7 changes no verdict in v0.
- Extraction errors pass through: e.g. a row of an earnings table (`Revenue | $6,644 | $7,163 | ... | $7,903`) was extracted as FY2022 Q1 guidance of $7.903 billion.
  No person checked the extraction output (team decision, ADR-0010 rejected 2026-10-17), so extraction errors are neither counted nor separated from resolver errors.

## Not done
- Any human check of the propositions (ADR-0010 rejected) and the B0 diagnostic of the original plan (B0 cut by ADR-0011).
- Withdrawal detection (`withdrawn` is never assigned in v0); half-year targets; yoy against a base other than the prior year.
- Publishing `resolved_v0.parquet` to the bucket; the container (M2-06.5).
