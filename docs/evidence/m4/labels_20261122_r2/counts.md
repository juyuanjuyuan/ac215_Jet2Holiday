# Label store `labels_20261122_r2`

Processed run `proc_20261120_r1`, rule `resolve_v5`, schema `label_store_v5`, code `d37cb450b729c92056f8acc736c1a3215829d880`.
Rows 215,606; scored 48,700 (7,643 distinct claims). t0: {'t0_same': 215606}.

## Rows by split and verdict

Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).

| split | fulfilled | indeterminate | not_fulfilled | withdrawn | total |
|---|---|---|---|---|---|
| development | 32171 | 137056 | 12527 | 627 | 182381 |
| purged | 1393 | 167 | 1046 | 3 | 2609 |
| heldout | - | - | - | - | 29552 |
| live | 0 | 1064 | 0 | 0 | 1064 |

## Scored rows by split and company group (ADR-0020 reporting columns)

| split | company group | scored rows |
|---|---|---|
| development | added_300 | 34614 |
| development | original_50 | 10084 |
| heldout | added_300 | 1147 |
| heldout | original_50 | 416 |
| purged | added_300 | 1969 |
| purged | original_50 | 470 |

## Rows by extraction run

| run | rows |
|---|---|
| ext_doc_v1 | 43236 |
| ext_doc_v1_d25 | 149989 |
| ext_doc_v1_d25b | 17610 |
| ext_doc_v1_d25c | 4771 |

## Coverage

- universe 350; companies with rows 345, with scored rows 339; without rows 5 (5 still held by the processed run's gates, 0 other); rows outside the universe 0.

## Withdrawals (ADR-0022; counted as not fulfilled downstream, ADR-0035)

- classifier answers 352 ({'ok': 351, 'ungrounded': 1}); withdrawal events 290 in 100 companies, by year {'2016': 9, '2017': 8, '2018': 3, '2019': 4, '2020': 227, '2021': 5, '2022': 7, '2023': 2, '2024': 9, '2025': 15, '2026': 1}, by period scope {'all_open': 58, 'periods': 232}, naming no metric 219
- withdrawn rows outside held-out 630 (held-out rows not counted); by family {'capex': 92, 'gross_margin': 20, 'other': 277, 'revenue': 241}; verdict before the withdrawal {'fulfilled': 190, 'indeterminate': 29, 'not_fulfilled': 411}; by split {'development': 627, 'purged': 3}

## Verdict sources (ADR-0032, ADR-0042; development rows)

- main verdict by source: {'company_release|fulfilled': 10796, 'company_release|indeterminate': 2798, 'company_release|not_fulfilled': 2589, 'sec_filing_text|fulfilled': 13446, 'sec_filing_text|not_fulfilled': 5270, 'sec_filing_text|withdrawn': 627, 'web|fulfilled': 697, 'web|not_fulfilled': 149, 'xbrl|fulfilled': 7232, 'xbrl|indeterminate': 134258, 'xbrl|not_fulfilled': 4519}
- directional verdict by source: {'company_release|fulfilled': 179, 'company_release|indeterminate': 176, 'company_release|not_fulfilled': 76, 'sec_filing_text|withdrawn': 186, 'xbrl|fulfilled': 6243, 'xbrl|indeterminate': 176745, 'xbrl|not_fulfilled': 733}
- run `nongaap_actual_v1_full` (magnitude, verdicts.csv.gz sha256 6835f4ed7960): 8053 claims, 15866 rows (7813 other mentions of the same claims), {'fulfilled': 10398, 'indeterminate': 2736, 'not_fulfilled': 2732}
- run `nongaap_actual_v1_full` (magnitude, verdicts.csv sha256 f4ccabe6cc1b): 449 claims, 632 rows (183 other mentions of the same claims), {'fulfilled': 490, 'indeterminate': 62, 'not_fulfilled': 80}
- run `non_numeric_v3_full` (non_numeric, M4-13, verdicts.csv.gz sha256 ec4b468d8fcd): 37036 statements {'fulfilled': 12123, 'indeterminate': 9204, 'not_fulfilled': 4349, 'open': 344, 'unscorable': 11016}; the 16472 decided ones set 20228 rows (3756 other mentions), by verdict {'fulfilled': 14479, 'not_fulfilled': 5749}, by source {'sec_filing_text': 19295, 'web': 933}, by split {'development': 19042, 'purged': 1186}; indeterminate, open and unscorable statements leave the XBRL verdict
- run `non_numeric_v3_d25c` (non_numeric, M4-13, verdicts.csv sha256 9237afdfdb8a): 953 statements {'fulfilled': 348, 'indeterminate': 266, 'not_fulfilled': 102, 'open': 2, 'unscorable': 235}; the 450 decided ones set 535 rows (85 other mentions), by verdict {'fulfilled': 414, 'not_fulfilled': 121}, by source {'sec_filing_text': 523, 'web': 12}, by split {'development': 522, 'purged': 13}; indeterminate, open and unscorable statements leave the XBRL verdict
- run `nongaap_direction_v1` (direction, verdicts.csv sha256 03b4defa6b0a): 244 claims, 446 rows (202 other mentions of the same claims), {'fulfilled': 180, 'indeterminate': 174, 'not_fulfilled': 92}
- run `nongaap_direction_v1` (direction, verdicts.csv sha256 121e7eb8ae0e): 1 claims, 2 rows (1 other mentions of the same claims), {'indeterminate': 2}

## Capex (rule `resolve_v5`, ADR-0045)

- capex rows 9,118, by split {'development': 7070, 'heldout': 905, 'live': 481, 'purged': 662} (held-out: total only)
- development rows by source and verdict: {'company_release|indeterminate': 2, 'sec_filing_text|fulfilled': 5, 'sec_filing_text|withdrawn': 92, 'web|not_fulfilled': 1, 'xbrl|fulfilled': 1297, 'xbrl|indeterminate': 2727, 'xbrl|not_fulfilled': 2946}
- development XBRL rows scored, by quantity and verdict: {'capex_level_usd|fulfilled': 1238, 'capex_level_usd|not_fulfilled': 2879, 'capex_to_revenue_pct|fulfilled': 51, 'capex_to_revenue_pct|not_fulfilled': 52, 'capex_yoy_pct|fulfilled': 8, 'capex_yoy_pct|not_fulfilled': 15}
- development XBRL rows indeterminate, by reason: {'capex_concept_changed_within_year': 1, 'capex_concept_suspect': 91, 'capex_definition_not_supported': 110, 'capex_no_concept': 187, 'capex_unit_not_supported': 45, 'capex_ytd_part_missing': 2, 'capex_zero_amount': 2, 'company_stopped_reporting': 3, 'comparison_not_supported_v0': 3, 'fact_missing': 5, 'half_year_not_mapped_v0': 20, 'non_gaap_basis': 871, 'segment_metric': 1, 'target_period_ambiguous': 22, 'target_period_ended_before_t0': 11, 'tier_below_3': 1290, 'unscorable_by_extractor': 63}
