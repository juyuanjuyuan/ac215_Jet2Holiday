# M4-01.3 group A: run records (2026-11-20, development only)

Evidence for `docs/experiments/ms4-predictor.md` (group A) and the entry "M4-01.3 group A" in `docs/worklog/longtimenos/1120.md`.
Protocol: `docs/experiments/ms4-predictor-protocol.md`. Aggregates only: the per-claim files (`rolling.parquet`) stay local and
gitignored. No held-out row was read. This worktree's `ingest_outputs/heldout_access.jsonl`, which `run.json` counts, and the main
checkout's had 0 lines before and after every run.

## Inputs (read-only; every `run.json` records each file's sha256)

| Input | Where it was read | sha256 |
|---|---|---|
| D-1 label run `labels_20261120_r6` (PR #193; `label_store_v5`, rule `resolve_v4`) | `ingest_outputs/labels/labels_20261120_r6/labels.parquet` | `4637b69719341978f7186561dd275a4170aec47f915bc0c5f5737a7b313486a0` (= its manifest) |
| processed run `proc_20261120_r1`: `dim_company`, `fin_periods`, `filing_context`, `sentences` | `ingest_outputs/processed_local/proc_20261120_r1/` | `e1768ff6...`, `85e18388...`, `28a2499b...`, `9caa8da2...` (= the processed manifest) |
| extraction records `ext_doc_v1` (5), `ext_doc_v1_d25` (5), `ext_doc_v1_d25b` (1) | `ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl` | the 11 values of r6's manifest |
| A1 only: Philadelphia Fed real-time data, 9 files (retrieved 2026-11-04; ADR-0038) | `ingest_outputs/macro_rt/*.xlsx` | in `m401_A1_*/run.json` |

The paths are links in the run worktree's gitignored `ingest_outputs/`. They point to the main checkout's `ingest_outputs/` (labels,
records, macro) and to the M4-14.1 worktree's local copy of `proc_20261120_r1`. No licensed data: the group A features come from
the label store, the extraction records, the processed SEC tables and, for A1, the public Philadelphia Fed files
(`src/predict/features.py`). CRSP, I/B/E/S and the price and consensus blocks are not imported.

## Environment and commands

Apple M5 Pro (15 cores, 24 GB), macOS; Python 3.13.15 (CI's 3.13); `uv run --python 3.13 --project src/predict --frozen` (lightgbm
4.7.0, numpy 2.5.4, pandas 3.0.6, scikit-learn 1.9.1, pyarrow 26.0.0, scipy 1.18.1) in a new environment. Each run, from the
repository root (`--macro-dir ingest_outputs/macro_rt` added for A1):

```bash
uv run --python 3.13 --project src/predict --frozen python -m src.predict.predictor \
  --labels ingest_outputs/labels/labels_20261120_r6/labels.parquet \
  --processed-dir ingest_outputs/processed_local/proc_20261120_r1 \
  --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \
  --withdrawn not_fulfilled --evaluate-only --candidate A0 --seed 20261104 --out ingest_outputs/predict_m401/m401_A0_s20261104_r2
uv run --python 3.13 --project src/predict --frozen python -m src.predict.seedcheck \
  --candidate-runs ingest_outputs/predict_m401/m401_A1_s20261104_r2 ingest_outputs/predict_m401/m401_A1_s20261105 ingest_outputs/predict_m401/m401_A1_s20261106 \
  --reference-runs ingest_outputs/predict_m401/m401_A0_s20261104_r2 ingest_outputs/predict_m401/m401_A0_s20261105 ingest_outputs/predict_m401/m401_A0_s20261106 \
  --out ingest_outputs/predict_m401/seedcheck_A1
PYTHONPATH=. uv run --python 3.13 --project src/predict --frozen python docs/evidence/ms4/predictor/compare_group_a.py \
  ingest_outputs/predict_m401 20261104 docs/evidence/ms4/predictor/compare_group_a.json _r2
PYTHONPATH=. uv run --python 3.13 --project src/predict --frozen python docs/evidence/ms4/predictor/count_first/count_first.py \
  ingest_outputs/labels/labels_20261120_r6/labels.parquet ingest_outputs/predict_m401/count_first_r3
```

## What is here

| Path | What |
|---|---|
| `runs.tsv` | every predictor run: start, end, exit code, wall and CPU seconds (`/usr/bin/time -l`), max RSS, held-out log lines before -> after (this worktree's and the main checkout's), commit, uncommitted files in `src/` |
| `m401_<id>_s20261104_r2/` | **the runs of record**, A0-A7 at commit `3e76304`: `run.json` and `metrics.json` |
| `m401_<id>_s20261104/` | the first runs, A0-A7 at commit `9d62834` (before the count fix of the lead, below): `run.json` only; each `metrics.json` is byte-identical to the `_r2` run's |
| `m401_A1_s2026110{5,6}/`, `m401_A0_s2026110{5,6}/` | the seed check's reruns at `3e76304`: `run.json` only; each `metrics.json` is byte-identical to the seed-20261104 `_r2` run's |
| `seedcheck_A1/seed_check.json` | `src.predict.seedcheck` on A1 and A0 at the three seeds |
| `compare_group_a.py`, `compare_group_a.json` | paired differences against A0 (pinball, MAE, Brier; company-clustered 95% intervals, bootstrap seed 20261104, 1,000 draws) and section 6's first three gates |
| `count_first/` | the count-first record (protocol section 2) at `3e76304` and its script. Run 2 at `0fba849`, recorded in the protocol's change log before the first fit, gave the same modelled, test-year and fold counts |

## Code fixes made during the runs

- `0fba849`: `data.build_claims` raised a `TypeError` on label store v5. The v5 store scores rows without a quantity (M4-12
  `company_release`, M4-13 `sec_filing_text` and `web`; 32,172 development rows), and sorting their missing quantity failed. The
  first fix counted them as `(none)`.
- `669a683` (the lead's request, so both group branches count alike): such rows are left out before claims are built and counted as
  `scored_rows_without_quantity`. On the v4 store `labels_20261112_r3` every earlier count and the claims frame are unchanged.
  `rolling.parquet` adds the boolean `withdrawn` in `--withdrawn not_fulfilled` runs.
- Neither fix changes a modelled claim, feature or prediction: the `_r2` runs reproduce the first runs' `metrics.json` byte for byte.

## Reruns of 2026-11-21: withdrawn claims (entry "M4-01 withdrawn claims", `docs/worklog/longtimenos/1121.md`)

longtimenos changed decision D-2 on 2026-11-21. Group A reruns with `--withdrawn reported_value`: a withdrawn claim keeps label 0
and enters fitting and the value metrics with its reported value. Group B reruns with withdrawn claims as not fulfilled (protocol
section 2). Inputs: group A as above, group B as its first run (its README). Code `dc1a538` (src clean); the held-out log has 0
lines before and after every run. Write-ups:
`docs/experiments/ms4-predictor.md` section 10 (group A) and `docs/experiments/m4-11-dynamic-probability.md` (group B rerun).

| Path | What |
|---|---|
| `runs_r3.tsv` | the 16 group A reruns, same columns as `runs.tsv`; all exit 0 |
| `m401_<id>_s20261104_r3/` | A0-A7 at seed 20261104: `run.json` and `metrics.json` |
| `m401_{A0,A1,A6,A7}_s2026110{5,6}_r3/` | the seed check's reruns: `run.json` only |
| `compare_group_a_r3.json` | `compare_group_a.py` on the `_r3` runs (paired on 2,525 claims) |
| `seedcheck_A1_r3/seed_check.json` | `src.predict.seedcheck`, A1 against A0 at the three seeds |
| `m401b_20261120/` | group B's first run (withdrawn claims left out, a deviation); own README |
| `m401w_20261121/` | group B's rerun (withdrawn claims as not fulfilled); own README |

## Re-freeze runs of 2026-11-23 on `labels_20261123_r2` (entry "M4-01 re-freeze on `labels_20261123_r2`", `docs/worklog/longtimenos/1123.md`)

longtimenos changed D-1 to the final label run `labels_20261123_r2` (all 350 companies; sha256 `13661d96de17...`, rule `resolve_v5`)
on 2026-11-23, before any run on it. Everything else as in the reruns of 2026-11-21. Group A ran locally and group B on a GCP VM, at
code `6bf10db` (src clean); the held-out log has 0 lines before and after every run. Write-ups: `docs/experiments/ms4-predictor.md`
section 11 (group A) and `docs/experiments/m4-11-dynamic-probability.md` (group B re-freeze). The frozen candidates:
`../freeze_20261123/`.

| Path | What |
|---|---|
| `count_first/labels_20261123_r2/counts.json` | the count-first record on the new label run, before any fit |
| `runs_r4.tsv` | the 16 group A runs, same columns as `runs.tsv`; all exit 0 |
| `m401_<id>_s20261104_r4/` | A0-A7 at seed 20261104: `run.json` and `metrics.json` |
| `m401_{A0,A1,A6,A7}_s2026110{5,6}_r4/` | the seed check's runs: `run.json` and `metrics.json` |
| `compare_group_a_r4.json` | `compare_group_a.py` on the `_r4` runs (paired on 2,603 claims) |
| `seedcheck_A1_r4/seed_check.json` | `src.predict.seedcheck`, A1 against A0 at the three seeds |
| `m401r2_20261123/` | group B on `labels_20261123_r2`; own README |
