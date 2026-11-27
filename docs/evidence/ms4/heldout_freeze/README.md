# M4-02.1 freeze of `ms4_heldout_v1` (2026-11-24)

The frozen protocol is `src/eval/config/ms4_heldout.yaml` with `docs/experiments/ms4-heldout-protocol.md` (section 12 lists every
value). Work log: `docs/worklog/juyuanjuyuan/1124.md`, entry "M4-02.8 LLM rerun ..., then the M4-02.1 freeze".

| Path | What |
|---|---|
| `preflight_a0.json` | `python -m src.eval.heldout preflight --protocol src/eval/config/ms4_heldout.yaml --candidate a0 --candidate-dir <a0> --labels <labels_20261123_r2>` on the frozen file: exit 0, 580 artifacts (`run.json`, 22 model files, 557 LLM responses), development history with `reported_value` (4,064 claims, B2 0.796998). Repository paths made relative; no held-out row read |

A0's candidate directory is rebuilt from git and the bucket: `run.json` and `model/` from
`gs://claimledger/models/m401_A0_frozen_20261123_r1/`, and `llm/` = `docs/evidence/ms4/llm_rerun/responses/gpt-oss-120b/*.json`.
`b2` and `analyst` are pinned from their preflight records in `../dynamic_scorers/` (longtimenos' machine, licensed data).

Run each candidate once (attempt records go create-only to `gs://claimledger/runs/heldout/ms4_heldout_v1/<candidate>/`):

    uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate a0 \
        --candidate-dir <a0> --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet --out docs/evidence/ms4/heldout/a0/
    uv run --project src/predict --group research --frozen python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml \
        --candidate b2 --candidate-dir <b2 dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout/b2/      # longtimenos
    (same for --candidate analyst)
