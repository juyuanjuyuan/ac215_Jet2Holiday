# ADR-0050: Population, outcome and missingness of the selection correction (M4-03)

- Status: proposed
- Date: 2026-11-29
- Number: ADR-0050 from 2026-12-02. It was ADR-0049 in PR #249 until then; ADR-0049 went to D19 (M4-10), which reached
  `main` first. Work log entries written before 2026-12-02 call this ADR-0049.
- Raised by: emilyyyliuu, in `docs/worklog/emilyyyliuu/1129.md` (plan M4-03.1)
- Decided by: pending (team; the plan's "Decisions for the auditor")

## Context
AGENTS.md section 5 asks for the naive fulfilment rate next to IPW estimates and assumption-free bounds. Every one of those numbers
depends on three choices the plan left open: which claims form the population N, which verdict is the outcome, and which claims count as
missing. The label store has two verdicts (the magnitude verdict of tier 3, and ADR-0027's directional verdict for tiers 1-3), many
`indeterminate` reasons of different kinds, and verdicts from several sources (ADR-0032). In `labels_20261124_r1`, 36.7% of the
development revenue claims with a truth condition can never be scored by the current rules (non-GAAP not tried, no direction, ...);
their probability of a verdict is zero, which IPW cannot handle.

## Options
1. **Directional verdict, revenue, tier >= 1; missing split into "cannot be verified" and "checkable, not observed".** Tiers compare on
   one predicate (the ladder needs it); IPW only where its overlap condition can hold; the unverifiable share is reported and bounded.
2. Magnitude verdict, tier 3 only: no ladder (one tier), and the estimand leaves out the vaguer claims the question is about.
3. Directional verdict, all missing rows treated alike in IPW: the unverifiable rows have propensity 0, the weights are undefined, and
   clipping would invent an answer for them.
4. Population tier >= 2: drops tier 1 (window-scored claims, 389 rows); the plan's default is tier >= 1.

## Decision
Option 1 (`src/selection/README.md` "Definitions", `src/selection/data.py`):
- N: development rows (`read_split` on `dir_resolved_at` / `dir_reason`) with extractor tier >= 1 in the families the directional
  rule scores (revenue), minus rows outside N (not forward-looking, another metric, tier 0, outcome known at t0, target period ended
  before t0, not yet reported).
- R: a directional verdict from any documented source (XBRL, company release, filing text); Y: fulfilled; withdrawn = not fulfilled
  (ADR-0035).
- R = 0 is "cannot be verified by this method" when `dir_reason` is a property of the claim itself (`data.UNVERIFIABLE`), otherwise
  "checkable, outcome not observed". IPW runs on checkable claims only; the ladder and the bounds on all of N.
- Both propensity learners are reported (logistic, gradient boosting); intervals by company bootstrap.

## Consequences
- The headline correction is a range for all revenue guidance (54.5%-92.0% on `labels_20261124_r1`) plus estimates for checkable claims
  (87.0-87.1%), not one corrected number. The ladder screen (M4-06.5) and `/v1/ladder` (M4-05) show both.
- A change to `tiers.DIR_REASONS` must place each new reason in one of the three sets; an unknown reason falls into "checkable" by
  default, which is visible in `missing_reasons.csv`.
- Gross margin and capex join when the directional rule covers them.

## Rollback plan
The sets and the family list are constants in `src/selection/data.py`; changing them and rerunning `python -m src.selection.run` (seconds)
rewrites every table. No other stage reads these outputs yet.
