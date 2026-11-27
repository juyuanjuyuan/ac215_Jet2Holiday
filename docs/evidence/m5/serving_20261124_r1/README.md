# Serving tables `serving_20261124_r1` (M4-11.5, M4-15.8, M5-04.6)

The open claims of `labels_20261124_r1` scored with the frozen models, published create-only on 2026-11-24. Work log:
`docs/worklog/longtimenos/1124.md`, entry "Serving predictions for live claims (continued)". Commands: `docs/runbooks/serving-predictions.md`.

| Object | sha256 of `manifest.json` |
|---|---|
| `gs://claimledger/models/serving_20261124_r1/` (7 objects) | `8b9a403da6cd4d7e59e329ce756eeafb681af581a91fffdcde9c158c68b5901b` |
| `gs://claimledger/models/m415_bundle_20261123_r1/` (9 objects, M4-15's family bundle) | `ce84f48dd910abed389db5aed577c1b13ca3907af918cb98db83171e7ad001bf` |

Every object was downloaded again after the upload and equals the local file by sha256 (`publish_dir.py`, the steps of
`src/predict/publish.py`).

| Table | Model | Run on | Rows | sha256 |
|---|---|---|---|---|
| `predictions.parquet` (`run.json`) | A0 `m401_A0_frozen_20261123_r1`, `serve.py t0` | longtimenos' Mac | 4,391 development, 603 live | `c1dd47fb9b33...` |
| `predictions_dynamic.parquet` (`run_dynamic.json`) | B2p `m401_B2p_frozen_20261123_r1`, `serve.py dynamic`, as of 2026-11-20 | GCP VM, Linux | 603 | `a7e187376e68...` |
| `predictions_families.parquet` (`run_families.json`) | `m415_bundle_20261123_r1`, `families.py predict` | GCP VM, Linux | 1,250 | `a50db708e351...` |

## Checks

- **A0:** the development rows equal the frozen run's row by row (4,391).
- **B2p:** 328 live revenue claims, 7,346 weekly snapshots, all scored; 603 rows (one per mention), all `available`.
- **Families on Linux:** on the inputs of the 2026-11-23 table, the serving VM reproduces that table (made on the M4-15 VM) exactly:
  1,138 rows, largest difference 0. The same code on this Mac gives probabilities up to 0.021 apart (median 0.0015), so the Mac table
  is not used. On the Mac, neither the thread count nor the code changes since the bundle changed any probability.
- **Promoted model:** the current pointer `m503_ci_20261124_45340906930` is A0's configuration refitted by CI on the same label run.
  Its probabilities equal the frozen A0's on every row; its value quantiles differ by at most 4e-13 (relative). So the A0 table is
  also the promoted model's rescoring.
- **Held-out access log:** 0 -> 0 in every run.
- **API bundle** (local, not deployed; `ingest_outputs/api_bundle_20261124_r1/`, `bundle.json` sha256 `626c2b6f0ae6...`): 187,318 rows;
  the three tables load with the published sha256; 65 directional family rows whose claim is not live are skipped and counted.
  `api_check.txt`: `GET /v1/claims/{id}` for a live revenue claim returns A0's value under `prediction.model` (the `prediction`
  block itself holds the M2-09 baselines, none for this label store), B2p's `dynamic` (p 0.922, 7 days) and the revenue base rate;
  for a live capex claim, `family_probability` p 0.166 next to the base rate 0.274 (n 1,841).

- **Deployed** on 2026-11-24 with `deploy.sh` (`SERVING_RUN`, PR #224): revision `claimledger-api-00009-84g`, smoke test 11 of 11
  (`deploy_20261124.txt`).

Files: `serving_manifest.json`, `m415_bundle_manifest.json`, `publish_dir.py`, `api_check.txt`, `deploy_20261124.txt`.
