# predict: outcome prediction (M2-09 baselines now; trained predictor in MS3)

Owner: ewu18 (M2-09); longtimenos (M3-04, from 2026-10-29). Plans: `docs/plans/milestone2/09-outcome-llm-baseline.md`, `docs/plans/milestone3/04-predictor-v0-conformal.md`. Protocol: `docs/experiments/ms2-outcome-baseline.md`.

Not investment advice. A guidance miss is not an accusation of bad faith. No person checked the extraction output (ADR-0010 rejected).

## What exists (2026-10-17)
- **Numeric baselines on development** (M2-09.2, M2-09.4): B1 always fulfilled, B2 development base rate (fit on earlier folds),
  B3 guidance midpoint, B4 prior surprise (company history resolved before t0). They are the comparison set for the trained predictor
  during development (M3-04, M4-01).
- **Container** (M2-09.5): `src/predict/Dockerfile` and the compose service `predict` (sample profile: reads `out/resolve/resolved_v0.parquet`,
  writes `out/predict/`; runs after `resolve`, before `api`). Built and run in `make run` on 2026-10-17 (commit `b3c321d`, linux/amd64) and 2026-10-18 (arm64; `docs/pipeline.md`).
- **LLM outcome baseline** (M2-09.3, in progress): `llm.py` + `config/llm.yaml` build the protocol section 5 prompt from information public at t0
  (structured claim, quarterly revenue through `src.process.xbrl.as_of`, earlier claims resolved before t0), call gpt-oss (Ollama raw harmony
  prompt, or an OpenAI-compatible API), validate the JSON answer and cache every call. `smoke` reads development rows only and is a dry run
  unless `--execute`; `report` checks format and units only.
- **Smoke test** (2026-10-19): gpt-oss-20b on a local Ollama, 20/20 valid answers on development claims (`docs/evidence/ms2/llm_smoke/`).
- **Held-out run** (ADR-0015, 2026-10-19): gpt-oss-120b on Vertex AI, 174 held-out claims, accuracy 0.839 vs 0.966 always fulfilled
  (`docs/evidence/ms2/llm_heldout/scores_gpt-oss-120b.md`). `heldout` reads held-out rows only with `--approval ADR-0015`; `score` adds the references.
- **Not yet:** the M4-02 comparison of the predictor with gpt-oss-120b on the final claim set (gpt-oss-20b withdrawn, ADR-0015).

