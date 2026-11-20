# M4-15.2-15.5 (first version): P(fulfilled) at t0 for every scored family, per-family against pooled

- **What:** one development table covering five families, with one row per claim: revenue, gross margin, directional, non-GAAP and
  non-numeric. On it: features known at t0, rolling folds 2019-2024, and five models compared on the same claims:
  - each family's base rate (B0);
  - per-family LightGBM, raw and Platt-calibrated;
  - one pooled LightGBM with the family as a feature, raw and Platt-calibrated.
  This follows ADR-0043, which is proposed and not yet confirmed by the team.
- **Not published, not served.** Development only. The revenue predictor (ADR-0028) and the 2026-11-23 freeze do not change.
- **Code:** `src/predict/families.py` at `f484917`; tests in `tests/predict/test_families.py`. The specification is in the module docstring.
- **Run:** `m415_families_20261120_r1`, local CPU, 7 s.
  ```bash
  uv run --project src/predict python -m src.predict.families run \
      --labels ingest_outputs/labels/labels_20261112_r3/labels.parquet \
      --non-numeric ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv \
      --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 --out ingest_outputs/predict_local/m415_families_20261120_r1
  ```
  A rerun gave a byte-identical `metrics.json` and `predictions.parquet`.
- **Inputs** (sha256 in `run.json`):
  - label store `labels_20261112_r3` (`851c88d6…`);
  - the M4-12 tables `docs/evidence/m4/nongaap_full/v1/verdicts.csv.gz` and `docs/evidence/m4/nongaap_direction/v1/verdicts.csv`;
  - the M4-13 table `v3_full_merged/verdicts.csv` (`93cf488a…`). It is identical to PR #182's `docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv.gz` once decompressed;
  - `dim_company` of `proc_20261104_r1`, for SIC2 and the fiscal year end.
- **Evidence:** `docs/evidence/m4/multi_family/m415_families_20261120_r1/`:
  - `metrics.json`: every number below, the Murphy terms, the reliability tables, and the fits per fold;
  - `run.json`: inputs, code commit, counts and the held-out log.
- **Entry:** `docs/worklog/longtimenos/1120.md`, "M4-15.2-15.5". The selection rule was written there before the first run.

Not investment advice. A missed claim is not an accusation of bad faith.

## Development data only

- The label store is read only through `split.read_split(..., "development")`. The directional verdict uses `dir_resolved_at` and
  `dir_reason`. The held-out split is never requested.
- Every claim is issued before 2025-01-01, and its outcome was public before 2025-01-01:
  - purged M4-13 rows are dropped (875 decided);
  - M4-12 already purged its releases from 2025.
- The held-out access log (`ingest_outputs/heldout_access.jsonl`) had 0 lines before the run and 0 after. In the main checkout it does not exist.

## The table: claims per family

y is 1 for fulfilled, and 0 for not fulfilled or withdrawn (ADR-0035). Indeterminate, open and unscorable rows are dropped.

**One family per claim.** A proposition with decided verdicts in two families goes to the first of revenue, gross margin, non-GAAP,
directional, non-numeric.
- The only overlap: 6,221 tier-3 revenue propositions also carry ADR-0027's directional verdict. They count in revenue, because the
  numeric verdict is the claim's own predicate.
- The directional family therefore holds the tier-1 and tier-2 revenue claims (678 propositions).
- M4-12 and M4-13 rows are indeterminate in the label store, so they overlap with nothing.

**One row per claim.** Each claim is kept at its first issue (t0, then accession, then proposition id) under a family key:
- revenue and gross margin: the label store's claim key `data.CLAIM_KEY` (cik, target, quantity, op, bounds), as in the v0 predictor;
- directional: (cik, window, quantity, direction);
- non-GAAP: M4-12's own first-issue keys;
- non-numeric: M4-13's first issue of each sentence.

No key had mentions that disagree on y.

