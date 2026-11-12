# ADR-0033: Gross-margin rule (resolver v1, M3-01.4)

- Status: accepted 2026-11-12 (the rule spec ADR-0029 gate 1 asks for, reviewed before code)
- Date: 2026-11-12
- Raised by: ewu18, M3-01.4 (`docs/worklog/ewu18/1112.md` "M3-01.4: gross-margin rule spec (ADR-0033, proposed) before code")
- Decided by: ewu18 (M3-01 owner), 2026-11-12: all five review points accepted
- Related: ADR-0029 (D6: gross margin second, basis `GAAP` or `unclear`), ADR-0012 (rule v0, revenue), ADR-0023 (label store schema),
  ADR-0027 (directional predicate, proposed), ADR-0028 (predictor models revenue `level` and `yoy_pct` only), ADR-0030 (D7 revenue guard)

## Context
- `processed/fin_periods.parquet` already carries, per company and fiscal period (FY, Q, H1 and 9M YTD; Q4 = FY minus 9M):
  `gp_first_reported` (gross profit, first reported), `gross_margin` (= gross profit / the revenue of the same accession, a ratio such as
  0.3497), `gm_source` (`GrossProfit` or `Revenue-Cost`), `gm_concept`, `gm_first_accn`, `known_date_gm`; `gm_yoy_delta` and
  `gm_qoq_delta` (ratio points) with `known_date_gm_yoy` / `known_date_gm_qoq`; `gm_status` / `gm_reason` (`no_cost_concept`,
  `partial_cost_only`, `concept_discontinued_after_YYYY`, `gap_within_resolvable_range`). `xbrl.as_of` returns these field groups point
  in time.
