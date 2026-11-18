# src/eval/: the held-out evaluation (M4-02)

The only code that reads held-out rows for an evaluation (AGENTS.md section 5). It evaluates frozen candidates once on claims issued
from 2025-01-01, under the protocol `docs/experiments/ms4-heldout-protocol.md`, whose machine-readable part is
`config/ms4_heldout.yaml`. Owner: juyuanjuyuan (M4-02; the trading test of M4-04 builds on its outputs).

```
uv run --project src/eval python -m src.eval.heldout check --protocol src/eval/config/ms4_heldout.yaml
uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate <id> \
    --candidate-dir <dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout/<id>/
```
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
| writes | `--out` (an empty directory; the protocol puts it in `docs/evidence/ms4/heldout/<candidate>/`) | `run.json`, `<table>.parquet` |
| writes | the ledger: `gs://claimledger/runs/heldout/<protocol_id>/<candidate>/` (YAML `ledger`) | **[SIDE EFFECT]** create-only (`gcloud storage cp --if-generation-match=0`); approval: the team's confirmation of the frozen protocol |
| writes | `ingest_outputs/heldout_access.jsonl` (local, gitignored) | through `read_split`; the run record copies the line |

## Scorers

`SCORERS` maps a candidate's `kind` to the label columns it needs and its scoring function.

| Kind | Task | Reads | Writes |
|---|---|---|---|
| `manifest` | M4-02.2: the held-out manifest | identity, dates, group, reason; **no verdict, no realized value** | `manifest.parquet` |
| frozen predictor, baselines B1-B4, LLM | M4-02.6, M4-02.8 | added after the M4-01 freeze (2026-11-23), for the frozen artifacts' format | |

## Not here

- No Dockerfile: the held-out run is a one-off local run, not a service.
- The library versions in `pyproject.toml` are those of `src/predict/uv.lock`, so a frozen predictor loads with the library it was built
  with. Change them only together with `src/predict`, before the freeze.
- `src/eval/heldout.py` is in the held-out reader allow-list of `tests/resolve/test_split.py` (decision `M4-02`).
