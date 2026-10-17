# Resolver v0 on ext_doc_v1 (M2-06.4)

2026-10-17, paranxia919. Rule `resolve_v0` (ADR-0012). Work log: `docs/worklog/paranxia919/1016.md`, `1017.md`.

Not investment advice. A guidance miss is not an accusation of bad faith: guidance is an estimate made under uncertainty.
No person checked the extraction output (ADR-0010 rejected); extraction errors pass into the verdicts unmeasured.

## Inputs and output
| | Identity |
|---|---|
| Propositions | `extractions/ext_doc_v1`, 43,236 records (layer hash `baf1e06d…` in `data_versions.yaml`) |
| XBRL | `processed/proc_20261002_r2/fin_periods.parquet` (sha256 `d70aae58…`), `dim_company.parquet` (`54768a36…`) |
| Output | `resolved_v0.parquet`, sha256 `8a6317e9b3996d000d3529a210d5b46481df8cd11714a05c18b9b7314468ba6e`, identical on a rerun |

## Split
Development = t0 before 2025-01-01 (37,060 records); held-out test = t0 from 2025-01-01 (6,176 records, 290 scored). All numbers below are development rows; the test rows' verdicts are not reported.

## Why records are or are not scored (development)
| Verdict / reason | Rows |
|---|---|
| **scored** | **1,998** (1,192 distinct claims, 33 companies) |
| `out_of_scope_metric` (not revenue) | 33,959 |
| `non_gaap_basis` | 639 |
| `tier_below_3` | 282 |
| `unscorable_by_extractor` | 80 |
| `target_period_ended_before_t0` (preliminary results in 8-Ks) | 62 |
| `company_stopped_reporting` (CELG, ESRX, ATVI, ALXN, WBA) | 24 |
| `basis_unclear` | 15 |
| `unit_not_supported_v0` | 1 |

All 101 open claims (`not_yet_reported`) have t0 in 2025-26. `fact_missing`, `revenue_concept_suspect`, `base_fact_missing`, `target_period_ambiguous` and `outcome_known_at_t0`: 0 rows.

## Verdicts (development)
| Quantity | fulfilled | not_fulfilled |
|---|---|---|
| level (dollars) | 1,238 | 109 |
| yoy growth (%) | 540 | 106 |
| qoq / sequential growth (%) | 3 | 0 |
| yoy change (dollars) | 1 | 1 |
| **all** | **1,782** | **216** |

| Guidance form | fulfilled | not_fulfilled |
|---|---|---|
| range | 1,273 | 155 |
| point ("approximately") | 498 | 59 |
| at least | 10 | 1 |
| at most | 1 | 1 |

- 685 rows land inside the range (or the point +- tolerance), 1,098 above it; 242 are fourth quarters (FY - 9M YTD).
- Distinct claims: 1,066 fulfilled, 126 not fulfilled. 8-K 1,906 rows, 10-Q 73, 10-K 19. Conditional claims: 341 rows, 25 not fulfilled.
- The point tolerance (1 % / 0.5 point) turns 52 point misses into fulfilled.
- These are naive rates over the claims companies chose to make; selection-corrected estimates come later (M3/M4).

## Checks
- Run-time gates passed: every scored row has `period_end > t0_date` and `resolved_at > t0_date`.
- Quarter targets end 13-85 days after t0, year targets 13-612 days after: no fiscal labels off by a year.
- The largest misses (below 90 % of the low end) are real, e.g. INTC FY2022 guided $76 billion in April 2022, reported $63.1 billion; INTU after the 2020 and 2021 tax-season moves.
- D7 changes no verdict: the 8 suspect CHTR periods have no in-scope guidance.
- Extraction errors pass through, e.g. a row of an earnings table extracted as FY2022 Q1 guidance.

## Not in v0
Withdrawal detection, half-year targets, yoy against a base other than the prior year, the container (M2-06.5).
