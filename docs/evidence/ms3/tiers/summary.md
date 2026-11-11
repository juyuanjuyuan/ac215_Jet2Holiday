# Directional predicate over `labels_20261106_r1` (direction_v1, ADR-0027 proposed)

Revenue propositions 15,731; development rows 12,447. Held-out and live rows are not counted here (AGENTS.md 6.6); purged rows (632) are left out. Rows, not de-duplicated claims.

## Development rows by tier and directional verdict

| tier | fulfilled | not fulfilled | indeterminate | fulfilled share of scored |
|---|---|---|---|---|
| 0 | 0 | 0 | 697 | n/a |
| 1 | 134 | 46 | 204 | 0.744 (n=180) |
| 2 | 374 | 123 | 529 | 0.753 (n=497) |
| 3 | 5,614 | 599 | 4,127 | 0.904 (n=6,213) |

## Development rows not scored, by reason and tier

| reason | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| base_fact_missing | 0 | 0 | 2 | 10 |
| basis_unclear | 6 | 5 | 8 | 22 |
| company_stopped_reporting | 0 | 0 | 0 | 15 |
| comparison_not_directional | 0 | 1 | 11 | 0 |
| comparison_not_supported_v0 | 0 | 0 | 0 | 2 |
| half_year_not_mapped_v0 | 0 | 0 | 57 | 34 |
| implied_direction_unknown | 0 | 0 | 0 | 665 |
| no_direction | 0 | 18 | 63 | 0 |
| non_gaap_basis | 113 | 116 | 159 | 2,720 |
| revenue_concept_suspect | 0 | 2 | 3 | 43 |
| second_order_claim | 0 | 33 | 14 | 34 |
| target_period_ambiguous | 0 | 5 | 0 | 13 |
| target_period_ended_before_t0 | 0 | 0 | 9 | 427 |
| tier_0 | 578 | 0 | 0 | 0 |
| unit_not_supported_v0 | 0 | 0 | 0 | 12 |
| unscorable_by_extractor | 0 | 0 | 203 | 130 |
| window_incomplete | 0 | 24 | 0 | 0 |

## Tiers 1-2, development rows by the extractor's unscorable_reason

| unscorable_reason | 1 | 2 |
|---|---|---|
| (none) | 0 | 648 |
| no_comparison_base | 0 | 140 |
| no_direction_or_magnitude | 0 | 9 |
| no_target_period | 268 | 44 |
| non_gaap_basis | 116 | 159 |
| other | 0 | 26 |

## Tier 3: rule v0 verdict vs directional verdict, development rows scored by both

| v0 \ direction | fulfilled | not_fulfilled |
|---|---|---|
| fulfilled | 4,692 | 242 |
| not_fulfilled | 922 | 357 |
