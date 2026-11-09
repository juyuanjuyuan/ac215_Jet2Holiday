# predict: outcome prediction (M2-09 baselines now; trained predictor in MS3)

Owner: ewu18 (M2-09). Plan: `docs/plans/milestone2/09-outcome-llm-baseline.md`. Protocol: `docs/experiments/ms2-outcome-baseline.md`.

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
- **Not yet:** the M4-02 comparison of the predictor with gpt-oss-120b on the final claim set (gpt-oss-20b withdrawn, ADR-0015)
  and the trained predictor (M3-04).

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
- `src/predict/train.py`: the entry point of the Vertex job and pipeline. It trains a **placeholder** logistic regression
  (`placeholder_logreg_v0`; development rows only through `read_split`; the M2-09 time folds; `model.json`, `metrics.json`,
  `run_record.json`, W&B run) until it calls the M3-04 predictor (`src/predict/predictor.py`, PR #113) instead; what that swap needs is
  in the Handoff in `docs/worklog/emilyyyliuu/1109.md`.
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
