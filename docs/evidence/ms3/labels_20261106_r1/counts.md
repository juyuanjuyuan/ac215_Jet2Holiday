# Label store `labels_20261106_r1`

Processed run `proc_20261104_r1`, rule `resolve_v0`, schema `label_store_v1`, code `fae24fb5acfcd5b69beafb4e74661957395467f1`.
Rows 210,835; scored 8,323 (4,832 distinct claims). t0: {'t0_same': 210835}.

## Rows by split and verdict

Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).

| split | fulfilled | indeterminate | not_fulfilled | total |
|---|---|---|---|---|
| development | 5320 | 173599 | 1437 | 180356 |
| purged | 434 | 60 | 163 | 657 |
| heldout | - | - | - | 29287 |
| live | 0 | 535 | 0 | 535 |

## Scored rows by split and company group (ADR-0020 reporting columns)

| split | company group | scored rows |
|---|---|---|
| development | added_300 | 4861 |
| development | original_50 | 1896 |
| heldout | added_300 | 664 |
| heldout | original_50 | 305 |
| purged | added_300 | 473 |
| purged | original_50 | 124 |

## Rows by extraction run

| run | rows |
|---|---|
| ext_doc_v1 | 43236 |
| ext_doc_v1_d25 | 149989 |
| ext_doc_v1_d25b | 17610 |

## Coverage

- universe 350; companies with rows 339, with scored rows 160; without rows 11 (11 still held by the processed run's gates, 0 other); rows outside the universe 0.
