# B2p held-out scorer rehearsal (M4-02.6, no held-out read)

Evidence for `src/eval/dynamic_candidate.py` (`dynamic_model`) before the protocol freeze. Nothing here read a held-out row: the
held-out access log (`ingest_outputs/heldout_access.jsonl`) had 2 lines before and after every command (both from the M3-05 API bundle
reads of 2026-11-08 and 2026-11-09). Work log: `docs/worklog/juyuanjuyuan/1123.md`, `docs/worklog/juyuanjuyuan/1124.md`.

| File | What | Command |
|---|---|---|
| `rehearsal.json` | development claims issued in 2024 (177 revenue claims, 3,200 snapshots) through the held-out builder (`snapshot_table`), compared with `points.development_tables` on the same claims: same snapshot rows, 0 of 73 columns differ; then predicted by the r2 B2p bundle's 2025 context (claims resolved before 2024-01-01, so leak free for 2024) against B0 of the 2024 fold. Code 48deaf3, clean | `uv run --project src/eval --group research python -m src.eval.dynamic_candidate rehearse --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet --bundle ingest_outputs/predict_m401/m401_B2p_frozen_20261123_r1 --processed-dir ingest_outputs/processed_local/proc_20261122_r1 --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl' --year 2024 --threads 8 --out docs/evidence/ms4/heldout_rehearsal/b2p` |
| `preflight.json` | `heldout preflight` of a candidate directory holding the r2 B2p bundle (`bundle/`) and the r2 A0 (`reference/`), with a copy of the draft protocol that lists only this candidate (`ingest_outputs/scratch/heldout_preflight/p.yaml`, not committed): every artifact's sha256, the bundle and reference records, B0, the context sizes, `OMP_NUM_THREADS=1` | `uv run --project src/eval --group research python -m src.eval.heldout preflight --protocol ingest_outputs/scratch/heldout_preflight/p.yaml --candidate b2p --candidate-dir ingest_outputs/scratch/heldout_preflight/b2p --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet` |

The 2024 numbers are a check that the pipeline runs end to end on real data, not a result: development claims, a context that is not
the one their fold used, B0 of their own fold. The held-out result comes only from the frozen protocol's one attempt.
