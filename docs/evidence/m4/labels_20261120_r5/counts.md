# Label store `labels_20261120_r5`

Processed run `proc_20261104_r1`, rule `resolve_v3`, schema `label_store_v5`, code `e8dfee48f158345b96d86a1cc85b0667e55c2b5a`.
Rows 210,835; scored 42,086 (5,294 distinct claims). t0: {'t0_same': 210835}.

## Rows by split and verdict

Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).

| split | fulfilled | indeterminate | not_fulfilled | withdrawn | total |
|---|---|---|---|---|---|
| development | 29811 | 139429 | 9355 | 507 | 179102 |
| purged | 1217 | 53 | 638 | 3 | 1911 |
| heldout | - | - | - | - | 29256 |
| live | 0 | 566 | 0 | 0 | 566 |

## Scored rows by split and company group (ADR-0020 reporting columns)

| split | company group | scored rows |
|---|---|---|
| development | added_300 | 29838 |
| development | original_50 | 9328 |
| heldout | added_300 | 747 |
| heldout | original_50 | 318 |
| purged | added_300 | 1481 |
| purged | original_50 | 374 |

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
- withdrawn rows outside held-out 510 (held-out rows not counted); by family {'gross_margin': 20, 'other': 257, 'revenue': 233}; verdict before the withdrawal {'fulfilled': 180, 'indeterminate': 14, 'not_fulfilled': 316}; by split {'development': 507, 'purged': 3}

## Verdict sources (ADR-0032, ADR-0042; development rows)

- main verdict by source: {'company_release|fulfilled': 10306, 'company_release|indeterminate': 2736, 'company_release|not_fulfilled': 2530, 'sec_filing_text|fulfilled': 13055, 'sec_filing_text|not_fulfilled': 5150, 'sec_filing_text|withdrawn': 507, 'web|fulfilled': 687, 'web|not_fulfilled': 148, 'xbrl|fulfilled': 5763, 'xbrl|indeterminate': 136693, 'xbrl|not_fulfilled': 1527}
- directional verdict by source: {'company_release|fulfilled': 179, 'company_release|indeterminate': 174, 'company_release|not_fulfilled': 76, 'sec_filing_text|withdrawn': 182, 'xbrl|fulfilled': 6031, 'xbrl|indeterminate': 173045, 'xbrl|not_fulfilled': 703}
- run `nongaap_actual_v1_full` (magnitude, verdicts.csv.gz sha256 6835f4ed7960): 8053 claims, 15866 rows (7813 other mentions of the same claims), {'fulfilled': 10398, 'indeterminate': 2736, 'not_fulfilled': 2732}
- run `non_numeric_v3_full` (non_numeric, M4-13, verdicts.csv.gz sha256 ec4b468d8fcd): 37036 statements {'fulfilled': 12123, 'indeterminate': 9204, 'not_fulfilled': 4349, 'open': 344, 'unscorable': 11016}; the 16472 decided ones set 20228 rows (3756 other mentions), by verdict {'fulfilled': 14479, 'not_fulfilled': 5749}, by source {'sec_filing_text': 19295, 'web': 933}, by split {'development': 19042, 'purged': 1186}; indeterminate, open and unscorable statements leave the XBRL verdict
- run `nongaap_direction_v1` (direction, verdicts.csv sha256 03b4defa6b0a): 244 claims, 446 rows (202 other mentions of the same claims), {'fulfilled': 180, 'indeterminate': 174, 'not_fulfilled': 92}
