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

## Multi-family predictor (M4-15, `families.py`; ADR-0043, accepted 2026-11-23)
P(fulfilled) at t0 for every scored family (revenue, gross margin, capex, non-GAAP, directional, non-numeric), on development only.
Plan `docs/plans/milestone4/15-multi-family-predictor.md`; results `docs/experiments/m4-15-multi-family.md`; the specification is the
module docstring. It does not change the revenue predictor or the M4-01 freeze.
- `run`: the table from a `label_store_v5` run and the M4-12 / M4-13 evidence files (several files per reader: the full runs and those of
  the companies that came back later), t0 features (claim fields, track record, SIC2, fiscal horizon, and from `fin_periods` company
  size and the measure's XBRL history), rolling folds 2019-2024 with b0, per-family and pooled models, raw and Platt. `--tabpfn`: TabPFN
  v2 (public weights, CPU; dependency group `research`) for fits of at most 10,000 rows, LightGBM otherwise (ADR-0043 item 4).
- `fit-bundle`: the variant the run's selection keeps (ADR-0043 item 5), fitted on development claims resolved before 2024 and
  Platt-calibrated on those resolved in 2024 (every development claim is used; the split of a 2025 fold), with each family's base rate
  and display flag (item 7). The bundle directory holds `run.json` (groups, Platt maps, base rates, display flags, inputs' sha256, code
  commit, seed), one LightGBM model file or TabPFN training context per fitted group, and `track.parquet` (the development outcomes the
  live track record counts). No licensed input.
- `predict`: scores the open claims of a label run at t0 (revenue, gross margin and capex claims `not_yet_reported`, and open
  directional claims). Non-GAAP and non-numeric claims are not scored: the label store does not mark which of them are open.

Fields of `predict`'s `predictions_families.parquet` (the API's table, M4-05; one row per open claim mention; `run.json` beside it holds
the bundle, the label run's sha256, the fits per family and the held-out access log lines):

| Field | Meaning |
|---|---|
| `claim_id` | the label store's `proposition_id` of the mention |
| `first_issue_id` | the `proposition_id` of the claim's first issue (earliest t0, then accession) under M4-15's family key, among the open mentions |
| `cik` | the company |
| `family` | `revenue`, `gross_margin`, `capex` or `directional` |
| `p_fulfilled` | P(fulfilled) at t0 from the kept model (Platt-calibrated), in [0, 1]; a family the bundle could not fit gets its base rate |
| `shown` | ADR-0043 item 7: true only where the kept model's development Brier minus the base rate has a 95% interval below 0; otherwise the app shows the base rate with its interval and n |
| `base_rate`, `base_rate_low`, `base_rate_high` | the family's share fulfilled over its development claims and its Wilson 95% interval |
| `base_rate_n` | the number of those development claims |
| `as_of` | the mention's t0 date (`YYYY-MM-DD`) |
| `model_version` | `m4-15-families:<bundle id>`, one value per table |
| `label_run_id` | the label run whose open claims were scored |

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
