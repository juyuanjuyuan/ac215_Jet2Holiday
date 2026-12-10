# predict: outcome prediction (baselines, the trained predictor, dynamic probability, metric families, the promotion gate)

Owner: ewu18 (M2-09); longtimenos (M3-04, from 2026-10-29). Plans: `docs/plans/milestone2/09-outcome-llm-baseline.md`, `docs/plans/milestone3/04-predictor-v0-conformal.md`. Protocol: `docs/experiments/ms2-outcome-baseline.md`.

Not investment advice. A guidance miss is not an accusation of bad faith. No person checked the extraction output (ADR-0010 rejected).

## M2-09 baselines (2026-10-17)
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
- **M4-02 comparison** with gpt-oss-120b on the held-out claims (gpt-oss-20b withdrawn, ADR-0015): done 2026-11-24,
  `docs/experiments/ms4-heldout.md` section 6.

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
manifest and prints the plan. A frozen bundle (`freeze fit`) is published the same way: `--run-dir` names its directory (`bundle.json`,
`context.parquet`, `run.json`). A bundle built from CRSP or I/B/E/S data, such as B2's, is refused before anything is written.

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
  interval (the base rate) stay as they are: the product shows the base rate while p does not beat it (ADR-0028), until
  the dynamic probability is served at every horizon (protocol D-4, ADR-0041).

## Dynamic probability (M4-11, `dynamic.py`; in progress)
Plan: `docs/plans/milestone4/11-dynamic-probability.md`. Results: `docs/experiments/m4-11-dynamic-probability.md`. Ported from the research
branch `longtimenos/predict-asof-research` (`asof.py`, `asof_versions.py`); the t0 predictor above is unchanged.

**What it gives.** For a claim and a date tau after its t0: P(fulfilled), from information public by the end of tau.

**Claims.** The t0 predictor's claims (`dataset.development_claims` / `live_claims`, through `split.read_split`), revenue only.

**Snapshots.**
- Development: from t0 to the day before the company's earnings release for the target period, weekly, plus 180, 90, 60, 30, 14, 7
  and 1 days before it. The release is the earnings 8-K in `filings.parquet`; when there is none, the XBRL report.
- Live: weekly from t0 to `--as-of`. The default is the processed run's last acceptance date.

**Features,** each known by tau (`build` stops otherwise):
- time since t0 and to the target period's end;
- later mentions of the same company, target, quantity and metric in the label store (reaffirmed or updated), counted from their
  acceptance date;
- the company's first-reported quarterly revenue, counted from its XBRL filing date (`fin_periods`);
- single-quarter claims only: other companies' revenue shocks for the same calendar quarter, and the t0 features (`--features`).

**Not used:**
- peers' guidance outcomes: for an open claim they are held-out verdicts (AGENTS.md section 5);
- prices, FRED and analysts' consensus: CRSP and I/B/E/S are licensed. Research comparisons that use them are under "Analyst
  benchmark" below.

**Model.**
- Full-year claims: LightGBM fitted on full-year claims, monotone in the guidance and nowcast gaps, with beta calibration.
- Single-quarter claims: LightGBM fitted on all claims, with Platt calibration.
- Each claim's snapshots weigh 1 in total. Seeds 1-3, probabilities averaged. Research LightGBM set B: 7 leaves, at least 200
  samples per leaf, 600 trees, learning rate 0.03.

**Evaluation and final model.**
- Development evaluation: the rolling folds of `dataset.folds` (test years 2019-2024), at each evaluation point. Compared on the same
  snapshots with the fold's base rate (pooled and by kind) and with the t0 predictor's out-of-fold probability (`predictor.rolling`).
- The final model is fitted on claims resolved before 2024 and calibrated on those resolved in 2024.

```bash
uv run --project src/predict python -m src.predict.dynamic \
    --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
    --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \
    --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \
    --out ingest_outputs/predict_m411/<run_id>        # variants: --features base+macro --macro-dir ..., --no-peer
```

**Writes under `--out`:**

