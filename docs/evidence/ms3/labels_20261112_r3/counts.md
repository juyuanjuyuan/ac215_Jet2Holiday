# Label store `labels_20261112_r3`

Processed run `proc_20261104_r1`, rule `resolve_v2`, schema `label_store_v4`, code `f9253f159fcfa343a11bc1ae2226f6422beed83a`.
Rows 210,835; scored 9,024 (5,294 distinct claims). t0: {'t0_same': 210835}.

## Rows by split and verdict

Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).

| split | fulfilled | indeterminate | not_fulfilled | withdrawn | total |
|---|---|---|---|---|---|
| development | 5763 | 172787 | 1527 | 211 | 180288 |
| purged | 482 | 53 | 187 | 3 | 725 |
| heldout | - | - | - | - | 29256 |
| live | 0 | 566 | 0 | 0 | 566 |

## Scored rows by split and company group (ADR-0020 reporting columns)

| split | company group | scored rows |
|---|---|---|
| development | added_300 | 5237 |
| development | original_50 | 2053 |
| heldout | added_300 | 747 |
| heldout | original_50 | 318 |
| purged | added_300 | 537 |
| purged | original_50 | 132 |

## Rows by extraction run

| run | rows |
|---|---|
| ext_doc_v1 | 43236 |
| ext_doc_v1_d25 | 149989 |
| ext_doc_v1_d25b | 17610 |

## Coverage

- universe 350; companies with rows 339, with scored rows 159; without rows 11 (11 still held by the processed run's gates, 0 other); rows outside the universe 0.

## Withdrawals (ADR-0022; counted as not fulfilled downstream, ADR-0035)

- classifier answers 338 ({'ok': 337, 'ungrounded': 1}); withdrawal events 277 in 96 companies, by year {'2016': 9, '2017': 8, '2018': 3, '2019': 4, '2020': 214, '2021': 5, '2022': 7, '2023': 2, '2024': 9, '2025': 15, '2026': 1}, by period scope {'all_open': 57, 'periods': 220}, naming no metric 215
- withdrawn rows outside held-out 214 (held-out rows not counted); by family {'gross_margin': 20, 'revenue': 194}; verdict before the withdrawal {'fulfilled': 86, 'indeterminate': 14, 'not_fulfilled': 114}; by split {'development': 211, 'purged': 3}
