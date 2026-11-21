# ADR-0045: Capex rule (rule `resolve_v4`): first-reported capex, ADR-0012's predicate, `capex_*` quantities

- Status: proposed by longtimenos (agent session), 2026-11-20; the M4-14.3 label run uses it; the team confirms
- Date: 2026-11-20
- Raised by: longtimenos, plan task M4-14.2 (`docs/worklog/longtimenos/1120.md`, "M4-14.2: the capex rule")
- Decided by: not yet (proposed). Writing and coding it was approved by longtimenos on 2026-11-20, after asking the M4-14 owner (ewu18).
- Related: ADR-0029 item c (capex third), ADR-0044 (the capex columns), ADR-0012 (rule v0's predicate and tolerances), ADR-0033 (the
  gross-margin rule, same structure), ADR-0027 (directional predicate), ADR-0028 (the predictor models `level` and `yoy_pct` only),
  ADR-0042 (`label_store_v5`), ADR-0022 and ADR-0035 (withdrawals)

## Context
- ADR-0029 item c makes capex the third scored family once a processed run has a capex column. ADR-0044 defines that column: the
  first-reported cash-flow capex of each `fin_periods` row, Q2-Q4 from year-to-date differences, a suspect flag, five unresolvable
  reasons. ADR-0029's gate 1 asks for the rule as a written spec before code.
- Development rows of `labels_20261120_r5`, read through `split.read_split(..., "development")`, with the sentences of their extraction
  records (2026-11-20):
  - 7,714 capex rows, all XBRL `indeterminate` (`out_of_scope_metric`).
  - Tier 3, basis GAAP (5,549) or unclear (11), forward-looking: 5,560 rows.
    - Level usd: 5,288 (`between` 2,589, `=` 2,579, `<=` 96, `>=` 24).
    - Level pct: 119, and every one names revenue or sales ("approximately 8% of sales").
    - Yoy pct 45, yoy usd 45, comparison unspecified 63.
    - Targets: FY 5,466, quarters 73, half years 21.
  - 80 level usd rows (18 companies) are written with the cash-flow sign ("Purchases of property, plant and equipment | ($1.8 to
    $2.0)"). All are `=` or `between`; no range crosses zero.
  - 112 of the 5,560 rows (20 companies) name another measure than the cash-flow purchases of PP&E: "net capital expenditures", "net
    capital budget", "capital expenditures, net", "net of proceeds" or "net of ... reimbursements", "including those financed under
    capital leases", "including principal payments on finance leases", "including capitalized software", "including acquisitions".
    Two of them have an extractor `unscorable_reason`, which is checked first.
  - Read one by one, 18 of the 45 yoy usd rows state the new level, not a change ("will increase to approximately $400 million",
    "near last year's level of $23.3 million").
  - Tiers 1-2 with basis GAAP or unclear: 1,090 rows, of which 295 tier-2 rows state a yoy direction (143 increase, 92 decrease, 60 flat).
  - 8 capex rows carry a verdict source other than XBRL: 6 tier-0 rows decided by M4-13 (`sec_filing_text` 5, `web` 1) and 2 non-GAAP
    tier-3 rows of M4-12 (`company_release`, both `indeterminate`).
- No processed run with the capex columns exists yet (M4-14.1 builds `proc_20261120_r1`), so no capex verdict has been computed on real
  data.

## Options
1. **ADR-0012's predicate and tolerances (chosen).** A guided level is met when the realized value reaches its low end, and a `<=` claim
   when it stays at or below the cap. Every magnitude verdict in the label store then reads the same way.
2. A two-sided test ("spent within the range"; a point within a band on both sides). Capex has no side that is better, so this reads
   guidance as a plan to hit. But the band would be a new parameter with no capex facts to set it from (ADR-0012 set its tolerances on
   development outcomes), and the predictor's threshold (`src/predict/dataset.py` `threshold`) assumes one side. The two-sided reading
   is still in the table: `within_range` and `above_high` are on every scored row.
3. Also score direction-only capex claims (tiers 1-2) with ADR-0027's predicate now: see item 7.

## Decision
Option 1. Code: `src/resolve/rule_capex.py` (`resolve_capex`); builder flag `label_store.py build --schema label_store_v5 ... --capex-rule`.