| File | Contents |
|---|---|
| `rolling_dynamic.parquet` | development evaluation rows, with outcomes; for reports, never served |
| `metrics.json` | per evaluation point, for all claims, full-year, single-quarter, and full-year claims not yet revised: Brier against the base rates and the t0 predictor (company-clustered intervals), AUC, ECE |
| `predictions_dynamic.parquet` | one row per live claim mention: `claim_id`, `first_issue_id`, `cik`, `kind`, `status`, `as_of`, `p_fulfilled`, `previous_as_of`, `previous_p_fulfilled`, `changes` (JSON), `history` (JSON), `model_version` (`m4-11-dynamic:<run_id>`), `label_run_id` |
| `model/` | LightGBM text files per kind and seed, and `config.json` (features, category levels, calibration coefficients) |
| `run.json` | config, input sha256s, code commit, counts, held-out access log lines before and after |

`changes` lists what became public since the previous snapshot: `guidance_reaffirmed` and `guidance_updated` (source = the mention's
claim id), and `quarter_reported` (source = the accession). These columns back the API v2 `dynamic` fields proposed for M4-05
(M4-11.5; not agreed yet).

## Analyst benchmark (ADR-0041): `consensus.py`, `price.py`, `points.py`
These modules compare our models with the analysts' consensus on development data. I/B/E/S and CRSP are licensed: they are read
from `ingest_outputs/` on the member's machine. Rows built from them stay local, and only aggregates are committed. Nothing here is
served yet; ADR-0041 (addendum of 2026-11-18) allows serving a model's probability, chosen in M4-11.4. Results: `docs/experiments/analyst-benchmark.md`.

- **`consensus.py`:** the consensus features of each snapshot (the latest I/B/E/S statistics on or before it; development pull
  only). B0 is ADR-0041's consensus-only model (LightGBM snapshot model on time and consensus features); it is compared with the
  dynamic model and with the two combined.
- **`price.py`:** CRSP market-price features of each snapshot (ADR-0003 source). They cover the company's market- and
  industry-adjusted returns since t0, over the last 20 days, before t0 and since the target period began, plus the market and
  industry returns and 60-day volatility. Every window ends at the last close before the snapshot date (`price_block` stops
  otherwise).
- **`points.py`:** TabPFN v2 fitted per evaluation point (t0, 90, 30, 7 days), one row per claim at the point, on the folds of
  `dataset.folds`. Models:
  - B1 `tpf_cons`: time and consensus features;
  - P1 `tpfnt_dyn_px`: our features plus prices, no analyst data (asserted);
  - P2 `tpfnt_both`: our features plus the consensus;
  - optional `tpfnt_dyn`: P1 without prices.

  B0 is refitted on the same folds. `metrics.json` holds every model against B0 and B1 by group and point, and the headline
  (30 days, P1 and P2 against B0 and B1).
- **TabPFN** is in the dependency group `research`. Install it with `uv sync --project src/predict --group research`; CI and the
  images do not install it. It uses the public v2 weights (`Prior-Labs/TabPFN-v2-clf`) on CPU, downloaded once into
  `TABPFN_MODEL_CACHE_DIR`, with no account or token. Their licence (Prior Labs License 1.1) requires attribution if the weights are
  ever shipped.

```bash
uv run --project src/predict --group research python -m src.predict.points \
    --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
    --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \
    --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \
    --years 2019 2020 2021 2022 --out ingest_outputs/predict_local/<run_id>     # --ibes-dir, --crsp-dir: local licensed data
```
Writes `points_predictions.parquet` (local only), `metrics.json` and `run.json` (config, input sha256s, TabPFN version, commit,
held-out access log lines before and after).

## M4-11.4: choosing B2 (`xguide.py`, `stacks.py`, `b2select.py`)
B2 is the dynamic model of the M4-01 protocol's group B. It is chosen on development by a rule fixed before any all-claims result
was read (`docs/worklog/longtimenos/1118.md`). Results: `docs/experiments/m4-11-dynamic-probability.md`, section "M4-11.4".

