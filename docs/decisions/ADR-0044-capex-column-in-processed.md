# ADR-0044: capex in `processed/fin_periods`: concepts, quarters from year-to-date values, columns and gates

- Status: proposed. Accepted on the approval of this ADR's PR by the `src/process` owner (juyuanjuyuan); ADR-0029 item c makes the
  concept list, the column names and the gates his.
- Date: 2026-11-20
- Raised by: ewu18 (M4-14 owner), `docs/worklog/ewu18/1120.md`, plan M4-14.1
- Decided by: juyuanjuyuan, review of PR #184 on 2026-11-20 (items 1, 3, 4, 5 agreed; items 2, 6, 7 and additions to 4 and 5 are his
  decisions, written in below). His approval of the PR is the record.
- Related: ADR-0029 (D6, item c: capex third, in the next processed run), ADR-0030 (D7, the R2 revenue guard in the same run),
  ADR-0012 (`revenue_concept_suspect` -> `indeterminate`, the pattern reused here), ADR-0027 (the directional predicate), ADR-0017,
  M4-14.2 (the capex resolver rule, which reads these columns)

## Context

- `processed/` has no capex column, so capex claims cannot be resolved (ADR-0029). The count study found 2,353 tier-3 capex sentences
  at 180 companies.
- Two sources of evidence, both over the newest companyfacts snapshot of all 350 companies, facts first filed from 2016-01-01:
  - the concept survey, `python -m src.process.qc_capex_survey --fetch`, 2026-11-20 (`docs/evidence/ms4/capex_survey/`; 1.08 GB read,
    metered);
  - the owner's simulation of items 2, 4, 6 and 7 in his review of PR #184 (script in the review). It takes FY values from annual
    reports only, groups periods by their year-to-date start, and joins to the FY revenue rows of `proc_20261104_r1`. It approximates
    stage C and is not the stage C code.
- Concepts (survey):
  - 338 companies report at least one of the four priority concepts (item 1).
  - 26 companies change concept between years (35 switches, 22 between PP&E and ProductiveAssets).
  - About half of the companies without a pick since 2016 are banks, insurers and mortgage REITs with no capex concept at all (BAC,
    PNC, PRU, LNC, NLY, ORC, ...).
  - `CapitalExpendituresIncurredButNotYetPaid` (159 companies) is a non-cash supplemental disclosure, not a payment.
  - The survey's per-year pick counts (`fy_picks`, `summary.json` `fy_pick_counts`) also count 12-month columns of 10-Qs, which are
    trailing-twelve-month values and not fiscal years (AMZN: 47). Use the simulation's numbers below for periods.
- Periods (simulation):
  - Year-to-date reporting dominates. Q2: 2,417 periods derived as H1 - Q1, 229 reported as a single quarter. Q3: 2,323 derived as
    9M - H1, 224 reported. So Q2 and Q3, not only Q4, must be built from differences.
  - Failures of a difference are rare: `negative_derived_quarter` 64 periods (40 companies); `concept_changed_within_year` 74 periods
    (25 companies, 61 of them at Q4, where the 10-K uses another concept than the 10-Qs); `negative_value` 2 periods.
  - A year-to-date or FY value without the smaller part it would be subtracted from: 432 periods (Q2 44, Q3 46, Q4 342). Most of the
    Q4 cases are the first fiscal year at the 2016 window edge, where the 9M value was first filed before 2016-01-01.
- Partial picks (simulation): the ratio of the largest suspect concept to the pick, in the same accession and period:

  | threshold | periods | companies | oil and gas | construction in process | real-estate development | real-estate acquisition |
  |---|---|---|---|---|---|---|
  | >= 0.10 | 358 | 29 | 72/6 | 85/7 | 58/4 | 183/17 |
  | >= 0.25 | 314 | 26 | 70/6 | 76/7 | 45/4 | 163/13 |
  | >= 0.50 | 281 | 23 | 69/5 | 66/7 | 32/2 | 153/12 |
  | > 1.00 | 215 | 21 | 46/5 | 45/5 | 31/2 | 125/12 |

  When the left-out part is r times the pick, the pick is 1 / (1 + r) of the total: r = 0.10 understates capex by 9 %, r = 0.25 by
  20 %, while capex guidance ranges are often about +-5 % wide. "Larger than the pick" never flags PDVW, AAL, ATO or TAST, and flags
  KNDI (median ratio 0.95) and TRNO (0.61) only in some periods.
