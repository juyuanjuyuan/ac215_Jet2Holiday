# ADR-0046: Quarantine out-of-range gross-margin periods instead of holding the company (gates D7 and D2.f7)

- Status: accepted 2026-11-23 (proposed by longtimenos (agent session) on 2026-11-22)
- Date: 2026-11-22
- Raised by: longtimenos, plan task M4-14.7 (`docs/worklog/longtimenos/1122.md`, "M4-14.7: the 5 companies held by gate D7 come back")
- Decided by: longtimenos, 2026-11-23 (terminal), after asking the team for its views. longtimenos chose this option on 2026-11-22
  (terminal) and approved the code, a processed run built with it and its create-only upload.
- Related: ADR-0017 D2 (held companies), ADR-0030 (the R2 revenue guard), the 2026-11-04 sum-check quarantine
  (`docs/worklog/longtimenos/1104.md`), STATUS data caveat 13 and open decision 4

## Context
- `proc_20261120_r1` holds 5 of the 350 companies. Gate `D7.gross_margin_in_range_in_window` fails on 7 periods first reported from
  2016 (`qc/d7_gross_margin_out_of_range.csv` of the run; first-reported revenue and gross profit):
  - MGPI FY2015 and FY2016: `Revenues` 18.8M and 22.4M against gross profit 58.5M and 65.3M. MGP's net sales were about USD 320M a
    year: the concept picked is a partial line.
  - GNE Q4 2021: revenue 17.5M against gross profit 21.2M (gross margin 1.21).
  - FF Q4 2019: revenue 20.2M against gross profit 62.1M (3.08).
  - PDLI Q2 and Q4 2019: revenue -22.5M and -5.8M, gross profit -34.9M and -19.2M (1.55 and 3.32): revenue that is negative in the
    filing itself.
  - SRNE Q4 2016: revenue 4.02M against gross profit 4.28M (1.065).
- FF is also held by `D2.f7_every_periodic_doc_had_one`. The audit found EDGAR's injected script in each of the 50's 1,968 10-K / 10-Q;
  in `proc_20261120_r1` 11,978 of 11,979 periodic documents have it. FF's 10-Q 0001437749-16-036891 does not: its HTML has no
  `</body>`, where EDGAR inserts the script. Its cleaned text has no script (`D2.f7_files_with_injected_script` passed).
- Holding a company drops all its filings and claims for 7 unusable periods and one document. The held set is not random (caveat 13).
- Precedent: on 2026-11-04 the same gate's sum-check failures stopped holding companies; stage C gives those years `sum_check_failed`
  (`xbrl.quarantine_sum_check_years`), and the resolvers skip them.

## Options
1. Keep holding the 5 companies: their claims never reach the label store.
2. Quarantine the periods the gate rejects, and accept the one document without the script (chosen): those periods give no verdict;
   every other period and filing of the 5 companies is used.
3. Fix each company's revenue concept: right for MGPI's partial line, but per-company concept work, and it does not cover PDLI's
   negative revenue or the other margins. Not now; it stays open.

## Decision
1. **D7.** Stage C gives `period_status` `gross_margin_out_of_range` to every `ok` period first reported on or after 2016-01-01 whose
   first-reported gross margin is above 1, or below -1 with revenue at or below 0: exactly the rows the D7 gate failed on. `period_note`
   says which. As with `sum_check_failed`, `as_of`, the resolvers (any status but `ok` gives `target_period_ambiguous`) and the growth
   rates skip such a period. Evidence item `C1.gross_margin_periods_quarantined` lists them. A gross loss larger than positive revenue
   stays `ok` (evidence, 2026-11-04). The D7 gate stays: an out-of-range period left `ok` still holds its company.
2. **D2.f7.** A 10-K / 10-Q cleaned with no injected script (`n_cdn_scripts` 0) and no residual one is listed in evidence item
   `D2.f7_periodic_docs_without_the_script` instead of holding its company. A document without these counts (not cleaned) still holds.
   `D2.f7_files_with_injected_script` still scans every text for any script.
3. Code `process-0.5.0`; first used by `proc_20261122_r1`.

## Consequences
- The 5 companies return with every period but the 7; they then need their extraction (M3-02.10), the readers and a label run.
- Contract: `fin_periods.period_status` gains the value `gross_margin_out_of_range`. Its consumers already treat any status but `ok` as
  unusable (`src/resolve/rule.py`, `rule_gm.py`, `rule_capex.py`, `as_of`), so none changes.
- The other 345 companies' tables do not change; the new run is compared with `proc_20261120_r1` (ADR-0030 gate 2).
- Risk: a partial revenue concept whose gross margin stays below 1 is not caught (MGPI's other years, any company). A concept review
  per company stays open.

## Rollback plan
Revert the code change; the next processed run holds the 5 companies again. `proc_20261122_r1` stays in the bucket (only a human
deletes); consumers go back by reading the earlier run id.
