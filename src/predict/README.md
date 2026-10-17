# predict: outcome prediction (M2-09 baselines now; trained predictor in MS3)

Owner: ewu18 (M2-09). Plan: `docs/plans/milestone2/09-outcome-llm-baseline.md`. Protocol: `docs/experiments/ms2-outcome-baseline.md`.

Not investment advice. A guidance miss is not an accusation of bad faith. No person checked the extraction output (ADR-0010 rejected).

## What exists (2026-10-17)
- **Numeric baselines on development** (M2-09.2, M2-09.4): B1 always fulfilled, B2 development base rate (fit on earlier folds),
  B3 guidance midpoint, B4 prior surprise (company history resolved before t0). They are the comparison set for the trained predictor
  during development (M3-04, M4-01).
- **Container** (M2-09.5): `src/predict/Dockerfile` and the compose service `predict` (sample profile: reads `out/resolve/resolved_v0.parquet`,
  writes `out/predict/`; runs after `resolve`, before `api`). Built and run in `make run` on 2026-10-17 (commit `b3c321d`, linux/amd64; `docs/pipeline.md`).
- **Knowledge probe** (M2-09.7, protocol section 5.1, ADR-0013 condition 4): `probe.py` + `config/probe.yaml`. `build` makes about 216
  dated multiple-choice questions from three raw objects of `macro_20261015_r1` and runs the question-set gate (no-knowledge forecasters);
  `run` asks one model through an OpenAI-compatible chat endpoint (dry run unless `--execute`; calls are a side effect under D5);
  `score` applies the pass rule. probe_v1 (2026-10-17) failed the question-set gate and is kept as a reported version (`docs/evidence/ms2/knowledge_probe/probe_v1/`); v2 awaits a team decision; no model called.
- **Not yet:** the LLM outcome baseline (M2-09.3; gpt-oss-120b and gpt-oss-20b predeclared under ADR-0013 (proposed), knowledge probe M2-09.7 first, scored once in M4-02 on the held-out test)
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

## Commands (from the repository root)
```bash
uv run --project src/predict pytest tests/predict -q -rs                     # offline, synthetic fixtures
uv run --project src/predict python -m src.predict.run \
    --resolved ingest_outputs/resolve_labels/resolved_v0.parquet --out-dir ingest_outputs/predict/m2_09_dev
```
Knowledge probe (raw objects copied read-only from `gs://claimledger/` to a local folder; paths in `config/probe.yaml`):
```bash
uv run --project src/predict python -m src.predict.probe build --bls <series_2021_2026.json> --h15 <FRB_h15_xml.zip> \
    --h10 <FRB_h10_xml.zip> --out-dir docs/evidence/ms2/knowledge_probe/<probe_version>
uv run --project src/predict python -m src.predict.probe run --questions docs/evidence/ms2/knowledge_probe/<probe_version>/questions.jsonl \
    --model gpt-oss-20b --base-url <OpenAI-compatible base URL> --request-model <served id> --serving "<stack, revision>" \
    --out-dir <dir>                      # dry run; add --execute only after the D5 approval
uv run --project src/predict python -m src.predict.probe score --questions docs/evidence/ms2/knowledge_probe/<probe_version>/questions.jsonl \
    --model gpt-oss-20b --responses <dir>/responses/gpt-oss-20b --out-dir docs/evidence/ms2/knowledge_probe/<probe_version>
```
Credentials (`--api-key-env NAME` or `--gcloud-token`) are read at call time and never written.

`--seed` (default 20261017), `--bootstrap` (default 2000 company-clustered resamples), `--first-eval-year` (default 2018) and `--min-history`
(default 2) are recorded in `metrics.json`. The same input and seed reproduce the three files byte for byte.
Without `--resolved` the command writes only `stage_status.json` (`"implemented": false`).
