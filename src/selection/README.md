# selection

**Status: M4-03 (owner emilyyyliuu).** How far the fulfilment rate of the claims we can score is from the rate of all the claims
companies make (AGENTS.md section 5: "report the naive fulfillment rate next to IPW estimates and assumption-free bounds"). The claims
that get a verdict are not a random sample: specific claims are easier to check, and specific claims may come true more often.
Development claims (M4-03); the replication on the held-out claims issued from 2025-01-01 ran once under M5-05.4 (protocol `ms5_selection_v1`, `docs/experiments/ms5-selection.md`).

## Definitions (M4-03.1)
One row is one proposition of the label store (a guidance repeated in a later filing is another row; the company bootstrap below
treats a company's rows as one unit, so repeats do not shrink the intervals).

- **Verdict:** ADR-0027's directional verdict (`dir_verdict`, rule `direction_v1`, `src/resolve/tiers.py`). It is the one predicate
  scored for every tier ("did the metric move in the stated direction"), so the tiers can be compared. Today it covers GAAP revenue only
  (`tiers.scope_reason`), so the tables have one family; another family joins when the predicate covers it.
- **Rows read:** `split.read_split(labels, "development", resolved_col="dir_resolved_at", reason_col="dir_reason")`: issued before
  2025-01-01, purged rows dropped (outcome public from 2025-01-01), no held-out row loaded.
- **Population N:** development rows with extractor tier >= 1 (a truth condition; tier 0 is boilerplate and has none) in a family the
  predicate scores, minus the rows whose `dir_reason` says they are not in N (`data.OUTSIDE`: not forward-looking, another metric, tier 0,
  outcome known at t0, target period ended before t0, not yet reported).
- **R = 1, scored:** `dir_verdict` is fulfilled, not fulfilled or withdrawn. **Y = 1:** fulfilled. Withdrawn counts as not fulfilled
  (ADR-0035).
- **R = 0** splits in two by `dir_reason`:
  - **cannot be verified by this method** (`data.UNVERIFIABLE`: non-GAAP or unclear basis, no direction, comparison not directional, no
    target period, direction conflict, period ambiguous, second-order claim, ...): the claim's own content keeps the rule from ever
    scoring it. Its chance of a verdict is zero, so no reweighting can reach it; its share of N is reported ("the share of guidance that
    cannot be falsified" by this method).
  - **checkable, outcome not observed** (every other reason: fact missing, base fact missing, company stopped reporting, window
    incomplete, revenue concept suspect, ...): the claim could be scored but the data needed is not there.

## Methods and their assumptions
| Method | Module | Applies to | Assumption |
|---|---|---|---|
| naive | `run.py` | scored claims | none; it describes the scored claims only |
| ladder | `ladder.py` | all N | within a tier, claims without a verdict come true as often as the tier's scored claims; rates fitted monotone (isotonic) across tiers |
| IPW | `ipw.py` | checkable claims | missing at random given X: whether a checkable claim got a verdict depends on Y only through tier, form, section, issue year and quarters ahead. Untestable |
| worst-case bounds | `bounds.py` | all N, and checkable claims | none |
| monotone bounds | `bounds.py` | all N | claims without a verdict come true no more often than scored ones |
| Gamma sensitivity | `bounds.py` | all N | the odds that a claim without a verdict came true are the scored claims' odds divided by Gamma |

- **Ladder** (Path 1): rate by tier with 95% Wilson intervals; Cochran-Armitage trend test (z > 0: more specific claims come true more
  often); weighted isotonic fit; the extrapolated rate of N weights each tier's fitted rate by its rows.
- **IPW** (Path 2): propensity P(R = 1 | X) by logistic regression and by gradient boosting (scikit-learn), cross-fitted in 5 folds
  grouped by company; Hajek estimate; propensities clipped at 0.01 (and 0.05 as a sensitivity); 95% interval from a company bootstrap
  (300 resamples of companies; the propensities are not refitted inside the bootstrap, so the interval is somewhat too narrow); overlap
  diagnostics (propensity quantiles of scored and missing rows, the largest weight's share, the effective sample size) in
  `diagnostics.json`. The two learners' difference is a diagnostic of model dependence.
- **Bounds** (Path 3): worst case (Manski); the monotone tightening; the rate under Gamma = 1.5, 2, 3, 5 and the smallest Gamma that
  brings the rate of N to 50%.

What the correction cannot do: IPW cannot fix selection on what X does not see, and it says nothing about claims this method cannot
verify; the worst-case bounds are wide by construction. Not done yet (plan M4-03.4): the sensitivity of a company's gap to its peers.

## Run
```bash
uv run --project src/selection python -m src.selection.run --labels <label run>/labels.parquet --out-dir <dir>
uv run --project src/selection pytest tests/selection -q
```
Outputs: `summary.csv` and `summary.md` (one table per family), `by_year.csv`, `ladder.csv`, `bounds.csv`, `ipw.csv`,
`missing_reasons.csv`, `diagnostics.json` (label file sha256, code commit, seed, the reason sets, overlap). Tests run offline on
synthetic data with a known selection mechanism (IPW recovers the truth under missing at random and misses visibly when missingness
depends on Y; the bounds contain the truth; the ladder's trend has the gradient's sign) and on a small synthetic label store.

Not investment advice. A miss is not an accusation of bad faith.
