# M4-01.6: the frozen M4-01 candidates (2026-11-21)

Aggregates and hashes only. Work log: `docs/worklog/longtimenos/1121.md`, entry "M4-01.6 freeze". Registered in `data_versions.yaml`
(layers `model`, `model_b2p`, `model_b2`). Development data only: the held-out access log has 0 lines before and after every run.

| Candidate | Where | Built by |
|---|---|---|
| A0, group A (t0 value model) | `gs://claimledger/models/m401_A0_frozen_20261121_r1/` | `python -m src.predict.predictor --candidate A0 --withdrawn reported_value --seed 20261104` at `9a81ca6` |
| B2p, group B without licensed data | `gs://claimledger/models/m401_B2p_frozen_20261121_r1/` | `python -m src.predict.freeze fit --model B2p --withdrawn not_fulfilled` at `dc1a538` (copy of `m401w_freeze_B2p`) |
| B2, group B with price and consensus features | local only: `ingest_outputs/predict_local/m401w_freeze_B2/` | `python -m src.predict.freeze fit --model B2 --withdrawn not_fulfilled` at `dc1a538`; built from I/B/E/S and CRSP, never uploaded |

Uploads: `python -m src.predict.publish --run-dir <dir> --execute`, create-only. Each object was read back and its sha256 checked.
`publish.py` refuses B2's bundle (licensed data).

| Path | What |
|---|---|
| `freeze_manifest.json` | every candidate's files and sha256; the label run, processed run and extraction record files with their sha256; the extractor configurations (model, prompt, examples, schema hashes); code commits, TabPFN version; the LLM outcome baseline's configuration hashes |
| `build_manifest.py` | builds `freeze_manifest.json` from the run directories (reads no label row) |
| `A0/` | A0's `run.json`, `metrics.json`, `model_card.md` and the published `manifest.json` |
| `B2p/manifest.json` | the published manifest of B2p |

The bundles' `bundle.json` and `run.json` are in `../predictor/m401w_20261121/freeze/`.
