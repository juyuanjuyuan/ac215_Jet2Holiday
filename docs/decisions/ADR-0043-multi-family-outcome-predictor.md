# ADR-0043: The outcome predictor covers every scored metric family

- Status: accepted 2026-11-23 (proposed 2026-11-20 by longtimenos, the predict owner)
- Date: 2026-11-20
- Raised by: longtimenos, plan M4-15 (`docs/plans/milestone4/15-multi-family-predictor.md`), work log `docs/worklog/longtimenos/1120.md`
- Decided by: longtimenos, 2026-11-23 (terminal), after asking the team for its views (proposed by longtimenos on 2026-11-20:
  "这些都做，不用管冻结")
- Related: ADR-0028 (the predictor: revenue only), ADR-0027 (directional verdicts), ADR-0029 (gross margin, capex), ADR-0032 (non-GAAP
  and non-numeric sources), ADR-0035 (withdrawn = `not_fulfilled`), ADR-0042 (label store v5), the M4-01 protocol (section 11: gross
  margin needs "a new ADR, not an M4-01 variant")

## Context
- ADR-0028 limits the predictor to revenue guidance. The label store and the evidence tables now hold decided development claims of
  other kinds (counted on 2026-11-20, development only, unique `claim_id`):
  - revenue with a magnitude: 6,565 (`labels_20261112_r3`);
  - directional claims (ADR-0027, revenue): 6,789 (`dir_verdict` of `labels_20261112_r3`);
  - gross margin: 714 (`labels_20261112_r3`);
  - non-GAAP (M4-12, the company's release): 6,574 decided claims with a magnitude and 158 direction-only claims (evidence tables;
    they reach the label store with schema v5, ADR-0042);
  - non-numeric (M4-13, later SEC filing text and the web): 16,472 decided statements, 15,597 not purged
    (`docs/evidence/m4/non_numeric_pilot/v3_full/`);
  - capex: none yet (M4-14.3).
- Every M4-12 and M4-13 verdict matches a label-store row by `proposition_id`, so one table can hold all families.
- The MS4 freeze on 2026-11-23 covers revenue only (protocol D-1 to D-4). These models are outside it.

## Options
1. **Keep the predictor revenue-only** (ADR-0028). The other families then show only the base rate.
2. **One model per family.** Each family gets its own claims and features. The small families (gross margin: 714) have little data.
3. **One pooled model with the family as a feature.** Small families borrow strength, but differences between families can blur.

## Decision
Options 2 and 3 are both built, and a rule fixed before any result chooses between them.
1. **Target:** P(fulfilled) at the claim's t0, for every family; `withdrawn` counts as `not_fulfilled` (ADR-0035). The value model
   (quantiles) stays revenue-only (A0). A per-horizon version, like B2, follows only for the numeric families, after the t0 models.
2. **Data:** development only (issue date before 2025-01-01; the purge rule). Verdicts come from the label store. Until the label run
   of M4-12.6 and M4-13.6 (schema v5) is published, development runs read the scored evidence tables joined to label-store rows.
   Every result that is reported as final is rerun on that label run.
3. **Features,** each known at t0:
   - claim fields: family, measure or event type, quantity, horizon to the target period or deadline, hedges, conditionality, extractor
     tier, range width;
   - the company: size, industry, and the history of the measure where XBRL has it;
   - the company's track record: earlier claims resolved before t0, over all families and within the same family.
4. **Models:** TabPFN v2 where a fit has at most 10,000 rows, else LightGBM with `models.CONFIG`. Defaults only, no tuning.
5. **Pooled or per family:** the per-family models are the default. The pooled model replaces them only if its claim-weighted Brier is
   lower with a paired, company-clustered 95% interval below 0, and no family's Brier is worse with an interval above 0.
6. **Evaluation:** rolling folds 2019-2024 by issue year (ADR-0028). For each family:
   - Brier against the family's base rate (the required baseline), with the Murphy decomposition and ECE;
   - company-clustered intervals;
   - every variant reported.
7. **Display:** a family's probability is shown only where its Brier beats the family's base rate with an interval below 0.
   Otherwise the base rate is shown with its interval and n (ADR-0028's rule, per family).
8. **Held-out:** not read. A one-time held-out evaluation of these models needs its own freeze and a team decision; M4-02 covers the
   2026-11-23 candidates only.
9. **LLM baseline:** the zero-shot LLM outcome baseline (M2-09) is run for these families only if the team approves the calls (D5).

## Consequences
- **New code** in `src/predict`: a multi-family development table, its features, and models with offline and point-in-time tests.
- **Plan:** M4-15 tracks the work.
- **Revenue unchanged:** the revenue models and the 2026-11-23 freeze do not change, and ADR-0028 still governs revenue.
- **API:** per-family probabilities reach the API only when M4-05 adds the fields.

## Rollback plan
The predictor stays revenue-only (ADR-0028). Nothing served changes until M4-05 adds the fields, so dropping this costs only the
development work.

## Amendments
- 2026-11-24 (longtimenos, terminal, after run r4's results; plan task M4-15.10, work log `docs/worklog/longtimenos/1124.md`, entry
  "M4-15.10"):
  - **Item 4:** one unified model for all families (the family is a feature) is added in four variants: LightGBM; TabPFN v2 on at
    most 10,000 training claims; TabPFN 2.5 and TabPFN 3.5 on all training claims. Each is scored with four calibrations fitted on
    the fold's calibration claims: raw; one Platt map; a shared slope with one intercept per family; one Platt map per family.
  - **Item 5:** the served variant is the one with the lowest claim-weighted Brier over all families, among the per-family, pooled
    and unified variants a bundle can serve. Each family's paired difference from the per-family Platt model is reported. This rule
    was set after r4's results were known; longtimenos accepted that ("不用考虑事后挑选的问题，统一模型效果好就用统一模型",
    "按照表现来选择"). The held-out set is still not read (item 8).
  - **Licenses:** the TabPFN 2.5 and 3.5 weights are under Prior Labs' `tabpfn-2.5-license-v1.1` and `tabpfn-3-5-license-v1.0`. Both
    allow testing and evaluation and forbid commercial or production use of the model and its outputs. longtimenos accepted them
    and decided that a winning 2.5 or 3.5 model may be served in the public API ("如果胜出，可以放进公开的API"). Later the same day
    longtimenos decided to put the TabPFN 3.5 file in the shared bucket, so that the whole chain can run in the cloud
    (`gs://claimledger/models/tabpfn_weights/`, original file name, create-only). It is not in the repository.
  - Item 7 (display) is unchanged.
- 2026-11-30 (the team agreed, relayed by longtimenos in the terminal; plan task M4-15.11, work log `docs/worklog/longtimenos/1130.md`,
  entry "M4-15.11"):
  - **Item 8:** the one-time held-out evaluation is done for the served bundle `m415_bundle_20261124_r1`, at t0, for every family,
    under its own frozen protocol `m415_heldout_v1` (`docs/experiments/m415-heldout-protocol.md`, `src/eval/config/m415_heldout.yaml`):
    one attempt; Brier of the bundle and of each family's development base rate, model minus base rate with a company-clustered
    interval, every family reported. The probabilities also serve variant V5 of the trading test (M4-04, juyuanjuyuan's request).
  - Only revenue, gross margin, capex and directional have held-out verdicts: M4-12's and M4-13's readers ran on development claims
    only, so non-GAAP and non-numeric have no held-out claim to score. longtimenos chose to read now with these four families.
  - Item 7 (display) is unchanged by the result.