- `fin_periods` has one row per revenue period (`xbrl.build_company` builds rows from the revenue facts). Capex is added to those rows;
  a capex period without a revenue row is not published. 309 companies of `proc_20261104_r1` have an FY revenue row.

## Options

1. **Cash-flow concepts with a fixed priority per accession, Q2-Q4 from year-to-date differences, a suspect flag** (the decision).
   Same machinery as revenue and gross profit. Risk: a pick that is only part of capex, handled by the flag.
2. Add the oil-and-gas, real-estate and construction concepts to the sum. More complete at some companies, but a sum of concepts is
   company-specific (double counting where a company reports both a total and its parts) and is an imputation the invariants rule out
   ("no imputation", AGENTS.md section 5).
3. FY only (no quarters). Simple, but quarterly claims would be unresolvable and there would be no point-in-time history for
   features. Not chosen; it is what remains if the quarterly gate fails.
4. Suspect only when the other concept is larger than the pick (the first draft). Rejected by the owner: it misses picks that are
   clearly incomplete (table above).

## Decision

1. **Concepts and priority, per accession** (as revenue, `xbrl.REVENUE_CONCEPTS`):
   `PaymentsToAcquirePropertyPlantAndEquipment`, `PaymentsToAcquireProductiveAssets`, `PaymentsForCapitalImprovements`,
   `PaymentsToAcquireOtherPropertyPlantAndEquipment`. The first one the accession reports for the period is used. Never used:
   `CapitalExpendituresIncurredButNotYetPaid` (non-cash), intangible-asset, software, business-acquisition and investment payments.
   No company extension concepts, no sums of concepts.
2. **Suspect concept.** `capex_concept_suspect = true` when, in the same accession and period, the largest concept of
   `CAPEX_SUSPECT_CONCEPTS` is **at least 0.10 x the picked value** (358 periods at 29 companies in the simulation, about 2.7 % of the
   ok capex periods). A flagged period costs an `indeterminate`; a missed one can give a wrong verdict. `CAPEX_SUSPECT_CONCEPTS`:
   - oil and gas: `PaymentsToAcquireOilAndGasProperty`, `PaymentsToAcquireOilAndGasPropertyAndEquipment`,
     `PaymentsToExploreAndDevelopOilAndGasProperties`, `PaymentsToAcquireOilAndGasEquipment`;
   - real-estate development: `PaymentsToDevelopRealEstateAssets`, `PaymentsToAcquireAndDevelopRealEstate`;
   - real-estate acquisition: `PaymentsToAcquireRealEstate`, `PaymentsToAcquireCommercialRealEstate`,
     `PaymentsToAcquireOtherRealEstate`, `PaymentsToAcquireResidentialRealEstate`, `PaymentsToAcquireHeldForSaleRealEstate`,
     `PaymentsToAcquireRealEstateAndRealEstateJointVentures`;
   - construction in process: `PaymentsForConstructionInProcess`.

   The real-estate acquisition concepts stay in the list: at REITs they cost some claims, but at a company like WDAY owned real estate
   is part of capex. The value is kept as the rule dictates and flagged. `as_of` blanks the capex fields of a flagged period (it does
   not drop the row, which is keyed by revenue), and the resolver makes the claim `indeterminate` with reason `capex_concept_suspect`,
   as for revenue (ADR-0012).
3. **Periods.** Capex facts are classified with the same duration classes (`DUR_CLASSES`) and attached to the existing revenue
   period rows by the same start/end tolerances as `merge_equivalent_periods`, clustered on their own. Clustering them together with
   revenue would move revenue's period dates and change the published revenue tables.
