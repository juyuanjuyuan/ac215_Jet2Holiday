# MS3 label coverage (M3-01.8)

- Label store: `labels_20261106_r1` (`gs://claimledger/labels/labels_20261106_r1/`, `labels.parquet` sha256 `d95536c6b68b...`;
  `data_versions.yaml` layer `labels`).
- Tables: `docs/evidence/ms3/labels_20261106_r1/coverage/` (`coverage.md`, `metric_year_tier.csv`, `verdict_reason.csv`,
  `per_company.csv`), made by `python -m src.resolve.coverage` (code `9134414`).
- Entry: `docs/worklog/ewu18/1106.md` "M3-01.8: label coverage tables over `labels_20261106_r1`".

## Definitions and limits
- **Row** = one extracted proposition. The same guidance restated in several filings is several rows; `claim_key` groups scored rows
  into claims (8,323 scored rows are 4,832 claims). Counts below are rows unless they say claims.
- **Tier** = the extractor's `resolvability_tier` (`docs/annotation/label_set.md`): 3 direction or level + magnitude + explicit period,
  2 direction + period, 1 direction + vague period, 0 otherwise. The ladder of M3-01.3 (tiers on the common directional predicate) is
  not built; these tiers are the extractor's, not the resolver's.
- **Cannot be falsified** = tier 0, or marked unscorable by the extractor (reason `unscorable_by_extractor`). A claim that is
  unscorable and also out of scope is counted under its first reason only, so this share is a lower bound.
- **Held-out rows** (29,287, issued from 2025-01-01) are counted only in tables built from extractor fields (metric, year, tier). Their
  verdicts and reasons are not counted anywhere here (AGENTS.md 6.6).

## Findings
1. **Revenue is a small part of the guidance.** Of 210,835 forward-looking rows, 15,731 are revenue (7.5 %), 9,100 capex, 2,465 gross
   margin; 142,215 are other metric families and 41,324 name no metric.
   Resolver v0 scores revenue only: 7,354 scored rows outside held-out (4,276 claims).
2. **Revenue guidance is mostly tier 3** (13,184 of 15,731 rows, 84 %), so the v0 rule (tier 3 only) already covers most of it; tier 2
   adds 1,309 rows once the directional predicate (M3-01.3) exists.
3. **2020 is visible.** Tier-3 revenue rows drop from about 1,250 a year to 817 in 2020 and tier-0 rows rise to 121, the highest year;
   gross margin tier 3 falls to 103 (123-210 in the other years). This matches the 2020 concentration of withdrawal candidates
   (`docs/experiments/ms3-withdrawal-candidates.md`, ADR-0022).
4. **Input for D6 (second metric family).** Tier-3 rows a year: capex 650-750 (2016-2025), gross margin 100-210. The count study
   M3-01.10 still has to de-duplicate these into claims and check the GAAP basis, but on rows capex has about four times the tier-3
   guidance of gross margin.
5. **Non-GAAP guidance is logged, not scored:** 3,108 development rows end as `indeterminate / non_gaap_basis`, 41 as `basis_unclear`.
6. **Why revenue rows are not scored (development):** out of scope metric 167,934 (all non-revenue rows), non-GAAP 3,108, tier below 3
   1,793, target period ended before t0 428, unscorable 130, suspect revenue concept 57 (longtimenos' fix, previously an assert),
   half-year target 35, company stopped reporting 24; missing facts 20. Open claims (`not_yet_reported`): 60 purged, 535 live.
7. **Per company.** Median share that cannot be falsified 31.8 % (quartiles 18.5 % and 51.6 %); original 50: 29.7 %, added 300: 27.5 %.
   The highest shares (above 80 % among companies with at least 20 forward-looking rows) include several small biotechnology
   companies without revenue guidance (ZIOP, IMMU, TCON, CARA). Only **158 of 339 companies** have a scored row outside held-out; the median company has none. Company-level track
   records will be empty for more than half the universe under v0, which the product and the peer base rate must show (AGENTS.md
   section 5: company x metric family x horizon, with sample size).

## What this changes
- M3-04 (predictor): training rows are revenue only and concentrated in 158 companies; report per-company counts next to any metric.
- M3-05.2 (API): show "no scored guidance" as a state, not as a missing value.
- D6 / M3-01.10: the capex vs gross margin comparison above is on rows; de-duplicate before deciding.
