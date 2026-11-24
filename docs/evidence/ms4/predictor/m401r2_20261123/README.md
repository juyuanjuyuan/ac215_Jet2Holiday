# M4-01 group B re-freeze on `labels_20261123_r2` (2026-11-23)

Aggregates only. The prediction tables and the frozen bundles stay in `ingest_outputs/` on the member's machine, because their rows
are built from licensed data (I/B/E/S, CRSP). Write-up: `docs/experiments/m4-11-dynamic-probability.md`, section "M4-01 group B
re-freeze on `labels_20261123_r2`". Work log: `docs/worklog/longtimenos/1123.md`, entry "M4-01 re-freeze on `labels_20261123_r2`".
Protocol: `docs/experiments/ms4-predictor-protocol.md` (D-1 is `labels_20261123_r2` since 2026-11-23). The 2026-11-21 run on
`labels_20261120_r6` is in `../m401w_20261121/`.

**Inputs:** labels `labels_20261123_r2` (sha256 `13661d96de17...`); processed run `proc_20261122_r1`; extraction runs `ext_doc_v1`,
`ext_doc_v1_d25`, `ext_doc_v1_d25b`, `ext_doc_v1_d25c`, `ext_doc_v1_d25d`; I/B/E/S development pull and CRSP daily. Every job ran with
`--withdrawn not_fulfilled`. B1 is group A's A0 at seed 20261104 on the same labels:
`ingest_outputs/predict_m401/m401_A0_s20261104_r4/rolling.parquet`.

**Where it ran:**
- VM jobs: GCP n2-standard-32, code `6bf10db` cloned from a git bundle, so `uncommitted_changes_in_src` is false in every run.json;
- `groupb` and the two scripts of `../m401w_20261121/`: run locally at `a27cdb0b`, unchanged.

Every run read development data only; the held-out access log has 0 lines before and after each run.

| Path | What |
|---|---|
| `groupb_metrics.json`, `groupb_run.json` | `python -m src.predict.groupb --withdrawn not_fulfilled`. Per point, B0, B2 and B2p: Brier, Murphy decomposition, ECE, reliability table, difference to B0. Also the breakdowns (quantity, test year, company group, claim kind), the seed check, pooled vs split, B1 at t0 and the counts. |
| `points/m401r2_split_s<seed>_y<year>_{run,metrics}.json` | `python -m src.predict.points --models tpfnt_dyn_xg_px_cons tpfnt_dyn_xg --withdrawn not_fulfilled --seed <seed> --years <year>`, seeds 20261104-06. `metrics.json` is the ADR-0041 comparison on claims with a consensus. |
| `points/m401r2_pooled_s20261104_y<year>_{run,metrics}.json` | The same with `--context pooled`. |
| `dynamic_run.json`, `dynamic_metrics.json` | `python -m src.predict.dynamic --withdrawn not_fulfilled`. B0, the fold's base rate, is taken from it. |
| `freeze/{B2,B2p}_{bundle,run}.json` | `python -m src.predict.freeze fit --model <B2/B2p> --withdrawn not_fulfilled`. `context.parquet` stays local. |
| `freeze_check/{B2,B2p}_{check,run}.json` | `python -m src.predict.freeze check --model <B2/B2p> --years 2024 --runs m401r2_split_s20261104_y2024 --withdrawn not_fulfilled`. B2p: largest difference 6.0e-8. B2: 1.9e-4 on 6 of 642 rows, above the 1e-5 the work log entry set; cause not investigated. |
| `freeze/consensus_{bundle,run}.json`, `freeze_check/consensus_{check,run}.json` | `python -m src.predict.freeze fit --model consensus --withdrawn not_fulfilled` and `check --model consensus --years 2024 --runs m401r2_split_s20261104_y2024`, locally at `66882a4` (2026-11-24): ADR-0041's consensus-only model for M4-02; fold 2024 reproduced within 9.3e-7 (642 rows). |
| `b0_sensitivity.json` | `../m401w_20261121/b0_sensitivity.py`, unchanged: B0 at 90, 30 and 7 days without the withdrawn claims no longer open at that point. Not deciding. |
| `withdrawn_t0.json` | `../m401w_20261121/withdrawn_t0.py`, unchanged: B2 - B0 at t0 on withdrawn claims and on the others. Descriptive. |
| `vm_status.txt` | Each VM job with its start and end time (UTC). All 29 jobs ok on the first attempt. |