4. **Quarters.** Q1 = the reported 3-month value. Q2 = a reported single-quarter value if there is one, else H1 YTD - Q1. Q3 = a
   reported single-quarter value if there is one, else 9M YTD - H1 YTD. Q4 = FY - 9M YTD always, as for revenue. A difference is built
   only from first-reported values of the same concept in both parts. Its known date is the later of the two first-filed dates, and
   its accession is the later one. `capex_source` is `reported` or `ytd_difference`.
   **FY values come only from the fiscal-year row:** a 12-month value in a 10-Q is a trailing-twelve-month column, not an FY, and is
   never used as one. A unit test covers it.
5. **Columns added to `fin_periods`** (all from first-reported values; USD; payments positive):
   `capex_first_reported`, `capex_concept`, `capex_first_accn`, `capex_first_filed_date`, `capex_source`, `capex_concept_suspect`,
   `capex_status` (`resolved` | `unresolvable` | null when `period_status` is not `ok`), `capex_reason`, `known_date_capex`,
   `capex_yoy`, `known_date_capex_yoy`. `capex_yoy` is null when the two years use different concepts (no comparison across
   concepts). `as_of` gets two field groups: `known_date_capex` (the value, its concept, accession, filed date and source) and
   `known_date_capex_yoy`.
6. **Unresolvable, never imputed** (`capex_reason`): `no_capex_concept`; `negative_value` (a first-reported value below 0);
   `negative_derived_quarter` (a difference below 0: a restatement or a change of concept between the parts);
   `concept_changed_within_year` (the parts use different concepts); `ytd_part_missing` (a year-to-date or FY value exists but the
   smaller part it would be subtracted from does not).
7. **Gates of the run** (stage `qc`; evidence files in `qc/`):
   - **G1 coverage, as a share.** Among the published companies with an FY revenue row, at least **92 %** have at least one resolved FY
     capex value since 2016; the run stops below. The simulation gives 297 / 309 = 96.1 %, and losing either of the first two priority
     concepts would trip it. `qc/` records the numerator, the denominator and the survey's 331 of 350.
   - **G2 unresolvable share: at most 2 %** for `negative_value`, `negative_derived_quarter` and `concept_changed_within_year`
     together, as a share of the ok periods with a capex fact; the run stops above. The simulation gives 140 / 13,111 = 1.07 %.
     `ytd_part_missing` is reported but not counted (counted, it would be 572 / 13,111 = 4.4 % and stop the run on the window edge).
     `no_capex_concept` is not counted. `qc/` also lists the suspect periods by company.
   - **G3** `--compare-with proc_20261104_r1`: every column that existed before is identical, except the rows ADR-0030's gate 2 lists
     (the R2 revenue guard).
   - Unit tests with synthetic facts for every item above, offline.

## Consequences

- `fin_periods` grows by additive columns. Readers that select columns by name are unaffected. The contract table in
  `src/process/README.md` and `docs/architecture.md` is updated in the code PR. The new run id is the M4-14.1 run.
- M4-14.2 (the capex rule in `src/resolve`) reads `capex_first_reported` through `as_of` and maps `capex_concept_suspect` and the
  unresolvable reasons to `indeterminate`.
- Banks, insurers and mortgage REITs keep no capex values, so their capex claims are `indeterminate` (`no_capex_concept`).
- About 2.7 % of the ok capex periods are flagged suspect, mostly at REITs, oil-and-gas producers and companies with large
  construction programs; their capex claims are `indeterminate`.
- Capex claims whose guidance includes acquisitions, software or leases may be compared with a narrower cash-flow line. That is a
  resolver concern (M4-14.2 spec), not a processed one.
- The code hash of `src/process` changes, so `proc_20261104_r1`'s manifest no longer matches `main`; the run itself is unchanged.

## Rollback plan

Remove the capex columns from stage C and publish a later run under a new id. The run built with them stays published under its own id
(runs are create-only). Labels built on it stay valid for revenue and gross margin.