- **`xguide.py`:** the cross-target guidance block (29 `xg_*` columns). It covers the company's guidance across all its targets
  (implied target from other targets' guidance, revisions of any target, timing and narrowing of the claim's own target), from its
  SEC filings only. Each value uses only mention days and XBRL quarters known by the snapshot; `block` stops otherwise and can
  recompute snapshots from data truncated at tau (`n_verify`). Ported from the hill-climb; equal to its features on all 119,129
  development snapshots.
- **`points.py` candidates (`M411`):** TabPFN per point on the dynamic features plus each subset of the guidance (`xg`), price
  (`px`, CRSP) and consensus (`cons`, I/B/E/S) blocks, with `--seed`.
- **`stacks.py`:** the hill-climb's logit stack `stack_x` (LightGBM dynamic + guidance, and the consensus model), ported; it
  reproduces the hill-climb's predictions exactly. `python -m src.predict.stacks` writes its predictions (local) and aggregates.
- **`b2select.py`:** the choice. It reads the candidates' local prediction tables (`points` runs, the M4-11 run, the stack) and
  computes per point Brier, the difference to B0 (the fold's base rate) and to the base rate by kind with company-clustered 95%
  intervals, ECE and the check of the display rule written on 11-17 (D-4 now shows every horizon). It names B2 (lowest mean Brier over t0, 90, 30 and 7 days)
  and B2p (the same without licensed data), and with `--seed-runs` checks that B2 keeps its signs under other seeds.

```bash
uv run --project src/predict --frozen python -m src.predict.b2select \
    --points-runs ingest_outputs/predict_local/<points runs, seed 0> \
    --m411-run ingest_outputs/predict_m411/m411_dyn_base_20261117_r3 --stack-pred <stack predictions> \
    --seed-runs <model>=<points run with another seed> ... --out ingest_outputs/predict_local/<run_id>
```
Writes `metrics.json` and `run.json` (input sha256s, commit, held-out access log lines); it reads no licensed file itself.

## Frozen B2 and B2p (`freeze.py`)
`Frozen` fits B2 (`tpfnt_dyn_xg_px_cons`) or B2p (`tpfnt_dyn_xg`) once from development claims and predicts any snapshot whose
evaluation point is known. Context: the development folds' rule applied to the claim's issue year, with development labels only
(issue year 2025: claims resolved before 2024-01-01; 2026 and later: every development claim). `fit --out` saves `bundle.json` and
`context.parquet`; `Frozen.load` refits TabPFN on the saved context. B2's context holds features computed from I/B/E/S and CRSP:
local only. `check` refits with a development year's context and compares with that year's `points.run` predictions.

```bash
uv run --project src/predict --group research --frozen python -m src.predict.freeze check --model B2 \
    --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \
    --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' --years 2024 \
    --runs ingest_outputs/predict_local/m411b2_stable_s20261104_y2024 --threads 3 --out ingest_outputs/predict_local/<check_id>
# --runs: a `points` run of that year; one made before 2026-11-18 (no `stable` in its run.json) needs --keep-constant-columns
# the bundle for the freeze: `fit --model B2` (or B2p) with the label run of protocol D-1 and --out ingest_outputs/predict_local/<bundle_id>
```

Price features (`price.py`) are NaN for a snapshot more than `COVER_DAYS` (5) days after the CRSP files' last trading day (`raw/crsp/`:
2026-09-30 since the refresh of 2026-11-18), instead of reusing the last close. Development snapshots are unaffected.

`between.py` (development only) ran the two checks before the freeze: which point model serves a snapshot between the evaluation
points (A) and calibration at t0 (B). `run` per fold group, then `report` over the runs:

```bash
uv run --project src/predict --group research --frozen python -m src.predict.between run \
    --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 \
    --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' --years 2019 2020 --threads 3 --out ingest_outputs/predict_local/<run_a>
uv run --project src/predict --frozen python -m src.predict.between report --runs <run_a> <run_b> <run_c> --out ingest_outputs/predict_local/<report>
```

`TabPFNKind(stable=True)` (default since 2026-11-18) settles the columns without variation in the context before TabPFN, so a
probability does not depend on the other rows of the predict call; `--keep-constant-columns` (points, between, freeze) reproduces
earlier runs.

