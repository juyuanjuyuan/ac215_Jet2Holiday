# ADR-0027: A common directional predicate across resolvability tiers (revenue)

- Status: accepted 2026-11-12, for resolver reporting, the track record and as training data for the outcome predictor (the predict
  owner agrees)
- Date: 2026-11-10
- Raised by: ewu18, in `docs/worklog/ewu18/1110.md` (entry "M3-01.3"); plan task M3-01.3
- Decided by: longtimenos (predict owner), 2026-11-12, including the use of `dir_verdict` as training data (`docs/worklog/longtimenos/1112.md`)
- Related: `docs/requirements/proposal-detailed-2026-09-24.md` (Path 1, the resolvability ladder); ADR-0012 (rule v0); ADR-0023 (label
  store); ADR-0007 (proposed on an unmerged branch; its "tiers" are claim-scope tiers, a different idea)

## Context
Rule v0 scores revenue claims of tier 3 only (direction or level + magnitude + explicit period) on their magnitude. The detailed
proposal's selection-bias Path 1 asks for a resolvability ladder: score every tier on the same, weaker test, so that a fulfilment rate
falling with specificity can be seen and extrapolated to the unscored tail. Tier 3 judged on its magnitude and tier 2 on its direction
would not be comparable.

Three facts shape the rule:
1. Tier-2 revenue claims often speak of the growth **rate** ("we expect our net sales growth rate to decelerate in Q3 2021";
   5 of 12 tier-2 revenue records in `data/sample`). The extraction schema has no field for a second-order claim, and the record's
   `direction` then refers to the rate, not to revenue. Scoring such a claim on revenue's direction would judge a different statement.
2. Tier-3 level guidance ("revenue between $60 and $62 billion") states no direction; it implies one against the same period a year
   earlier.
3. Tier 1 has a vague period ("over the coming year"), so a window must be declared in advance.

## Options
1. **Direction-only verdict next to rule v0, with stated exclusions (this ADR).**
2. Replace rule v0's magnitude verdict by the directional one for every tier. Loses the stronger test where it exists.
3. Score tiers 1-2 with an LLM reading the sentence and the later outcome. A judge without a fixed rule; not checkable.

## Decision (proposed)
Option 1, rule `direction_v1`, `src/resolve/tiers.py`. A second verdict, `dir_verdict`, next to rule v0's; the label store keeps both
when resolver v1 adds it (`label_store_v2`).

1. **Scope:** forward-looking, revenue, GAAP basis, tier 1-3, no extractor `unscorable_reason` except the one that names what the tier
   lacks by definition (tier 2: `no_direction_or_magnitude`; tier 1: that or `no_target_period`, since the window replaces the period),
   and **not a second-order claim**: a
   sentence matching `SECOND_ORDER` (growth rate, rate or pace of growth, accelerate, decelerate, slower / slowing, growth to moderate)
   is left out with reason `second_order_claim`. The pattern is crude on purpose and visible; M3-01.9's tier-2 stratum measures what it
   misses.
2. **Direction:** tier 3 growth claims, the sign of the signed guidance midpoint (rule v0's signed bounds; a stated direction that
   disagrees stops the claim); tier 3 level claims, implied by the midpoint against the same period a year earlier **as first reported
   and public at t0** (inside the flat band: flat); tiers 1-2, the stated direction (`increase`, `decrease`, `flat`).
3. **Comparison:** tier 2 needs `yoy`, or `qoq` / `sequential` for a quarter; tier 1 takes `yoy` or `unspecified`; others stop with
   `comparison_not_directional`.
4. **Realized quantity**, first-reported values, point in time as in rule v0: the target period's yoy (or qoq) growth; for tier 1, the
   growth of the sum of the **first four fiscal quarters ending after t0** over the four quarters before them (`WINDOW_QUARTERS = 4`),
   public at the latest of the window's known dates.
5. **Predicate:** increase -> growth > 0; decrease -> growth < 0; flat -> |growth| <= **2 percentage points** (`FLAT_BAND_PCT`).
6. **Use:** the ladder (fulfilment by tier) is reported on development rows only; held-out directional verdicts are not counted before
   the final evaluation. `dir_verdict` is **not** a label for the outcome predictor until the team decides so separately.

Parameters for the team to confirm or change: the 4-quarter window, the 2-point flat band, the second-order pattern, and the use of
implied direction for level guidance.

## Consequences
- Tier 3 gets two verdicts; a claim can meet its range and miss the direction (guided down, came in down less than the range but still
  up), or the reverse. The ladder compares tiers on `dir_verdict` only.
- Coverage of tier 1-2 revenue claims stays small: many are second-order or carry an extractor `unscorable_reason`.
- A schema change (a `rate_of` or `second_order` field in the extraction) would replace the pattern in a later extraction version.

## Rollback plan
Nothing reads `dir_verdict` yet. Rolling back means not adding it to the label store; rule v0 is unchanged.

## Amendments
- 2026-11-12 (longtimenos, predict owner): `dir_verdict` may be used as training data for the outcome predictor. This is the separate
  decision that item 6 leaves open; how it is used is the M4-01 owner's design, with every variant reported.
- 2026-11-12 (ewu18, M3-01 owner; `docs/worklog/ewu18/1112.md`, entry "M3-01.3: directional columns"): the directional verdict goes into
  the label store as schema **`label_store_v4`** (v3 of ADR-0022 plus, in this order, the `tiers.py` columns `dir_rule_version`,
  `extractor_unscorable`, `dir_verdict`, `dir_reason`, `dir_direction`, `dir_direction_source`, `dir_quantity`, `dir_window`,
  `dir_realized`, `dir_resolved_at`; then `dir_verdict_without_withdrawal`, `dir_resolved_at_without_withdrawal`, `dir_withdrawn_at`,
  `dir_withdrawal_accession`, `dir_withdrawal_sent_id`; then `dir_split`), not v2 as the Decision first said.
  - **Withdrawals apply to `dir_verdict` too**, by ADR-0022 item 3 with the directional verdict, reason and outcome date (ewu18's
    decision, following ADR-0035's "every binary label"): a tier 1-2 claim, whose main verdict is never scored, can be withdrawn on its
    directional verdict. A tier-1 claim has no target period, so only a withdrawal that names no period reaches it.
  - **`dir_split`** is the shared split computed from `dir_resolved_at` and `dir_reason`; a reader that uses `dir_verdict` reads with
    `split.read_split(..., resolved_col="dir_resolved_at", reason_col="dir_reason")`, so a development claim whose directional outcome
    was public from 2025-01-01 on is purged. `split` stays the main verdict's.
  - Item 1's measurement by M3-01.9 does not happen: M3-01.9 was cut (no human checks, 2026-11-12).