| family | label (outcome date) | decided propositions | in revenue instead | restated mentions collapsed | claims | fulfilled share | evaluated 2019-2024 | companies evaluated |
|---|---|---|---|---|---|---|---|---|
| revenue | label store `verdict` (`resolved_at`) | 6,767 | - | 2,769 | 3,998 | 0.797 | 2,545 | 131 |
| gross margin | label store `verdict` (`resolved_at`) | 734 | - | 271 | 463 | 0.695 | 268 | 29 |
| non-GAAP | M4-12 tables (`release_t0`) | 6,732 | - | 0 | 6,732 | 0.807 | 4,270 | 171 |
| directional | label store `dir_verdict` (`dir_resolved_at`) | 6,899 | 6,221 | 174 | 504 | 0.738 | 307 | 99 |
| non-numeric | M4-13 table (`resolved_at`) | 15,597 | - | 0 | 15,597 | 0.741 | 8,943 | 282 |
| **all** | | 36,729 | 6,221 | 3,214 | **27,294** | 0.764 | **16,333** | 288 |

- Capex has no decided claim yet (M4-14.3).
- Claims issued in 2016-2018 are used only for training and for the track record.
- These counts are claims, so they are smaller than ADR-0043's proposition counts. For example, ADR-0043 counts 6,565 unique revenue
  `claim_id`s.

## Features, folds and models

**Features,** all known at t0:
- the claim's fields from the label store: extractor family, quantity, op, comparison type, magnitude source, conditionality, document
  type, section, basis, direction, extractor tier;
- the target kind, from the target label;
- the relative range width;
- the non-GAAP measure and the M4-13 stratum;
- the company group, SIC2, and the fiscal quarters from t0 to the target;
- the track record: count and share fulfilled of the company's earlier claims in the table whose outcome date is strictly before t0, over
  all families and within the family.

**Never used as features:**
- outcome-side columns, such as realized values, release fields and reasons;
- M4-13's `event_type`, `deadline`, `deadline_basis`, `checkable` and `outcome`, which come from an LLM that read later filings;
- `period_type`, which the resolver fills from the outcome's XBRL fact;
- `quarters_ahead`, which is empty in this label run.

**Folds:** `dataset.folds`. Train on claims resolved before Y-1, calibrate on claims resolved in Y-1, test on claims issued in Y.

**Models:**
- B0 is the family's share fulfilled among its claims resolved before Y (ADR-0028's B2).
- LightGBM uses `models.CONFIG` and seed 20261104, with no tuning.
- Platt scaling is a logistic regression on logit p, fitted on the calibration year. A family with fewer than 30 calibration claims keeps
  its raw p; this happened once, for gross margin in 2022 (26 claims).
- Every per-family model was fitted: no family had fewer than 30 training claims in any fold.

**Intervals:** company-clustered bootstrap, 1,000 draws, seed 20261104. All models of a block share the same draws, so each comparison is
paired on the same claims.

## Results: each family against its base rate

- Uncertainty is the Murphy uncertainty term.
- Reliability and resolution use 10 equal-width bins. The within-bin remainder is in `metrics.json`.
- AUC is not shown for B0, which is constant within a fold.