1. **Scope**, checked in this order; the first failing check is the `reason`.
   - Forward-looking (`not_forward_looking`); family `capex` (`out_of_scope_metric`).
   - Basis `GAAP` or `unclear`, as for gross margin (ADR-0029 b): `non_gaap_basis`, `basis_unclear`.
   - Tier 3 (`tier_below_3`); no extractor `unscorable_reason` (`unscorable_by_extractor`).
   - Not a segment: "segment" or "division" in the sentence is `segment_metric` (ADR-0033's hint).
   - The cash-flow definition: a sentence matching `DEFINITION_RX` is `capex_definition_not_supported`. The pattern matches net capex
     or net capital, ", net", "net of", capital or finance leases, software, and "including ... acquisitions". It is crude on purpose and
     versioned in the code. Non-GAAP claims and these company-defined (operational) measures are logged with their reason, never scored.
2. **Target period**: rule v0's. `FYyyyy` is the FY row; `FYyyyyQn` is the quarter row, with Q4 = FY - 9M. Half years are
   `half_year_not_mapped_v0`.
3. **Fact**: ADR-0044's `capex_first_reported` on that row (first reported; Q2 and Q3 reported or a year-to-date difference, Q4 = FY -
   9M, one concept in both parts). It is read through `xbrl.as_of(fin, cik, resolved_at)`. No imputation, no sum of concepts, no
   restated value.
4. **Signs.** Capex is a positive amount spent (ADR-0044 item 5). A negative first-reported value is `negative_value` in `processed/` and
   never reaches the rule.
   - A level guided with the cash-flow sign (every number <= 0, at least one < 0) is negated: (1.8) to (2.0) becomes 1.8 to 2.0.
   - With `>=` or `<=`, or a range across zero, the intended side is unclear: `capex_sign_ambiguous` (no development row).
   - A level whose low end is zero (`=`, `between`, `>=`) is `capex_zero_amount`: capex is never negative, so the test could not fail
     (2 development rows).
   - Growth: rule v0's signs. A decrease written as positive numbers is negated, and `>=` / `<=` swap.
5. **Quantities** (new values, ADR-0028), the realized value and its date:

   | comparison, unit | quantity | realized | `resolved_at` |
   |---|---|---|---|
   | level, usd | `capex_level_usd` | `capex_first_reported` | `known_date_capex` |
   | yoy, pct | `capex_yoy_pct` | `capex_yoy` x 100 (null across a change of concept or a suspect year, ADR-0044) | `known_date_capex_yoy` |
   | level, pct, the sentence names revenue or sales | `capex_to_revenue_pct` | capex / `revenue_first_reported` of the same row x 100 | the later of `known_date_capex` and `known_date_revenue` |

   - Comparisons other than `level` and `yoy` are `comparison_not_supported_v0`; `processed/` has no first-reported quarter-over-quarter
     capex.
   - Other unit pairs are `capex_unit_not_supported`. This includes yoy usd: 18 of its 45 development rows state a level, and rule v0
     would compare that level with a change in dollars.
   - A yoy claim whose stated base is not the prior year is `base_period_not_prior_year`.
   - `resolved_at` moves to the row's revenue known date when that is later, because `as_of` returns a row only once its revenue is public
     (ADR-0044 keys rows by revenue). A claim made when its realized value was already public (the date in the table on or before t0)
     is `outcome_known_at_t0`. A verdict needs `period_end > t0` and `resolved_at > t0`.
6. **Predicate and tolerance**: ADR-0012's, unchanged.
   - `between` and `=`: realized >= the low end; `>=`: realized >= value; `<=`: realized <= value. Equality counts as met.
   - Point tolerance, `=` only: 1 % of the amount for `capex_level_usd`; 0.5 point for `capex_yoy_pct` and `capex_to_revenue_pct`.
   - Why ADR-0012's: base rates per family then mean the same thing, and no capex-specific value can be set from development outcomes yet.
   - A capex above the guided range is fulfilled and has `above_high` true.
7. **Directional predicate (ADR-0027): not in this rule.** Capex rows keep `dir_verdict` `indeterminate` (`out_of_scope_metric`). Reasons:
   - `tiers.py` is revenue-specific in every step: growth columns, suspect flag, known dates, the window and the implied direction. A
     capex version would be a new `dir_rule_version`, carried by every row of a build that uses it.
   - Its parameters were set for revenue and left to the team (ADR-0027): the 2-point flat band and the 4-quarter window. Guided capex
     changes are mostly 10 % to 50 % in development, so "similar to last year" needs a capex band of its own.
   - `processed/` has no first-reported quarter-over-quarter capex.

   A directional capex rule, with a band the team sets, is open.
