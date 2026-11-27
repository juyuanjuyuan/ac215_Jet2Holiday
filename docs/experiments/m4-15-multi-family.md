# M4-15.2-15.5 (first version): P(fulfilled) at t0 for every scored family, per-family against pooled

> Four later sections follow r1's:
> - M4-15.7, run `m415_families_20261120_r2`, on the v5 label run `labels_20261120_r6`, with capex as a sixth family
>   ([section](#m4-157-rerun-on-the-v5-label-run-with-capex-m415_families_20261120_r2));
> - M4-15.9, run `m415_families_20261121_r3`, on `labels_20261120_r7`, whose capex verdicts are two-sided
>   ([section](#m4-159-rerun-on-the-two-sided-capex-verdicts-m415_families_20261121_r3));
> - M4-15.3-15.5 completed and M4-15.8, run `m415_families_20261123_r4`, on the final label run `labels_20261123_r2` (all 350
>   companies), with company size, the measure's XBRL history and TabPFN, and the serving bundle
>   ([section](#m4-153-155-completed-and-m4-158-the-final-label-run-with-the-xbrl-features-and-tabpfn-m415_families_20261123_r4));
> - M4-15.10, run `m415_unified_20261124_r1`, on r4's table: one unified model for all families (LightGBM, TabPFN v2, 2.5 and 3.5,
>   each with four calibrations), chosen by performance; the unified TabPFN 3.5 with one Platt map is kept and served
>   ([last section](#m4-1510-one-unified-model-for-all-families-chosen-by-performance-m415_unified_20261124_r1)).
>
> M4-15.10's numbers are the current ones. r1's to r4's follow unchanged, because every variant tried is reported.

- **What:** one development table covering five families, with one row per claim: revenue, gross margin, directional, non-GAAP and
  non-numeric. On it: features known at t0, rolling folds 2019-2024, and five models compared on the same claims:
  - each family's base rate (B0);
  - per-family LightGBM, raw and Platt-calibrated;
  - one pooled LightGBM with the family as a feature, raw and Platt-calibrated.
  This follows ADR-0043 (accepted 2026-11-23).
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

## M4-15.7: rerun on the v5 label run, with capex (`m415_families_20261120_r2`)

> **Superseded by M4-15.9** ([below](#m4-159-rerun-on-the-two-sided-capex-verdicts-m415_families_20261121_r3)). r2 read
> `labels_20261120_r6`, whose capex verdicts are one-sided (rule `resolve_v4`): spending above the guided range counted as fulfilled.
> ADR-0045 now uses a two-sided predicate (rule `resolve_v5`, `labels_20261120_r7`), and r3 reran on it. r2's numbers stay here as
> they were.

- **What changed from r1:**
  - **Labels:** every family's verdict and outcome date now come from the label run `labels_20261120_r6` (schema `label_store_v5`,
    rule `resolve_v4`, processed run `proc_20261120_r1`; PR #193). It is read only through `split.read_split(..., "development")`.
  - **Capex** is a sixth family: XBRL verdicts under ADR-0045 (proposed), with the quantities `capex_level_usd`, `capex_yoy_pct` and
    `capex_to_revenue_pct`. Its range width is in percent of the midpoint for `capex_level_usd`, and in points otherwise.
  - **`dim_company`** comes from `proc_20261120_r1`. SIC2 and the fiscal year end are the same as in r1 for the 339 companies in both runs.
  - Nothing else changed. The features, folds, models, metrics and the selection rule are r1's.
- **Code:** `src/predict/families.py` at `078a7c5`; 18 offline tests in `tests/predict/test_families.py`.
- **Run:** local CPU, 6 s. A rerun to another directory gave a byte-identical `metrics.json` and `predictions.parquet`. So did the first
  run, at `903e8bb`, before a commit that changed only the docstring.
  ```bash
  uv run --project src/predict python -m src.predict.families run \
      --labels ingest_outputs/labels/labels_20261120_r6/labels.parquet \
      --non-numeric ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv \
      --processed-dir ingest_outputs/processed_local/proc_20261120_r1 --out ingest_outputs/predict_local/m415_families_20261120_r2
  ```
- **Inputs** (sha256 in `run.json`):
  - `labels_20261120_r6/labels.parquet` (`4637b697…`, as in its manifest);
  - the M4-12 tables, unchanged from r1, which are the label run's own inputs (manifest sha256);
  - r1's M4-13 table (`93cf488a…`), which is the label run's input `non_numeric_v3_full` once decompressed;
  - `dim_company` of `proc_20261120_r1` (`e1768ff6…`, as in its manifest).
- **Evidence:** `docs/evidence/m4/multi_family/m415_families_20261120_r2/` (`metrics.json`, `run.json`).
- **Entry:** `docs/worklog/longtimenos/1120.md`, "M4-15.7".
- **Held-out access log:** 0 lines before the run and 0 after (`run.json`). It does not exist in the main checkout either.

### How the label run is read

- **The verdict's source decides the family** (`source_run`, `verdict_source`):
  - revenue, gross margin and capex: XBRL verdicts, and withdrawals of them, by `metric_family`;
  - directional: `dir_verdict`, except on the rows of M4-12's direction run;
  - non-GAAP: M4-12's runs `nongaap_actual_v1_full` (main verdict) and `nongaap_direction_v1` (`dir_verdict`);
  - non-numeric: M4-13's run `non_numeric_v3_full`.
  - So a non-GAAP revenue claim is non-GAAP, and a capex statement that M4-13 decided is non-numeric, as in r1.
- **One row per claim, as in r1.** The label store copies an M4-12 or M4-13 verdict to the claim's other mentions, in the same filing
  or later ones: 8,015 non-GAAP and 3,445 non-numeric development rows. These are dropped, and the claim is the row its run scored,
  which is its first issue. The label store has no measure, sentence or M4-12 bounds, so these mentions cannot be keyed from it.
- **The evidence tables are still read, but not for labels.** They give:
  - which label row is an M4-12 or M4-13 claim's first issue;
  - the claim-side features that the label store does not carry: M4-12's target, measure, quantity, op, bounds and direction, and
    M4-13's stratum.
- **Withdrawn claims** (ADR-0022) have y = 0 (ADR-0035). Their outcome date is the withdrawal date.
- **Leakage:**
  - Every outcome column of the label run is outside the features: verdicts, reasons, realized values, outcome dates, `verdict_source`,
    `source_run`, `*_xbrl`, `evidence_*`, and the `dir_*` outcome columns.
  - As in r1, `dir_quantity` stays the directional claim's quantity: `tiers.py` sets it from the claim's tier, comparison and quantity.
    `dir_direction` (stated, or implied by a level against revenue public at t0) and `dir_window` (the target period, or the four
    fiscal quarters after t0) enter only the key.
  - The tests also flip one claim per family (its verdict, outcome date, realized value and evidence): its y changes, and its features
    do not.

### Evidence tables against the label run, claim by claim (plan assumption 2)

| evidence table | claims | same verdict | `withdrawn` in the label run | no development row in the label run |
|---|---|---|---|---|
| M4-12, with a magnitude | 8,053 | 7,893 | 160 (54 were fulfilled, 106 not fulfilled) | 0 |
| M4-12, direction only | 244 | 238 | 6 (1 was fulfilled, 5 not fulfilled) | 0 |
| M4-13 | 37,036 | 36,159 | 2 (both were fulfilled) | 875 (the purged ones, as in r1) |

- "Same verdict" includes undecided claims, which keep XBRL's `indeterminate` in the label run:
  - M4-12: 1,479 with a magnitude and 86 direction only;
  - M4-13: 9,204 indeterminate, 344 open and 11,016 unscorable.
- Where both verdicts are decided and equal, the outcome dates are equal. t0 is equal for every claim.
- **Assumption 2 holds, except for withdrawals.** The label run applies them on top: 168 claims (166 non-GAAP, 2 non-numeric) are
  `withdrawn`, and 57 of them were fulfilled in the evidence tables.

### Claims per family

| family | decided propositions | in revenue instead | restated mentions collapsed | claims (r1) | fulfilled share | evaluated 2019-2024 (r1) | companies evaluated |
|---|---|---|---|---|---|---|---|
| revenue | 6,822 | - | 2,800 | 4,022 (3,998) | 0.796 | 2,569 (2,545) | 132 |
| gross margin | 734 | - | 271 | 463 (463) | 0.695 | 268 (268) | 29 |
| capex | 4,332 | - | 2,505 | 1,821 (-) | 0.404 | 1,090 (-) | 130 |
| non-GAAP | 6,732 | - | 0 | 6,732 (6,732) | 0.798 | 4,270 (4,270) | 171 |
| directional | 6,978 | 6,297 | 174 | 507 (504) | 0.738 | 310 (307) | 99 |
| non-numeric | 15,597 | - | 0 | 15,597 (15,597) | 0.741 | 8,943 (8,943) | 282 |
| **all** | 41,195 | 6,297 | 5,750 | **29,142** (27,294) | 0.740 | **17,450** (16,333) | 289 |

- **Capex:**
  - by quantity, `capex_level_usd` 1,764, `capex_to_revenue_pct` 41 and `capex_yoy_pct` 16;
  - 49 of the 1,821 claims are withdrawn;
  - 2 keys (6 rows) had mentions that disagree on y and are dropped. No other family has such a key.
  - Capex overlaps with no other family: ADR-0045 leaves its `dir_verdict` indeterminate.
- **Non-GAAP:** the same 6,732 claims as r1, but 166 are now withdrawn (y = 0). The fulfilled share falls from 0.807 to 0.798.
- **Non-numeric:** the same 15,597 claims, 2 of them withdrawn.
- **Revenue (+24 claims) and directional (+3)** change with the label run and its processed run. Every revenue and gross-margin claim
  evaluated in r1 is evaluated again, with the same y and outcome date.
- **Missing quantity:** only the 15,597 non-numeric claims have no quantity, which is by design. The model sees the level "NA".

### Results: each family against its base rate

The columns are as in r1. The interval is company-clustered: 1,000 draws, seed 20261104.

| family (n; uncertainty) | model | Brier | Brier - B0 [95% interval] | ECE | reliability | resolution | AUC |
|---|---|---|---|---|---|---|---|
| revenue (2,569; 0.1696) | B0 base rate | 0.1720 | - | 0.0474 | 0.0024 | 0.0009 | - |
|  | per-family, raw | 0.1867 | +0.0147 [+0.0012, +0.0277] | 0.1269 | 0.0226 | 0.0053 | 0.611 |
|  | per-family, Platt | 0.1900 | +0.0180 [+0.0105, +0.0261] | 0.1208 | 0.0232 | 0.0027 | 0.549 |
|  | pooled, raw | 0.1702 | -0.0018 [-0.0111, +0.0076] | 0.0718 | 0.0095 | 0.0082 | 0.658 |
|  | pooled, Platt | 0.1674 | -0.0046 [-0.0118, +0.0026] | 0.0432 | 0.0051 | 0.0066 | 0.641 |
| gross margin (268; 0.2266) | B0 base rate | 0.2414 | - | 0.1783 | 0.0346 | 0.0176 | - |
|  | per-family, raw | 0.2437 | +0.0022 [-0.0277, +0.0390] | 0.1703 | 0.0348 | 0.0151 | 0.628 |
|  | per-family, Platt | 0.2439 | +0.0025 [-0.0303, +0.0454] | 0.1331 | 0.0244 | 0.0096 | 0.555 |
|  | pooled, raw | 0.2252 | -0.0162 [-0.0410, +0.0083] | 0.1068 | 0.0153 | 0.0165 | 0.640 |
|  | pooled, Platt | 0.2221 | -0.0194 [-0.0442, +0.0039] | 0.0787 | 0.0067 | 0.0091 | 0.625 |
| capex (1,090; 0.2375) | B0 base rate | 0.2374 | - | 0.0077 | 0.0001 | 0.0000 | - |
|  | per-family, raw | 0.2646 | +0.0272 [+0.0074, +0.0473] | 0.1588 | 0.0344 | 0.0065 | 0.578 |
|  | per-family, Platt | 0.2348 | -0.0026 [-0.0106, +0.0055] | 0.0439 | 0.0028 | 0.0054 | 0.574 |
|  | pooled, raw | 0.2450 | +0.0076 [-0.0095, +0.0250] | 0.0945 | 0.0160 | 0.0092 | 0.588 |
|  | pooled, Platt | 0.2417 | +0.0043 [-0.0090, +0.0171] | 0.0983 | 0.0145 | 0.0104 | 0.598 |
| non-GAAP (4,270; 0.1659) | B0 base rate | 0.1683 | - | 0.0498 | 0.0026 | 0.0010 | - |
|  | per-family, raw | 0.1727 | +0.0044 [-0.0083, +0.0185] | 0.1039 | 0.0174 | 0.0105 | 0.655 |
|  | per-family, Platt | 0.1726 | +0.0043 [+0.0003, +0.0090] | 0.0749 | 0.0118 | 0.0047 | 0.608 |
|  | pooled, raw | 0.1686 | +0.0003 [-0.0087, +0.0109] | 0.0786 | 0.0111 | 0.0081 | 0.652 |
|  | pooled, Platt | 0.1639 | -0.0044 [-0.0118, +0.0038] | 0.0427 | 0.0052 | 0.0068 | 0.644 |
| directional (310; 0.2074) | B0 base rate | 0.2121 | - | 0.0506 | 0.0026 | 0.0000 | - |
|  | per-family, raw | 0.2050 | -0.0070 [-0.0264, +0.0130] | 0.1091 | 0.0178 | 0.0195 | 0.658 |
|  | per-family, Platt | 0.2327 | +0.0206 [+0.0080, +0.0328] | 0.1450 | 0.0289 | 0.0059 | 0.475 |
|  | pooled, raw | 0.2323 | +0.0202 [+0.0019, +0.0381] | 0.1426 | 0.0312 | 0.0073 | 0.527 |
|  | pooled, Platt | 0.2237 | +0.0116 [-0.0010, +0.0254] | 0.1381 | 0.0224 | 0.0055 | 0.489 |
| non-numeric (8,943; 0.1955) | B0 base rate | 0.1962 | - | 0.0213 | 0.0005 | 0.0000 | - |
|  | per-family, raw | 0.1913 | -0.0049 [-0.0129, +0.0032] | 0.0770 | 0.0078 | 0.0118 | 0.655 |
|  | per-family, Platt | 0.1841 | -0.0121 [-0.0189, -0.0048] | 0.0256 | 0.0011 | 0.0122 | 0.657 |
|  | pooled, raw | 0.1877 | -0.0085 [-0.0156, -0.0008] | 0.0618 | 0.0048 | 0.0125 | 0.661 |
|  | pooled, Platt | 0.1839 | -0.0123 [-0.0185, -0.0052] | 0.0240 | 0.0009 | 0.0119 | 0.660 |
| **all families** (17,450; 0.1965) | B0 base rate | 0.1894 | - | 0.0215 | 0.0009 | 0.0079 | - |
|  | per-family, raw | 0.1917 | +0.0024 [-0.0041, +0.0086] | 0.0905 | 0.0116 | 0.0161 | 0.678 |
|  | per-family, Platt | 0.1871 | -0.0023 [-0.0069, +0.0024] | 0.0519 | 0.0036 | 0.0127 | 0.654 |
|  | pooled, raw | 0.1854 | -0.0040 [-0.0094, +0.0013] | 0.0649 | 0.0059 | 0.0167 | 0.684 |
|  | pooled, Platt | 0.1815 | -0.0079 [-0.0126, -0.0032] | 0.0253 | 0.0011 | 0.0153 | 0.679 |

- **Beating B0 with an interval below 0:**
  - non-numeric: per-family Platt, and pooled raw and Platt;
  - all families together: pooled Platt only;
  - revenue, gross margin, capex, non-GAAP and directional: no model.
- **Worse than B0 with an interval above 0:**
  - revenue: per-family raw +0.0147 [+0.0012, +0.0277] and per-family Platt +0.0180 [+0.0105, +0.0261];
  - capex: per-family raw +0.0272 [+0.0074, +0.0473];
  - non-GAAP: per-family Platt +0.0043 [+0.0003, +0.0090];
  - directional: per-family Platt +0.0206 [+0.0080, +0.0328] and pooled raw +0.0202 [+0.0019, +0.0381].
- **Against r1,** pooled Platt minus B0:

  | family | r1 | r2 |
  |---|---|---|
  | revenue | -0.0065 [-0.0143, +0.0011] | -0.0046 [-0.0118, +0.0026] |
  | gross margin | -0.0240 [-0.0462, -0.0039] | -0.0194 [-0.0442, +0.0039] |
  | non-GAAP | -0.0079 [-0.0152, -0.0008] | -0.0044 [-0.0118, +0.0038] |
  | directional | +0.0084 [-0.0050, +0.0220] | +0.0116 [-0.0010, +0.0254] |
  | non-numeric | -0.0138 [-0.0203, -0.0067] | -0.0123 [-0.0185, -0.0052] |
  | capex | - | +0.0043 [-0.0090, +0.0171] |
  | all families | -0.0109 [-0.0156, -0.0062] | -0.0079 [-0.0126, -0.0032] |

  - Gross margin and non-GAAP no longer beat B0 with an interval below 0.
  - Non-GAAP: 54 of its 4,270 evaluated claims change from fulfilled to withdrawn, and 155 take the withdrawal date as their outcome
    date. Its B0 Brier rises from 0.1593 to 0.1683.
  - Gross margin's 268 claims and its B0 (0.2414) are r1's. Its models change because of two things. The track record over all
    families now counts capex and the relabelled claims. The pooled model also trains on capex.
- **Revenue in 2021:** per-family Platt 0.1875 against B0's 0.1058 (r1: 0.186 against 0.107); pooled Platt 0.1264. This is r1's
  regime shift.

### Capex

- 1,821 claims, of which 1,090 are evaluated, in 130 companies. The fulfilled share is 0.404, and 0.388 among the evaluated claims.
- B0's Brier is 0.2374, against an uncertainty of 0.2375.
- **No model beats B0:**
  - per-family Platt: -0.0026 [-0.0106, +0.0055];
  - pooled Platt: +0.0043 [-0.0090, +0.0171];
  - pooled raw: +0.0076 [-0.0095, +0.0250];
  - per-family raw is worse: +0.0272 [+0.0074, +0.0473].
- AUC is 0.574-0.598.
- Pooled minus per-family (Platt) is +0.0069 [-0.0044, +0.0181]. It is the only family where pooled is worse on the point estimate,
  and its interval includes 0.
- Under ADR-0043 item 7, capex would show its base rate.
- The labels use ADR-0012's one-sided predicate (ADR-0045): spending above the guided range counts as fulfilled.

### Pooled against per-family, and what the rule chooses

The rule is unchanged from r1 and applies to the Platt pair. The difference is pooled minus per-family, per claim (negative means
pooled is better):

| family | n | raw [95% interval] | Platt [95% interval] |
|---|---|---|---|
| revenue | 2,569 | -0.0165 [-0.0266, -0.0074] | -0.0226 [-0.0313, -0.0146] |
| gross margin | 268 | -0.0184 [-0.0574, +0.0213] | -0.0218 [-0.0630, +0.0157] |
| capex | 1,090 | -0.0196 [-0.0342, -0.0063] | +0.0069 [-0.0044, +0.0181] |
| non-GAAP | 4,270 | -0.0041 [-0.0111, +0.0023] | -0.0087 [-0.0145, -0.0029] |
| directional | 310 | +0.0272 [+0.0046, +0.0533] | -0.0090 [-0.0279, +0.0099] |
| non-numeric | 8,943 | -0.0036 [-0.0063, -0.0010] | -0.0002 [-0.0026, +0.0023] |
| **all families** | 17,450 | -0.0063 [-0.0093, -0.0034] | **-0.0056 [-0.0081, -0.0032]** |

- **Decision: the pooled model replaces the per-family models, as in r1.** On the Platt pair it is lower by 0.0056 with an interval
  below 0 (r1: -0.0054 [-0.0078, -0.0028]), and no family is worse with an interval above 0.
- **The raw pair now reads differently.** Pooled is lower overall, -0.0063 [-0.0093, -0.0034], but directional is worse with an interval
  above 0 (+0.0272 [+0.0046, +0.0533]). On the raw pair the rule would therefore keep the per-family models. The rule was fixed before
  r1 to use the Platt pair.
- **Display (ADR-0043 item 7, proposed).** The pooled Platt probability would be shown for non-numeric only. In r1 it was shown for gross
  margin, non-GAAP and non-numeric. The other five families keep the base rate with its interval and n.

### By test year (all families)

| test year | n | B0 | per-family, raw | per-family, Platt | pooled, raw | pooled, Platt |
|---|---|---|---|---|---|---|
| 2019 | 3,569 | 0.2025 | 0.2048 | 0.1935 | 0.1948 | 0.1875 |
| 2020 | 3,160 | 0.2108 | 0.2221 | 0.2028 | 0.2124 | 0.2017 |
| 2021 | 3,384 | 0.1675 | 0.1685 | 0.1860 | 0.1621 | 0.1697 |
| 2022 | 3,377 | 0.1979 | 0.1934 | 0.1869 | 0.1927 | 0.1875 |
| 2023 | 2,889 | 0.1833 | 0.1869 | 0.1814 | 0.1831 | 0.1769 |
| 2024 | 1,071 | 0.1407 | 0.1395 | 0.1392 | 0.1310 | 0.1325 |

- Pooled Platt is lower than B0 in every test year except 2021 (0.1697 against 0.1675). In r1 it was lower in every year. These are point
  estimates, without intervals.

### Fits

- Every per-family model was fitted; no family fell back to B0 in any fold.
- The only Platt fallback is the one in r1: gross margin in 2022, with 26 calibration claims, keeps its raw p.

### Caveats (r2)

- **Evidence tables are still inputs.** The non-GAAP and non-numeric labels come from the label run. The first issues and some
  claim-side features still come from the evidence tables (above).
- **ADR-0043 and ADR-0045 are proposed.** Capex inherits ADR-0045's limits: the precision of its definition pattern is not measured,
  and no person checks a verdict.
- **The pooled model's training data changed** (capex was added and claims were relabelled). This moves the pooled numbers of families
  whose labels did not change, such as gross margin.
- **r1's other caveats still apply:**
  - no TabPFN;
  - no company size and no XBRL history of the measure;
  - SIC2 and the fiscal year end are current values, not values as of t0;
  - the intervals are not adjusted for multiplicity (6 families x 4 models against B0, plus the pooled comparison);
  - no LLM baseline;
  - development only.

## M4-15.9: rerun on the two-sided capex verdicts (`m415_families_20261121_r3`)

- **What changed from r2: only the label run.**
  - r3 reads `labels_20261120_r7` (schema `label_store_v5`, rule `resolve_v5`, processed run `proc_20261120_r1`; M4-14.5, draft PR
    #195), only through `split.read_split(..., "development")`.
  - Its capex predicate is two-sided (ADR-0045, proposed, revised 2026-11-20). A range is met only when the realized value lies inside
    it, and a point only within 5 % (`capex_level_usd`) or 0.5 point (the pct quantities) on either side. `>=` and `<=` stay one-sided.
  - Against r6, only capex verdicts change (M4-14.5): the development capex XBRL rows are 1,297 fulfilled and 2,943 not fulfilled
    (30.6 %; r6 43.7 %). Outside held-out, every other column of every row is equal, except `rule_version` and `label_run_id`.
  - The code, the other inputs, the features, folds, models, metrics and the selection rule are r2's.
- **Code:** `src/` and `tests/` are as at r2's commit 078a7c5. `run.json` records 2f6990e, a commit that adds only this rerun's work
  log entry. Its `plan_tasks` is the code's constant (M4-15.2-15.7); this run is M4-15.9.
- **Run:** local CPU, 9 s, in a new venv built from the frozen lock. A rerun to another directory (6 s) gave a byte-identical
  `metrics.json` and `predictions.parquet`; the two `run.json` files differ only in `seconds`.
  ```bash
  UV_PROJECT_ENVIRONMENT=<new dir>/venv uv run --python 3.13 --project src/predict --frozen python -m src.predict.families run \
      --labels ingest_outputs/labels/labels_20261120_r7/labels.parquet \
      --non-numeric ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv \
      --processed-dir ingest_outputs/processed_local/proc_20261120_r1 --out ingest_outputs/predict_local/m415_families_20261121_r3
  ```
- **Inputs** (sha256 in `run.json`):
  - `labels_20261120_r7/labels.parquet` (`a34f1b9b…`, as in its manifest);
  - every other input is r2's file, with r2's sha256: the M4-12 tables, r1's M4-13 table (`93cf488a…`) and `dim_company` of
    `proc_20261120_r1` (`e1768ff6…`);
  - the package versions are r2's: Python 3.13.15, LightGBM 4.7.0, scikit-learn 1.9.1, pandas 3.0.6, NumPy 2.5.4.
- **Evidence:** `docs/evidence/m4/multi_family/m415_families_20261121_r3/`:
  - `metrics.json` and `run.json`;
  - `tables_r6_vs_r7.json`, written by `compare_tables.py` in the same folder.
- **Entry:** `docs/worklog/longtimenos/1121.md`, "M4-15.9".
- **Held-out access log:** 0 lines before the run and 0 after (`run.json`). It does not exist in the main checkout either.

### The table: only capex's labels change

`compare_tables.py` builds the development table from r6 and from r7 with this code, and compares them claim by claim
(`tables_r6_vs_r7.json`):
- **The same claims.** Every family has r2's 29,142 claims, with the same first-issue keys, t0 and outcome dates. The conflicting
  keys, the collapsed mentions and the comparison with the evidence tables (plan assumption 2) are r2's.
- **Capex:** 481 of its 1,821 claims change y: 358 go from fulfilled to not fulfilled, and 123 the other way. Its fulfilled share falls
  from 0.404 to 0.275, and from 0.388 to 0.265 among the 1,090 evaluated claims.

  | capex claims | fulfilled | not fulfilled | withdrawn |
  |---|---|---|---|
  | r2 (`labels_20261120_r6`, one-sided) | 735 | 1,037 | 49 |
  | r3 (`labels_20261120_r7`, two-sided) | 500 | 1,272 | 49 |

- **No other family's y changes,** so their n and B0 are r2's.
- **Features:** only the track-record shares move, because they count capex outcomes.
  - `track_share_all` changes for 8,029 claims: revenue 957, gross margin 96, capex 855, non-GAAP 2,059, directional 130 and non-numeric
    3,932.
  - `track_share_family` changes for 855 capex claims.
  - Every other feature value is r2's.
  - So the other families' models change only through `track_share_all`. The pooled model also changes through capex's labels.

### Results: each family against its base rate

The columns are as in r1 and r2. The interval is company-clustered: 1,000 draws, seed 20261104.

| family (n; uncertainty) | model | Brier | Brier - B0 [95% interval] | ECE | reliability | resolution | AUC |
|---|---|---|---|---|---|---|---|
| revenue (2,569; 0.1696) | B0 base rate | 0.1720 | - | 0.0474 | 0.0024 | 0.0009 | - |
|  | per-family, raw | 0.1907 | +0.0187 [+0.0037, +0.0327] | 0.1318 | 0.0257 | 0.0047 | 0.599 |
|  | per-family, Platt | 0.1901 | +0.0181 [+0.0113, +0.0260] | 0.1209 | 0.0230 | 0.0025 | 0.541 |
|  | pooled, raw | 0.1681 | -0.0039 [-0.0147, +0.0066] | 0.0622 | 0.0080 | 0.0093 | 0.663 |
|  | pooled, Platt | 0.1671 | -0.0050 [-0.0141, +0.0036] | 0.0439 | 0.0058 | 0.0076 | 0.648 |
| gross margin (268; 0.2266) | B0 base rate | 0.2414 | - | 0.1783 | 0.0346 | 0.0176 | - |
|  | per-family, raw | 0.2418 | +0.0004 [-0.0273, +0.0331] | 0.1683 | 0.0338 | 0.0186 | 0.627 |
|  | per-family, Platt | 0.2425 | +0.0011 [-0.0272, +0.0386] | 0.1578 | 0.0316 | 0.0175 | 0.556 |
|  | pooled, raw | 0.2255 | -0.0159 [-0.0381, +0.0058] | 0.1011 | 0.0153 | 0.0124 | 0.637 |
|  | pooled, Platt | 0.2219 | -0.0195 [-0.0429, +0.0027] | 0.0603 | 0.0081 | 0.0121 | 0.629 |
| capex (1,090; 0.1948) | B0 base rate | 0.1956 | - | 0.0275 | 0.0008 | 0.0002 | - |
|  | per-family, raw | 0.2001 | +0.0045 [-0.0054, +0.0157] | 0.0960 | 0.0119 | 0.0076 | 0.602 |
|  | per-family, Platt | 0.1886 | -0.0070 [-0.0109, -0.0030] | 0.0116 | 0.0005 | 0.0062 | 0.600 |
|  | pooled, raw | 0.2039 | +0.0083 [-0.0026, +0.0199] | 0.0813 | 0.0134 | 0.0055 | 0.585 |
|  | pooled, Platt | 0.2130 | +0.0174 [+0.0050, +0.0297] | 0.1355 | 0.0231 | 0.0038 | 0.586 |
| non-GAAP (4,270; 0.1659) | B0 base rate | 0.1683 | - | 0.0498 | 0.0026 | 0.0010 | - |
|  | per-family, raw | 0.1726 | +0.0043 [-0.0088, +0.0190] | 0.1046 | 0.0176 | 0.0113 | 0.653 |
|  | per-family, Platt | 0.1735 | +0.0052 [+0.0007, +0.0101] | 0.0836 | 0.0119 | 0.0039 | 0.600 |
|  | pooled, raw | 0.1667 | -0.0016 [-0.0111, +0.0088] | 0.0700 | 0.0097 | 0.0085 | 0.656 |
|  | pooled, Platt | 0.1638 | -0.0045 [-0.0127, +0.0045] | 0.0433 | 0.0060 | 0.0080 | 0.651 |
| directional (310; 0.2074) | B0 base rate | 0.2121 | - | 0.0506 | 0.0026 | 0.0000 | - |
|  | per-family, raw | 0.2091 | -0.0030 [-0.0225, +0.0171] | 0.1172 | 0.0185 | 0.0152 | 0.638 |
|  | per-family, Platt | 0.2350 | +0.0229 [+0.0091, +0.0355] | 0.1483 | 0.0270 | 0.0029 | 0.469 |
|  | pooled, raw | 0.2235 | +0.0114 [-0.0065, +0.0294] | 0.1309 | 0.0213 | 0.0039 | 0.553 |
|  | pooled, Platt | 0.2200 | +0.0080 [-0.0059, +0.0216] | 0.1184 | 0.0165 | 0.0022 | 0.518 |
| non-numeric (8,943; 0.1955) | B0 base rate | 0.1962 | - | 0.0213 | 0.0005 | 0.0000 | - |
|  | per-family, raw | 0.1902 | -0.0060 [-0.0136, +0.0021] | 0.0773 | 0.0077 | 0.0128 | 0.660 |
|  | per-family, Platt | 0.1832 | -0.0130 [-0.0196, -0.0055] | 0.0254 | 0.0011 | 0.0123 | 0.662 |
|  | pooled, raw | 0.1866 | -0.0096 [-0.0174, -0.0015] | 0.0565 | 0.0046 | 0.0129 | 0.663 |
|  | pooled, Platt | 0.1837 | -0.0125 [-0.0196, -0.0047] | 0.0239 | 0.0013 | 0.0124 | 0.663 |
| **all families** (17,450; 0.1999) | B0 base rate | 0.1868 | - | 0.0227 | 0.0010 | 0.0140 | - |
|  | per-family, raw | 0.1877 | +0.0010 [-0.0055, +0.0073] | 0.0871 | 0.0095 | 0.0216 | 0.693 |
|  | per-family, Platt | 0.1840 | -0.0027 [-0.0074, +0.0017] | 0.0552 | 0.0037 | 0.0191 | 0.670 |
|  | pooled, raw | 0.1813 | -0.0054 [-0.0112, +0.0002] | 0.0555 | 0.0038 | 0.0218 | 0.701 |
|  | pooled, Platt | 0.1794 | -0.0073 [-0.0123, -0.0022] | 0.0242 | 0.0008 | 0.0205 | 0.697 |

- **Beating B0 with an interval below 0:**
  - capex: per-family Platt (new in r3);
  - non-numeric: per-family Platt, and pooled raw and Platt, as in r2;
  - all families together: pooled Platt only;
  - revenue, gross margin, non-GAAP and directional: no model.
- **Worse than B0 with an interval above 0:**
  - revenue: per-family raw +0.0187 [+0.0037, +0.0327] and per-family Platt +0.0181 [+0.0113, +0.0260];
  - capex: pooled Platt +0.0174 [+0.0050, +0.0297] (new in r3). Per-family raw is no longer worse;
  - non-GAAP: per-family Platt +0.0052 [+0.0007, +0.0101];
  - directional: per-family Platt +0.0229 [+0.0091, +0.0355]. Pooled raw is no longer worse.
- **Against r2,** the two Platt models (Brier minus B0):

  | family | per-family Platt, r2 | per-family Platt, r3 | pooled Platt, r2 | pooled Platt, r3 |
  |---|---|---|---|---|
  | revenue | +0.0180 [+0.0105, +0.0261] | +0.0181 [+0.0113, +0.0260] | -0.0046 [-0.0118, +0.0026] | -0.0050 [-0.0141, +0.0036] |
  | gross margin | +0.0025 [-0.0303, +0.0454] | +0.0011 [-0.0272, +0.0386] | -0.0194 [-0.0442, +0.0039] | -0.0195 [-0.0429, +0.0027] |
  | capex | -0.0026 [-0.0106, +0.0055] | -0.0070 [-0.0109, -0.0030] | +0.0043 [-0.0090, +0.0171] | +0.0174 [+0.0050, +0.0297] |
  | non-GAAP | +0.0043 [+0.0003, +0.0090] | +0.0052 [+0.0007, +0.0101] | -0.0044 [-0.0118, +0.0038] | -0.0045 [-0.0127, +0.0045] |
  | directional | +0.0206 [+0.0080, +0.0328] | +0.0229 [+0.0091, +0.0355] | +0.0116 [-0.0010, +0.0254] | +0.0080 [-0.0059, +0.0216] |
  | non-numeric | -0.0121 [-0.0189, -0.0048] | -0.0130 [-0.0196, -0.0055] | -0.0123 [-0.0185, -0.0052] | -0.0125 [-0.0196, -0.0047] |
  | **all families** | -0.0023 [-0.0069, +0.0024] | -0.0027 [-0.0074, +0.0017] | -0.0079 [-0.0126, -0.0032] | -0.0073 [-0.0123, -0.0022] |

  - Outside capex, these differences move by at most 0.0037 (directional, pooled Platt: +0.011649 to +0.007975 in `metrics.json`). No
    family outside capex changes its standing against B0 in a Platt model.

### Capex

- 1,821 claims, of which 1,090 are evaluated, in 130 companies. The fulfilled share is 0.275 (r2 0.404), and 0.265 among the evaluated
  claims (r2 0.388).
- B0's Brier is 0.1956 (r2 0.2374), against an uncertainty of 0.1948.

  | capex model | Brier, r2 | Brier - B0, r2 | Brier, r3 | Brier - B0, r3 | ECE, r3 | AUC, r3 |
  |---|---|---|---|---|---|---|
  | B0 base rate | 0.2374 | - | 0.1956 | - | 0.0275 | - |
  | per-family, raw | 0.2646 | +0.0272 [+0.0074, +0.0473] | 0.2001 | +0.0045 [-0.0054, +0.0157] | 0.0960 | 0.602 |
  | per-family, Platt | 0.2348 | -0.0026 [-0.0106, +0.0055] | 0.1886 | -0.0070 [-0.0109, -0.0030] | 0.0116 | 0.600 |
  | pooled, raw | 0.2450 | +0.0076 [-0.0095, +0.0250] | 0.2039 | +0.0083 [-0.0026, +0.0199] | 0.0813 | 0.585 |
  | pooled, Platt | 0.2417 | +0.0043 [-0.0090, +0.0171] | 0.2130 | +0.0174 [+0.0050, +0.0297] | 0.1355 | 0.586 |

- **Per-family Platt now beats B0** with an interval below 0: -0.0070 [-0.0109, -0.0030]. Per-family raw is no longer worse than B0.
- **Pooled Platt is now worse than B0** with an interval above 0: +0.0174 [+0.0050, +0.0297].
  - It is badly calibrated on capex: ECE 0.1355 and reliability 0.0231, against 0.0116 and 0.0005 for per-family Platt.
  - The pooled model has one Platt map for all families, and capex's fulfilled share among evaluated claims (0.265) is now far below the
    other families' (0.653-0.790).
  - Pooled raw is not worse with an interval above 0: +0.0083 [-0.0026, +0.0199].
- AUC is 0.585-0.602 (r2: 0.574-0.598).

### Pooled against per-family, and what the rule chooses

The rule is r1's and r2's, applied to the Platt pair. The difference is pooled minus per-family, per claim (negative means pooled is
better):

| family | n | raw, r3 | Platt, r3 | raw, r2 | Platt, r2 |
|---|---|---|---|---|---|
| revenue | 2,569 | -0.0226 [-0.0325, -0.0127] | -0.0230 [-0.0330, -0.0148] | -0.0165 [-0.0266, -0.0074] | -0.0226 [-0.0313, -0.0146] |
| gross margin | 268 | -0.0163 [-0.0502, +0.0195] | -0.0206 [-0.0531, +0.0101] | -0.0184 [-0.0574, +0.0213] | -0.0218 [-0.0630, +0.0157] |
| capex | 1,090 | +0.0038 [-0.0076, +0.0149] | **+0.0244 [+0.0128, +0.0357]** | -0.0196 [-0.0342, -0.0063] | +0.0069 [-0.0044, +0.0181] |
| non-GAAP | 4,270 | -0.0060 [-0.0130, +0.0007] | -0.0097 [-0.0166, -0.0025] | -0.0041 [-0.0111, +0.0023] | -0.0087 [-0.0145, -0.0029] |
| directional | 310 | +0.0144 [-0.0082, +0.0382] | -0.0149 [-0.0360, +0.0066] | +0.0272 [+0.0046, +0.0533] | -0.0090 [-0.0279, +0.0099] |
| non-numeric | 8,943 | -0.0037 [-0.0067, -0.0007] | +0.0005 [-0.0022, +0.0034] | -0.0036 [-0.0063, -0.0010] | -0.0002 [-0.0026, +0.0023] |
| **all families** | 17,450 | -0.0064 [-0.0094, -0.0037] | **-0.0046 [-0.0074, -0.0017]** | -0.0063 [-0.0093, -0.0034] | -0.0056 [-0.0081, -0.0032] |

- **Decision: the per-family models stay (r2: pooled).**
  - On the Platt pair, pooled is lower overall, with an interval below 0: -0.0046 [-0.0074, -0.0017].
  - But capex is worse under pooled, with an interval above 0: +0.0244 [+0.0128, +0.0357] (r2: +0.0069 [-0.0044, +0.0181]).
  - The pooled model replaces the per-family models only if no family is worse, so the per-family models are kept.
  - Over all families, pooled Platt beats B0 with an interval below 0 (-0.0073 [-0.0123, -0.0022]) and per-family Platt does not
    (-0.0027 [-0.0074, +0.0017]). The rule keeps the per-family models anyway, because one family is worse under pooled.
- **The raw pair now reads the other way.** Pooled is lower overall, -0.0064 [-0.0094, -0.0037], and no family is worse with an interval
  above 0: directional's +0.0144 [-0.0082, +0.0382] now includes 0 (r2: +0.0272 [+0.0046, +0.0533]). On the raw pair the rule would
  pick the pooled model. The rule was fixed before r1 to use the Platt pair.
- **The decision turns on one family's labels.** Changing only capex's labels flipped both readings between r2 and r3.
- **Display (ADR-0043 item 7, proposed).** With the per-family models, the per-family Platt probability would be shown for capex and
  non-numeric, where it beats B0 with an interval below 0. Revenue, gross margin, non-GAAP and directional keep the base rate with its
  interval and n. In r2 (pooled), only non-numeric's was shown. Revenue stays under ADR-0028 in any case.

### By test year (all families)

| test year | n | B0 | per-family, raw | per-family, Platt | pooled, raw | pooled, Platt |
|---|---|---|---|---|---|---|
| 2019 | 3,569 | 0.2007 | 0.2045 | 0.1918 | 0.1936 | 0.1876 |
| 2020 | 3,160 | 0.2078 | 0.2151 | 0.1994 | 0.2085 | 0.2002 |
| 2021 | 3,384 | 0.1657 | 0.1639 | 0.1829 | 0.1600 | 0.1680 |
| 2022 | 3,377 | 0.1938 | 0.1885 | 0.1831 | 0.1829 | 0.1810 |
| 2023 | 2,889 | 0.1803 | 0.1828 | 0.1771 | 0.1776 | 0.1746 |
| 2024 | 1,071 | 0.1398 | 0.1373 | 0.1377 | 0.1326 | 0.1353 |

- Pooled Platt is lower than B0 in every test year except 2021 (0.1680 against 0.1657), as in r2.
- Per-family Platt is higher than B0 only in 2021 (0.1829 against 0.1657).
- These are point estimates, without intervals.

### Fits

- Every per-family model was fitted; no family fell back to B0 in any fold.
- The only Platt fallback is r1's and r2's: gross margin in 2022, with 26 calibration claims, keeps its raw p.

### Caveats (r3)

- **The decision turns on capex,** whose labels follow ADR-0045, which is proposed. Its 5 % point band is a choice, set from the widths
  of the guided ranges (ADR-0045 item 6). If the team changes the predicate or the band, capex and the decision are rerun.
- **One Platt map for the pooled model.** It miscalibrates capex, whose fulfilled share is far from the other families'. No other
  calibration of the pooled model was tried.
- **ADR-0043 and ADR-0045 are proposed.** Nothing here is a decision to serve these probabilities.
- **r2's other caveats still apply:**
  - the evidence tables still give the first issues and some claim-side features;
  - no TabPFN;
  - no company size and no XBRL history of the measure;
  - SIC2 and the fiscal year end are current values, not values as of t0;
  - the intervals are not adjusted for multiplicity (6 families x 4 models against B0, plus the pooled comparison);
  - no LLM baseline;
  - development only.


## M4-15.3-15.5 completed and M4-15.8: the final label run, with the XBRL features and TabPFN (`m415_families_20261123_r4`)

- **What changed from r3:**
  - **The label run:** `labels_20261123_r2` (schema `label_store_v5`, rule `resolve_v5`, processed run `proc_20261122_r1`, 216,908
    rows). It holds all 350 companies, including the 11 that came back on 2026-11-22 and 2026-11-23 (PRs #202-#205). It is read only
    through `split.read_split(..., "development")`.
  - **The evidence files:** each evidence argument now takes several files. r4 reads the eight that the label run's manifest lists:
    the full M4-12 and M4-13 runs, plus the runs of the returned companies (`*_d25c`, `*_d25d`). The merged M4-13 file
    (`93cf488a…`) is the table of the manifest's `v3_full/verdicts.csv.gz` (`ec4b468d…`): 37,036 rows and 28 columns, every value
    equal (checked 2026-11-23).
  - **M4-15.3 (company size and the measure's XBRL history):** four numeric features from first-reported values in
    `fin_periods` of `proc_20261122_r1`. Each value is known strictly before t0, and only periods with `period_status` `ok` are used:
    - `size_log_revenue`: log10 of the latest fiscal-year revenue (every family);
    - `hist_fy_yoy`: the latest fiscal-year change of the claim's XBRL measure: revenue, gross margin or capex (for a directional
      claim, its metric family's);
    - `hist_q_yoy`: the same on the latest quarter;
    - `hist_level`: the latest gross margin, or capex over revenue of the same year.
    No licensed data is used. `known_xbrl_*` holds the latest known date, and `check_point_in_time` asserts it is before t0.
  - **M4-15.4:** TabPFN v2 (public weights, CPU, defaults, seed 20261104) for every fit with at most 10,000 training claims, and
    LightGBM with `models.CONFIG` above that (ADR-0043 item 4). The per-family LightGBM models of r1-r3 are kept as a reported
    variant (`family_lgbm_*`).
  - The folds, the Platt step, the metrics, the bootstrap and the selection rule are r3's. The features and the TabPFN rule were
    written in the entry before the run.
- **Code:** run r4 at `ed2f8f4`; the bundle and the predictions at `d3ab325`, which renames the bundle record to `run.json` and fixes
  two docstrings. `src` was clean for all three. `pytest tests/predict` in a new venv (no `research` group, as in CI): 134 passed,
  0 skipped.
- **Run:** GCP VM `claimledger-m415r4` (n2-standard-16, no service account, inputs by `gcloud compute scp`, sha256 checked on the
  VM). r4 took 4,370 s: folds 2019-2024 took 691, 1,458, 615, 915, 300 and 381 s. TabPFN 10.2.0, torch 2.15.0, 15 threads, Python
  3.13.15, LightGBM 4.7.0. The VM was deleted after the run (cost in the entry).
  ```bash
  uv run --project src/predict --group research python -m src.predict.families run --tabpfn --threads 15 \
      --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet \
      --non-numeric ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv \
                    docs/evidence/m4/non_numeric_pilot/v3_d25c/verdicts.csv docs/evidence/m4/non_numeric_pilot/v3_d25d/verdicts.csv \
      --nongaap-full docs/evidence/m4/nongaap_full/v1/verdicts.csv.gz docs/evidence/m4/nongaap_full/v1_d25c/verdicts.csv \
                     docs/evidence/m4/nongaap_full/v1_d25d/verdicts.csv \
      --nongaap-direction docs/evidence/m4/nongaap_direction/v1/verdicts.csv docs/evidence/m4/nongaap_direction/v1_d25c/verdicts.csv \
      --processed-dir ingest_outputs/processed_local/proc_20261122_r1 --out ingest_outputs/predict_local/m415_families_20261123_r4
  ```
- **Inputs** (sha256 in `run.json`):
  - `labels_20261123_r2/labels.parquet` (`13661d96…`, as in its manifest);
  - `dim_company` (`77006e1f…`) and `fin_periods` (`c7b8e066…`) of `proc_20261122_r1`;
  - the three M4-13 files and the five M4-12 files above.
- **Evidence:** `docs/evidence/m4/multi_family/`:
  - `m415_families_20261123_r4/`: `metrics.json`, `run.json`, and `tables_r7_vs_r2.json` with the `compare_tables.py` that wrote it;
  - `m415_bundle_20261123_r1/run.json`: the serving bundle's record;
  - `m415_live_20261123_r1/run.json`: the record of the live predictions.
- **Entry:** `docs/worklog/longtimenos/1123.md`, "M4-15 completed".
- **Held-out access log:** 0 lines before and after r4, the bundle, the predictions and the table comparison.
- **Cross-machine check:** r4's LightGBM-only per-family probabilities on the VM (Linux, x86_64) equal those of a LightGBM-only run on
  a Mac (arm64), within 3.3e-16, for all 18,159 evaluated claims.

### The table: r3's claims plus those of the returned companies

`compare_tables.py` builds the development table from r7 (r3's label run) and from r2 with this code, and compares them claim by claim:
- **r3's 29,142 claims are all in r4**, with the same family, y, t0 and outcome date.
- **r4 adds 1,182 claims, all from the 11 returned companies:** revenue 106, gross margin 2, capex 20, non-GAAP 427, directional 16
  and non-numeric 611. No claim is dropped.
- **Companies with claims:** 334 in r3, 345 in r4. Total claims: 30,324, of which 18,159 are evaluated in 2019-2024 (r3: 17,450).
- **XBRL features, share of claims with a value:**
  - size: 98-99 % in every family except non-numeric (91 %);
  - the measure's history: 98-100 % in revenue, gross margin, capex and directional, and none in non-GAAP and non-numeric (no XBRL
    measure);
  - `hist_level`: gross margin and capex only.

### Results: each family against its base rate

"Per-family (item 4)" is ADR-0043 item 4's model: TabPFN, or LightGBM above 10,000 training claims. That is non-numeric in 2023 and
2024 only; every other per-family fit is TabPFN. The pooled model is TabPFN in 2019 and 2020 and LightGBM from 2021. The interval is
company-clustered: 1,000 draws, seed 20261104.

| family (n; uncertainty) | model | Brier | Brier - B0 [95% interval] | ECE | reliability | resolution | AUC |
|---|---|---|---|---|---|---|---|
| revenue (2,648; 0.1681) | B0 base rate | 0.1704 | - | 0.0482 | 0.0024 | 0.0011 | - |
|  | per-family (item 4), raw | 0.1699 | -0.0004 [-0.0098, +0.0090] | 0.0630 | 0.0091 | 0.0070 | 0.638 |
|  | per-family (item 4), Platt | 0.1840 | +0.0137 [+0.0078, +0.0197] | 0.0985 | 0.0185 | 0.0015 | 0.544 |
|  | per-family LightGBM, raw | 0.1860 | +0.0156 [+0.0023, +0.0291] | 0.1240 | 0.0238 | 0.0057 | 0.612 |
|  | per-family LightGBM, Platt | 0.1835 | +0.0131 [+0.0082, +0.0185] | 0.1050 | 0.0195 | 0.0036 | 0.543 |
|  | pooled, raw | 0.1611 | -0.0093 [-0.0189, -0.0000] | 0.0458 | 0.0063 | 0.0125 | 0.692 |
|  | pooled, Platt | 0.1660 | -0.0043 [-0.0124, +0.0041] | 0.0456 | 0.0063 | 0.0089 | 0.653 |
| gross margin (268; 0.2266) | B0 base rate | 0.2409 | - | 0.1772 | 0.0340 | 0.0176 | - |
|  | per-family (item 4), raw | 0.2332 | -0.0076 [-0.0256, +0.0105] | 0.1237 | 0.0217 | 0.0147 | 0.614 |
|  | per-family (item 4), Platt | 0.2493 | +0.0085 [-0.0123, +0.0318] | 0.1615 | 0.0331 | 0.0106 | 0.517 |
|  | per-family LightGBM, raw | 0.2821 | +0.0413 [+0.0013, +0.0885] | 0.2188 | 0.0638 | 0.0084 | 0.566 |
|  | per-family LightGBM, Platt | 0.2594 | +0.0185 [-0.0136, +0.0629] | 0.1631 | 0.0388 | 0.0047 | 0.497 |
|  | pooled, raw | 0.2179 | -0.0229 [-0.0419, -0.0059] | 0.1060 | 0.0142 | 0.0206 | 0.677 |
|  | pooled, Platt | 0.2250 | -0.0158 [-0.0322, -0.0002] | 0.1149 | 0.0162 | 0.0188 | 0.649 |
| capex (1,104; 0.1941) | B0 base rate | 0.1949 | - | 0.0289 | 0.0009 | 0.0002 | - |
|  | per-family (item 4), raw | 0.1863 | -0.0087 [-0.0154, -0.0019] | 0.0302 | 0.0013 | 0.0094 | 0.636 |
|  | per-family (item 4), Platt | 0.1876 | -0.0073 [-0.0137, -0.0010] | 0.0456 | 0.0025 | 0.0091 | 0.625 |
|  | per-family LightGBM, raw | 0.2159 | +0.0210 [+0.0076, +0.0339] | 0.1345 | 0.0260 | 0.0048 | 0.588 |
|  | per-family LightGBM, Platt | 0.1925 | -0.0024 [-0.0079, +0.0023] | 0.0366 | 0.0028 | 0.0039 | 0.575 |
|  | pooled, raw | 0.1900 | -0.0049 [-0.0143, +0.0053] | 0.0580 | 0.0065 | 0.0104 | 0.644 |
|  | pooled, Platt | 0.2054 | +0.0105 [-0.0018, +0.0224] | 0.1393 | 0.0215 | 0.0099 | 0.635 |
| non-GAAP (4,542; 0.1636) | B0 base rate | 0.1662 | - | 0.0427 | 0.0019 | 0.0006 | - |
|  | per-family (item 4), raw | 0.1598 | -0.0064 [-0.0173, +0.0045] | 0.0534 | 0.0091 | 0.0128 | 0.692 |
|  | per-family (item 4), Platt | 0.1709 | +0.0047 [-0.0001, +0.0096] | 0.0691 | 0.0130 | 0.0052 | 0.615 |
|  | per-family LightGBM, raw | 0.1697 | +0.0036 [-0.0087, +0.0162] | 0.1006 | 0.0167 | 0.0107 | 0.655 |
|  | per-family LightGBM, Platt | 0.1688 | +0.0027 [-0.0020, +0.0071] | 0.0699 | 0.0092 | 0.0045 | 0.605 |
|  | pooled, raw | 0.1586 | -0.0076 [-0.0147, +0.0006] | 0.0521 | 0.0068 | 0.0116 | 0.689 |
|  | pooled, Platt | 0.1634 | -0.0028 [-0.0092, +0.0042] | 0.0577 | 0.0069 | 0.0068 | 0.647 |
| directional (320; 0.2075) | B0 base rate | 0.2117 | - | 0.0478 | 0.0023 | 0.0000 | - |
|  | per-family (item 4), raw | 0.1796 | -0.0321 [-0.0447, -0.0194] | 0.0490 | 0.0048 | 0.0326 | 0.743 |
|  | per-family (item 4), Platt | 0.2158 | +0.0040 [-0.0085, +0.0180] | 0.1146 | 0.0201 | 0.0106 | 0.578 |
|  | per-family LightGBM, raw | 0.2159 | +0.0042 [-0.0128, +0.0241] | 0.1323 | 0.0247 | 0.0147 | 0.639 |
|  | per-family LightGBM, Platt | 0.2386 | +0.0268 [+0.0140, +0.0418] | 0.1762 | 0.0329 | 0.0032 | 0.455 |
|  | pooled, raw | 0.2150 | +0.0033 [-0.0115, +0.0189] | 0.1003 | 0.0173 | 0.0089 | 0.571 |
|  | pooled, Platt | 0.2207 | +0.0089 [-0.0021, +0.0210] | 0.1131 | 0.0181 | 0.0051 | 0.514 |
| non-numeric (9,277; 0.1958) | B0 base rate | 0.1965 | - | 0.0203 | 0.0004 | 0.0000 | - |
|  | per-family (item 4), raw | 0.1830 | -0.0135 [-0.0199, -0.0067] | 0.0652 | 0.0044 | 0.0170 | 0.683 |
|  | per-family (item 4), Platt | 0.1785 | -0.0180 [-0.0256, -0.0105] | 0.0124 | 0.0003 | 0.0166 | 0.684 |
|  | per-family LightGBM, raw | 0.1856 | -0.0109 [-0.0185, -0.0039] | 0.0697 | 0.0052 | 0.0151 | 0.671 |
|  | per-family LightGBM, Platt | 0.1805 | -0.0160 [-0.0231, -0.0088] | 0.0191 | 0.0005 | 0.0148 | 0.673 |
|  | pooled, raw | 0.1827 | -0.0138 [-0.0229, -0.0043] | 0.0363 | 0.0021 | 0.0148 | 0.676 |
|  | pooled, Platt | 0.1791 | -0.0174 [-0.0249, -0.0094] | 0.0150 | 0.0004 | 0.0164 | 0.685 |
| all families (18,159; 0.1990) | B0 base rate | 0.1859 | - | 0.0217 | 0.0008 | 0.0139 | - |
|  | per-family (item 4), raw | 0.1762 | -0.0098 [-0.0147, -0.0048] | 0.0475 | 0.0026 | 0.0253 | 0.716 |
|  | per-family (item 4), Platt | 0.1797 | -0.0062 [-0.0105, -0.0019] | 0.0298 | 0.0018 | 0.0204 | 0.683 |
|  | per-family LightGBM, raw | 0.1855 | -0.0004 [-0.0061, +0.0055] | 0.0806 | 0.0084 | 0.0218 | 0.696 |
|  | per-family LightGBM, Platt | 0.1809 | -0.0050 [-0.0090, -0.0008] | 0.0391 | 0.0025 | 0.0201 | 0.675 |
|  | pooled, raw | 0.1750 | -0.0109 [-0.0165, -0.0052] | 0.0355 | 0.0017 | 0.0252 | 0.718 |
|  | pooled, Platt | 0.1763 | -0.0096 [-0.0148, -0.0047] | 0.0147 | 0.0003 | 0.0227 | 0.706 |

- **Beating B0 with an interval below 0:**
  - capex: per-family raw and Platt;
  - directional: per-family raw only, -0.0321 [-0.0447, -0.0194];
  - non-numeric: every model;
  - gross margin: pooled raw and Platt;
  - revenue: pooled raw only, -0.0093 [-0.0189, -0.0000];
  - non-GAAP: no model;
  - all families together: every model except per-family LightGBM raw.
- **Worse than B0 with an interval above 0:**
  - revenue: per-family Platt, +0.0137 [+0.0078, +0.0197], and both LightGBM variants;
  - gross margin: LightGBM raw;
  - capex: LightGBM raw;
  - directional: LightGBM Platt.
- **TabPFN against LightGBM (per family, the paired difference in the next table):**
  - raw: TabPFN is better overall, -0.0093 [-0.0119, -0.0067], and in revenue, gross margin, capex, non-GAAP and directional;
  - Platt: no difference overall, -0.0013 [-0.0029, +0.0004]; only directional is better, -0.0228 [-0.0329, -0.0118].
- **The Platt step hurts TabPFN.** In every family except non-numeric, TabPFN's raw p has a lower Brier than its Platt p. The gap is
  0.011-0.036 in revenue, gross margin, non-GAAP and directional, and 0.001 in capex. The AUC over all folds falls too (directional:
  0.743 raw, 0.578 Platt), because each fold has its own map: revenue's slope runs from 0.16 (2023) to 1.03 (2024). The rule was fixed
  before r1 to use the Platt pair, and it is not changed here.
- **Against r3** (Brier minus B0; r3's per-family model was LightGBM):

  | family | n, r3 / r4 | B0 Brier, r3 / r4 | per-family Platt, r3 (LightGBM) | per-family Platt, r4 (item 4) | pooled Platt, r3 | pooled Platt, r4 |
  |---|---|---|---|---|---|---|
  | revenue | 2,569 / 2,648 | 0.1720 / 0.1704 | +0.0181 [+0.0113, +0.0260] | +0.0137 [+0.0078, +0.0197] | -0.0050 [-0.0141, +0.0036] | -0.0043 [-0.0124, +0.0041] |
  | gross margin | 268 / 268 | 0.2414 / 0.2409 | +0.0011 [-0.0272, +0.0386] | +0.0085 [-0.0123, +0.0318] | -0.0195 [-0.0429, +0.0027] | -0.0158 [-0.0322, -0.0002] |
  | capex | 1,090 / 1,104 | 0.1956 / 0.1949 | -0.0070 [-0.0109, -0.0030] | -0.0073 [-0.0137, -0.0010] | +0.0174 [+0.0050, +0.0297] | +0.0105 [-0.0018, +0.0224] |
  | non-GAAP | 4,270 / 4,542 | 0.1683 / 0.1662 | +0.0052 [+0.0007, +0.0101] | +0.0047 [-0.0001, +0.0096] | -0.0045 [-0.0127, +0.0045] | -0.0028 [-0.0092, +0.0042] |
  | directional | 310 / 320 | 0.2121 / 0.2117 | +0.0229 [+0.0091, +0.0355] | +0.0040 [-0.0085, +0.0180] | +0.0080 [-0.0059, +0.0216] | +0.0089 [-0.0021, +0.0210] |
  | non-numeric | 8,943 / 9,277 | 0.1962 / 0.1965 | -0.0130 [-0.0196, -0.0055] | -0.0180 [-0.0256, -0.0105] | -0.0125 [-0.0196, -0.0047] | -0.0174 [-0.0249, -0.0094] |
  | **all families** | 17,450 / 18,159 | 0.1868 / 0.1859 | -0.0027 [-0.0074, +0.0017] | -0.0062 [-0.0105, -0.0019] | -0.0073 [-0.0123, -0.0022] | -0.0096 [-0.0148, -0.0047] |

### Pooled against per-family, and what the rule chooses

The difference is per claim and paired (negative: the first model is better). The last two columns compare item 4's per-family
models with the LightGBM-only ones.

| group | pooled - per-family, Platt | pooled - per-family, raw | per-family (item 4) - LightGBM-only, Platt | raw |
|---|---|---|---|---|
| all families | -0.0034 [-0.0057, -0.0009] | -0.0011 [-0.0042, +0.0021] | -0.0013 [-0.0029, +0.0004] | -0.0093 [-0.0119, -0.0067] |
| revenue | -0.0180 [-0.0247, -0.0115] | -0.0089 [-0.0143, -0.0041] | +0.0006 [-0.0041, +0.0050] | -0.0161 [-0.0262, -0.0071] |
| gross margin | -0.0243 [-0.0433, -0.0076] | -0.0153 [-0.0377, +0.0073] | -0.0101 [-0.0435, +0.0163] | -0.0489 [-0.0905, -0.0157] |
| capex | +0.0178 [+0.0072, +0.0275] | +0.0037 [-0.0025, +0.0105] | -0.0049 [-0.0099, +0.0008] | -0.0296 [-0.0402, -0.0179] |
| non-GAAP | -0.0075 [-0.0130, -0.0016] | -0.0012 [-0.0073, +0.0051] | +0.0021 [-0.0008, +0.0049] | -0.0100 [-0.0147, -0.0048] |
| directional | +0.0049 [-0.0086, +0.0190] | +0.0354 [+0.0208, +0.0514] | -0.0228 [-0.0329, -0.0118] | -0.0363 [-0.0559, -0.0197] |
| non-numeric | +0.0006 [-0.0015, +0.0030] | -0.0003 [-0.0052, +0.0046] | -0.0020 [-0.0041, +0.0002] | -0.0026 [-0.0052, +0.0001] |

- **Decision: the per-family models stay, as in r3.**
  - On the Platt pair, pooled is lower overall, with an interval below 0: -0.0034 [-0.0057, -0.0009].
  - But capex is worse under pooled, with an interval above 0: +0.0178 [+0.0072, +0.0275]. So the per-family models are kept.
- **The raw pair reads the same way this time.** Pooled is not lower overall (-0.0011 [-0.0042, +0.0021]), and directional is worse
  under it (+0.0354 [+0.0208, +0.0514]). In r3 the raw pair would have picked pooled.
- **Display (ADR-0043 item 7, accepted 2026-11-23).** The kept model is per-family Platt:
  - **shown:** capex, -0.0073 [-0.0137, -0.0010], and non-numeric, -0.0180 [-0.0256, -0.0105];
  - **base rate with its interval and n:** revenue, gross margin, non-GAAP and directional;
  - revenue's served numbers stay under ADR-0028 and the M4-01 freeze in any case.

### By test year (all families)

| test year | n | B0 | per-family Platt | per-family LightGBM Platt | pooled Platt |
|---|---|---|---|---|---|
| 2019 | 3,732 | 0.2004 | 0.1871 | 0.1879 | 0.1824 |
| 2020 | 3,308 | 0.2106 | 0.1942 | 0.2000 | 0.2001 |
| 2021 | 3,509 | 0.1628 | 0.1809 | 0.1744 | 0.1634 |
| 2022 | 3,503 | 0.1918 | 0.1780 | 0.1820 | 0.1802 |
| 2023 | 3,014 | 0.1780 | 0.1734 | 0.1742 | 0.1703 |
| 2024 | 1,093 | 0.1390 | 0.1293 | 0.1357 | 0.1285 |

- Per-family Platt is lower than B0 in every test year except 2021 (0.1809 against 0.1628). Point estimates, without intervals.

### Fits

- No family fell back to B0 in any fold.
- The only Platt fallback is gross margin in 2022 (26 calibration claims), as in r1-r3.
- Every fold's Platt slope for item 4's models is positive. Among the LightGBM variant's maps, directional in 2020 has a negative
  slope (-0.31, 62 calibration claims).

### Serving bundle (M4-15.8) and the live predictions

- **Bundle:** `m415_bundle_20261123_r1`, published create-only on 2026-11-24 to `gs://claimledger/models/m415_bundle_20261123_r1/`
  (`docs/evidence/m5/serving_20261124_r1/`). It holds the variant the rule keeps:
  per-family Platt. Fitted as a 2025 fold would be: trained on development claims resolved before 2024-01-01, and Platt-calibrated on
  those resolved in 2024. So every development claim is used, and nothing is calibrated in sample.
  - **Files:** `run.json` (groups, Platt maps, base rates, display flags, the selection run's sha256, the inputs' sha256, code commit,
    seed); one TabPFN training context per TabPFN family, which `predict` refits (TabPFN stores no weights); the LightGBM model of
    non-numeric; `track.parquet` (the development outcomes that a live claim's track record counts).
  - **No licensed input:** the features come from the label store, `dim_company` and XBRL `fin_periods`. The bundle is publishable.
  - **Fit:** 270 s on the VM, at `d3ab325`.

| family | model | training claims | calibration claims | Platt slope, intercept | base rate [Wilson 95%] | n | development Brier - B0 of the kept model | shown |
|---|---|---|---|---|---|---|---|---|
| revenue | tabpfn | 3,619 | 509 | +0.863, -0.073 | 0.797 [0.784, 0.809] | 4,128 | +0.0137 [+0.0078, +0.0197] | no |
| gross margin | tabpfn | 409 | 56 | -0.202, +1.624 | 0.695 [0.651, 0.735] | 465 | +0.0085 [-0.0123, +0.0318] | no |
| capex | tabpfn | 1,616 | 225 | +0.748, -0.022 | 0.274 [0.254, 0.295] | 1,841 | -0.0073 [-0.0137, -0.0010] | **yes** |
| non-GAAP | tabpfn | 6,222 | 937 | +0.427, +0.759 | 0.803 [0.794, 0.812] | 7,159 | +0.0047 [-0.0001, +0.0096] | no |
| directional | tabpfn | 467 | 56 | +0.844, -0.174 | 0.736 [0.697, 0.772] | 523 | +0.0040 [-0.0085, +0.0180] | no |
| non-numeric | lightgbm | 14,673 | 1,535 | +0.829, +0.002 | 0.740 [0.733, 0.746] | 16,208 | -0.0180 [-0.0256, -0.0105] | **yes** |

  - **Gross margin's Platt slope is negative** (-0.202), fitted on 56 claims resolved in 2024. Its `p_fulfilled` therefore reverses
    the model's ranking. Gross margin is not shown (item 7), so the app shows its base rate. Every fold's slope was positive (above).
- **Commands:**
  ```bash
  uv run --project src/predict --group research python -m src.predict.families fit-bundle --tabpfn --threads 15 <r4's inputs> \
      --metrics ingest_outputs/predict_local/m415_families_20261123_r4/metrics.json --out ingest_outputs/predict_local/m415_bundle_20261123_r1
  uv run --project src/predict --group research python -m src.predict.families predict --threads 15 \
      --bundle ingest_outputs/predict_local/m415_bundle_20261123_r1 \
      --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet --processed-dir ingest_outputs/processed_local/proc_20261122_r1 \
      --out ingest_outputs/predict_local/m415_live_20261123_r1
  ```
- **Live predictions:** `ingest_outputs/predict_local/m415_live_20261123_r1/predictions_families.parquet` (local; not uploaded), with
  its `run.json`. The columns are the API's (`src/predict/README.md`).
  - **Rows:** 1,138 open claim mentions of `labels_20261123_r2` (550 first issues, 151 companies, t0 2025-01-22 to 2026-10-29): revenue
    544, gross margin 43, capex 492 and directional 59. 102 s on the VM, at `d3ab325`.
  - **Shown:** 492 rows, all capex (item 7).
  - **Not scored:** non-GAAP and non-numeric, because the label store does not mark which of their claims are open.

### Caveats (r4)

- **The Platt step:** TabPFN's raw p beats its Platt p in five of six families (above). Using raw would be a new rule, fixed before a
  new run.
- **The decision and the display both turn on capex,** whose labels follow ADR-0045 (accepted 2026-11-23).
- **Live track record:** a live claim's track record counts development outcomes only (before 2025), because held-out outcomes are not
  used for model work. For development claims it counts every outcome before t0. This is a difference between training and serving.
- **XBRL features:** non-GAAP and non-numeric get only company size. Revenue has no `hist_level`. SIC2 and the fiscal year end are
  current values, not values as of t0.
- **Multiplicity:** the intervals are not adjusted (6 families x 6 models against B0, plus the pooled and the TabPFN comparisons).
- **Not done here:** no LLM baseline. Development only; the held-out set is not read.

## M4-15.10: one unified model for all families, chosen by performance (`m415_unified_20261124_r1`)

- **What:** four unified models (one model for all six families, with the family as a feature) against r4's per-family and pooled
  models, on r4's table, features, folds and calibration claims:
  - `unified_lgbm`: LightGBM (`models.CONFIG`) on all training claims;
  - `unified_tpfn10k`: TabPFN v2 on at most 10,000 training claims (families under a common cap are kept whole, larger ones are
    sampled down to it, seed 20261104);
  - `unified_tpfn25`: TabPFN 2.5 on all training claims (5,382 to 23,675 per fold);
  - `unified_tpfn35`: TabPFN 3.5 on all training claims.

  Each has four calibrations, fitted on the fold's calibration claims: raw; one Platt map; a shared slope with one intercept per family
  (L2 penalty C=1, so the family intercepts shrink to the shared one); one Platt map per family.
- **Rule (ADR-0043 amendment of 2026-11-24):** the variant with the lowest claim-weighted Brier over all families is served, among the
  20 variants a bundle can serve (per-family and pooled, raw and Platt; 16 unified). longtimenos set this rule after r4's results
  ("不用考虑事后挑选的问题，统一模型效果好就用统一模型", "按照表现来选择"). Item 7 (display) is unchanged. The held-out set is not read.
- **Code:** `src/predict/families.py` at `46dd8b4` (`--unified`, `LARGE_TABPFN`, `combine`); `src` clean. `pytest tests/predict` in a
  new venv without the `research` group: 259 passed, 0 skipped.
- **Run:** GCP VM `claimledger-m415u` (n2-standard-32, default service account with read-only storage scope), two runs in parallel
  with 15 threads each, then `combine`:
  - A, `m415_unified_20261124_a`: r4's command (`--tabpfn`) plus `--unified lgbm tpfn10k`; 8,428 s.
  - B, `m415_unified_20261124_b`: `--unified tpfn25 tpfn35` with the two checkpoint files, without `--tabpfn`; 10,452 s. Its
    per-family and pooled columns are LightGBM's and are not used. B's first attempt stopped at its first LightGBM fit, because the
    Debian image has no `libgomp1` (A gets torch's copy, since its first fit is TabPFN); `libgomp1` was installed and B was rerun.
  - `combine --runs A B` gives `m415_unified_20261124_r1`: A's b0, per-family and pooled columns and both runs' unified columns
    (2 s).
  ```bash
  PY="uv run --project src/predict --group research python -m src.predict.families"
  $PY run <r4's inputs> --tabpfn --threads 15 --unified lgbm tpfn10k --out ingest_outputs/predict_local/m415_unified_20261124_a
  $PY run <r4's inputs> --threads 15 --unified tpfn25 tpfn35 --tabpfn25-checkpoint <dir>/tabpfn-v2.5-classifier-v2.5_default.ckpt \
      --tabpfn35-checkpoint <dir>/tabpfn-v3.5-20260909.safetensors --out ingest_outputs/predict_local/m415_unified_20261124_b
  $PY combine --runs ingest_outputs/predict_local/m415_unified_20261124_a ingest_outputs/predict_local/m415_unified_20261124_b \
      --out ingest_outputs/predict_local/m415_unified_20261124_r1
  ```
- **Reproduction of r4:** A's b0, per-family and pooled predictions equal r4's in all 16 columns on every row; the inputs' sha256, the
  features and the counts are r4's (`run_a_vs_r4.txt`).
- **Weights:** TabPFN 2.5 `tabpfn-v2.5-classifier-v2.5_default.ckpt` (`5d7170e2…`) and TabPFN 3.5 `tabpfn-v3.5-20260909.safetensors`
  (`ece4d67e…`); tabpfn 10.2.0, torch 2.15.0, Python 3.13.15. Their licenses allow evaluation and forbid commercial or production use;
  longtimenos decided that a winning 2.5 or 3.5 model may be served in the public API (ADR-0043 amendment). The files are not in the
  repository or the bucket.
- **Evidence:** `docs/evidence/m4/multi_family/m415_unified_20261124_r1/`: the combined run's `metrics.json` and `run.json`;
  `run_a.json`, `run_b.json`; `run_a_vs_r4.txt` with `check_vs_r4.py`; `pairwise.txt` with `pairwise.py`.
- **Entry:** `docs/worklog/longtimenos/1124.md`, "M4-15.10".
- **Held-out access log:** unchanged by both runs.

### Every servable variant, all families

18,159 evaluated claims, 300 companies; B0's Brier is 0.1859. Differences are paired, with company-clustered 95% intervals.

| rank | variant | Brier | Brier - B0 | Brier - per-family Platt | ECE | AUC |
|---|---|---|---|---|---|---|
| 1 | **unified TabPFN 3.5, one Platt map (kept)** | 0.1722 | -0.0137 [-0.0185, -0.0089] | -0.0075 [-0.0103, -0.0047] | 0.0150 | 0.723 |
| 2 | unified TabPFN 3.5, raw | 0.1728 | -0.0131 [-0.0180, -0.0082] | -0.0069 [-0.0104, -0.0035] | 0.0450 | 0.730 |
| 3 | unified TabPFN 2.5, one Platt map | 0.1737 | -0.0122 [-0.0171, -0.0071] | -0.0060 [-0.0091, -0.0030] | 0.0203 | 0.717 |
| 4 | unified TabPFN 2.5, raw | 0.1740 | -0.0120 [-0.0173, -0.0063] | -0.0057 [-0.0097, -0.0017] | 0.0450 | 0.724 |
| 5 | unified TabPFN v2 (10,000 rows), one Platt map | 0.1748 | -0.0111 [-0.0163, -0.0060] | -0.0049 [-0.0076, -0.0019] | 0.0183 | 0.709 |
| 6 | pooled, raw | 0.1750 | -0.0109 [-0.0165, -0.0052] | -0.0046 [-0.0078, -0.0013] | 0.0355 | 0.718 |
| 7 | per-family, raw | 0.1762 | -0.0098 [-0.0147, -0.0048] | -0.0035 [-0.0071, -0.0001] | 0.0475 | 0.716 |
| 8 | pooled, Platt | 0.1763 | -0.0096 [-0.0148, -0.0047] | -0.0034 [-0.0057, -0.0009] | 0.0147 | 0.706 |
| 9 | unified LightGBM, one Platt map | 0.1766 | -0.0093 [-0.0140, -0.0048] | -0.0031 [-0.0057, -0.0004] | 0.0199 | 0.702 |
| 10 | unified TabPFN 3.5, shared slope + family intercepts | 0.1773 | -0.0086 [-0.0129, -0.0041] | -0.0023 [-0.0034, -0.0013] | 0.0284 | 0.696 |
| 11 | unified TabPFN v2 (10,000 rows), raw | 0.1774 | -0.0085 [-0.0156, -0.0015] | -0.0023 [-0.0069, +0.0023] | 0.0577 | 0.719 |
| 12 | unified TabPFN v2 (10,000 rows), shared slope + family intercepts | 0.1775 | -0.0084 [-0.0127, -0.0040] | -0.0021 [-0.0033, -0.0009] | 0.0299 | 0.700 |
| 13 | unified TabPFN 3.5, Platt per family | 0.1779 | -0.0080 [-0.0124, -0.0034] | -0.0017 [-0.0028, -0.0007] | 0.0321 | 0.692 |
| 14 | unified TabPFN v2 (10,000 rows), Platt per family | 0.1783 | -0.0076 [-0.0122, -0.0030] | -0.0014 [-0.0026, -0.0002] | 0.0338 | 0.695 |
| 15 | unified LightGBM, raw | 0.1788 | -0.0071 [-0.0119, -0.0022] | -0.0009 [-0.0045, +0.0026] | 0.0529 | 0.705 |
| 16 | unified TabPFN 2.5, shared slope + family intercepts | 0.1789 | -0.0070 [-0.0113, -0.0027] | -0.0008 [-0.0020, +0.0003] | 0.0258 | 0.687 |
| 17 | unified TabPFN 2.5, Platt per family | 0.1796 | -0.0063 [-0.0106, -0.0019] | -0.0000 [-0.0012, +0.0011] | 0.0270 | 0.683 |
| 18 | per-family, Platt (r4's kept model) | 0.1797 | -0.0062 [-0.0105, -0.0019] | - | 0.0298 | 0.683 |
| 19 | unified LightGBM, shared slope + family intercepts | 0.1812 | -0.0047 [-0.0093, -0.0003] | +0.0015 [-0.0002, +0.0031] | 0.0401 | 0.683 |
| 20 | unified LightGBM, Platt per family | 0.1817 | -0.0042 [-0.0090, +0.0004] | +0.0020 [+0.0003, +0.0037] | 0.0462 | 0.680 |

- TabPFN 3.5 and 2.5, each raw or with one Platt map, rank first to fourth.
- For every model, both calibrations by family (shared slope with family intercepts, and one Platt map per family) have a higher Brier
  than one Platt map.

### The kept variant per family

| family (n) | B0 | per-family Platt: Brier, - B0 | kept: Brier, - B0 | kept - per-family Platt | shown (item 7) |
|---|---|---|---|---|---|
| revenue (2,648) | 0.1704 | 0.1840, +0.0137 [+0.0078, +0.0197] | 0.1598, -0.0105 [-0.0180, -0.0032] | -0.0242 [-0.0312, -0.0179] | yes |
| gross margin (268) | 0.2409 | 0.2493, +0.0085 [-0.0123, +0.0318] | 0.2149, -0.0259 [-0.0447, -0.0090] | -0.0344 [-0.0522, -0.0200] | yes |
| capex (1,104) | 0.1949 | 0.1876, -0.0073 [-0.0137, -0.0010] | 0.1965, +0.0015 [-0.0069, +0.0092] | +0.0088 [+0.0019, +0.0151] | no |
| non-GAAP (4,542) | 0.1662 | 0.1709, +0.0047 [-0.0001, +0.0096] | 0.1595, -0.0067 [-0.0148, +0.0014] | -0.0114 [-0.0182, -0.0041] | no |
| directional (320) | 0.2117 | 0.2158, +0.0040 [-0.0085, +0.0180] | 0.1948, -0.0169 [-0.0283, -0.0058] | -0.0210 [-0.0347, -0.0067] | yes |
| non-numeric (9,277) | 0.1965 | 0.1785, -0.0180 [-0.0256, -0.0105] | 0.1770, -0.0195 [-0.0267, -0.0121] | -0.0015 [-0.0034, +0.0004] | yes |

- **Shown under item 7:** revenue, gross margin, directional and non-numeric. With r4's per-family Platt model only capex and
  non-numeric were shown.
- **Capex is worse under the kept variant** than under its per-family model (+0.0088 [+0.0019, +0.0151]) and no better than its base
  rate, so capex now shows its base rate. Non-GAAP is better than under its per-family model, but its interval against the base rate
  includes 0, so it also shows its base rate.

### Supplementary comparisons (not part of the rule)

Paired Brier differences on the same claims and bootstrap draws (`pairwise.py`):

| comparison | difference [95%] |
|---|---|
| TabPFN 3.5 - TabPFN 2.5 (one Platt map each) | -0.0015 [-0.0029, -0.0002] |
| TabPFN 3.5 - TabPFN v2, 10,000 rows (one Platt map each) | -0.0026 [-0.0042, -0.0009] |
| TabPFN 2.5 - TabPFN v2, 10,000 rows (one Platt map each) | -0.0011 [-0.0027, +0.0006] |
| TabPFN 3.5 - LightGBM (unified, one Platt map each) | -0.0044 [-0.0064, -0.0025] |
| TabPFN 3.5: one Platt map - raw | -0.0006 [-0.0021, +0.0009] |
| TabPFN 3.5 one Platt map - pooled raw | -0.0029 [-0.0057, -0.0002] |
| TabPFN 3.5 one Platt map - per-family raw | -0.0040 [-0.0062, -0.0019] |

### By test year (all families)

| test year | n | B0 | per-family Platt | kept |
|---|---|---|---|---|
| 2019 | 3,732 | 0.2004 | 0.1871 | 0.1771 |
| 2020 | 3,308 | 0.2106 | 0.1942 | 0.1960 |
| 2021 | 3,509 | 0.1628 | 0.1809 | 0.1602 |
| 2022 | 3,503 | 0.1918 | 0.1780 | 0.1746 |
| 2023 | 3,014 | 0.1780 | 0.1734 | 0.1669 |
| 2024 | 1,093 | 0.1390 | 0.1293 | 0.1288 |

- The kept variant is lower than per-family Platt in every year except 2020. Point estimates, without intervals.

### Run time per fold (seconds, two runs sharing the VM)

| fold | training claims | unified TabPFN v2 (10,000 rows) | unified TabPFN 2.5 | unified TabPFN 3.5 | run A fold | run B fold |
|---|---|---|---|---|---|---|
| 2019 | 5,382 | 358 | 307 | 199 | 946 | 510 |
| 2020 | 9,331 | 714 | 596 | 354 | 2,224 | 952 |
| 2021 | 13,149 | 799 | 984 | 566 | 1,435 | 1,553 |
| 2022 | 17,035 | 754 | 1,444 | 799 | 1,688 | 2,246 |
| 2023 | 20,099 | 749 | 1,900 | 1,045 | 1,065 | 2,949 |
| 2024 | 23,675 | 666 | 1,448 | 779 | 1,061 | 2,230 |

Each time covers one fit and one prediction call on the fold's test and calibration claims. In 2024 run A had finished, so run B ran
alone. Unified LightGBM took 1-2 s per fold.

### Serving bundle and the live predictions

- **Bundle:** `m415_bundle_20261124_r1` (`fit-bundle` with the run's performance choice, 943 s on the VM): one unified TabPFN 3.5 group,
  trained on the 27,006 development claims resolved before 2024-01-01 (revenue 3,619, gross margin 409, capex 1,616, non-GAAP
  6,222, directional 467, non-numeric 14,673), with one Platt map (slope 0.753, intercept 0.164) fitted on the 3,318 claims resolved
  in 2024. It stores the training context, the map, each family's base rate and display flag, and `track.parquet`; no TabPFN weights.
  Published create-only to `gs://claimledger/models/m415_bundle_20261124_r1/` (manifest sha256 `4b56b246…`).
- **Live predictions:** `predict` on the open claims of `labels_20261124_r1` (`proc_20261123_r1`; 886 s on the VM): 1,250 rows,
  616 claims, the same rows as `serving_20261124_r1`'s table (revenue 606, gross margin 48, capex 531, directional 65). 719 rows are
  shown (revenue, gross margin, directional), against 531 (capex) before. Mean `p_fulfilled` by family, before and after: revenue
  0.636 and 0.712; gross margin 0.826 and 0.604 (the earlier bundle's gross margin map had a negative slope, and gross margin was not
  shown); capex 0.299 and 0.326; directional 0.648 and 0.668.
- **Serving tables:** `models/serving_20261124_r2/` (manifest sha256 `c73eb92f…`) holds this families table and `serving_20261124_r1`'s
  A0 and B2p tables unchanged (same sha256). In the API bundle built from it, only `families.parquet` differs from the bundle of
  revision `claimledger-api-00009-84g`; 654 family rows are shown (the 65 directional rows belong to held-out claims and are skipped,
  as before). Served by revision `claimledger-api-00010-54l` since 2026-11-25 00:11 UTC (smoke test 11 of 11). Evidence: `docs/evidence/m5/serving_20261124_r2/`.
- **Held-out access log:** 0 lines before and after `fit-bundle` and `predict`.

### Caveats (M4-15.10)

- **The rule came after r4:** 20 variants were compared on the same development folds, and the kept variant's margin over the
  per-family Platt model includes some selection optimism. The held-out set is not read; M4-02 scores only the 2026-11-23 revenue
  candidates.
- **Capex** is worse under the kept variant than under its per-family model, and shows its base rate.
- **Linux only:** TabPFN on CPU gives different probabilities on macOS arm64 and Linux x86-64; the runs, the bundle and the live
  predictions were made on Linux, and a rescoring must be too.
- **The TabPFN 3.5 weights** are under an evaluation license. The API needs no weights (it serves the precomputed tables), and the
  automated retraining of M5-03 (A0, LightGBM) does not use TabPFN; refitting this bundle or scoring a new label run needs the
  checkpoint file, which longtimenos decided to put in the shared bucket (`gs://claimledger/models/tabpfn_weights/tabpfn-v3.5-20260909.safetensors`). Fallback:
  `m415_bundle_20261123_r1` (TabPFN v2, public weights).
- **Analyst consensus:** not compared on these claims. The consensus covers revenue only; the existing comparison is M4-11's
  (`docs/experiments/analyst-benchmark.md`).
- **Multiplicity:** the intervals are not adjusted.
