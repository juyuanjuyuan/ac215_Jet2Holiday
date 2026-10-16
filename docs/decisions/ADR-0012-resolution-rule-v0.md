# ADR-0012: Resolution rule v0 for revenue guidance

- Status: proposed (needs the team, or the predict owner as the consumer of the labels, to agree in the PR)
- Date: 2026-10-16
- Raised by: paranxia919 (M2-06 owner), work log `docs/worklog/paranxia919/1016.md`, entry "M2-06 resolver v0", for task M2-06.1
- Decided by: _pending_

## Context
M2-06 turns extracted revenue guidance into verdicts (`fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`). Those verdicts are the labels of the
outcome predictor (ADR-0005, M2-09) and the basis of every track record, so the rule decides "every number downstream" (plan M2-06, "Decisions for the auditor").
Until now the rule existed only as prose in the proposals. Fixed points from AGENTS.md section 5: first-reported XBRL values only; periods from fact start/end dates;
Q4 = FY - 9M YTD; a missing fact or a broken concept is `indeterminate`; no imputation; GAAP claims only, non-GAAP logged and not scored.

Inputs: schema-v0 records (ADR-0004) of run `ext_doc_v1` and `fin_periods` of `processed/proc_20261002_r2` (one row per company period, first-reported revenue,
`revenue_yoy` / `revenue_qoq` on first-reported values, a known date for every field, and `xbrl.as_of`, the point-in-time reader).

## Options
For the predicate on a stated range (the contested part; the plan listed it for the auditor):
1. **`fulfilled` iff realized >= the low end** of the guidance; `within_range` and `above_high` stored as diagnostics. "Met" is a one-sided question:
   companies guide conservatively and beating the range is meeting it. Simple, monotone, no tolerance parameter.
2. `fulfilled` iff low <= realized <= high ("accurate"). Treats a beat as a failure, which is not what a reader means by a kept promise, and makes the
   label depend on how wide the company chose its range.
3. Option 1 for ranges plus a rounding tolerance for point guidance ("approximately $5.6 billion"). Kinder to "about" numbers, but needs a tolerance per unit, chosen on data.

For the other choices the plan's defaults are taken: D7 keep the literal revenue rule (suspect rows `indeterminate`); import `xbrl.as_of` rather than re-implement it.

## Decision
Option 1, applied as follows (spec and reason codes: `src/resolve/README.md`; code: `src/resolve/rule.py`, `RULE_VERSION = "resolve_v0"`):
- **Scope.** Scored only if `metric.family = revenue`, `basis = GAAP`, `resolvability_tier = 3`, `unscorable_reason` null, `is_forward_looking`. Everything else is `indeterminate` with the reason it was not scored.
- **Target period.** `target_period.label` (`FY2021`, `FY2021Q3`) is matched to `fin_periods` by `fiscal_year`, `fiscal_quarter` and `period_type` (`Q4` is the derived FY - 9M row).
  Half years (`FY2021H2`) are not mapped in v0. A period that ended on or before `t0_date` is not a forecast (`target_period_ended_before_t0`).
- **Realized quantity**, on first-reported values: level + usd -> revenue; yoy + pct -> `revenue_yoy` x 100; qoq / sequential + pct (quarters) -> `revenue_qoq` x 100; yoy + usd -> revenue minus the prior year's.
  A yoy claim whose stated base is not the prior year is not scored in v0.
- **Signs.** A growth claim written with positive numbers and direction `decrease` ("down 2% to 3%") is compared as -3 .. -2; `>=` and `<=` swap. Levels are never negated.
- **Predicate.** `between` and `=`: realized >= low; `>=`: realized >= value; `<=`: realized <= value; equality counts as met; a 1e-9 margin absorbs float noise only.
- **Point in time.** `resolved_at` is the known date of the realized quantity (for yoy / qoq the later of the two periods). The row is re-read with `xbrl.as_of(fin, cik, resolved_at)`,
  so no number filed later and no `*_latest` / `restated_flag` value can enter. A verdict requires `resolved_at > t0_date`; the run stops if any scored row breaks this.
- **No outcome yet.** No row in `fin_periods`: `company_stopped_reporting` if the company stopped SEC reporting (acquired, private) and the period ends after its last filing;
  `not_yet_reported` if the period ends after the company's last filing in the processed run (an open claim); otherwise `fact_missing`.
- **`withdrawn` is not detected in v0.** No row gets it; `withdrawal_checked = false` on every row. A withdrawn claim is scored against the outcome like any other.
- **Conditional claims** ("assuming current exchange rates") are scored; `conditionality` is kept on the row so they can be excluded or analysed.

## Consequences
- Labels exist for the development split: 1,998 scored rows from `ext_doc_v1` with t0 before 2025 (1,192 distinct claims, 33 companies); report: `docs/evidence/ms2/resolver_v0_report.md`.
- The point-guidance choice is visible in the data: of the 111 development point claims judged `not_fulfilled`, 52 are within rounding of the stated number
  (32 of 59 level claims within 1 %, 20 of 51 growth claims within 0.5 point). Option 3 would turn those into `fulfilled`. This is the one choice the predict owner and the team should confirm;
  it must be made on development rows only.
- D7 (keep the literal revenue rule) blocks nothing in v0: the 8 CHTR suspect rows (FY2022-25) have no in-scope revenue guidance in `ext_doc_v1`.
- `src/resolve` imports `src.process.xbrl` (and `fiscal`). That is a cross-stage contract, noted in `src/process/README.md`; a change to `as_of` or to the `fin_periods` columns it reads must keep `tests/resolve` passing.
- Duplicates (the same guidance in a headline sentence and an outlook table) are resolved row by row and counted once in "distinct claims"; claim lineage is M3-01.
- The plan said "ADR 0003 records the rejected option" for the range predicate; ADR-0003 is about market data sources. The rejected options are recorded here instead.

## Rollback plan
The rule is code with a version string. A later rule (`resolve_v1`, M3-01) writes a new output file next to this one; nothing downstream reads `resolved_v0.parquet` yet, so changing v0 now costs a rerun of seconds.
