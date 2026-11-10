# docs/experiments: experiment records and the run-logging contract

One Markdown file per experiment or measurement (`ms2-outcome-baseline.md`, `ms3-label-coverage.md`, `ms3-costs.md`, ...), each naming
its inputs, code commit and work log entry.

## Run-logging contract (M3-03.1, ADR-0026)
Scope: the M3-03 training entry point `src/predict/train.py`, as run locally, by the Vertex AI custom job and by the pipeline. Each run
writes `run_record.json` next to its artifacts and logs the same record to Weights & Biases (entity `emilyliu-harvard-university`,
project `claimledger`, at `forge.coreweave.com`). The M3-04 predictor run on its own (`python -m src.predict.predictor`, PR #113) writes
its own `run.json` (seed, config, code commit, inputs, counts) and does not log to W&B; it comes under this contract when `train.py`
calls it (Handoff in `docs/worklog/emilyyyliuu/1109.md`). Implemented in
`src/predict/train.py` (`run_record.json`, `log_wandb`); the pipeline adds `prepare.json` and `evaluation.json` (`src/predict/steps.py`).

| Field | Content |
|---|---|
| `run_id` | `train_<UTC time>_<image tag>` (custom job) or `pipe_<UTC time>_<image tag>` (pipeline) |
| `placeholder`, `model` | `true`, `placeholder_logreg_v0` while `train.py` trains the placeholder |
| `seed` | random seed (default 20261017) |
| `config` | features, model settings, evaluation years |
| `data` | label store path and sha256, `label_run_id`, `processed_run`, `rule_version`, `schema_version`, label-store code commit, split (`development (read_split)`), exclusion counts (`purged_rows`: purged scored rows, from `read_split(..., "purged")`) |
| `code` | `code_commit` of the training code (from git, or the image's `GIT_COMMIT` build argument) |
| `metrics` | model and baselines B1/B2 on the same claims: n, Brier, AUC, accuracy, recall and precision on misses |
| `artifact_uri` | where the run's files live, e.g. `gs://claimledger/models/<run_id>` |
| `runtime` | seconds, Python, machine, `local` or `vertex`, Vertex job id |
| `wandb_url` | the W&B run page (empty for offline runs until `deploy/vertex/train.sh sync`) |

Not logged: filing text, held-out rows or their verdicts, credentials. W&B keys stay on each operator's machine (`wandb login`); Vertex
jobs log W&B offline and are synced from the operator's machine. Tests use W&B offline or disabled mode. Fields for extraction runs
(model, prompt, example and schema hashes) and LLM inference runs (provider settings, tokens, cost) are added when those runs use this
contract (M3-03.6, M4-02); they are not logged by the outcome predictor today.
