# ADR-0044: capex in `processed/fin_periods`: concepts, quarters from year-to-date values, columns and gates

- Status: proposed. Accepted on the approval of this ADR's PR by the `src/process` owner (juyuanjuyuan), with his changes to any
  numbered item below; ADR-0029 item c makes the concept list, the column names and the gates his.
- Date: 2026-11-20
- Raised by: ewu18 (M4-14 owner), `docs/worklog/ewu18/1120.md`, plan M4-14.1
- Decided by: (pending) the `src/process` owner on this PR
- Related: ADR-0029 (D6, item c: capex third, in the next processed run), ADR-0030 (D7, the R2 revenue guard in the same run),
  ADR-0012 (`revenue_concept_suspect` -> `indeterminate`, the pattern reused here), ADR-0027 (the directional predicate), ADR-0017,
  M4-14.2 (the capex resolver rule, which reads these columns)

## Context

- `processed/` has no capex column, so capex claims cannot be resolved (ADR-0029). The count study found 2,353 tier-3 capex sentences
  at 180 companies.
- Evidence: `python -m src.process.qc_capex_survey --fetch` over the newest companyfacts of all 350 companies, 2026-11-20
  (`docs/evidence/ms4/capex_survey/`; 1.08 GB read, metered). Facts first filed from 2016-01-01:
  - 331 companies have a fiscal year whose first 10-K reports one of four cash-flow concepts. The first one present in that filing
    is picked 3,488 times over those company-years: `PaymentsToAcquirePropertyPlantAndEquipment` 2,890, `PaymentsToAcquireProductiveAssets`
    442, `PaymentsForCapitalImprovements` 81, `PaymentsToAcquireOtherPropertyPlantAndEquipment` 75.
  - **Year-to-date only: 302 of the 331** report Q1, H1, 9M and FY on the cash-flow statement and no single Q2 or Q3 (median 1.0
    single-quarter period per fiscal year). Only 29 report single quarters. So Q2 and Q3, not only Q4, must be built from differences.
  - 26 companies change the picked concept between years (35 switches; 22 of them between PP&E and ProductiveAssets).
  - At 3 oil-and-gas producers (HES, AR, RSPP) the pick is `PaymentsToAcquireOtherPropertyPlantAndEquipment` in some or all years,
    and the same companies also report `PaymentsToAcquireOilAndGasProperty*` / `PaymentsToExploreAndDevelopOilAndGasProperties`. The
    survey counts concepts, not values: whether the pick is only part of their capex is checked by gate G2's suspect list.
  - 19 companies have no pick since 2016: about half are banks, insurers and mortgage REITs with no capex concept at all (BAC, PNC,
    PRU, LNC, NLY, ORC, ...); the others report a candidate concept only before 2016 or only in a non-priority concept.
  - `CapitalExpendituresIncurredButNotYetPaid` (159 companies) is a non-cash supplemental disclosure, not a payment.
  - 11 companies have a negative value in the PP&E concept at least once.
- `fin_periods` has one row per revenue period (`xbrl.build_company` builds rows from the revenue facts). Capex is added to those rows;
  a capex period without a revenue row is not published.

## Options

1. **Cash-flow concepts with a fixed priority per accession, Q2-Q4 from year-to-date differences, a suspect flag** (proposed below).
   Same machinery as revenue and gross profit. Covers 331 companies. Risk: a pick that is only part of capex (possibly the oil-and-gas case),
   handled by the flag.
2. Add the oil-and-gas, real-estate-development and software concepts to the sum. More complete at some companies, but a sum of
   concepts is company-specific (double counting where a company reports both a total and its parts) and is an imputation the
   invariants rule out ("no imputation", AGENTS.md section 5).
3. FY only (no quarters). Simple, but most capex guidance is for a fiscal year anyway and quarterly claims would be unresolvable;
   it also gives no point-in-time history for features. Rejected as the default; it is what remains if the quarterly gate fails.

## Decision (proposed; each item is the owner's)

