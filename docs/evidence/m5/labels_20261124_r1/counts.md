# Label store `labels_20261124_r1`

Processed run `proc_20261123_r1`, rule `resolve_v5`, schema `label_store_v5`, code `7e94730fe96da8117a94ddb35b82e03a9a51fac3`.
Rows 219,041; scored 49,129 (7,732 distinct claims). t0: {'t0_same': 219041}.

## Rows by split and verdict

Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).

| split | fulfilled | indeterminate | not_fulfilled | withdrawn | total |
|---|---|---|---|---|---|
| development | 32352 | 137884 | 12639 | 630 | 183505 |
| purged | 1402 | 167 | 1056 | 3 | 2628 |
| heldout | - | - | - | - | 31723 |
| live | 0 | 1185 | 0 | 0 | 1185 |

## Scored rows by split and company group (ADR-0020 reporting columns)

| split | company group | scored rows |
|---|---|---|
| development | added_300 | 34907 |
| development | original_50 | 10084 |
| heldout | added_300 | 1245 |
| heldout | original_50 | 435 |
| purged | added_300 | 1988 |
| purged | original_50 | 470 |

## Rows by extraction run

| run | rows |
|---|---|
| ext_doc_v1 | 43236 |
| ext_doc_v1_d25 | 149989 |
| ext_doc_v1_d25b | 17610 |
| ext_doc_v1_d25c | 4771 |
| ext_doc_v1_d25d | 1302 |
| ext_doc_v1_inc20261123 | 2133 |

## Coverage

