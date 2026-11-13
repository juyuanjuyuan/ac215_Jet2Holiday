# ADR-0029: D6, gross margin is the second scored metric family, capex the third

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: ewu18, D6 count study (M3-01.10, `docs/experiments/ms3-resolver-counts.md`, `docs/worklog/ewu18/1110.md`)
- Decided by: the team, 2026-11-12 (group chat; questions a, b and c below, all answered yes; relayed by ewu18 in
  `docs/worklog/ewu18/1112.md`). Item c is the `src/process` owner's (juyuanjuyuan) agreement to build the capex column.
- Related: ADR-0012 (resolver v0), ADR-0023 (label store schema), ADR-0027 (directional predicate, proposed), ADR-0028 (predictor),
  AGENTS.md sections 5 (scope) and 6.1 (scope changes ask first), roadmap decision register D6, D7

## Context
- Resolver v0 scores revenue only (GAAP basis, extractor tier 3). In `labels_20261106_r1` revenue is 15,731 of 210,835 rows (7.5 %);
  capex 9,100 (4.3 %), gross margin 2,465 (1.2 %), `other` 142,215 (67.5 %), `none` 41,324 (19.6 %). 8,323 rows are scored (3.95 %).
- AGENTS.md section 5 already allows a second family: "gross margin only where guided on a GAAP basis (capex is the fallback)". The D6
  register row (written before ADR-0020) leaned to capex because gross margin had "only 41 tier-3 sentences" among the 50.
- The count study over the 350 (M3-01.10), tier-3 claims first issued before 2025-01-01 whose extracted basis is not `non_GAAP`:
  revenue 4,766 (195 companies), **gross margin 555 (60 companies)**, **capex 2,353 (180 companies)**. With tier 2 added: gross margin
  707, capex 2,843.
- Gross margin can be scored from the current `processed/` run: `fin_periods` carries the first-reported gross margin, its known date
  and year-over-year and quarter-over-quarter deltas (`src/process/xbrl.py`). Capex cannot: `processed/` has no capex column.
- Gross margin's weak point is its basis: the extractor marks 36 % of its tier-3 claims before 2025 `non_GAAP` (15 % for capex, 22 % for
  revenue). The 555 depend on that field. The blind check of 80 gross-margin claims (`docs/evidence/ms3/d6_counts/gm_basis_sheet.csv`)
  measures it; it is not filled yet.

## Options
1. **Gross margin now, capex with the next processed run** (the count study's recommendation).
2. Capex as the only second family (the register's earlier lean): four times the claims, but nothing can be scored before a new
   processed run, and every downstream layer is rebuilt for it.
3. Gross margin as direction only (tier 2): fewer claims, and it drops the magnitude test that tier-3 gross-margin guidance supports.
4. No second family: company track records stay empty for more than half of the universe (`docs/experiments/ms3-label-coverage.md`).

## Decision
**Option 1**, decided by the team on 2026-11-12:

a. **Gross margin is the second scored family**, built now (M3-01.4) from the gross margin already in `processed/`: tier 3 on a magnitude
   rule, and tiers 2-3 on the directional predicate when ADR-0027 is accepted. **Capex is the third family**, scored after the next
   processed run adds it (M3-01.1, bundled with D7 and the other pending `processed/` decisions).
b. **Basis.** Gross-margin claims whose extracted basis is `GAAP` or `unclear` are scorable; `non_GAAP` claims are logged with their
   reason and never scored (AGENTS.md section 5). Note for the record: under `src/extract/prompts/rules_v1.md` a metric with no
   qualifier is `GAAP`; `unclear` means the context conflicts or does not tell. Tier-3 gross-margin claims before 2025 with basis
   `unclear` are 7 (11 rows). Every scored row keeps its basis, so they can be excluded or analysed, like conditional claims (ADR-0012).
   Revenue keeps rule v0's scope (GAAP only) until a separate decision.
c. **Capex in `processed/`.** The `src/process` owner adds first-reported capex per fiscal period in the next processed run: the
   cash-flow concept (e.g. `PaymentsToAcquirePropertyPlantAndEquipment`), year-to-date values turned into quarters (Q4 = FY minus 9M),
   its known date, the same point-in-time rules as revenue. The concept list, the column names and the gates are the owner's, in the
   `processed/` contract change (an ADR of its own, AGENTS.md section 3) and a new processed run id.

**Quality gates (the order of work; no date pressure, quality first):**
1. The gross-margin rule is written as a spec (claim forms, units, periods, tolerance, point in time, reasons) and reviewed before it is
   coded (M3-01.4).
2. The code is tested offline (no GCS) and checked on the development split only.
3. The blind basis check (M3-01.10, 80 claims, filled by ewu18 without the extractor's answer or an LLM) is scored **before** any
   gross-margin verdict is published or reported. If the extractor's basis agrees poorly with the check, the team revisits item b and
   the scorable set before publishing.
4. New families reach consumers only through a new label run id and schema version (ADR-0023: columns are added, never changed).

## Consequences
- **Label store.** Gross-margin (and later capex) verdicts arrive in `label_store_v2` under a new label run id. The revenue-named
  columns of rule v0 (`target_revenue`, `base_revenue`) are not reused for other families; the schema change is stated in the v2
  ADR. `labels_20261106_r1` is unchanged and stays what the deployed API reads until the consumers switch.
- **Predictor.** ADR-0028 models revenue `level` and `yoy_pct` claims only (`src/predict/data.py` `NUMERIC_QUANTITIES`); claims of the
  new families must use distinct `quantity` values so they are counted, not modelled, until the M3-04 / M4-01 team decides to model them.
  Base rates stay per metric family (AGENTS.md section 5). The predict owner checks the counts and base rates on the v2 label run.
- **API.** The ledger already groups by metric family (`src/api/main.py`); a gross-margin row appears when the API reads the v2 run.
- **Scope wording.** AGENTS.md section 5 is updated in the same PR: gross margin is scored, capex is the third family.
- **Expected size** (estimate, not a result): applying revenue's share of tier-3 GAAP rows that end scored (85 %) gives about 900 more
  scored gross-margin rows and, after the processed run, about 5,600 capex rows; the scored share of all rows would go from 3.95 % to
  about 7 %. Development claims for the predictor would grow from 3,989 to roughly 6,400 if the new families are modelled.
- **D7** still gates the bundled processed run (M3-01.1) and the 11 held companies.

## Rollback plan
Before a v2 label run is published: revert this ADR's PR and the M3-01.4 code. After: consumers keep or return to
`labels_20261106_r1` (unchanged, create-only); a later label run without the new families is a new run id. The capex column is
additive in a new processed run; earlier processed runs are unchanged.

## Amendments
- 2026-11-12 (team decision, relayed by ewu18): quality gate 3 (the blind basis check before gross-margin verdicts are published) is dropped; M3-01.10 is done without it.
- 2026-11-12 (team decision, relayed by longtimenos): quality gate 1 needs the written spec only; a review by a person is no longer a gate
  (the gross-margin spec is ADR-0033). No human check is a gate in the data part.
- 2026-11-12 (ewu18, M3-01 owner): M3-01 closed; the capex work it names (M3-01.1, the capex half of M3-01.4) moved to plan M4-14
  (`docs/plans/milestone4/14-capex-and-processed-run.md`). The decision is unchanged.