### M4-11.5: served fields of the dynamic probability (proposed to the M4-05 owner; not agreed yet)
With protocol D-4 the probability shown at every horizon is B2's (B2p's if licensed features cannot be shown). Proposed `dynamic`
object of a live claim in API v2, from one table row per live claim mention:

| field | meaning |
|---|---|
| `p_fulfilled` | B2's (or B2p's) probability that the guidance is met |
| `horizon` | the evaluation point whose model gave it: `t0`, `90`, `30` or `7` (days before the expected release) |
| `as_of` | the snapshot date: only information public by its end is used |
| `expected_release` | the date the horizon counts from (below) |
| `model` | `B2` or `B2p`; `model_version` `m4-11-b2:<bundle id>` |
| `previous_as_of`, `previous_horizon`, `previous_p_fulfilled` | the snapshot before |
| `changes` | what became public since then, from SEC filings: `guidance_reaffirmed`, `guidance_updated` (source: the mention's claim id), `quarter_reported` (source: the accession). Price and consensus moves change p too, but no licensed value is shown (ADR-0041) |
| `history` | every earlier snapshot: `as_of`, `horizon`, `p_fulfilled` |
| `label_run_id` | the label store the claim comes from |

- The base rate with its interval and n stays next to it (AGENTS.md section 5); the display flag of the 11-17 draft is dropped (D-4).
- Per-horizon development results (n, Brier against the base rate with its interval, ECE) go to the calibration screen and the
  model card, not to each claim.
- **Serving rule:** snapshots weekly from t0 and on the serving date. The model is the one of the next evaluation point (check A of
  2026-11-18, rule R2): the t0 model on the issue date, then the 90-day model until 90 days before the expected release, the 30-day
  model until 30 days, then the 7-day model. The expected release is the period end plus the company's median lag over its last four
  releases of the same kind known by the snapshot (development: median error 3 days). Results: `docs/experiments/m4-11-dynamic-probability.md`.
- The live table is `serve.py dynamic` (below), for B2p: a B2 bundle is refused there, because B2's consensus and price inputs are not
  current for open claims (WRDS's I/B/E/S summary ends at the 2026-08-20 statistics date, and pulls of 2026-11-06 and 2026-11-20 were
  byte-identical; CRSP ends 2026-09-30).

### Serving live claims (`serve.py`, M4-11.5 and M5-04.6)
`serve.py dynamic` gives every live revenue claim of a label run the frozen B2p's probability, at weekly snapshots from t0 to the
serving date (`--as-of`): live claims and snapshots as `dynamic.py` builds them (`dataset.live_claims`; the held-out split is never
read), the guidance block (`xguide.block`), then the serving point of rule R2 and `Frozen.load(...).predict`. Expected release: the
period end plus the company's median lag over its last four earnings releases of the same kind public before the snapshot (pooled
over companies when it has none). It writes `predictions_dynamic.parquet`, one row per live claim mention with the fields above
(`p_fulfilled`, `horizon`, `as_of`, `expected_release`, `previous_*`, `changes`, `history`, `model`, `model_version`,
`label_run_id`; `status` `not_available` without any earnings release of the kind yet), and `run.json` (input hashes, served
points, the held-out access log). TabPFN predicts every snapshot of every live claim, so the full run belongs on a GCP VM;
`--sample N` keeps the first N live claims for a smoke test.

```bash
uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic \
    --labels ingest_outputs/labels/<label run>/labels.parquet --processed-dir ingest_outputs/processed_local/<processed run> \
    --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl' \
    --bundle ingest_outputs/predict_local/<frozen B2p bundle> --as-of YYYY-MM-DD --threads 8 --out ingest_outputs/predict_local/<run id>
```

`serve.py t0` serves the frozen A0 on a label run for `src/api/bundle.py --predictions`: live claims from the saved `model/` (loaded,
not refitted), development claims from the frozen run's rolling folds (compared row by row with its table; it stops on any
difference). The table carries the frozen run's `model_version` and the label run's id. On `labels_20261123_r2` it reproduces
`m401_A0_frozen_20261123_r1/predictions.parquet` byte for byte.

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

