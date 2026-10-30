# ADR-0017 D2 on real data: no hold, a forced audit hold, a forced `process` hold (2026-10-29)

Branch `juyuanjuyuan/process-d2-per-company-holds` (`audit-0.3.0`, `process-0.3.0`), owner's machine, local cache of today's raw state
(6,236 `raw/edgar*` objects, digest `70fd9a284900`, audit run `audit_20261029_r1`). Nothing was written to GCS; the scratch audit runs
and processed runs below were local only and are not kept in the repo. Baseline: `proc_dev_part2_a` (`process-0.2.0`, PR #79).

## 1. No hold: the outputs do not change

```
uv run --project src/process python -m src.process.run --stage all --run-id proc_dev_d2_a --compare-with proc_dev_part2_a
```
Exit 0 in 1:43. 37 of 37 gates pass (the 35 of `process-0.2.0` plus `A4.companies_held_by_audit` and `C1.xbrl_company_built`), no
`held` item. `D2.rerun_all_table_and_text_hashes_identical`: `dim_company`, `filings`, `sentences`, `fin_periods`, `filing_context`
and `rejects.csv` identical, 4,123 text files compared, 0 different. `qc/held_companies.csv` has the header only. Only gate text changed:
`D4.reduced_format_flagged` states "7 narrative-analysis docs of DISH (none of the other 50), every narrative-analysis doc flagged".
Run again with the final code of this PR (after the fix in section 2) as `proc_dev_d2_b`: the same result, `code_version` `process-0.3.0`.

## 2. Forced audit hold: AAPL

A copy of `ingest_outputs/audit/sec_cache/edgar_index_accepted.csv` with the filing date of AAPL `0000320193-17-000006` changed from
2017-08-01 to 1999-01-01, then an offline audit run on it:
```
uv run --project src/audit python -m src.audit.run run --run-id audit_d2forced_t1 --inventory ingest_outputs/raw_cache/_inventory_raw.jsonl --offline --referee-cache <the copy>
```
Exit 0 in 5 s. `referee_filing_date_equals_stored` failed with `held` = {AAPL: that accession}; `held_companies_within_limit` passed
(1 of 50); `gates_failed` []; `held_ciks` = {0000320193: AAPL, [referee_filing_date_equals_stored]}; counts 4,035 filings, 49 companies.

```
uv run --project src/process python -m src.process.run --stage all --run-id proc_dev_d2_heldaudit --audit-run audit_d2forced_t1
```
The first attempt stopped at `D2.pilot_raw_pairs_count` (expected 172, got 129): AAPL is one of the five pilot companies, and its 43
pilot pairs had nothing to pair with. Fixed in this PR (the pilot pairs, D9's named 8-Ks and the DISH row of known gaps account for the
companies the audit held; the F3 comparison covers the 50 only). The rerun: exit 0; AAPL held by `A4.companies_held_by_audit` and
`D2.pilot_raw_pairs_count` (129 = 172 - 43); rejects.csv 88 rows `held_by_audit:audit_d2forced_t1:referee_filing_date_equals_stored`.
Compared with `proc_dev_part2_a` without AAPL's rows: the five tables are equal (Arrow `Table.equals`; 49 / 4,035 / 1,663,772 / 5,610 /
4,035 rows) and the 4,035 text files hash the same.

## 3. Forced `process` hold: MSFT

A copy of `audit_20261029_r1` as `audit_d2forced_p1` with the `acceptance_et` of MSFT `0000950170-23-014423` changed from 16:07:43 to
23:59:59 (same day) and the manifest's `run_id` and `t0_acceptance.csv` SHA-256 updated:
```
uv run --project src/process python -m src.process.run --stage all --run-id proc_dev_d2_heldproc --audit-run audit_d2forced_p1
```
Exit 0; MSFT held by `A3.acceptance_time_equals_audit` ("differs 0000950170-23-014423"); every count gate passed (they compare all 50
companies before the removal); at the end of stage D its 87 filings left the tables and their text files were deleted; rejects.csv 87
rows `held_by_process:A3.acceptance_time_equals_audit`. Compared with `proc_dev_part2_a` without MSFT: the five tables equal (49 / 4,036 /
1,648,599 / 5,608 / 4,036 rows), the 4,036 text files hash the same.

## 4. Data-level tests on the three runs

`PROCESS_RUN_ID=<run> uv run --project src/process --with pytest python -m pytest tests/process/test_run_outputs.py -q -rs`: 8 passed for
each of `proc_dev_d2_a`, `proc_dev_d2_heldaudit` and `proc_dev_d2_heldproc`, 0 skipped.