1. **Concepts and priority, per accession** (as revenue, `xbrl.REVENUE_CONCEPTS`):
   `PaymentsToAcquirePropertyPlantAndEquipment`, `PaymentsToAcquireProductiveAssets`, `PaymentsForCapitalImprovements`,
   `PaymentsToAcquireOtherPropertyPlantAndEquipment`. The first one the accession reports for the period is used. Never used:
   `CapitalExpendituresIncurredButNotYetPaid` (non-cash), intangible-asset, software, business-acquisition and investment payments.
   No company extension concepts, no sums of concepts.
2. **Suspect concept.** `capex_concept_suspect = true` when, in the same accession and period, a payment concept of
   `CAPEX_SUSPECT_CONCEPTS` (oil-and-gas property and exploration/development, real-estate acquisition and development, construction
   in process) is larger than the picked value. The value is kept as the rule dictates and flagged. `as_of` blanks the capex fields of
   such a period (it does not drop the row, which is keyed by revenue), and the resolver makes the claim `indeterminate` with reason
   `capex_concept_suspect`, as for revenue (ADR-0012).
3. **Periods.** Capex facts are classified with the same duration classes (`DUR_CLASSES`) and attached to the existing revenue
   period rows by the same start/end tolerances as `merge_equivalent_periods`, clustered on their own. Clustering them together with
   revenue would move revenue's period dates and change the published revenue tables.
4. **Quarters.** Q1 = the reported 3-month value. Q2 = a reported single-quarter value if there is one, else H1 YTD - Q1. Q3 = a
   reported single-quarter value if there is one, else 9M YTD - H1 YTD. Q4 = FY - 9M YTD always, as for revenue. A difference is built
   only from first-reported values of the same concept in both parts. Its known date is the later of the two first-filed dates, and
   its accession is the later one. `capex_source` is `reported` or `ytd_difference`.
5. **Columns added to `fin_periods`** (all from first-reported values; USD; payments positive):
   `capex_first_reported`, `capex_concept`, `capex_first_accn`, `capex_first_filed_date`, `capex_source`, `capex_concept_suspect`,
   `capex_status` (`resolved` | `unresolvable` | null when `period_status` is not `ok`), `capex_reason`, `known_date_capex`,
   `capex_yoy`, `known_date_capex_yoy`. `as_of` gets two field groups: `known_date_capex` (the value, its concept, accession, filed
   date and source) and `known_date_capex_yoy`.
6. **Unresolvable, never imputed** (`capex_reason`): `no_capex_concept`; `negative_value` (a first-reported value below 0);
   `negative_derived_quarter` (a difference below 0: a restatement or a change of concept between the parts);
   `concept_changed_within_year` (the parts use different concepts).
7. **Gates of the run** (stage `qc`; evidence files in `qc/`):
   - G1 coverage: companies with at least one resolved FY capex value since 2016 among the published companies, written next to the
     survey's 331 of 350. The owner sets the floor in `config/expectations.yaml` (proposal: the run stops below 300).
   - G2 counts by `capex_reason`, and the list of suspect periods by company. The owner sets the share above which the run stops
     (proposal: unresolvable reasons other than `no_capex_concept` above 2 % of the `ok` periods with a capex fact).
   - G3 `--compare-with proc_20261104_r1`: every column that existed before is identical, except the rows ADR-0030's gate 2 lists
     (the R2 revenue guard).
   - Unit tests with synthetic facts for every item above, offline.

## Consequences

- `fin_periods` grows by additive columns. Readers that select columns by name are unaffected. The contract table in
  `src/process/README.md` and `docs/architecture.md` is updated in the code PR. The new run id is the M4-14.1 run.
- M4-14.2 (the capex rule in `src/resolve`) reads `capex_first_reported` through `as_of` and maps `capex_concept_suspect` and the
  unresolvable reasons to `indeterminate`.
- Banks, insurers and mortgage REITs keep no capex values, so their capex claims are `indeterminate` (`no_capex_concept`).
- Capex claims whose guidance includes acquisitions, software or leases may be compared with a narrower cash-flow line. That is a
  resolver concern (M4-14.2 spec), not a processed one.
- The code hash of `src/process` changes, so `proc_20261104_r1`'s manifest no longer matches `main`; the run itself is unchanged.

## Rollback plan

Remove the capex columns from stage C and publish a later run under a new id. The run built with them stays published under its own id
(runs are create-only). Labels built on it stay valid for revenue and gross margin.
