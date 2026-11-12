# MS3 resolvability ladder: revenue fulfilment by tier on one directional predicate (M3-01.3)

- Rule: `direction_v1` (`src/resolve/tiers.py`, ADR-0027 **proposed**; its parameters are for the team to confirm).
- Inputs: label store `labels_20261106_r1` (t0 and split), its extraction records, processed run `proc_20261104_r1`.
- Output: `docs/evidence/ms3/tiers/summary.md` (made by `python -m src.resolve.tiers count`); `directions.parquet` stays local.
- Entry: `docs/worklog/ewu18/1110.md` "M3-01.3".
- **Development rows only.** Held-out and live rows are not counted (AGENTS.md 6.6); purged rows are left out. Counts are rows
  (propositions), not de-duplicated claims.

## Result

| tier | what the claim states | fulfilled | not fulfilled | fulfilled share | 95 % Wilson interval |
|---|---|---|---|---|---|
| 3 | direction or level + magnitude + explicit period | 5,614 | 599 | **90.4 %** | 89.6 - 91.1 % |
| 2 | direction + explicit period | 374 | 123 | **75.3 %** | 71.3 - 78.8 % |
| 1 | direction + vague period (next four fiscal quarters) | 134 | 46 | **74.4 %** | 67.6 - 80.3 % |

Tier 3 is fulfilled on direction far more often than tiers 1-2 (the intervals do not overlap); tiers 1 and 2 cannot be told apart at
these sizes. This is the pattern the detailed proposal's selection-bias Path 1 expects: managers are specific when confident, so a
fulfilment rate computed on tier 3 alone overstates the rate of all guidance.

On the same 6,213 tier-3 rows, rule v0's magnitude test is met by 4,934 (79.4 %); 922 rows miss their range but move in the guided
direction, 242 meet the range (at or above the low end) but move against the implied direction.

## How rows were scored and dropped (development)
- Tier 1: 180 of 384 scored. Dropped mostly as non-GAAP (116), second-order (33, "growth rate to decelerate"), window incomplete (24),
  no direction (18).
- Tier 2: 497 of 1,026 scored. Dropped as extractor-unscorable (203; among all tier-2 rows the extractor's reasons
  are `no_comparison_base` 140, `no_target_period` 44, `other` 26), non-GAAP (159), no direction (63), half-year target (57), second-order (14).
- Tier 3: 6,213 of 10,340 scored. Dropped as non-GAAP (2,720), level guidance whose year-earlier revenue was not public at t0 or not
  found (`implied_direction_unknown`, 665, not yet investigated), target period ended before t0 (427).
- A first run dropped every tier-1 row, because it excluded any extractor `unscorable_reason`, and tier 1 carries `no_target_period` by
  definition; the rule now keeps the reason that names what a tier lacks (ADR-0027 item 1).

## Caveats
1. **Base rate of growth.** Most companies grow most years, so "revenue will increase" is often met by trend alone. The next step is a
   reference: the share of development company-periods with positive yoy revenue growth, per tier's period mix, to see how far each
   tier sits above it.
2. **Rows, not claims.** Restated guidance counts once per filing; de-duplicate with `claim_id` / `lineage_id`
   (`docs/experiments/ms3-label-coverage.md`, `src/resolve/lineage.py`) before quoting a claim-level rate.
3. **Second-order pattern.** A visible regex, not a classifier; what it misses is not measured (the human check of M3-01.9 was cut on 2026-11-12).
4. **Not a label.** `dir_verdict` is not used by the outcome predictor until the team decides so.
