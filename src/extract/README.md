# src/extract/ — sentences → proposition records

Turns candidate sentences from `processed/<run_id>/` into proposition records in a fixed schema (v0, ADR-0004). For MS2 this stage holds the
**baselines** of plan M2-05. The LoRA proposition generator (M3-02) is added here later and must beat them.
Owner: longtimenos. Experiment log and protocol: `docs/experiments/ms2-baselines.md`.

| Baseline | What decides "forward-looking" | Every other field | Status (2026-10-09) |
|---|---|---|---|
| B0 `b0_rules` | the rule flag `is_candidate_fls` from `processed/` | rule parser (`baselines/rules.py`) | runs; 500/500 valid on the seed set |
| B1 `b1_finbert_fls` | FinBERT-FLS (`yiyanghkust/finbert-fls`, pinned revision): forward-looking unless the arg-max class is `Not FLS` | same rule parser | runs; 500/500 valid; byte-identical rerun |
| B2 zero-shot LLM | — | — | not written: waits for decision D5 (provider, model, spend cap) |
| adapted B1 (M2-05.7) | — | — | waits for the M2-04 gold labels |

## Commands (from the repository root)

```bash
# tests: offline (no network, no GCS, no model download, no torch)
uv run --project src/extract pytest tests/extract -q -rs

# B0 only (no torch)
uv run --project src/extract python -m src.extract.run --run-id ext_<YYYYMMDD>_<tag> --baselines b0

# B0 + B1 (installs the `finbert` extra: CPU torch + transformers; first run downloads the 440 MB model into ~/.cache/huggingface)
uv run --project src/extract --extra finbert python -m src.extract.run --run-id ext_<YYYYMMDD>_<tag> --baselines b0,b1

# score against gold labels (seed-file format: sent_id + annotation{is_forward_looking, metric, direction})
uv run --project src/extract --extra finbert python -m src.extract.run --run-id ... --gold <gold.jsonl>

# determinism check between two runs
uv run --project src/extract python -m src.extract.run --compare <run_a> <run_b>
```

## Inputs

A local copy of the processed run named in `config/extract.yaml` (`processed_run`, now `proc_20261002_r2`) in the gitignored `ingest_outputs/extract_cache/<run_id>/`.
It is about 89 MB, read-only from the bucket:

```bash
R=proc_20261002_r2; C=ingest_outputs/extract_cache/$R
mkdir -p $C/qc $C/annotations/seed_v0
gcloud storage cp gs://claimledger/processed/$R/sentences.parquet gs://claimledger/processed/$R/manifest.json $C/
gcloud storage cp gs://claimledger/processed/$R/qc/seed_strata.json $C/qc/
gcloud storage cp gs://claimledger/annotations/seed_v0/seed_candidates.jsonl $C/annotations/seed_v0/
```

- The run refuses to start if an input is missing or if `manifest.json`'s `run_id` differs from the config.
- Seed sentences are joined to their rule features by `sent_id`. A missing join or a text mismatch is an error, never a skip.

## Outputs

`ingest_outputs/extract_runs/<run_id>/` (gitignored). Create-only: an existing run id is refused.

- `predictions_<baseline>.jsonl`: one schema-v0 record per seed sentence, in seed-file order, keys sorted.
- `metrics.json`, the run record:
  - config and its sha256, seed;
  - `data_versions`: processed run id and sha256 of `sentences.parquet`, `manifest.json`, `seed_strata.json` and the seed file;
  - `code`: commit, branch, uncommitted paths, tree sha256 of `src/extract`;
  - `environment` (package versions), model id, revision and license note;
  - per baseline: wall time, schema validity (invalid examples listed), field distributions;
  - B0-vs-B1 agreement on the forward-looking decision, overall and by section;
  - scores against gold (`evaluate.py`: T1-T3, stratum-weighted, cluster bootstrap over accessions) once labels exist.

Nothing is written to GCS. Publishing a run is a separate decision.

## Proposition schema v0 (contract; consumers: resolve, predict)

`schema/proposition.schema.json`, validated by `schema.py` (JSON Schema 2020-12 plus `char_end > char_start`). ADR-0004 has the field list and the reasoning.
Changing a field name, an enum or a required field is `v1`: write an ADR and tag the consumers' owners.

## B0 field mapping (`baselines/rules.py`)

Deterministic rules over the `processed/` features (`src/process/README.md`, "Sentences"):

| Schema field | Rule |
|---|---|
| `is_forward_looking` | `is_candidate_fls`. True for every seed sentence, by construction of the seed set |
| `metric.family` | `in_scope_metric` (`revenue_growth` → revenue, `gross_margin` → gross_margin); else the first of revenue, gross_margin, capex among `metric_candidates` families; else `other` if any metric was found; else `none` |
| `metric.basis` | `non_GAAP` if the text says non-GAAP / adjusted / excluding / constant currency / organic / pro forma; `GAAP` if it says GAAP; else `unclear`. Over-calls non-GAAP (see the experiment log) |
| `metric.concept` | null (the resolver maps concepts) |
| `direction` | `direction_cue` |
| `target_period.label` | `FY<year>` only when exactly one fiscal year is named (`fiscal 2018`, `year:2021`); quarters and halves are not parsed |
| `target_period.kind`, `.quarters_ahead` | `horizon_kind`, `horizon_quarters_heuristic` (negative → null) |
| `comparison.type` | `yoy` / `qoq` from explicit words (year-over-year, sequential, ...); `level` if `level_guidance_flag`; else `unspecified`. `base_period` is always null |
| `magnitude` | the **first** pct/usd/bps/x number or band word. `between` for ranges and bands; `>=` / `<=` from "at least", "up to" and similar; else `=`. `source` = `imputed` for band words ("mid-single-digit"), else `stated`; no number → all null and `source: none` |
| `conditionality` | `is_conditional_heuristic` |
| `hedge_strength` | `hedge_proxy` (a proxy in [0, 1), not a measured strength) |
| `resolvability_tier` | `pre_tier` if forward-looking, else 0 |

## B1 (`baselines/finbert_fls.py`)

- **Model and inference.** `yiyanghkust/finbert-fls` at revision `443586dc31c765c0aaf1c4daaed8cf3643c92fa5`. Settings: `max_length` 256 with truncation counted, one CPU thread, eval mode.
  Probabilities are rounded to 6 decimals in `extractor.scores`. Ties go to `not_fls`, then `non_specific`.
- **Labels.** `Not FLS` → `not_fls`, `Non-specific FLS` → `non_specific`, `Specific FLS` → `specific`. The run checks the model's label names against the config.
- **License.** The model card declares none; the authors' repository `github.com/yya518/FinBERT` is Apache-2.0. The weights are downloaded at run time into the Hugging Face cache.
  They are **never committed and never baked into an image**: mount the cache.
- **Domain.** The model was trained on 10-K MD&A sentences. It rejects most rule-flagged press-release sentences (experiment log, section 3), so report by section.

## Docker

`Dockerfile` (build from the repo root) installs the `finbert` extra with CPU-only torch. The processed-run copy and the model cache are mounted; the run command is in the Dockerfile header.
The image has no git, so `metrics.json` → `code.git_commit` is empty inside the container; `src_extract_tree_sha256` still identifies the code.
Build status: see `docs/worklog/longtimenos/1009.md` (M2-05 entry, Outcome).

## Tests (`tests/extract/`, offline)

`tests/extract/fixtures/seed_rows_20.jsonl` is 20 real seed sentences (public SEC filing text) with their rule features and **empty** labels.
The scorer tests use synthetic labels written in the test file, never real annotations.
