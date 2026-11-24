# M4-01 re-freeze: the frozen M4-01 candidates on `labels_20261123_r2` (2026-11-23)

Aggregates and hashes only. They replace the 2026-11-21 freeze on `labels_20261120_r6` (`../freeze/`), because D-1 of the protocol
became `labels_20261123_r2` on 2026-11-23 (all 350 companies). Work log: `docs/worklog/longtimenos/1123.md`, entry "M4-01 re-freeze on
`labels_20261123_r2`". Registered in `data_versions.yaml` (layers `model`, `model_b2p`, `model_b2`). Development data only: the
held-out access log has 0 lines before and after every run.

| Candidate | Where | Built by |
|---|---|---|
| A0, group A (t0 value model) | `gs://claimledger/models/m401_A0_frozen_20261123_r1/` | `python -m src.predict.predictor --candidate A0 --withdrawn reported_value --seed 20261104` at `6bf10db` |
| B2p, group B without licensed data | `gs://claimledger/models/m401_B2p_frozen_20261123_r1/` | `python -m src.predict.freeze fit --model B2p --withdrawn not_fulfilled` at `6bf10db` (copy of `m401r2_freeze_B2p`) |
| B2, group B with price and consensus features | local only: `ingest_outputs/predict_local/m401r2_freeze_B2/` | `python -m src.predict.freeze fit --model B2 --withdrawn not_fulfilled` at `6bf10db`; built from I/B/E/S and CRSP, never uploaded |
| ADR-0041's consensus-only model (B0 of `points.run`), for M4-02's analyst benchmark | local only: `ingest_outputs/predict_local/m401r2_freeze_cons/` | `python -m src.predict.freeze fit --model consensus --withdrawn not_fulfilled` at `66882a4` (2026-11-24); fold 2025; LightGBM on I/B/E/S features, never uploaded |

Selection (protocol section 6 and the group B rule of `docs/worklog/longtimenos/1120.md`): A0 stays in group A (run r4); in group B,
B2 and B2p beat B0 at all four points and the split models stay (pooled is not better). Numbers: `../predictor/m401r2_20261123/` and
`docs/experiments/m4-11-dynamic-probability.md`.

Uploads: `python -m src.predict.publish --run-dir <dir> --execute`, create-only into empty prefixes. Each object was read back and its
sha256 checked. `publish.py` refuses B2's bundle (licensed data).

| Path | What |
|---|---|
| `freeze_manifest.json` | every candidate's files and sha256; the label run, processed run and the 13 extraction record files with their sha256; the extractor configurations; code commits, TabPFN version; the LLM outcome baseline's configuration hashes. Built by `../freeze/build_manifest.py` with `--protocol` (reads no label row) |
| `A0/` | A0's `run.json`, `metrics.json`, `model_card.md` and the published `manifest.json` |
| `B2p/manifest.json` | the published manifest of B2p |
| `consensus_only.json` | the consensus-only bundle: its files' sha256, fold, fitted claims, inputs, and the fold-2024 check against the r2 split run's `p_consensus` (642 rows, largest difference 9.3e-7) |

The bundles' `bundle.json` and `run.json` are in `../predictor/m401r2_20261123/freeze/`. Freeze check (fold 2024): B2p reproduces
the evaluation run within 6.0e-8; B2 differs by up to 1.9e-4 on 6 of 642 rows (cause not investigated; B2 is not served).