8. **No outcome**:
   - `capex_not_in_processed_run`: a processed run built before ADR-0044 (the builder stops instead).
   - `capex_concept_suspect`: ADR-0044 item 2; for `capex_yoy_pct` also when the prior year is suspect.
   - ADR-0044 item 6, one reason each: `capex_no_concept`, `capex_negative_value`, `capex_negative_derived_quarter`,
     `capex_concept_changed_within_year`, `capex_ytd_part_missing`.
   - `capex_concept_changed`: the two years of a yoy claim use different concepts.
   - `base_fact_missing`: no usable prior year, or no positive revenue for `capex_to_revenue_pct`.
   - `revenue_concept_suspect`: `as_of` does not return the period (D7).
   - Rule v0's: `company_unknown`, `company_stopped_reporting`, `not_yet_reported`, `fact_missing`, `target_period_ambiguous`,
     `target_period_ended_before_t0`, `outcome_known_at_t0`.
9. **Label store.** `--capex-rule` builds rule `resolve_v4`: `resolve_v3` with capex claims resolved by `rule_capex` (in
   `run.resolve_all`: capex by `rule_capex`, gross margin by `rule_gm`, the rest by rule v0).
   - No new column, so the schema stays `label_store_v5`.
   - Capex rows fill `quantity`, the signed bounds, `realized`, `target_value` (the period's capex) and `fact_accession`
     (`capex_first_accn`). `base_value` is the prior year's capex (`capex_yoy_pct`). `target_revenue` is the denominator of
     `capex_to_revenue_pct`. `verdict_source` is `xbrl`.
   - The manifest gets a `capex` block, and `counts.md` a section.
   - Without the flag, a v5 build is `resolve_v3`, byte for byte as before.
   - STOP: the flag with another schema, or a processed run without ADR-0044's columns.

## Consequences
- **What consumers see in a run built with the flag:**
  - `rule_version` is `resolve_v4` on every row.
  - Capex rows can be `fulfilled` or `not_fulfilled`, or open (`not_yet_reported`, so `purged` or `live`). Withdrawals reach them
    (ADR-0022, ADR-0035).
  - Their `indeterminate` reasons are the capex ones instead of `out_of_scope_metric`. `claim_key` is set once a quantity is.
  - Every other row is identical in every other column (tested).
- **Predictor**: capex quantities are counted, not modelled. `src/predict/dataset.py` keeps only claims whose `quantity` is in
  `data.NUMERIC_QUANTITIES = ("level", "yoy_pct")` (`data.py` line 24; development line 112, live line 136). The placeholder logistic
  model of `train.py` (kept for the M3-03 tests) takes every scored claim, with feature `q_other`, as it already does for gross margin.
  M4-15 decides whether capex is modelled.
- **M4-12 and M4-13**: their capex rows are non-GAAP or tier 0. The rule never decides those (tested), so the builder's STOP on a
  replaced decided XBRL verdict cannot fire. Their `reason_xbrl` becomes `non_gaap_basis` or `tier_below_3`.
- **Before facts** (development rows of `labels_20261120_r5`): 5,316 of the 7,714 capex rows reach the fact, at 170 companies:
  `capex_level_usd` 5,153, `capex_to_revenue_pct` 118, `capex_yoy_pct` 45. The rest stop at `tier_below_3` 1,292, `non_gaap_basis`
  862, `capex_definition_not_supported` 110, `unscorable_by_extractor` 63, `capex_unit_not_supported` 45, `half_year_not_mapped_v0` 20,
  `comparison_not_supported_v0` 3, `capex_zero_amount` 2, `segment_metric` 1. How many are scored depends on the processed run
  (M4-14.3).
- **On `proc_20261120_r1`** (M4-14.3, `labels_20261120_r6`, development): 4,240 capex rows scored from XBRL, 1,852 fulfilled
  (43.7 %) and 2,388 not fulfilled. 1,076 of the fulfilled spent above the guided range; 715 of the 4,240 (16.9 %) are within it.
  longtimenos kept option 1 after these numbers (2026-11-20).
- **Not handled or not measured:**
  - The definition pattern's precision: its development hits were read by the agent only. It also misses subsets the sentence
    does not name.
  - 2 of the 45 development yoy pct rows compare with an earlier plan, not the prior year. Their extracted base is the prior year, so
    they are scored.
  - No person checks a verdict (ADR-0029 amendment).
- **`check.py`**: capex quantities are outside its plausibility units, so `check.py labels` counts them under "plausibility not checked".

## Rollback plan
Build without `--capex-rule`: rule `resolve_v3`, byte for byte the code before this rule. A published `resolve_v4` run stays
(create-only); a later run without capex verdicts gets a new run id.
