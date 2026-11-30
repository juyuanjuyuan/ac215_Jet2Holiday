# M4-03 selection correction on development claims

- **Plan:** M4-03 (`docs/plans/milestone4/03-selection-correction.md`), definitions in ADR-0049 (proposed) and `src/selection/README.md`.
- **Work log:** `docs/worklog/emilyyyliuu/1129.md`, PR #249.
- **Input:** `gs://claimledger/labels/labels_20261124_r1/labels.parquet` (the newest label run, M5-04; sha256 `5be82a3003e8...`),
  development rows only (`split.read_split(..., "development", resolved_col="dir_resolved_at", reason_col="dir_reason")`): 185,474 rows
  read, no held-out row.
- **Code:** `src/selection/` at the commit in `docs/evidence/ms4/m4-03_selection/diagnostics.json`; seed 20261129; 300 company-bootstrap
  resamples. Command: `uv run --project src/selection python -m src.selection.run --labels <labels.parquet> --out-dir
  docs/evidence/ms4/m4-03_selection`. All tables: `docs/evidence/ms4/m4-03_selection/`.

## Population
ADR-0027's directional verdict ("did revenue move in the stated direction") is the one predicate scored in every tier, so the analysis
is on **revenue** claims: extractor tier >= 1 (tier 0 is boilerplate with no truth condition), forward-looking, development period.

| | claims | share of N |
|---|---|---|
| N | 11,564 (221 companies) | 100% |
| scored (fulfilled, not fulfilled, withdrawn; any documented source) | 7,222 | 62.5% |
| checkable, outcome not observed (fact missing, window incomplete, company release tried and silent, ...) | 99 | 0.9% |
| cannot be verified by this method (non-GAAP not tried 2,903; implied direction unknown 657; extractor marked unscorable 343; ...) | 4,243 | 36.7% |

Sources of the scored verdicts (`dir_verdict_source`): XBRL 6,994, company release (non-GAAP, M4-12) 56, filing text (withdrawals)
172; withdrawn counts as not fulfilled (ADR-0035). The reasons of the unscored rows: `missing_reasons.csv`.

## Result

| method | estimate | 95% interval | applies to | assumption |
|---|---|---|---|---|
| naive | 87.2% | 86.5%–88.0% (Wilson) | 7,222 scored | none; describes the scored claims |
| ladder extrapolation | 87.0% | | all N | within a tier, unscored claims come true as often as scored ones; monotone across tiers |
| IPW, logistic | 87.1% | 85.1%–88.9% (company bootstrap) | 7,321 checkable | missing at random given tier, basis, form, section, year, quarters ahead |
| IPW, gradient boosting | 87.0% | 85.0%–88.9% (company bootstrap) | 7,321 checkable | same |
| worst-case bounds | | 54.5%–92.0% | all N | none |
| worst-case bounds | | 86.1%–87.4% | 7,321 checkable | none |
| monotone bounds | | 54.5%–87.2% | all N | unscored claims come true no more often than scored ones |
| Gamma = 2 | 83.5% | | all N | unscored odds = scored odds / 2 |

**The ladder (fulfilment rate by tier):** tier 1 73.1% (66.3%–79.0%, n = 186), tier 2 74.6% (70.9%–77.9%, n = 578), tier 3 88.8%
(88.0%–89.5%, n = 6,458). Cochran-Armitage z = 10.9, p = 1e-27. Coverage rises with the tier: 47.8%, 54.9%, 63.8%.

## What it means
1. **The selection the proposal worried about is real.** Specific claims come true more often than vague ones (89% against 73-75%), and
   they are scored more often. Assumption 1 of the plan holds.
2. **But reweighting by what we observe barely moves the rate**, because 87.5% of N is tier 3 and the coverage gap between tiers is
   modest: the ladder and both IPW learners give 87.0-87.1% against the naive 87.2%. Among claims the method *can* check, the outcome
   is missing for only 99, so even without any assumption the rate of checkable claims lies in 86.1%-87.4%.
3. **The real unknown is the 36.7% that this method cannot verify**, mostly non-GAAP guidance that no source has tried (2,903). Nothing
   in the data says how often those come true. Without assumptions, the rate of all revenue guidance is anywhere in **54.5%-92.0%**;
   if they come true no more often than the checked claims, 54.5%-87.2%; if their odds are half the checked ones', 83.5%. The
   rate does not fall to 50% at any Gamma, because the scored claims alone guarantee 54.5%.
4. For the product: the track record's "87% of checked revenue guidance came true" describes the checked claims; overall about a third of
   revenue guidance (36.7%) cannot be checked this way, and the page should say so next to the rate.

By issue year (`by_year.csv`): naive and IPW agree within 0.7 points in every year; 2020 is the low year (72.7%); in 2024 59.4% of N
cannot be verified and only 301 claims are scored (not analysed further here).

## Diagnostics
- Overlap (checkable claims): scored rows' propensity 5th percentile 0.978 (logistic) / 0.984 (boosting); no scored row below 0.05
  under logistic, 0.08% under boosting; the largest weight is 0.08% / 0.35% of all weight; effective n 7,080 / 4,422. Clipping at
  0.05 instead of 0.01 changes the estimate by less than 0.1 point.
- The two learners agree within 0.1 point: the IPW number does not depend on the model.

## Limits
- IPW cannot correct selection on what X does not see, and it says nothing about claims the method cannot verify (their propensity is
  zero by construction, so they are not in its population).
- The bootstrap holds the propensities fixed; the intervals are somewhat too narrow.
- One family (revenue). Gross margin and capex join when the directional predicate covers them (ADR-0029, ADR-0045 item 7).
- Rows are propositions: a guidance repeated in later filings is several rows. The company bootstrap treats a company as the unit, so
  the intervals are not shrunk by repeats, but the point estimates weight repeated guidance more.
- Not done: the sensitivity of one company's gap to its peers (plan M4-03.4); the held-out replication (M4-03.6, after M4-02).

Not investment advice. A miss is not an accusation of bad faith.