- Claim forms seen (repository sample, 61 gross-margin records; 80 development sentences of the D6 sheet): a margin level in percent
  ("between 37.5% and 38.0%", "approximately 38 percent"), a margin change in basis points ("at least 100 bps improvement", "80-130 basis
  points"), gross profit in dollars ("270 - 280") or its growth in percent ("Year over year growth - Gross profit 13% | 18%"), and
  direction only ("expect gross margin in 2019 will increase", "flat to slightly improved"). Extractor units: `pct` for levels, `bps` for
  changes (its rules write a 4-6 point change as 400-600 bps), `usd` for gross profit.

## Decision (proposed)
1. **Scope (checked in this order; the first failing check is the `reason`).** As rule v0, with family `gross_margin`: forward-looking;
   family `gross_margin`; basis `GAAP` or `unclear` (`non_gaap_basis` otherwise; ADR-0029 item b); tier 3 for this rule (tiers 1-2 go to
   the directional predicate of ADR-0027 once accepted; `tier_below_3` here); no extractor `unscorable_reason`; a usable target period
   (`FYyyyy` or `FYyyyyQn`; half years `half_year_not_mapped_v0`); **not a segment or product margin**: a sentence naming a segment,
   division, or a product / services / hardware / software gross margin gets `segment_metric` (consolidated facts cannot check it; a
   keyword hint, its pattern versioned in the code).
2. **Quantities** (comparison, unit -> quantity, realized value on the claim's scale):

   | comparison | unit | quantity | realized |
   |---|---|---|---|
   | `level` | `pct` | `gm_level_pct` | `gross_margin` x 100 |
   | `yoy` | `bps` | `gm_yoy_bps` | `gm_yoy_delta` x 10,000 |
   | `qoq` / `sequential` (quarters only) | `bps` | `gm_qoq_bps` | `gm_qoq_delta` x 10,000 |
   | `level` | `usd` | `gp_level_usd` | `gp_first_reported` |
   | `yoy` | `pct`, sentence names gross profit, not margin | `gp_yoy_pct` | (gross profit / prior-year gross profit - 1) x 100 |

   Any other pair (for example `yoy` + `pct` on a margin sentence, which could mean points or percent) is `unit_not_supported_v1`. A `yoy`
   claim whose stated base is not the prior year is `base_period_not_prior_year`, as in v0.
3. **Periods and point in time.** As rule v0: the target row by fiscal year, quarter and period type (Q4 = the derived FY minus 9M row);
   the row is re-read with `xbrl.as_of(fin, cik, resolved_at)`; `resolved_at` is `known_date_gm` (levels), `known_date_gm_yoy` /
   `known_date_gm_qoq` (changes) or the later of the two gross-profit dates (`gp_yoy_pct`). A verdict needs `period_end > t0_date` and
   `resolved_at > t0_date` (`target_period_ended_before_t0`, `outcome_known_at_t0` otherwise).
4. **Signs and predicate.** As rule v0: changes and growth written as positive numbers with direction `decrease` ("down 50 to 100 bps")
   are negated (-100 .. -50) and `>=` / `<=` swap; levels are taken as written. `between` and `=`: fulfilled iff realized >= low; `>=`:
   realized >= value; `<=`: realized <= value. `within_range` and `above_high` are diagnostics.
5. **Point tolerance (`=` only).** Margin level and margin change: 0.5 percentage point (0.5 on `gm_level_pct`, 50 on the bps scales);
   gross profit in dollars: 1 % of the amount; gross-profit growth: 0.5 point. The same allowances as v0's growth and dollar claims.
6. **No outcome.** `gm_status = unresolvable` gives `gm_unresolvable` (the row keeps `gm_reason`); otherwise v0's reasons
   (`company_stopped_reporting`, `not_yet_reported`, `fact_missing`, `base_fact_missing`, `target_period_ambiguous`). If the period's
   revenue is `revenue_concept_suspect`, the margin's denominator is suspect too: `revenue_concept_suspect`.
7. **Output.** The resolver v0 columns keep their meaning for revenue. Gross-margin rows carry `quantity` from the table above (never
   `level` or `yoy_pct`, so the predictor counts them and does not model them, ADR-0028), `realized`, and two new columns `target_value`
   and `base_value` (the target and comparison period's margin, gross profit or ratio as used); `target_revenue` and `base_revenue` stay
   null. `rule_version` `resolve_v1`. These are added columns of the next label store schema (stated in its ADR, ADR-0023's rule).
8. **Tests (offline, before any run).** Each quantity on synthetic rows; a decrease change negated; point tolerance; Q4 derived; as-of
   cut (a later restatement never enters); `gm_unresolvable`, `segment_metric`, `unit_not_supported_v1`; revenue rows identical to rule v0
   (byte-identical label build on the repository sample for revenue rows).

## Points for the review
1. One-sided "at least the low end" for margins, as for revenue: a margin above a guided range counts as met.
2. A 0.5-point allowance on "approximately X%" margins.
3. Gross profit in dollars and its growth are scored under this family (they use the same `processed/` columns).
4. The segment / product keyword hint (it will miss some and catch a few consolidated sentences).
5. `yoy` + `pct` on a margin sentence is left unscored rather than guessed as points.

## Consequences
- Gross-margin verdicts reach consumers only in a new label run under the next schema version; `labels_20261106_r1` is unchanged.
- The denominator of `gross_margin` is the revenue of the same accession, which the D7 guard (ADR-0030) does not change; the suspect-revenue
  check of item 6 keeps a partial denominator out.

## Rollback plan
Drop the family from the resolver's scope; a later label run without it gets a new run id. Published label runs are unchanged.

## Review notes (2026-11-12)
- Point 5 checked on the development records (tier 3, basis not non-GAAP, t0 before 2025): of 895 gross-margin rows, `level`+`pct` 710,
  `yoy`+`bps` 115, `yoy`+`pct` on a gross-profit sentence 31, `level`+`usd` 14, `qoq`+`bps` 3 (873 with a quantity); `unspecified`
  comparisons 18 and other pairs 4 are not scored; point 5 leaves out 1 row.
