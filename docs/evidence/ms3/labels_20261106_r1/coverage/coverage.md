# Label coverage: `labels_20261106_r1`

Input `labels.parquet` sha256 `d95536c6b68bd447ffc7ef7a4a8a9f04e08bb7c261dcbfcacfa12d5c18caf32e`; 210,835 rows, 210,835 forward-looking. Tier is the extractor's `resolvability_tier` (3 direction or level + magnitude + explicit period, 2 direction + period, 1 direction + vague period, 0 otherwise); the M3-01.3 ladder is not built yet. Made by `python -m src.resolve.coverage`.

## Forward-looking rows by metric family and tier (all splits; extractor fields only)

| metric family | 0 | 1 | 2 | 3 | total |
|---|---|---|---|---|---|
| other | 19,625 | 8,476 | 20,455 | 93,659 | 142,215 |
| none | 37,958 | 285 | 1,158 | 1,923 | 41,324 |
| revenue | 792 | 446 | 1,309 | 13,184 | 15,731 |
| capex | 240 | 187 | 1,137 | 7,536 | 9,100 |
| gross_margin | 198 | 124 | 371 | 1,772 | 2,465 |

## Revenue: forward-looking rows by issue year and tier

| issue year | 0 | 1 | 2 | 3 | total |
|---|---|---|---|---|---|
| 2016 | 96 | 54 | 160 | 1,201 | 1,511 |
| 2017 | 60 | 58 | 137 | 1,224 | 1,479 |
| 2018 | 46 | 55 | 119 | 1,253 | 1,473 |
| 2019 | 55 | 54 | 114 | 1,267 | 1,490 |
| 2020 | 121 | 42 | 121 | 817 | 1,101 |
| 2021 | 64 | 43 | 119 | 1,272 | 1,498 |
| 2022 | 62 | 40 | 103 | 1,406 | 1,611 |
| 2023 | 78 | 30 | 113 | 1,212 | 1,433 |
| 2024 | 115 | 27 | 114 | 1,227 | 1,483 |
| 2025 | 68 | 26 | 124 | 1,272 | 1,490 |
| 2026 | 27 | 17 | 85 | 1,033 | 1,162 |

Full metric x year x tier table: `metric_year_tier.csv`. Scored rows outside held-out by metric family: revenue 7,354 rows (4,276 claims).

## Verdicts by reason (development, purged, live)

Held-out rows: 29,287 in total; their verdicts and reasons are not counted here (AGENTS.md 6.6).

| verdict / reason | development | purged | live | total |
|---|---|---|---|---|
| fulfilled / (scored) | 5,320 | 434 | 0 | 5,754 |
| indeterminate / out_of_scope_metric | 167,934 | 0 | 0 | 167,934 |
| indeterminate / non_gaap_basis | 3,108 | 0 | 0 | 3,108 |
| indeterminate / tier_below_3 | 1,793 | 0 | 0 | 1,793 |
| indeterminate / not_yet_reported | 0 | 60 | 535 | 595 |
| indeterminate / target_period_ended_before_t0 | 428 | 0 | 0 | 428 |
| indeterminate / unscorable_by_extractor | 130 | 0 | 0 | 130 |
| indeterminate / revenue_concept_suspect | 57 | 0 | 0 | 57 |
| indeterminate / basis_unclear | 41 | 0 | 0 | 41 |
| indeterminate / half_year_not_mapped_v0 | 35 | 0 | 0 | 35 |
| indeterminate / company_stopped_reporting | 24 | 0 | 0 | 24 |
| indeterminate / target_period_ambiguous | 15 | 0 | 0 | 15 |
| indeterminate / unit_not_supported_v0 | 12 | 0 | 0 | 12 |
| indeterminate / base_fact_missing | 10 | 0 | 0 | 10 |
| indeterminate / fact_missing | 10 | 0 | 0 | 10 |
| indeterminate / comparison_not_supported_v0 | 2 | 0 | 0 | 2 |
| not_fulfilled / (scored) | 1,437 | 163 | 0 | 1,600 |

## Guidance that cannot be falsified, per company

Share of a company's forward-looking rows that are tier 0 or marked unscorable by the extractor. Companies with forward-looking rows: 339; quartiles of the share: 18.5%, 31.8%, 51.6%. Companies without rows: 11.

| company group | companies | forward_looking | cannot_falsify | scored | share_cannot_falsify |
|---|---|---|---|---|---|
| added_300 | 289 | 165,520 | 45,500 | 5,334 | 27.5% |
| original_50 | 50 | 45,315 | 13,444 | 2,020 | 29.7% |

Highest shares among companies with at least 20 forward-looking rows:

| ticker | forward_looking | cannot_falsify | share_cannot_falsify | scored_outside_heldout |
|---|---|---|---|---|
| FCSC | 302 | 293 | 97.0% | 0 |
| ZIOP | 618 | 581 | 94.0% | 0 |
| CXDC | 157 | 147 | 93.6% | 0 |
| IMMU | 140 | 129 | 92.1% | 0 |
| TBNK | 27 | 24 | 88.9% | 0 |
| TCON | 1,053 | 919 | 87.3% | 0 |
| CHCT | 329 | 286 | 86.9% | 0 |
| WHG | 36 | 30 | 83.3% | 0 |
| CARA | 758 | 627 | 82.7% | 0 |
| DMTX | 142 | 117 | 82.4% | 0 |

Every company: `per_company.csv` (`share_scored` = scored rows / forward-looking rows, both outside held-out).
