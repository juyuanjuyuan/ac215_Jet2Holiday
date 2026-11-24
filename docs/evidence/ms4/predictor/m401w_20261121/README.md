# M4-01 group B rerun on `labels_20261120_r6`: withdrawn claims as not fulfilled (2026-11-21)

Aggregates only. The prediction tables and the frozen bundles stay in `ingest_outputs/` on the member's machine, because their rows
are built from licensed data (I/B/E/S, CRSP). Write-up: `docs/experiments/m4-11-dynamic-probability.md`, section "M4-01 group B rerun".
Work log: `docs/worklog/longtimenos/1121.md`, entry "M4-01 withdrawn claims" (rules fixed before any result). Protocol:
`docs/experiments/ms4-predictor-protocol.md` (change log, 2026-11-21). The first run, with withdrawn claims left out, is in
`../m401b_20261120/`.

**Inputs:** as the first run (labels `labels_20261120_r6`, sha256 `4637b6971934...`; processed run `proc_20261120_r1`; extraction
runs `ext_doc_v1`, `ext_doc_v1_d25`, `ext_doc_v1_d25b`; I/B/E/S development pull and CRSP daily). Every job ran with
`--withdrawn not_fulfilled`. B1 is group A's A0 from the group A rerun: `ingest_outputs/predict_m401/m401_A0_s20261104_r3/rolling.parquet`
(sha256 `7308794fbe20...`).

**Where it ran:**
- VM jobs: GCP n2-standard-32, code `dc1a538` cloned from a git bundle, so `uncommitted_changes_in_src` is false in every run.json;
- `groupb` and the two scripts here: run locally at `36cf782`.

Every run read development data only; the held-out access log has 0 lines before and after each run.

| Path | What |
|---|---|
| `groupb_metrics.json`, `groupb_run.json` | `python -m src.predict.groupb --withdrawn not_fulfilled`. Per point, B0, B2 and B2p: Brier, Murphy decomposition, ECE, reliability table, difference to B0. Also the breakdowns (quantity, test year, company group, claim kind), the seed check, pooled vs split, B1 at t0 and the counts. |
| `points/m401w_split_s<seed>_y<year>_{run,metrics}.json` | `python -m src.predict.points --models tpfnt_dyn_xg_px_cons tpfnt_dyn_xg --withdrawn not_fulfilled --seed <seed> --years <year>`, seeds 20261104-06. `metrics.json` is the ADR-0041 comparison on claims with a consensus. |
| `points/m401w_pooled_s20261104_y<year>_{run,metrics}.json` | The same with `--context pooled`. |
| `dynamic_run.json`, `dynamic_metrics.json` | `python -m src.predict.dynamic --withdrawn not_fulfilled`. B0, the fold's base rate, is taken from it. |
| `freeze/{B2,B2p}_{bundle,run}.json` | `python -m src.predict.freeze fit --model <B2/B2p> --withdrawn not_fulfilled`. `context.parquet` stays local. |
| `freeze_check/{B2,B2p}_{check,run}.json` | `python -m src.predict.freeze check --model <B2/B2p> --years 2024 --runs m401w_split_s20261104_y2024 --withdrawn not_fulfilled`. |
| `b0_sensitivity.py`, `b0_sensitivity.json` | B0 at 90, 30 and 7 days without the withdrawn claims no longer open at that point. Declared before the results; not deciding. |
| `withdrawn_t0.py`, `withdrawn_t0.json` | Where B2's t0 change comes from: B2 - B0 on withdrawn claims and on the others; test year 2020 by claim kind. Post hoc and descriptive. |
| `vm_status.txt` | Each VM job with its start and end time (UTC). All 29 jobs ok on the first attempt. |
