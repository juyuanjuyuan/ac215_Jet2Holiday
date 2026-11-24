# src/eval/: the held-out evaluation (M4-02)

The only code that reads held-out rows for an evaluation (AGENTS.md section 5). It evaluates frozen candidates once on claims issued
from 2025-01-01, under the protocol `docs/experiments/ms4-heldout-protocol.md`, whose machine-readable part is
`config/ms4_heldout.yaml`. Owner: juyuanjuyuan (M4-02; the trading test of M4-04 builds on its outputs).

```
uv run --project src/eval python -m src.eval.heldout check --protocol src/eval/config/ms4_heldout.yaml
uv run --project src/eval python -m src.eval.heldout preflight --protocol src/eval/config/ms4_heldout.yaml --candidate <id> \
    --candidate-dir <dir> --labels <labels.parquet>
uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate <id> \
    --candidate-dir <dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout/<id>/
```
`preflight` rehearses what `run` checks before it reserves an attempt (artifact hashes the protocol lists, the scorer's input and model
checks), without the frozen-status and git checks, so it can be used before the freeze; it reads no held-out row, writes nothing, and
prints the sha256 of the labels and of every file in the candidate directory (the `artifacts` block for the freeze).
Run from the repository root. Tests: `uv run --project src/eval python -m pytest tests/eval -q -rs` (offline: synthetic label store,
temporary git repository, local ledger, fake `gcloud`, temporary access log).

## Guards (`heldout.py`)

`check` reads no held-out row; it prints what the protocol still lacks and exits 1 until the protocol is ready. `run` refuses with exit
code 2, before reading anything, unless:

| Guard | How |
|---|---|
| Protocol frozen | `status: frozen`, every freeze field filled (`frozen_at`, `code.commit`, `labels.*`, `outcome_cutoff`, `candidates`) |
| Protocol committed before access | the YAML file and its document are tracked and unchanged in the working tree; the run record keeps the protocol's commit and time |
| Code as frozen | `git diff <code.commit> HEAD -- <code.paths>` is empty (the protocol file and its document excluded) and nothing in those paths is modified locally |
| Inputs as frozen | sha256 of the label file and of every candidate artifact equal the protocol's |
| Scorer preflight | the scorer's own checks (for `quantile_model`: every file it uses is pinned, the model was trained on the frozen label run, its processed tables and extraction records match the training run's sha256, the model loads); a failure is refused before the reservation |
| One attempt per candidate | the ledger holds fewer `attempt_<n>.start.json` for the candidate than 1 plus its entries in `reruns` |

Then: the attempt is reserved create-only (`attempt_<n>.start.json`) before the read, so a failed run still counts; held-out rows are
read once through `src.resolve.split.read_split(..., final_evaluation=True)`, which appends one line to
`ingest_outputs/heldout_access.jsonl` (the run checks it grew by exactly one); rows are sorted into `eval_group` = `scored`,
`indeterminate` (a resolver reason is set), `after_cutoff` (outcome public after `outcome_cutoff`: the prospective set, ADR-0036) and
`out_of_scope` (family or quantity not scored); the candidate's scorer runs; `run.json` and the scorer's tables go to `--out`, and the
record goes create-only to the ledger as `attempt_<n>.result.json` (status `ok` or `failed`). The command has no option that changes
what is computed.

## Reads and writes

| | Where | Notes |
|---|---|---|
| reads | the frozen label run's `labels.parquet` (`--labels`) | held-out rows only, once per attempt, logged |
| reads | the candidate's artifacts (`--candidate-dir`) | checked by sha256 |
| reads | `quantile_model`: the training run's processed tables, extraction records (and macro workbooks for `base+macro`), at the paths its `run.json` records or the candidate's `inputs` | checked against `run.json`'s sha256; the development split for history, B2 and B4 (not logged: not held-out) |
| reads | `dynamic_model`: the processed tables and extraction records the bundle's `run.json` names (filing_context and sentences checked against `reference/run.json` or `inputs.processed_sha256`) | the development split for history, B0 and mentions (not logged) |
| writes | `--out` (an empty directory; the protocol puts it in `docs/evidence/ms4/heldout/<candidate>/`) | `run.json`, `<table>.parquet` |
| writes | the ledger: `gs://claimledger/runs/heldout/<protocol_id>/<candidate>/` (YAML `ledger`) | **[SIDE EFFECT]** create-only (`gcloud storage cp --if-generation-match=0`); approval: the team's confirmation of the frozen protocol |
| writes | `ingest_outputs/heldout_access.jsonl` (local, gitignored) | through `read_split`; the run record copies the line |

## Scorers

`SCORERS` maps a candidate's `kind` to the label columns it needs and its scoring function.