- universe 350; companies with rows 350, with scored rows 344; without rows 0 (0 still held by the processed run's gates, 0 other); rows outside the universe 0.

## Withdrawals (ADR-0022; counted as not fulfilled downstream, ADR-0035)

- classifier answers 356 ({'ok': 355, 'ungrounded': 1}); withdrawal events 291 in 101 companies, by year {'2016': 9, '2017': 8, '2018': 3, '2019': 4, '2020': 228, '2021': 5, '2022': 7, '2023': 2, '2024': 9, '2025': 15, '2026': 1}, by period scope {'all_open': 58, 'periods': 233}, naming no metric 220
- withdrawn rows outside held-out 633 (held-out rows not counted); by family {'capex': 93, 'gross_margin': 20, 'other': 278, 'revenue': 242}; verdict before the withdrawal {'fulfilled': 193, 'indeterminate': 29, 'not_fulfilled': 411}; by split {'development': 630, 'purged': 3}

## Verdict sources (ADR-0032, ADR-0042; development rows)

- main verdict by source: {'company_release|fulfilled': 10826, 'company_release|indeterminate': 2802, 'company_release|not_fulfilled': 2589, 'sec_filing_text|fulfilled': 13563, 'sec_filing_text|not_fulfilled': 5351, 'sec_filing_text|withdrawn': 630, 'web|fulfilled': 704, 'web|not_fulfilled': 149, 'xbrl|fulfilled': 7259, 'xbrl|indeterminate': 135082, 'xbrl|not_fulfilled': 4550}
- directional verdict by source: {'company_release|fulfilled': 179, 'company_release|indeterminate': 176, 'company_release|not_fulfilled': 76, 'sec_filing_text|withdrawn': 187, 'xbrl|fulfilled': 6257, 'xbrl|indeterminate': 177862, 'xbrl|not_fulfilled': 737}
- run `nongaap_actual_v1_full` (magnitude, verdicts.csv.gz sha256 6835f4ed7960): 8053 claims, 15866 rows (7813 other mentions of the same claims), {'fulfilled': 10398, 'indeterminate': 2736, 'not_fulfilled': 2732}
- run `nongaap_actual_v1_full` (magnitude, verdicts.csv sha256 f4ccabe6cc1b): 449 claims, 632 rows (183 other mentions of the same claims), {'fulfilled': 490, 'indeterminate': 62, 'not_fulfilled': 80}
- run `nongaap_actual_v1_full` (magnitude, verdicts.csv sha256 42df317752c3): 31 claims, 35 rows (4 other mentions of the same claims), {'fulfilled': 31, 'indeterminate': 4}
- run `non_numeric_v3_full` (non_numeric, M4-13, verdicts.csv.gz sha256 ec4b468d8fcd): 37036 statements {'fulfilled': 12123, 'indeterminate': 9204, 'not_fulfilled': 4349, 'open': 344, 'unscorable': 11016}; the 16472 decided ones set 20228 rows (3756 other mentions), by verdict {'fulfilled': 14479, 'not_fulfilled': 5749}, by source {'sec_filing_text': 19295, 'web': 933}, by split {'development': 19042, 'purged': 1186}; indeterminate, open and unscorable statements leave the XBRL verdict
- run `non_numeric_v3_d25c` (non_numeric, M4-13, verdicts.csv sha256 9237afdfdb8a): 953 statements {'fulfilled': 348, 'indeterminate': 266, 'not_fulfilled': 102, 'open': 2, 'unscorable': 235}; the 450 decided ones set 535 rows (85 other mentions), by verdict {'fulfilled': 414, 'not_fulfilled': 121}, by source {'sec_filing_text': 523, 'web': 12}, by split {'development': 522, 'purged': 13}; indeterminate, open and unscorable statements leave the XBRL verdict
- run `non_numeric_v3_d25d` (non_numeric, M4-13, verdicts.csv sha256 8732aca84504): 421 statements {'fulfilled': 105, 'indeterminate': 107, 'not_fulfilled': 69, 'unscorable': 140}; the 174 decided ones set 210 rows (36 other mentions), by verdict {'fulfilled': 129, 'not_fulfilled': 81}, by source {'sec_filing_text': 203, 'web': 7}, by split {'development': 205, 'purged': 5}; indeterminate, open and unscorable statements leave the XBRL verdict
- run `nongaap_direction_v1` (direction, verdicts.csv sha256 03b4defa6b0a): 244 claims, 446 rows (202 other mentions of the same claims), {'fulfilled': 180, 'indeterminate': 174, 'not_fulfilled': 92}
- run `nongaap_direction_v1` (direction, verdicts.csv sha256 121e7eb8ae0e): 1 claims, 2 rows (1 other mentions of the same claims), {'indeterminate': 2}

## Capex (rule `resolve_v5`, ADR-0045)

- capex rows 9,305, by split {'development': 7136, 'heldout': 969, 'live': 531, 'purged': 669} (held-out: total only)
- development rows by source and verdict: {'company_release|indeterminate': 2, 'sec_filing_text|fulfilled': 5, 'sec_filing_text|withdrawn': 93, 'web|not_fulfilled': 1, 'xbrl|fulfilled': 1310, 'xbrl|indeterminate': 2752, 'xbrl|not_fulfilled': 2973}
- development XBRL rows scored, by quantity and verdict: {'capex_level_usd|fulfilled': 1251, 'capex_level_usd|not_fulfilled': 2906, 'capex_to_revenue_pct|fulfilled': 51, 'capex_to_revenue_pct|not_fulfilled': 52, 'capex_yoy_pct|fulfilled': 8, 'capex_yoy_pct|not_fulfilled': 15}
- development XBRL rows indeterminate, by reason: {'capex_concept_changed_within_year': 1, 'capex_concept_suspect': 98, 'capex_definition_not_supported': 110, 'capex_no_concept': 187, 'capex_unit_not_supported': 45, 'capex_ytd_part_missing': 2, 'capex_zero_amount': 2, 'company_stopped_reporting': 3, 'comparison_not_supported_v0': 3, 'fact_missing': 5, 'half_year_not_mapped_v0': 20, 'non_gaap_basis': 875, 'segment_metric': 1, 'target_period_ambiguous': 26, 'target_period_ended_before_t0': 11, 'tier_below_3': 1300, 'unscorable_by_extractor': 63}
