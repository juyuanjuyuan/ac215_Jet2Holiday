# Label store `labels_20261112_r1`

Processed run `proc_20261104_r1`, rule `resolve_v1`, schema `label_store_v2`, code `2d1367ebce5dacb7bf55ba5cc4e9bd635c1735f4`.
Rows 210,835; scored 9,237 (5,404 distinct claims). t0: {'t0_same': 210835}.

## Rows by split and verdict

Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).

| split | fulfilled | indeterminate | not_fulfilled | total |
|---|---|---|---|---|
| development | 5849 | 172787 | 1641 | 180277 |
| purged | 482 | 67 | 187 | 736 |
| heldout | - | - | - | 29244 |
| live | 0 | 578 | 0 | 578 |

## Scored rows by split and company group (ADR-0020 reporting columns)

| split | company group | scored rows |
|---|---|---|
| development | added_300 | 5406 |
| development | original_50 | 2084 |
| heldout | added_300 | 751 |
| heldout | original_50 | 327 |
| purged | added_300 | 537 |
| purged | original_50 | 132 |

## Rows by extraction run

| run | rows |
|---|---|
| ext_doc_v1 | 43236 |
| ext_doc_v1_d25 | 149989 |
| ext_doc_v1_d25b | 17610 |

## Coverage

- universe 350; companies with rows 339, with scored rows 160; without rows 11 (11 still held by the processed run's gates, 0 other); rows outside the universe 0.
