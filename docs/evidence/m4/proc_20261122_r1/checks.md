# `proc_20261122_r1`: gates and comparisons before the upload (M4-14.7)

Built 2026-11-23 02:21 UTC from commit d39cd3e (`process-0.5.0`, ADR-0046 proposed; src clean) on a GCP VM (n2-standard-16, default
service account, read-only storage scope; raw cache of the three EDGAR prefixes only, 37,883 objects, 60.98 GB, raw digest
`e4523131c2cd`). Entries: `docs/worklog/longtimenos/1122.md` and `1123.md` ("M4-14.7").

## Gates
- ADR-0030 gate 1, `pytest tests/process -q -rs` on the VM with the raw cache: before the build 197 passed, 8 skipped (no finished
  run). After it, with the run: 204 passed, 1 failed. `test_f7_and_mdna`, the data-level copy of gate D2.f7, still asserted the rule
  before ADR-0046 and failed on FF's 10-Q; updated to ADR-0046's rule (d7907ff). On the Mac, fresh Python 3.13 venv, with the run:
  200 passed, 5 skipped (no raw cache there; those 5 passed on the VM).
- The run's own gates: 38 of 38 passed, `gates_failed: []`, no company held (`qc/gates.json`; `qc/held_companies.csv` is a header).
- D7 (ADR-0046): 7 periods of 5 companies get `period_status` `gross_margin_out_of_range` (`C1.gross_margin_periods_quarantined`,
  `compare/quarantined_periods.csv`): MGPI FY2015 and FY2016, SRNE Q4 2016, PDLI Q2 and Q4 2019, FF Q4 2019, GNE Q4 2021. These are
  the 7 periods `proc_20261120_r1` held the companies for. `D7.gross_margin_in_range_in_window` finds none left.
- D2.f7 (ADR-0046): 11,978 of 11,979 periodic documents had the injected script; FF's 10-Q 0001437749-16-036891 is listed in
  `D2.f7_periodic_docs_without_the_script`. `D2.f7_files_with_injected_script` passed.
- Capex G1: 308 of 320 companies (96.25 %, minimum 92 %), as in `proc_20261120_r1`. G2: 118 of 17,670 periods (0.67 %, maximum 2 %).
  `proc_20261120_r1`'s 119 of 17,677 counted the 5 companies before its holds; the 7 quarantined periods are no longer `ok`.
- `period_status`: ok 31,016, ambiguous 206, sum_check_failed 130, gross_margin_out_of_range 7.

## Comparison with `proc_20261120_r1` (`compare_runs.py`, `compare/compare_summary.json`)
- The 345 companies of both runs: every row of all five tables is identical, column by column (pyarrow, rows matched by key, NaN
  equal to NaN). No column added, removed or retyped.
- Added, the 5 companies only: `dim_company` 5 rows; `filings` and `filing_context` 344 (FF 86, GNE 86, MGPI 93, PDLI 42, SRNE 37);
  `fin_periods` 511; `sentences` 113,888.

## ADR-0030 gate 2 and ADR-0044 G3 (`qc_fin_diff`, `fin_diff/`)
- As in M4-14.1, the one duplicate key (cik 0001128928, Q 2016-10-09 to 2016-12-31, an `ambiguous` row next to the `ok` one) is set
  aside on both sides; it is identical in both runs.
- 0 periods with a revenue change; 0 rows added or removed and 0 cells changed in 47 columns of the common companies; presence
  changes: the 5 companies (new only). G3 ok, exit 0.

## Effect on labels
None yet: the 5 companies have no extraction records. Their extraction (M3-02.10), the readers and a label run come next.

## Upload
longtimenos approved the upload on 2026-11-22. `--stage upload` from the Mac (2026-11-23 05:01-05:06 UTC; same
`src/process` tree hash as the build, `a50bf04c...`): 25,698 objects created plus `qc/upload_report.json`, none missing, no size
mismatch; gate `U.upload_complete_and_consistent` passed (`qc/upload_report.json`). The bucket's `manifest.json` read back: sha256 `e28947a7d50b...`, equal to the local file and
to its sha256 metadata.
