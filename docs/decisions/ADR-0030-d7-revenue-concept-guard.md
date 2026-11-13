# ADR-0030: D7, the revenue-concept rule is the 90 % guard over the priority concepts (R2)

- Status: accepted on the approval of this ADR's PR by the `src/process` owner (juyuanjuyuan); proposed until then
- Date: 2026-11-12
- Raised by: juyuan, revenue-concept audit of 2026-10-08 (`docs/worklog/juyuan/1008.md`, STATUS open decision 1); roadmap register D7
- Decided by: the `src/process` owner, juyuanjuyuan, agreeing in an agent session of 2026-11-12 (written up by ewu18 in
  `docs/worklog/ewu18/1112.md`); the owner's approval of the PR is the record
- Related: ADR-0029 (D6; capex joins the same processed run), ADR-0012 (resolver v0, `revenue_concept_suspect` -> `indeterminate`),
  ADR-0017 D2 (per-company holds), STATUS data caveat 13 (the 11 held companies), M3-01.1, M3-02.10

## Context
- Stage C picks revenue per accession: the first concept of `xbrl.REVENUE_CONCEPTS` the accession reports (`revenue_rules.BASELINE`).
  A few filers report a partial subtotal under an earlier concept and the total under a later one, so the baseline picks the subtotal.
- Today such rows are flagged `revenue_concept_suspect` (another revenue concept of the same accession > 1.5x the chosen one) and
  `as_of` never returns them: the resolver gives `indeterminate`. Safe, but labels are lost.
- The audit of 2026-10-08 on `proc_20261002_r2` (the 50): of 129 flagged periods, 51 could be read against the filing text and 4 were
  wrong, all CHTR FY2022-25 10-Ks (a ~USD 1B subtotal next to `Revenues` of ~USD 54B); 0 wrong in 100 random unflagged controls (95 %
  upper bound 3.7 %). On the 151 high-confidence readings (`tests/process/fixtures/revenue_adjudicated.csv`): baseline 147/151;
  R1 (`Revenues` first) 151/151 but changes 254 periods; **R2 (guard 0.9 over the priority concepts) 151/151 (150 strict) and changes
  only the 8 CHTR periods** (4 FY + 4 derived Q4); R3 (a CHTR-only override) the same 8; R2b (a guard over every name-matched concept)
  141/151, misled by pro-forma and investee revenue.
- 11 of the 350 companies are held by the processed run's range gates (gross profit above revenue, or revenue <= 0), which the process
  README attributes to the revenue rule picking a subtotal (ESS, FCFS, FF, GNE, IPAR, KNDI, MANH, MGPI, NPO, PDLI, SRNE).
- The next processed run (M3-01.1) bundles D7 with the capex column of ADR-0029; D7 open blocks it.

## Options
1. Keep the literal rule: no change, the 8 CHTR periods stay `indeterminate`, the 11 stay held.
2. R3, a CHTR-only override: the same 8 periods; every later case needs another hand entry.
3. **R2, a guard over the priority concepts**: the same 8 periods in r2, a general rule for the next filer with the same pattern.
4. R1, `Revenues` first: also 151/151, but 254 periods change (245 by <= 0.1 %) for no adjudicated error.

## Decision
**Option 3.** `revenue_rules.PRODUCTION = R2_GUARD90`: keep the priority order; when the chosen concept's value is below 90 % of the
largest priority concept of the same accession and period, use that largest concept. Only the six priority concepts can be picked (not
the broad name set of R2b). `revenue_concept_suspect` stays as the safety net: a partial concept the guard cannot replace is still
flagged and kept out of `as_of`.

**Gate before a processed run publishes it** (the owner's machine; this PR builds no run):
1. `uv run --project src/process pytest tests/process -q` with the local raw cache: the formerly strict-`xfail`
   `test_production_rule_selects_every_adjudicated_period_correctly` must pass (it XPASSed with R2 in the 2026-10-08 mutation check).
2. A local run on the current raw state, not uploaded, `--compare-with proc_20261104_r1`: list every period whose revenue changes and
   every company whose hold status changes. Expected: the CHTR periods change; whether any of the 11 held companies comes back is
   **not known** (the 2026-10-08 simulation covered the 50 only). If changes reach beyond what the guard should touch, stop and revisit.

## Consequences
- `processed/` columns and their meaning are unchanged (no contract change); values change for the periods the guard replaces. They reach
  consumers only with a new processed run id (M3-01.1), then a new label run.
- Any of the 11 held companies the guard fixes returns with that run; the others stay held, listed in `qc/held_companies.csv`.
- The code hash of `src/process` changes, so `proc_20261104_r1`'s manifest no longer matches `main`'s code; the run itself is unchanged.
- STATUS open decision 1 is closed by this ADR; the register row D7 is decided.

## Rollback plan
Set `revenue_rules.PRODUCTION = BASELINE` and restore the strict `xfail`; a processed run built with R2 stays published under its own run
id and a later run without it gets a new id.

## Amendments
- 2026-11-12 (ewu18, M3-01 owner): the bundled processed run named here as M3-01.1 is now task M4-14.1 (M3-01 closed). The decision
  is unchanged.
