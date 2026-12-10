# Model card: metric-family bundle (`m4-15-families:m415_bundle_20261124_r1`)

Not investment advice. A missed guidance is not an accusation of bad faith.

Written for the final report (M5-05.6) from `docs/experiments/m4-15-multi-family.md` (section M4-15.10) and ADR-0043 with its
amendment of 2026-11-24.

## What it predicts
- For a claim of any scored metric family (revenue, gross margin, capex, non-GAAP, directional, non-numeric): the probability at t0
  that it is met.
- Method: one unified TabPFN 3.5 model for all families, with the family as a feature, and one Platt map (slope 0.753, intercept
  0.164). It was chosen by the lowest claim-weighted Brier score over all families among the 20 variants a bundle can serve (rule
  set on 2026-11-24, after the r4 results).
- The API shows the probability only for the families where the model beats its base rate on development (revenue, gross margin,
  directional, non-numeric). Capex and non-GAAP show their base rate.

## Inputs (all public at t0)
- Claim features, the company's first-reported XBRL facts and its earlier resolved development claims. No price, consensus or other
  licensed data.

## Data
- Training: the 27,006 development claims resolved before 2024-01-01 (revenue 3,619, gross margin 409, capex 1,616, non-GAAP 6,222,
  directional 467, non-numeric 14,673). Calibration: the 3,318 claims resolved in 2024.
- Label run `labels_20261123_r2` (run `m415_families_20261123_r4`'s table), development split only.
- Bundle `gs://claimledger/models/m415_bundle_20261124_r1/` (manifest sha256 `4b56b246…`); it holds no TabPFN weights.

## Development evaluation (rolling folds 2019-2024; B0 = the family's base rate; company-clustered 95% intervals)

| Family | n | B0 Brier | Kept model Brier | Kept - B0 | Shown |
|---|---|---|---|---|---|
| revenue | 2,648 | 0.1704 | 0.1598 | -0.0105 [-0.0180, -0.0032] | yes |
| gross margin | 268 | 0.2409 | 0.2149 | -0.0259 [-0.0447, -0.0090] | yes |
| capex | 1,104 | 0.1949 | 0.1965 | +0.0015 [-0.0069, +0.0092] | no |
| non-GAAP | 4,542 | 0.1662 | 0.1595 | -0.0067 [-0.0148, +0.0014] | no |
| directional | 320 | 0.2117 | 0.1948 | -0.0169 [-0.0283, -0.0058] | yes |
| non-numeric | 9,277 | 0.1965 | 0.1770 | -0.0195 [-0.0267, -0.0121] | yes |

## Held-out evaluation (ids in [`../numbers.md`](../numbers.md))
- M4-15 held-out test (928 claims): pooled no better than B0 `[F1]`; revenue not better `[F2]`; capex better `[F4]`.
- MS5 prospective set: pooled no better than B0 `[P13]`; revenue worse `[P19]`; the other families have fewer than 30 claims.

## Limitations
- The selection rule came after the r4 results, so the kept model's margin includes some selection optimism; the intervals are not
  adjusted for the 20 variants.
- On the M4-15 held-out test only capex, whose probability the screen does not show, was better than its base rate; the shown
  families with held-out claims (revenue, gross margin, directional) were not `[F2]`, `[F3]`, `[F5]`.
- TabPFN 3.5 weights are under Prior Labs' evaluation license; the API serves precomputed tables and needs no weights
  (`docs/licences.md`). Refitting needs the checkpoint file. Probabilities differ between macOS arm64 and Linux x86-64; the served
  tables were computed on Linux.
