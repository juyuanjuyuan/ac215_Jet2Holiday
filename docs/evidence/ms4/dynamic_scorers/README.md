# M4-02 held-out scorers for B2/B2p and the analyst benchmark: rehearsal on development rows (2026-11-24)

`src/eval/dynamic_scorers.py` (kinds `dynamic_model` and `analyst_benchmark`). Work log: `docs/worklog/longtimenos/1124.md`, entry
"M4-02: held-out scorers". No held-out row and no row of the I/B/E/S held-out pull was read; the held-out access log has 0 lines before
and after.

| Path | What |
|---|---|
| `rehearse_dev2024.py` | the development claims issued in 2024 go through `dynamic_scorers.snapshot_features` as if they were held-out rows (only the date of the held-out guards is moved, inside this script); their snapshot features are compared column by column with `points.development_tables`' for the same claims and points; then the consensus-only model of fold 2024 is applied through the scorer's child process and compared with the r2 split run's `p_consensus` |
| `rehearsal_dev2024.json` | the result at `4657088` |
| `preflight_dynamic_model.json`, `preflight_analyst_benchmark.json` | `python -m src.eval.heldout preflight` (under `src/predict`'s environment) for a `dynamic_model` and an `analyst_benchmark` candidate built from the frozen bundles, with a protocol copy that lists them (local, not committed): both pass; the held-out access log stays at 0 lines. They hold the `artifacts` hashes (`candidate_dir_sha256`) and `inputs_to_pin`, the values to copy into `src/eval/config/ms4_heldout.yaml` at the freeze |

Result:
- All 642 development snapshots of 2024 (four points) are matched; the held-out path builds 36 more, from later mentions that are a
  claim's first issue within 2024's rows only.
- 84 columns compared (the dynamic, guidance, price and consensus features, the outcome and the claim kind): all equal on every
  matched snapshot.
- The consensus-only model through the child process: 642 rows, largest difference 9.3e-7 to the split run (LightGBM on this Mac
  against the run on the Linux VM).
- A first rehearsal found the guidance block different in 15 columns, because it was given only the scored rows: the company's
  180-day look-back needs earlier mentions. The scorer now passes the development and live rows as mentions too (`4657088`).
