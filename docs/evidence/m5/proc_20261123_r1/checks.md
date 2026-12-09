# `proc_20261123_r1`: the first incremental processed run (M5-04, 2026-11-23/24)

Work log: `docs/worklog/longtimenos/1123.md` and `1124.md`, entries "M5-04". Built on GCP VM `claimledger-inc1123` (n2-standard-16,
read-only storage scope, no user credentials) at `a27cdb0b` from the raw state `d8a63aa7a3d1` (38,949 objects) after the audit run
`audit_20261123_r1` (0 gates failed, no company held). Uploaded from the Mac with `--stage upload`: 25,936 objects created, none
missing; `manifest.json` read back (sha256 `d0c0f030e2d7...`).

| Check | Result |
|---|---|
| Gates | 38 of 38 passed; no company held |
| `pytest tests/process` with the run present | 205 passed |
| New rows | filings +238 (10-Q 119, 8-K Item 2.02 108, 10-K 9, 8-K-earnings 1, 8-K-guidance 1; filed 2026-10-30 to 2026-11-20); sentences +109,309; fin_periods +229 |
| Old rows (`compare_inc.py`, `compare/compare_summary.json`) | none missing; `sentences` unchanged; the differing columns are listed below |

The comparison allows only `*_latest` columns to change, so it reports `old_rows_unchanged: false`. Every other difference, checked row
by row (the script was not changed):

| Table | Columns | Rows | Cause |
|---|---|---|---|
| `filings` | `period_basis`, `period_end` | 29 (4 with `period_end`) | earnings 8-Ks of 2026-10-14 to 10-29: `fye_rule` -> `periodic_match` once their 10-Q arrived; 4 get the actual 52/53-week period end; fiscal year and quarter unchanged |
| `filing_context` | `last_rev_yoy`, `rev_yoy_mean_last4`, `rev_yoy_std_last8`, `n_quarters_history`, `last_period_end`, `asof_max_known_date` | 4 | AAL (2026-10-22) and Acadia (2026-07-28), an 8-K and a 10-Q each: the new companyfacts snapshot holds the quarter those filings reported, known on their own date, which the old snapshot lacked |
| `fin_periods` | `gp_first_reported` and the gross-margin columns | 3 | Callaway, three 2025 periods: missing before (`gap_within_resolvable_range`), now first reported on 2026-11-05 |
| `fin_periods` | `revenue_latest_filed_date`, `revenue_n_reports`, `restated_flag`, `revenue_latest` | 345 / 233 / 8 / 11 | latest-value columns: later reports of the same periods (8 periods of 3 companies restated) |
| `dim_company` | current name, former names, tickers, exchanges, fiscal year end, filing counts, last filing date, gross-margin coverage | 1-136 | the companies' newest submissions snapshots and their filing history |

No first-reported revenue, gross profit or capex value that existed in `proc_20261122_r1` changed.

**2026-12-05 (M5-04.3):** the same comparison as `tests/process/test_append_only.py -k full_data` (`src/process/append_only.py`), with the t0 check against the audit run: `append_only.json`. Same differences as above; no first-reported value that existed changed; the 238 new filings' acceptance time and t0 equal `audit_20261123_r1`'s `t0_acceptance.csv` (sha256 `21cc1480...`), and no old filing's t0 moved.
