# Label store `labels_20261120_r6`

Processed run `proc_20261120_r1`, rule `resolve_v4`, schema `label_store_v5`, code `b8cd4857ca644d2e5beb1a0b0679cc6372df80cd`.
Rows 210,835; scored 47,399 (7,522 distinct claims). t0: {'t0_same': 210835}.

## Rows by split and verdict

Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).

| split | fulfilled | indeterminate | not_fulfilled | withdrawn | total |
|---|---|---|---|---|---|
| development | 31695 | 134380 | 11762 | 603 | 178440 |
| purged | 1481 | 167 | 922 | 3 | 2573 |
| heldout | - | - | - | - | 28775 |
| live | 0 | 1047 | 0 | 0 | 1047 |

## Scored rows by split and company group (ADR-0020 reporting columns)

| split | company group | scored rows |
|---|---|---|
| development | added_300 | 33373 |
| development | original_50 | 10084 |
| heldout | added_300 | 1123 |
| heldout | original_50 | 416 |
| purged | added_300 | 1933 |
| purged | original_50 | 470 |

## Rows by extraction run

| run | rows |
|---|---|
| ext_doc_v1 | 43236 |
| ext_doc_v1_d25 | 149989 |
| ext_doc_v1_d25b | 17610 |

## Coverage

- universe 350; companies with rows 339, with scored rows 333; without rows 11 (11 still held by the processed run's gates, 0 other); rows outside the universe 0.

## Withdrawals (ADR-0022; counted as not fulfilled downstream, ADR-0035)

- classifier answers 338 ({'ok': 337, 'ungrounded': 1}); withdrawal events 277 in 96 companies, by year {'2016': 9, '2017': 8, '2018': 3, '2019': 4, '2020': 214, '2021': 5, '2022': 7, '2023': 2, '2024': 9, '2025': 15, '2026': 1}, by period scope {'all_open': 57, 'periods': 220}, naming no metric 215
- withdrawn rows outside held-out 606 (held-out rows not counted); by family {'capex': 92, 'gross_margin': 20, 'other': 257, 'revenue': 237}; verdict before the withdrawal {'fulfilled': 198, 'indeterminate': 29, 'not_fulfilled': 379}; by split {'development': 603, 'purged': 3}

## Verdict sources (ADR-0032, ADR-0042; development rows)

- main verdict by source: {'company_release|fulfilled': 10306, 'company_release|indeterminate': 2736, 'company_release|not_fulfilled': 2530, 'sec_filing_text|fulfilled': 13055, 'sec_filing_text|not_fulfilled': 5150, 'sec_filing_text|withdrawn': 603, 'web|fulfilled': 687, 'web|not_fulfilled': 148, 'xbrl|fulfilled': 7647, 'xbrl|indeterminate': 131644, 'xbrl|not_fulfilled': 3934}
- directional verdict by source: {'company_release|fulfilled': 179, 'company_release|indeterminate': 174, 'company_release|not_fulfilled': 76, 'sec_filing_text|withdrawn': 184, 'xbrl|fulfilled': 6107, 'xbrl|indeterminate': 172966, 'xbrl|not_fulfilled': 704}
- run `nongaap_actual_v1_full` (magnitude, verdicts.csv.gz sha256 6835f4ed7960): 8053 claims, 15866 rows (7813 other mentions of the same claims), {'fulfilled': 10398, 'indeterminate': 2736, 'not_fulfilled': 2732}
- run `non_numeric_v3_full` (non_numeric, M4-13, verdicts.csv.gz sha256 ec4b468d8fcd): 37036 statements {'fulfilled': 12123, 'indeterminate': 9204, 'not_fulfilled': 4349, 'open': 344, 'unscorable': 11016}; the 16472 decided ones set 20228 rows (3756 other mentions), by verdict {'fulfilled': 14479, 'not_fulfilled': 5749}, by source {'sec_filing_text': 19295, 'web': 933}, by split {'development': 19042, 'purged': 1186}; indeterminate, open and unscorable statements leave the XBRL verdict
- run `nongaap_direction_v1` (direction, verdicts.csv sha256 03b4defa6b0a): 244 claims, 446 rows (202 other mentions of the same claims), {'fulfilled': 180, 'indeterminate': 174, 'not_fulfilled': 92}

## Capex (rule `resolve_v4`, ADR-0045)

- capex rows 9,100, by split {'development': 7052, 'heldout': 905, 'live': 481, 'purged': 662} (held-out: total only)
- development rows by source and verdict: {'company_release|indeterminate': 2, 'sec_filing_text|fulfilled': 5, 'sec_filing_text|withdrawn': 92, 'web|not_fulfilled': 1, 'xbrl|fulfilled': 1852, 'xbrl|indeterminate': 2712, 'xbrl|not_fulfilled': 2388}
- development XBRL rows scored, by quantity and verdict: {'capex_level_usd|fulfilled': 1785, 'capex_level_usd|not_fulfilled': 2329, 'capex_to_revenue_pct|fulfilled': 54, 'capex_to_revenue_pct|not_fulfilled': 49, 'capex_yoy_pct|fulfilled': 13, 'capex_yoy_pct|not_fulfilled': 10}
- development XBRL rows indeterminate, by reason: {'capex_concept_changed_within_year': 1, 'capex_concept_suspect': 91, 'capex_definition_not_supported': 110, 'capex_no_concept': 187, 'capex_unit_not_supported': 45, 'capex_ytd_part_missing': 2, 'capex_zero_amount': 2, 'company_stopped_reporting': 3, 'comparison_not_supported_v0': 3, 'fact_missing': 5, 'half_year_not_mapped_v0': 20, 'non_gaap_basis': 860, 'segment_metric': 1, 'target_period_ambiguous': 22, 'target_period_ended_before_t0': 11, 'tier_below_3': 1286, 'unscorable_by_extractor': 63}
