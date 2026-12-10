# MS5 protocol: selection-correction tables on the held-out claims (`ms5_selection_v1`)

Plan rows M5-05.4 and M4-03.6. Machine-readable part: `src/eval/config/ms5_selection.yaml`. Frozen on 2026-12-10, before any
held-out read under this protocol id. Work log: `docs/worklog/longtimenos/1210.md`, entry "M5-05.4".

## 1. What is computed

The M4-03 tables (`src/selection/README.md`; development results in `docs/experiments/ms4-selection.md`) on the held-out claims:
- the naive fulfilment rate of scored claims;
- the ladder extrapolation;
- IPW on the checkable claims (logistic regression and gradient boosting);
- the worst-case and monotone bounds, and the Gamma sensitivity.

Each estimate is reported with its sample size, its interval and its assumption. The tables describe how far the scored claims are
from all claims. They select nothing: no model, feature, prompt or threshold depends on them (AGENTS.md section 5).

## 2. Rows

- **Held-out claims:** every label row issued from 2025-01-01. They are read once, through `src/eval/heldout.py`, which logs the read.
- **Label run:** `labels_20261207_r1`, the cut-off label run of the weekly refresh of 2026-12-07 (M5-04.9).
- **Cut-off:** a directional verdict first public after 2026-12-07 (`dir_resolved_at`) counts as not yet reported.
- **Population N:** as M4-03 (`src.selection.data.population`): revenue, extractor tier 1 to 3, and not outside N by `dir_reason`. A
  claim not yet reported is outside N.
- **Settings:** as M4-03: 300 company-bootstrap replicates, seed 20261129, propensities clipped at 0.01 (0.05 as a sensitivity).
- **All held-out claims:** this includes the claims M4-02 scored. The tables are not a model evaluation, so the rule of
  `ms5_prospective_v1` (`outcome_after`: M4-02's rows are never scored again) does not apply to them.

## 3. Attempts

One attempt (`reruns` empty). A failed attempt is recorded in the ledger and reported; a rerun needs an entry in `reruns`, committed
before it.

## 4. Reporting

`docs/experiments/ms5-selection.md` shows this table next to M4-03's development table. The development rerun on `labels_20261207_r1`
(`docs/evidence/ms5/selection/development/`) is identical, byte for byte, to M4-03's table on `labels_20261124_r1`.

Not investment advice. A miss is not an accusation of bad faith.
