# M4-01 group B on `labels_20261120_r6` (runs of 2026-11-20 and 11-21)

Aggregates only. The prediction tables and the frozen bundles stay in `ingest_outputs/` on the member's machine, because their rows
are built from licensed data (I/B/E/S, CRSP). Write-up: `docs/experiments/m4-11-dynamic-probability.md`, section "M4-01 group B".
Work log: `docs/worklog/longtimenos/1120.md` (rules fixed before any result) and `1121.md`. Protocol:
`docs/experiments/ms4-predictor-protocol.md`.

**Inputs:**
- labels `labels_20261120_r6` (sha256 `4637b6971934...`; PR #193);
- processed run `proc_20261120_r1`;
- extraction runs `ext_doc_v1`, `ext_doc_v1_d25` and `ext_doc_v1_d25b`;
- I/B/E/S development pull (statistics to 2024-12-19) and CRSP daily (to 2026-09-30);
- B1: group A's A1 rolling-fold t0 predictions, `ingest_outputs/predict_m401/m401_A1_s20261104_r2/rolling.parquet` (sha256
  `0c4ac40d48bd...`; branch `longtimenos/predict-m4-01-group-a-runs`, commit `3cb92b9`).

**Where it ran:**
- VM jobs: GCP n2-standard-32, code `0483301` cloned from a git bundle, so `uncommitted_changes_in_src` is false in every run.json;
- `groupb`: run locally at `811727a`.

Every run read development data only; the held-out access log has 0 lines before and after each run.

| Path | What |
|---|---|
| `groupb_metrics.json`, `groupb_run.json` | `python -m src.predict.groupb`. Per point, B0, B2 and B2p: Brier, Murphy decomposition, ECE, reliability table, difference to B0. Also the breakdowns (quantity, test year, company group, claim kind), the seed check, pooled vs split, and B1 at t0. |
| `points/m401b_split_s<seed>_y<year>_{run,metrics}.json` | `python -m src.predict.points --models tpfnt_dyn_xg_px_cons tpfnt_dyn_xg --seed <seed> --years <year>`, seeds 20261104-06. `metrics.json` is the ADR-0041 comparison on claims with a consensus. |
| `points/m401b_pooled_s20261104_y<year>_{run,metrics}.json` | The same with `--context pooled`: one context for both kinds, the kind indicator `target_is_fy`. |
| `dynamic_run.json`, `dynamic_metrics.json` | `python -m src.predict.dynamic`, the M4-11 LightGBM run. B0, the fold's base rate, is taken from it. |
| `freeze/{B2,B2p}_{bundle,run}.json` | `python -m src.predict.freeze fit --model <B2/B2p>`. Holds the feature lists, context rows per issue year, point and kind, and the context sha256. `context.parquet` stays local. |
| `freeze_check/{B2,B2p}_{check,run}.json` | `python -m src.predict.freeze check --years 2024 --runs m401b_split_s20261104_y2024`. |
| `vm_status.txt` | Each VM job with its start and end time (UTC), attempt 2. Attempt 1 stopped on a missing system library before any fit (work log). |