## Predictor v0 (M3-04, `predictor.py`; 2026-11-08; the `base` run published at `models/m304_v0_base_20261108_r1/`)
D8 is decided by ADR-0028 (2026-11-11): this target, model, interval and probability rule. The `base` run is published at `gs://claimledger/models/m304_v0_base_20261108_r1/` (create-only, `manifest.json` lists every file's sha256); the API serves it (M3-05: Cloud Run revision `00007-p9p`, PR #115; first served by `00006-wf9`, PR #114). M3-03's training entry point (`train.py`, PR #111) is to call `predictor` in place of its placeholder model; the M3-04 owner wires it into the Vertex job and pipeline, in a PR that M3-03 reviews (`docs/worklog/longtimenos/1109.md`).
- `dataset.py`: claims from the label store (ADR-0023), read only through `src.resolve.split.read_split` for `development` and `live`.
  Development claims: one per claim (first issue), with the target (realized surprise against the guidance midpoint: percent for
  levels, points for growth) and the threshold that reproduces each verdict. Live claims: the open claims, one per claim.
- `features.py`: 7 categorical and 16 numeric features (variant `base`, the default), all public at t0 (checked by
  `dataset.assert_point_in_time`); no price or licensed data. Track-record features use development claims only, so a live claim never
  uses a held-out outcome. Variant `base+macro` adds 9 Philadelphia Fed real-time macro features: its source and vintage rule (the
  vintage known at t0) are approved by ADR-0038 (D23, 2026-11-12); M4-01 decides whether it is a candidate.
- `models.py`: one LightGBM quantile regressor per level 0.05 ... 0.95 (config c1, seed 20261104), split-conformal calibration per
  claim kind (at least 30 claims), p(fulfilled) read off the calibrated distribution. Frozen from the local exploration on development
  folds (branch `longtimenos/predict-asof-research`).
- `predictor.py` (`python -m src.predict.predictor`): rolling development folds (test years 2019-2024) for evaluation; the final model trained on claims resolved before
  2024-01-01 and calibrated on those resolved in 2024; the prediction table below.
- `variants.py` (`python -m src.predict.variants`, M3-04.3 and .5; development only, nothing served or published). It reruns v0's
  folds and adds, on the same claims and metrics:
  - the linear quantile baseline (`models.LinearQuantileModel`);
  - adaptive conformal inference on v0's quantiles (`models.aci_calibrate`, steps 0.005 and 0.02).

  Same arguments as `predictor.py`. It writes `metrics_<variant>.json`, `variants.json`, `run.json` and `rolling_<variant>.parquet`.
  Results: `docs/experiments/ms3-predictor.md`, section "Variants". Neither variant is adopted.

```bash
uv run --project src/predict python -m src.predict.predictor \
    --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
    --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \
    --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' --features base \
    --out ingest_outputs/predict_m304/<run_id>       # --features base+macro --macro-dir ingest_outputs/macro_rt for the other variant
```
Writes under `--out`: `model/` (19 LightGBM text files, `prep.json`, `config.json`, `calibration.json`), `predictions.parquet`,
`rolling.parquet` (the development evaluation's rows with their outcomes; for reports, never served), `metrics.json` (pinball, MAE and RMSE against B3 and B4, 80% coverage and width, Brier against B1 and B2, ECE, pooled reliability tables), `run.json` (config, seed, label run, processed run, input sha256s, code commit, counts, held-out access log lines before
and after the run) and `model_card.md`.

Publication (M3-04.7, create-only, only after the team's go-ahead): `uv run --project src/predict python -m src.predict.publish
--run-dir ingest_outputs/predict_m304/<run_id> [--execute]`. It writes `manifest.json` (sha256 and size of every file, model version,
label run, processed run, code commit) and uploads `predictions.parquet`, `model/`, `metrics.json`, `run.json`, `model_card.md` and the
manifest to `gs://claimledger/models/<run_id>/` (D17, ADR-0017 C2). It stops if that prefix already holds an object or cannot be
listed, and checks every object's sha256 after the upload. `rolling.parquet` is not published. Without `--execute` it only writes the
manifest and prints the plan.

### Prediction table for the API (proposed; M3-05 to confirm)
`predictions.parquet`, one row per claim mention that has a prediction:

| column | meaning |
|---|---|
| `claim_id` | the label store's `proposition_id`, the API's `claim_id` |
| `first_issue_id` | the claim's first mention: every mention of a claim gets its first issue's prediction |
| `cik` | the company |
| `split` | `development`: issued 2019-2024, predicted by the rolling fold of its year (out of sample); `live`: an open claim, predicted by the final model |
| `as_of` | t0 of the first issue: only information public then is used |
| `metric_family`, `quantity`, `unit` | from the label store; `quantity` is `level` (unit from the label store) or `yoy_pct` (unit `percent`) |
| `guided_low`, `guided_high`, `side` | the claim's signed bounds as stored; `side` `ge`: met at or above the threshold, `le`: at or below |
| `value_q10`, `value_q50`, `value_q90` | the predicted realized value on the claim's own scale: the median and an 80% interval (`interval_level` 0.8) |
| `p_fulfilled` | the model's probability that the guidance is met under resolver v0 |
| `calibration` | the calibration group: `level`, `yoy_pct`, or `pooled` when the claim's kind had fewer than 30 calibration claims |
| `model_source` | `fold_<year>` or `final` |
| `model_version` | `m3-04-v0:<run_id>`, the value for the API's `model_version` |
| `label_run_id` | the label store the rows come from |

- A claim without a prediction (fewer than 30 calibration claims in its kind and pooled) has no row; `run.json` counts them.
- Never in the table: held-out claims (issued from 2025-01-01 with an outcome; the API answers `withheld`), purged claims, development
  claims issued before 2019, and claims that are not numeric revenue claims (the API keeps `insufficient_support`).
- ADR-0021 decision 7: these become added fields of `prediction` in `POST /v1/predict`. The existing `p_fulfilled` and its Wilson
  interval (the base rate) stay as they are: the product shows the base rate while p does not beat it (ADR-0028).

## M4-01 group A candidates (M4-01.2, 2026-11-20)
Protocol: `docs/experiments/ms4-predictor-protocol.md` (owner ewu18; the runs are M4-01.3). `predictor.py` runs every group A candidate
of its section 4 on the rolling development folds. Development only: the held-out split is never read, and no candidate other than A0
is served. Without the flags below a run is the M3-04 v0 run with the same predictions, model files and model card (checked against
`main` on a synthetic label store, `docs/worklog/longtimenos/1120.md`); `metrics.json` adds keys.

| Id | `--candidate` | Model | Features | Calibration |
|---|---|---|---|---|
| A0 | `A0` (the default) | LightGBM quantile, config c1 | `base` | split-conformal per claim kind, min 30, else pooled |
| A1 | `A1` | as A0 | `base+macro` (reads `--macro-dir`, default `ingest_outputs/macro_rt`) | as A0 |
| A2 | `A2` | as A0 | `base_no_xbrl_history`: `base` without the 7 columns of `features.XBRL_HISTORY_NUMS` | as A0 |
| A3 | `A3` | as A0 | `base_no_track_record`: `base` without `track_n`, `track_mean_surprise`, `track_hit_rate` | as A0 |
| A4 | `A4` | as A0 | `base` | split-conformal, one group for all kinds |
| A5 | `A5` | as A0 | `base` | none: the raw quantiles, sorted per claim (the rearrangement A0 applies after its shift) |
| A6 | `A6` | `models.LinearQuantileModel` (M3-04.3; the same predictions as `variants.py`'s `linear`) | `base` | as A0 |
| A7 | `A7` | `models.EmpiricalQuantileModel`: the training target's quantiles per claim kind | none | as A0 |

Flags:
- `--candidate A0 ... A7` sets model, features and calibration. `--features` alone still works (`base` is A0, `base+macro` A1, the two
  ablation variants A2 and A3) and must not contradict `--candidate`.
- `--withdrawn not_fulfilled`, for the M4-01 runs (protocol section 2). A withdrawn claim keeps its prediction and has binary label 0
  (ADR-0035 item 2): it counts as not fulfilled in B2, in the track-record features and in every probability metric (Brier, ECE,
  reliability table, Murphy decomposition). It has no value target, so it is never fitted or calibrated on and the value metrics leave
  it out (decision D-2's proposed default). Its reported value is used nowhere: its `resolved_at` is the withdrawal date, before that
  value was public. The default `drop` is the M3-04 behaviour, which `train.py`, `steps.py` and the served model keep. Either way
  `run.json` counts withdrawn rows and claims (`counts.development.withdrawn`), and every block of `metrics.json` has `n_withdrawn`.
- `--seed N`: LightGBM's seed (default 20261104). Config c1 has no bagging and no feature subsampling, so the seed changes no
  prediction on these data; the linear and empirical models have no seed.
- `--evaluate-only` writes only `rolling.parquet`, `metrics.json` and `run.json`: no live claims, final model, prediction table or model
  card. Required for A2-A7; A0 and A1 can also run in full.

`run.json` adds `candidate` (id, model, features, calibration, evaluate only), the seed used, `withdrawn` (handling and rule) and
`bootstrap` (draws, seed 20261104) to what it had: the label file, its sha256 and label run, the processed run and the sha256 of its four
tables, the extraction records' sha256, the code commit, the counts and the held-out access log lines before and after.
`rolling.parquet` adds `verdict` and the boolean `withdrawn` in `--withdrawn not_fulfilled` runs (so group B's B1 can be scored with or without withdrawn claims). `counts.development.scored_rows_without_quantity` counts the scored rows without a quantity that `label_store_v5` adds (M4-12, M4-13): they are left out before claims are built (0 on earlier label stores). Every block of `metrics.json` adds, after its earlier keys,
`n_value` (claims in the value metrics), `n_withdrawn`, and `murphy` and `murphy_b2`: the Murphy decomposition of the predictor's and
B2's Brier score in the 10 equal-width bins of the reliability table, brier = reliability - resolution + uncertainty + within_bin
(`predictor.murphy`; the same terms as the held-out scorer's `src/eval/scoring.py`).

Commands for the eight candidates, from the repository root (D-1's proposed label run; replace the paths if the team picks another).
The M4-01.3 runs used D-1's decided run `labels_20261120_r6` with `proc_20261120_r1`: their commands, inputs and records are in
`docs/evidence/ms4/predictor/README.md`, the results in `docs/experiments/ms4-predictor.md`.
```bash
L=ingest_outputs/labels/labels_20261112_r3/labels.parquet
P=ingest_outputs/processed_gcs/proc_20261104_r1
R='ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl'
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A0 --out ingest_outputs/predict_m401/m401_A0_s20261104
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A1 --macro-dir ingest_outputs/macro_rt --out ingest_outputs/predict_m401/m401_A1_s20261104
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A2 --out ingest_outputs/predict_m401/m401_A2_s20261104
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A3 --out ingest_outputs/predict_m401/m401_A3_s20261104
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A4 --out ingest_outputs/predict_m401/m401_A4_s20261104
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A5 --out ingest_outputs/predict_m401/m401_A5_s20261104
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A6 --out ingest_outputs/predict_m401/m401_A6_s20261104
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A7 --out ingest_outputs/predict_m401/m401_A7_s20261104
```

Seed check (protocol section 3): rerun the candidate that section 6 selects (A1 in this example) and A0 with the two other seeds, then
compare the six runs. `seedcheck.py` reads only their `run.json` and `rolling.parquet`; it refuses (exit 2) unless the candidate runs
share one candidate id other than A0, the reference runs are A0, each side has each of the seeds 20261104, 20261105 and 20261106 once,
and all six used the same label file, processed tables, extraction records and withdrawn handling.
```bash
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A1 --macro-dir ingest_outputs/macro_rt --seed 20261105 --out ingest_outputs/predict_m401/m401_A1_s20261105
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A1 --macro-dir ingest_outputs/macro_rt --seed 20261106 --out ingest_outputs/predict_m401/m401_A1_s20261106
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A0 --seed 20261105 --out ingest_outputs/predict_m401/m401_A0_s20261105
uv run --project src/predict python -m src.predict.predictor --labels $L --processed-dir $P --records "$R" --withdrawn not_fulfilled --evaluate-only --candidate A0 --seed 20261106 --out ingest_outputs/predict_m401/m401_A0_s20261106
uv run --project src/predict python -m src.predict.seedcheck \
    --candidate-runs ingest_outputs/predict_m401/m401_A1_s20261104 ingest_outputs/predict_m401/m401_A1_s20261105 ingest_outputs/predict_m401/m401_A1_s20261106 \
    --reference-runs ingest_outputs/predict_m401/m401_A0_s20261104 ingest_outputs/predict_m401/m401_A0_s20261105 ingest_outputs/predict_m401/m401_A0_s20261106 \
    --out ingest_outputs/predict_m401/seedcheck_A1
```
`seed_check.json` gives per seed the claims paired (both runs scored them in the value metrics), the candidate's and A0's pooled
pinball, the difference with its company-clustered 95% interval (bootstrap seed 20261104 as the selection rule's, and the run's seed),
and its sign; then `sign_kept`, the spread over the seeds, and `identical_predictions_across_seeds` for each side. With config c1 that
last flag is expected to be true, and the spread of the difference zero: the seed check then only confirms one sign.

## Inputs and outputs (contract)
| | What | Where |
|---|---|---|
| in | `resolved_v0.parquet` of resolver v0 (columns in `src/resolve/README.md`) | `gs://claimledger/labels/resolve_v0/` (layer `verdicts`); a local copy |
| out | `baselines_dev.parquet`: one row per evaluation claim (first issue, t0 in 2018-2024) with every baseline's prediction | `--out-dir` (not published) |
| out | `metrics.json`: config, seed, input sha256, processed run, rule version, code commit, counts, metrics with bootstrap intervals | same |
| out | `report.md`: the baseline tables | same |

Only rows with `t0_date < 2025-01-01` are read (the filter is applied by the parquet reader); the held-out test is not loaded.
A claim is one value of (`cik`, `target_label`, `quantity`, `op`, `guided_low`, `guided_high`), kept at its first issue.

Cross-stage import: `baselines.py` uses `src.resolve.rule.predicate` (which imports `src.process.fiscal` and `src.process.xbrl`) so an implied
label is judged exactly like a resolver verdict.

## Training on Vertex AI (M3-03, 2026-11-09)
- `src/predict/train.py`: the entry point of the Vertex job and pipeline. With `--processed-dir` and `--records` it trains the M3-04
  predictor (`predictor.main`) and writes the M3-03.1 run record and W&B run from its `run.json` and `metrics.json`; the predictor's
  seed is its own `models.SEED` (`--seed` is recorded as requested). Without them it trains the earlier **placeholder** logistic
  regression (`placeholder_logreg_v0`), kept for its tests.
- `src/predict/steps.py`: the four pipeline steps (prepare leakage gate, train, evaluate quality gate, export to `models/<run_id>/`).
- `src/predict/Dockerfile.train`: the training image used by the Vertex AI custom job and pipeline.
- Runbook, reproduce instructions with the recorded tolerance, and the C3.3 statement: `deploy/vertex/README.md`. Run-logging contract:
  `docs/experiments/README.md`. Costs: `docs/experiments/ms3-costs.md`.

```bash
WANDB_MODE=disabled uv run --project src/predict python -m src.predict.train --labels <labels.parquet> --out <new dir> [--seed N]
```

## Commands (from the repository root)
```bash
uv run --project src/predict pytest tests/predict -q -rs                     # offline, synthetic fixtures
uv run --project src/predict python -m src.predict.run \
    --resolved ingest_outputs/resolve_labels/resolved_v0.parquet --out-dir ingest_outputs/predict/m2_09_dev
```
LLM smoke test (development, at most 20 claims; the sample resolver output is enough):
```bash
uv run --project src/predict python -m src.predict.llm smoke --resolved <resolved_v0.parquet> --processed-dir data/sample/processed \
    --model gpt-oss-20b --backend ollama --base-url http://localhost:11434 --serving "<Ollama version, machine>" \
    --out-dir docs/evidence/ms2/llm_smoke                     # dry run; add --execute to call the model
uv run --project src/predict python -m src.predict.llm report --out-dir docs/evidence/ms2/llm_smoke --model gpt-oss-20b
```

`--seed` (default 20261017), `--bootstrap` (default 2000 company-clustered resamples), `--first-eval-year` (default 2018) and `--min-history`
(default 2) are recorded in `metrics.json`. The same input and seed reproduce the three files byte for byte.
Without `--resolved` the command writes only `stage_status.json` (`"implemented": false`).