## Multi-family predictor (M4-15, `families.py`; ADR-0043, accepted 2026-11-23)
P(fulfilled) at t0 for every scored family (revenue, gross margin, capex, non-GAAP, directional, non-numeric), on development only.
Plan `docs/plans/milestone4/15-multi-family-predictor.md`; results `docs/experiments/m4-15-multi-family.md`; the specification is the
module docstring. It does not change the revenue predictor or the M4-01 freeze.
- `run`: the table from a `label_store_v5` run and the M4-12 / M4-13 evidence files (several files per reader: the full runs and those of
  the companies that came back later), t0 features (claim fields, track record, SIC2, fiscal horizon, and from `fin_periods` company
  size and the measure's XBRL history), rolling folds 2019-2024 with b0, per-family and pooled models, raw and Platt. `--tabpfn`: TabPFN
  v2 (public weights, CPU; dependency group `research`) for fits of at most 10,000 rows, LightGBM otherwise (ADR-0043 item 4).
  `--unified` (M4-15.10, ADR-0043 amendment of 2026-11-24) adds one model for all families: `lgbm`, `tpfn10k` (TabPFN v2 on at most
  10,000 training claims; needs `--tabpfn`), `tpfn25` and `tpfn35` (TabPFN 2.5 and 3.5 on all training claims; need
  `--tabpfn25-checkpoint` and `--tabpfn35-checkpoint`). Each is scored raw, with one Platt map, with a shared slope and one intercept per
  family (`fint`), and with one Platt map per family (`fplatt`). `selection_by_performance` in `metrics.json` names the variant with the
  lowest claim-weighted Brier over all families.
- `combine --runs <A> <B> ...`: one evaluation of runs of the same table that hold different unified variants (run in parallel on one
  machine). The first run gives the b0, per-family and pooled columns; the runs must share their commit, inputs, features, claims,
  folds, outcomes and b0.
- `fit-bundle`: by default the variant of `selection_by_performance` (`--variant` overrides; a run without it falls back to ADR-0043
  item 5), fitted on development claims resolved before 2024 and calibrated on those resolved in 2024 (every development claim is used;
  the split of a 2025 fold), with each family's base rate and display flag (item 7). The bundle directory holds `run.json` (groups,
  calibration maps, base rates, display flags, inputs' sha256, code commit, seed), one LightGBM model file or TabPFN training context per
  fitted group, and `track.parquet` (the development outcomes the live track record counts). No licensed input.
- `predict`: scores the open claims of a label run at t0 (revenue, gross margin and capex claims `not_yet_reported`, and open
  directional claims). Non-GAAP and non-numeric claims are not scored: the label store does not mark which of them are open. A bundle
  with a TabPFN 2.5 or 3.5 group needs its checkpoint option.
- **TabPFN 2.5 and 3.5 weights** (Prior Labs' `tabpfn-2.5-license-v1.1` and `tabpfn-3-5-license-v1.0`: evaluation allowed, commercial or
  production use not) are downloaded once after accepting the license in a browser. A run reads only the local file (no account or
  token), under its original name, from which TabPFN reads the version. The files are never committed. The 3.5 file is in the shared bucket on
  longtimenos' decision (`gs://claimledger/models/tabpfn_weights/tabpfn-v3.5-20260909.safetensors`); a VM copies it from there.

Fields of `predict`'s `predictions_families.parquet` (the API's table, M4-05; one row per open claim mention; `run.json` beside it holds
the bundle, the label run's sha256, the fits per family and the held-out access log lines):

| Field | Meaning |
|---|---|
| `claim_id` | the label store's `proposition_id` of the mention |
| `first_issue_id` | the `proposition_id` of the claim's first issue (earliest t0, then accession) under M4-15's family key, among the open mentions |
| `cik` | the company |
| `family` | `revenue`, `gross_margin`, `capex` or `directional` |
| `p_fulfilled` | P(fulfilled) at t0 from the kept model with its calibration, in [0, 1]; a family the bundle could not fit gets its base rate |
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