| Kind | Task | Reads | Writes |
|---|---|---|---|
| `manifest` | M4-02.2: the held-out manifest | identity, dates, group, reason; **no verdict, no realized value** | `manifest.parquet` |
| `quantile_model` (`candidates.py`) | M4-02.6, .7, .8: a frozen t0 value model of M4-01 group A (the frozen candidate; A0), with B1-B4 and the early gpt-oss-120b score on the same claims | the label columns of `src/predict/dataset.py`; the candidate directory: `run.json`, `model/`, optional `reference/` (A0 when the candidate is not A0) and `llm/` (the ADR-0015 responses) | `claims.parquet` (per claim: target, threshold, quantiles q10/q50/q90, p, baselines, LLM), `excluded.parquet` (claims that could not be built, with the reason); metrics in `run.json` |
| `dynamic_model` (`dynamic_candidate.py`) | M4-02.6, .7: the frozen dynamic probability of M4-01 group B (B2p, `tpfnt_dyn_xg`) at t0, 90, 30 and 7 days before the release, with B0 (the development base rate by claim kind) and B1 (the frozen group A candidate, at t0) on the same snapshots | the label columns above plus the withdrawal columns; the candidate directory: `bundle/` (`bundle.json`, `context.parquet`, `run.json` as `src/predict/freeze.py fit` writes them) and optional `reference/` (B1); the processed run and records the bundle's `run.json` names | `snapshots.parquet` (per claim and point: tau, days to release, p, B0, B1 at t0), `excluded.parquet`; metrics in `run.json` |
| B2 of M4-11 (`tpfnt_dyn_xg_px_cons`, licensed) | M4-02.6 | refused by `dynamic_model`: its held-out snapshots need I/B/E/S statistics from 2025 on and CRSP after 2026-09-30, and no loader for either exists (protocol section 12) | |

`quantile_model` metrics (`scoring.py`, protocol sections 5-6, definitions as `src/predict/predictor.py`): pinball over the 19 levels,
MAE and RMSE of the median, 80% coverage and width, the insufficient-support share; Brier with the Murphy decomposition, ECE and the
reliability table (10 bins); paired differences candidate minus B3 and B4 (MAE), B2 (Brier), and A0 (pinball, Brier) when given;
1,000 company-clustered bootstrap draws (seed 20261104), 95% percentile intervals; pooled, by claim kind, by issue year and in the three
ADR-0020 columns (the 50; the 300 weighted by 1 / `inclusion_prob`; the 350 unweighted); cells under 30 claims show counts only. The
LLM is reported on its common set with the candidate and on its full set, separately (section 8). The product rule (Brier minus B2 below
zero) is reported, not applied. Withdrawn claims count as not fulfilled in probability metrics and follow
`claims.withdrawn_in_value_metrics` (M4-01 D-2) in value metrics. A held-out claim that cannot be built is excluded and listed, not
raised; a feature dated after t0 stops the run (the attempt counts as failed). The development claims used as history, B2 and B4 are
built with the training run's withdrawn handling (`run.json` `withdrawn.handling`; A0 of M4-01: `reported_value`).

`dynamic_model` (protocol sections 3 and 5, as `src/predict/groupb.py` on development): the scored claims of `quantile_model`, their
snapshots built by the development path's functions (`features.build` with group B's development claims as history, `dynamic.calendar`,
`dynamic.build`, `xguide.block` with 200 snapshots recomputed from truncated data), guidance mentions from the development and held-out
rows (identity, bounds, acceptance date only), the bundle's TabPFN contexts (issue year 2025: claims resolved before 2024-01-01; 2026:
every development claim). Per point, on the claims still open: `scoring.evaluate` (Brier with the Murphy decomposition, ECE,
reliability, B2p minus B0 and at t0 minus B1, intervals and breakdowns as above) plus claim kind, and the mean Brier over the four
points. It needs TabPFN: `uv run --project src/eval --group research python -m src.eval.heldout ...` (same versions as
`src/predict`'s `research` group); the offline tests use a stub classifier.

Rehearsal without a held-out read: `uv run --project src/eval --group research python -m src.eval.dynamic_candidate rehearse --labels
<labels.parquet> --bundle <bundle dir> --processed-dir <dir> --records '<globs>' --year 2024 --out <dir>` runs development claims of one
year through the same builder, compares every snapshot with `points.development_tables` and scores them with the bundle's 2025 context.

## Preprocessing checks (`preprocessing.py`, M4-02.4)

```
uv run --project src/eval python -m src.eval.preprocessing --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \
    --sentences ingest_outputs/processed_gcs/proc_20261104_r1/sentences.parquet \
    --run-logs 'ingest_outputs/extractions_gcs_runlogs/ext_doc_v1*/shard_*/*.json' --out docs/evidence/ms4/preprocessing
```
Protocol section 9: per extraction run, period (`development`, `heldout_period` from 2025-01-01) and source type, the records that pass
the schema (`src/extract/schema.py`), carry their run's single provenance (version, config, prompt, verifier prompt, examples, schema
sha256), whose quote is found in the processed run's sentences over its character range (the extractor's normalisation), and the
verifier's outcome per record; from per-filing run logs, when given, the extraction and verifier call attempts, verified chunks, the
verifier's totals and rejected propositions, and whether the logs cover the records (`run_log_coverage`: filings with records but no
log, logs whose record count differs from the records files). The run logs are the per-filing JSON files of every shard, read-only from
`gs://claimledger/extractions/<run>/shard_<k>/shard_<k>/` (about 24,000 files, 500 MB; `limit_events*.jsonl` there are not filing
logs). Writes `checks.json`, `checks_by_group.csv` and `records_not_passing.csv`. It reads no label
store row and no outcome; no number is an accuracy (no human check).

## Not here

- No Dockerfile: the held-out run is a one-off local run, not a service.
- The library versions in `pyproject.toml` are those of `src/predict/uv.lock`, so a frozen predictor loads with the library it was built
  with. Change them only together with `src/predict`, before the freeze.
- `src/eval/heldout.py` is in the held-out reader allow-list of `tests/resolve/test_split.py` (decision `M4-02`).
