# MS3 outcome predictor v0: development evaluation (M3-04)

2026-11-08, longtimenos, PR #113. The `base` run is published at `gs://claimledger/models/m304_v0_base_20261108_r1/` (create-only, 2026-11-09 03:48 UTC);
the API serves it (M3-05: Cloud Run revision `00007-p9p`, PR #115; first served by `00006-wf9`, PR #114). The feature variant and D8 are team decisions (last section). Work log: `docs/worklog/longtimenos/1108.md`.

Not investment advice. A missed guidance is not an accusation of bad faith.

## Setup
- **Data:** the label store `labels_20261106_r1` that the API serves (rule `resolve_v0`), processed run `proc_20261104_r1`, extraction
  runs `ext_doc_v1`, `ext_doc_v1_d25`, `ext_doc_v1_d25b`. Every input matches the sha256 in its manifest.
  - Rows are read only through `split.read_split`, for `development` and `live`. The held-out split is never read; the held-out access
    log is unchanged by the runs.
- **Claims:** 3,989 development claims (first issue, scored, issued and resolved before 2025-01-01). 3,926 are modelled: level and
  growth claims; 58 claims of other kinds are counted; 5 implausible level claims are left out.
  - Purged: 657 rows issued before 2025-01-01 whose outcome became public from that date or is not public yet (597 scored, 60 open).
    `read_split` drops them before `build_claims`, so the v0 run records (`docs/evidence/ms3/predictor_v0/*/run.json` and the published
    run) report `purged_rows: 0`. The count was wrong, not the data. Runs from PR #113's review fix on count them (`purged_by: read_split`).
- **Target:** the realized surprise against the guidance midpoint, in percent of the midpoint for levels and in percentage points for
  growth. **Threshold:** the surprise at which the verdict flips; it reproduces every development verdict.
- **Model**, frozen from the local exploration (no new choice):
  - one LightGBM quantile regressor per level 0.05 ... 0.95 (config c1, seed 20261104);
  - split-conformal calibration (CQR) per claim kind: at least 30 calibration claims, else pooled, else insufficient support;
  - p(fulfilled) read off the calibrated distribution at the claim's threshold.
- **Features**, all public at t0, no price or licensed data:
  - `base` (the default): 7 categorical and 16 numeric (the claim, its wording, the company's first-reported XBRL history, its track
    record on earlier development claims);
  - `base+macro`: adds 9 Philadelphia Fed real-time macro features. The source is outside the 22 indicators of ADR-0009 and the macro
    feature policy (D23) is open.
- **Evaluation:** rolling folds, test years 2019-2024.
  - For test year Y: train on claims resolved before Y-1, calibrate on claims resolved in Y-1, test on claims issued in Y.
  - Baselines on the same claims: B1 always fulfilled; B2 the fold's base rate (the share met among the claims the fold may use); B3 the
    guidance midpoint.
  - Company-clustered 95% intervals (1,000 draws, seed 20261104).
- **Assumption of the intervals:** the calibration year's residuals are exchangeable with the test year's. Coverage holds only when
  the next year resembles the calibration year.

## Results: 2,501 test claims, 131 companies, 79.8% met

| Variant | Pinball | MAE | MAE - B3 (4.633) | 80% coverage | Width | Brier | Brier - B2 (0.1626) |
|---|---|---|---|---|---|---|---|
| base | 1.856 | 4.377 | -0.256 [-0.459, -0.083] | 0.801 | 13.3 | 0.1591 | -0.0035 [-0.0105, +0.0032] |
| base+macro | 1.804 | 4.278 | -0.355 [-0.525, -0.209] | 0.795 | 12.1 | 0.1613 | -0.0013 [-0.0115, +0.0082] |

B1 always fulfilled: Brier 0.2023.

By claim kind and company group:

| Claims | n | base: MAE - B3 | base: Brier - B2 | base+macro: MAE - B3 | base+macro: Brier - B2 |
|---|---|---|---|---|---|
| Level | 1,531 | -0.308 [-0.515, -0.107] | -0.0005 [-0.0064, +0.0061] | -0.433 [-0.612, -0.258] | +0.0018 [-0.0058, +0.0113] |
| Growth | 970 | -0.174 [-0.403, +0.025] | -0.0083 [-0.0209, +0.0035] | -0.232 [-0.413, -0.078] | -0.0062 [-0.0231, +0.0109] |
| Original 50 | 717 | -0.489 [-0.935, -0.146] | -0.0003 [-0.0112, +0.0097] | -0.576 [-0.992, -0.267] | +0.0067 [-0.0054, +0.0188] |
| Added 300 | 1,784 | -0.162 [-0.391, +0.045] | -0.0048 [-0.0134, +0.0040] | -0.267 [-0.449, -0.103] | -0.0045 [-0.0167, +0.0090] |

80% coverage by test year, 2019-2024: base 0.80 / 0.49 / 0.83 / 0.92 / 0.87 / 0.84; base+macro 0.78 / 0.51 / 0.82 / 0.84 / 0.92 / 0.89.

**Reading:**
- **The numeric forecast beats the guidance midpoint** in both variants: the pooled intervals exclude zero. The forecast of
  `base+macro` is better in every subset; with `base`, the intervals for growth claims and for the added 300 include zero.
- **The probability does not beat the base rate** in either variant: every interval includes zero.
- **Coverage** is close to 80% pooled, but not in every year: about 0.5 in 2020.

## Reproduction of the research candidate
- The research runs (branch `longtimenos/predict-asof-research`, run `run_05_corrected_c1`) were evaluated on 2,332 claims. All of them
  are in this set, with the same verdicts and targets. On them:

| Variant | Pinball (v0 / research) | MAE | 80% coverage | Brier |
|---|---|---|---|---|
| base | 1.779 / 1.777 | 4.198 / 4.207 | 0.809 / 0.793 | 0.1560 / 0.1558 |
| base+macro | 1.726 / 1.720 | 4.093 / 4.073 | 0.802 / 0.800 | 0.1587 / 0.1578 |

- The 169 other claims all come from `ext_doc_v1_d25b` and are harder: the midpoint's MAE is 7.29 on them, against 4.44 on the 2,332.
  They explain the higher pooled errors.

## Final model and predictions for the API
- The final model of each variant is trained on the 3,445 claims resolved before 2024-01-01 and calibrated on the 481 resolved in
  2024. Both claim kinds have at least 30 calibration claims.
- **Prediction table:**
  - 276 live claims (93 companies, 531 mentions), from the final model;
  - 2,501 development claims (4,206 mentions), each from the rolling fold of its year;
  - none with insufficient support. Columns: `src/predict/README.md`.
- Median p on live claims: 0.70 in both variants (range 0.053-0.975 for `base`, 0.346-0.944 for `base+macro`).
- A rerun gives byte-identical outputs; only the run time in `run.json` differs.
- **Vertex AI** (PR #116): the pipeline run `pipe_20261110_195722_011a05a5f686` (W&B `1nznf3x7`) trains `base` from the image
  `predict-train:011a05a5f686`. Its predictions and model files equal a local run of that image. Against this run, the trees and
  metrics are the same and the quantiles differ by at most 3.05e-5 (rounding between x86_64 and arm64). Screenshots:
  `docs/evidence/ms3/m3-04_vertex_pipeline_graph.png` and `m3-04_wandb_run_vertex.png`.

## Limitations
- **t0 only**, and numeric revenue claims only (level and year-over-year growth).
- **The probability is no better than the base rate** on development. On the held-out test, the research t0 candidate (variant
  `base+macro`) was worse than the base rate (Brier 0.120 against 0.099; results file 4.9 on the research branch).
- **Coverage** depends on the calibration year resembling the next one (2020).
- **Live claims:** the track-record features stop at 2024, because held-out outcomes are not used for model work.
- **Labels:** the label store as published. The research branch's label corrections are not applied; on the 2,332 common claims the
  verdicts and targets agree.
- **Not done here:**
  - RMSE, reliability and ECE;
  - the prior-surprise baseline B4.

## Decisions for the team
1. **Variant for the API:** `base` (no new data source) or `base+macro` (needs an ADR for the Philadelphia Fed real-time data, and D23).
2. **The probability shown next to the base rate** (D8).
3. **Publication:** done for `base` (M3-04.7). M3-05 built the column contract into PR #112 (ADR-0021 decision 7).

## Reproduction
```bash
gcloud storage cp gs://claimledger/labels/labels_20261106_r1/{labels.parquet,manifest.json} ingest_outputs/labels/labels_20261106_r1/
gcloud storage cp gs://claimledger/processed/proc_20261104_r1/{dim_company,filing_context,fin_periods,sentences}.parquet \
    ingest_outputs/processed_gcs/proc_20261104_r1/
for r in ext_doc_v1 ext_doc_v1_d25 ext_doc_v1_d25b; do
    gcloud storage cp "gs://claimledger/extractions/$r/shard_*/shard_*.records.jsonl" ingest_outputs/extractions_gcs/$r/
done
uv run --project src/predict python -m src.predict.predictor --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
    --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \
    --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' --features base \
    --out ingest_outputs/predict_m304/m304_v0_base_20261108_r1
# the other variant: --features base+macro --macro-dir ingest_outputs/macro_rt --out .../m304_v0_basemacro_20261108_r1
uv run --project src/predict pytest tests/predict -q
```
Evidence of both runs (model card, metrics, run record): `docs/evidence/ms3/predictor_v0/base/` and `.../basemacro/`.