| family (n; uncertainty) | model | Brier | Brier - B0 [95% interval] | ECE | reliability | resolution | AUC |
|---|---|---|---|---|---|---|---|
| revenue (2,545; 0.1685) | B0 base rate | 0.1708 | - | 0.0461 | 0.0022 | 0.0009 | - |
|  | per-family, raw | 0.1816 | +0.0108 [-0.0009, +0.0226] | 0.1144 | 0.0190 | 0.0057 | 0.611 |
|  | per-family, Platt | 0.1875 | +0.0167 [+0.0099, +0.0234] | 0.1126 | 0.0218 | 0.0025 | 0.550 |
|  | pooled, raw | 0.1665 | -0.0043 [-0.0142, +0.0056] | 0.0561 | 0.0066 | 0.0093 | 0.657 |
|  | pooled, Platt | 0.1643 | -0.0065 [-0.0143, +0.0011] | 0.0271 | 0.0035 | 0.0070 | 0.646 |
| gross margin (268; 0.2266) | B0 base rate | 0.2414 | - | 0.1783 | 0.0346 | 0.0176 | - |
|  | per-family, raw | 0.2382 | -0.0032 [-0.0305, +0.0306] | 0.1495 | 0.0274 | 0.0163 | 0.635 |
|  | per-family, Platt | 0.2406 | -0.0009 [-0.0318, +0.0421] | 0.1458 | 0.0292 | 0.0186 | 0.584 |
|  | pooled, raw | 0.2242 | -0.0172 [-0.0388, +0.0016] | 0.1011 | 0.0169 | 0.0188 | 0.634 |
|  | pooled, Platt | 0.2174 | -0.0240 [-0.0462, -0.0039] | 0.0548 | 0.0041 | 0.0127 | 0.643 |
| non-GAAP (4,270; 0.1584) | B0 base rate | 0.1593 | - | 0.0110 | 0.0001 | 0.0000 | - |
|  | per-family, raw | 0.1611 | +0.0018 [-0.0073, +0.0117] | 0.0845 | 0.0102 | 0.0083 | 0.646 |
|  | per-family, Platt | 0.1555 | -0.0039 [-0.0086, +0.0012] | 0.0359 | 0.0023 | 0.0053 | 0.630 |
|  | pooled, raw | 0.1538 | -0.0055 [-0.0149, +0.0033] | 0.0498 | 0.0053 | 0.0101 | 0.670 |
|  | pooled, Platt | 0.1515 | -0.0079 [-0.0152, -0.0008] | 0.0250 | 0.0019 | 0.0086 | 0.665 |
| directional (307; 0.2072) | B0 base rate | 0.2117 | - | 0.0516 | 0.0027 | 0.0000 | - |
|  | per-family, raw | 0.2100 | -0.0018 [-0.0228, +0.0196] | 0.1104 | 0.0224 | 0.0197 | 0.659 |
|  | per-family, Platt | 0.2352 | +0.0235 [+0.0102, +0.0378] | 0.1648 | 0.0300 | 0.0070 | 0.464 |
|  | pooled, raw | 0.2283 | +0.0166 [-0.0017, +0.0351] | 0.1380 | 0.0271 | 0.0056 | 0.525 |
|  | pooled, Platt | 0.2201 | +0.0084 [-0.0050, +0.0220] | 0.1001 | 0.0142 | 0.0030 | 0.495 |
| non-numeric (8,943; 0.1954) | B0 base rate | 0.1961 | - | 0.0212 | 0.0004 | 0.0000 | - |
|  | per-family, raw | 0.1882 | -0.0078 [-0.0161, +0.0003] | 0.0712 | 0.0063 | 0.0135 | 0.664 |
|  | per-family, Platt | 0.1825 | -0.0136 [-0.0210, -0.0058] | 0.0202 | 0.0009 | 0.0130 | 0.664 |
|  | pooled, raw | 0.1861 | -0.0100 [-0.0174, -0.0021] | 0.0568 | 0.0047 | 0.0135 | 0.665 |
|  | pooled, Platt | 0.1823 | -0.0138 [-0.0203, -0.0067] | 0.0201 | 0.0005 | 0.0128 | 0.666 |
| **all families** (16,333; 0.1834) | B0 base rate | 0.1836 | - | 0.0215 | 0.0005 | 0.0007 | - |
|  | per-family, raw | 0.1813 | -0.0022 [-0.0079, +0.0037] | 0.0802 | 0.0087 | 0.0110 | 0.657 |
|  | per-family, Platt | 0.1781 | -0.0054 [-0.0100, -0.0010] | 0.0424 | 0.0028 | 0.0080 | 0.635 |
|  | pooled, raw | 0.1760 | -0.0075 [-0.0134, -0.0020] | 0.0566 | 0.0045 | 0.0118 | 0.667 |
|  | pooled, Platt | 0.1727 | -0.0109 [-0.0156, -0.0062] | 0.0194 | 0.0007 | 0.0108 | 0.664 |

- **Beating B0 with an interval below 0:**
  - non-numeric: per-family Platt and pooled (raw and Platt);
  - gross margin and non-GAAP: pooled Platt only;
  - revenue and directional: no model.
- **Per-family models can be worse than B0:**
  - revenue Platt: +0.0167 [+0.0099, +0.0234];
  - directional Platt: +0.0235 [+0.0102, +0.0378].
- **Revenue and 2021.** The per-family revenue Platt model has Brier 0.186 in 2021, against 0.107 for B0. Its calibration year was 2020,
  the year of the COVID misses. 214 of the label run's 277 withdrawal events (ADR-0022) also fall in 2020. The pooled Platt model loses
  less that year: 0.123. This is the same regime-shift limit that ADR-0028 reports for the revenue interval.

## Pooled against per-family, and what the rule chooses

The rule was fixed in the work log before the first run. It applies to the Platt pair, and the raw pair is a secondary reading:

> The per-family models are the default. The pooled model replaces them only if its claim-weighted Brier is lower with a paired,
> company-clustered 95% interval below 0, and no family's Brier is worse with an interval above 0 (ADR-0043 item 5).

The difference is pooled minus per-family, per claim (negative means pooled is better):

| family | n | raw [95% interval] | Platt [95% interval] |
|---|---|---|---|
| revenue | 2,545 | -0.0151 [-0.0227, -0.0080] | -0.0232 [-0.0318, -0.0157] |
| gross margin | 268 | -0.0140 [-0.0480, +0.0166] | -0.0232 [-0.0621, +0.0099] |
| non-GAAP | 4,270 | -0.0073 [-0.0128, -0.0021] | -0.0040 [-0.0088, +0.0005] |
| directional | 307 | +0.0184 [-0.0046, +0.0438] | -0.0151 [-0.0345, +0.0046] |
| non-numeric | 8,943 | -0.0021 [-0.0050, +0.0005] | -0.0002 [-0.0026, +0.0022] |
| **all families** | 16,333 | -0.0053 [-0.0079, -0.0027] | **-0.0054 [-0.0078, -0.0028]** |

- **Decision: the pooled model replaces the per-family models.**
  - Platt pair: lower by 0.0054, interval below 0, and no family worse with an interval above 0.
  - The raw pair reads the same way: -0.0053 [-0.0079, -0.0027], no family worse.
- **Caveat on the directional family.** Pooled raw is worse than per-family raw by +0.0184, but the interval [-0.0046, +0.0438] includes
  0, so the rule does not block the pooled model.
- **Display (ADR-0043 item 7, proposed).** Under its rule, the pooled Platt probability would be shown for gross margin, non-GAAP and
  non-numeric. Revenue and directional would keep the base rate with its interval and n. Revenue stays under ADR-0028 in any case.

## By test year (all families)

| test year | n | B0 | per-family, raw | per-family, Platt | pooled, raw | pooled, Platt |
|---|---|---|---|---|---|---|
| 2019 | 3,334 | 0.1982 | 0.1954 | 0.1868 | 0.1894 | 0.1815 |
| 2020 | 2,921 | 0.2012 | 0.2077 | 0.1943 | 0.1994 | 0.1904 |
| 2021 | 3,165 | 0.1625 | 0.1620 | 0.1733 | 0.1567 | 0.1603 |
| 2022 | 3,170 | 0.1943 | 0.1791 | 0.1756 | 0.1787 | 0.1772 |
| 2023 | 2,697 | 0.1774 | 0.1782 | 0.1739 | 0.1733 | 0.1688 |
| 2024 | 1,046 | 0.1351 | 0.1364 | 0.1389 | 0.1260 | 0.1293 |

- Pooled Platt has a lower Brier than B0 in every test year. These are point estimates; the per-year metrics carry no intervals.
- Per-family Platt is higher than B0 in 2021 and 2024.
- 2024 holds only claims resolved by the end of 2024, so it leans toward short horizons, as in v0.

## Caveats

- **Evidence tables, not a label run.** The non-GAAP and non-numeric verdicts come from M4-12 v1 and M4-13 `v3_full_merged`. Every result
  reported as final is rerun on the v5 label run of M4-12.6 and M4-13.6 (M4-15.7).
- **ADR-0043 is proposed.** The team has not confirmed it. Nothing here is a decision to serve these probabilities.
- **Development only.** No held-out claim was read. A held-out evaluation of these models would need its own freeze and a team decision
  (ADR-0043 item 8).
- **Capex is absent:** it has 0 decided claims until M4-14.3 (M4-15.6).
- **No TabPFN yet.** It is not on this base branch. ADR-0043 item 4 prefers TabPFN for fits of at most 10,000 rows; every fit here is
  LightGBM.
- **Company features are partial.**
  - SIC2 and the fiscal year end come from `dim_company`: the current SIC and fiscal year end, not a value as of t0.
  - Size and the measure's XBRL history (ADR-0043 item 3) are not in this version.
- **One row per claim** follows the first-issue convention (above). A per-proposition count would weight restated guidance more.
- **Many comparisons:** 5 families x 4 models against B0, plus the pooled comparison. The intervals are not adjusted for multiplicity;
  only the selection rule was fixed in advance.
- **No LLM baseline.** The zero-shot LLM baseline was not run for these families, because the calls need team approval (D5;
  ADR-0043 item 9).
