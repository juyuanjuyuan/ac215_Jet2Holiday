# `proc_20261120_r1`: gates and comparisons before the upload (M4-14.1)

Built 2026-11-21 00:34 UTC from PR #189's commit 135419a (`process-0.4.0`, src clean) on a GCP VM (read-only storage scope, raw cache
of the three EDGAR prefixes only, 37,883 objects, 60.98 GB). Entry: `docs/worklog/longtimenos/1120.md` ("M4-14.1").

## Gates
- ADR-0030 gate 1: `pytest tests/process -q -rs` with the raw cache, before the build: 189 passed, 8 skipped (no finished run yet),
  including `test_production_rule_selects_every_adjudicated_period_correctly`. After the build, with the run: 197 passed, 0 skipped.
- The run's own gates: `gates_failed: []` (`qc/gates.json`). Capex G1: 308 of 320 companies (96.25 %, minimum 92 %). G2: 119 of
  17,677 periods unresolvable (0.67 %, maximum 2 %).
- Held companies: 5 (FF, GNE, MGPI, PDLI, SRNE; gross margin out of range, D7). Of the 11 held by `proc_20261104_r1`, 6 come back with
  the R2 guard (ESS, FCFS, IPAR, KNDI, MANH, NPO).

## ADR-0030 gate 2 and ADR-0044 G3 (`qc_fin_diff`, PR #189's code)
- Both runs' `fin_periods` have the same one duplicate key (cik 0001128928, Q 2016-10-09 to 2016-12-31: an `ambiguous` row next to the
  derived `ok` row), and `qc_fin_diff` stops on duplicate keys. The diff ran with that `ambiguous` row set aside on both sides; it is
  identical in both runs.
- On the 339 companies of both runs, no row is added or removed. First-reported revenue changes in 607 periods of 36 companies
  (`fin_diff/revenue_changes.csv`):
  - 562: the old value is positive and below 90 % of the new one, and the new concept is a single priority concept: the guard replaced a
    partial concept by the largest one.
  - 24: the old value was zero or negative (a concept reported as 0, or a negative derived quarter). The new value is positive in all but
    one (HCHC, Q4 2020).
  - 21: derived quarters (Q4 = FY - 9M) that move with their parts.
  - Most are banks, insurers, REITs and utilities, whose contract revenue is part of total `Revenues`. ADR-0030's simulation (the 50
    only) expected CHTR's 8 periods.
- G3 exits 1 on LJPC and RGCO. Their first-reported revenue is unchanged; their later restated revenue (`revenue_latest`) and the
  columns built on it change. That is the same guard, applied to a later filing.
- Other tables, the 339 common companies: `filings` (24,051 rows) and `sentences` (10,831,954 rows) are identical. `dim_company` and
  `filing_context` differ only in columns built from `fin_periods` (gross-margin summaries, revenue-growth history, quarter counts), and
  only for the companies above.

## Effect on labels (local dry build, not published)
A `label_store_v5` build on this run with the inputs of `labels_20261120_r5` and `--capex-rule`, compared with r5 (`check.py labels
--previous`): 0 of the 41,021 rows r5 decided change verdict or realized value. 55 revenue rows that r5 left `revenue_concept_suspect`
get a verdict (32 fulfilled, 19 not fulfilled, 4 withdrawn), and 81 revenue directional verdicts change.

## Decision and upload
longtimenos chose to upload on 2026-11-20 after reading these numbers (the team reviews them). `--stage upload` from the Mac at 135419a:
25,354 objects created plus `qc/upload_report.json`, none missing, no size mismatch (`qc/upload_report.json`).
