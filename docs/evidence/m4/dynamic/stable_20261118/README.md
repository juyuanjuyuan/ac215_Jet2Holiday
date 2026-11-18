# B2 and B2p with `TabPFNKind(stable=True)`: reruns on a GCP VM (2026-11-18)

Development only. Code `eadb3ff` (git archive on VM `claimledger-m411-freeze`, n2-standard-32; `GIT_COMMIT` set, so
`uncommitted_changes_in_src` is null), labels `labels_20261106_r1`, processed `proc_20261104_r1`, CRSP and I/B/E/S as in M4-11.4
(CRSP to 2026-06-30). Held-out access log 0 before and after in every run. Results and reading:
`docs/experiments/m4-11-dynamic-probability.md`, section "Before the freeze".

- `batch_check.txt`: fold 2024, B2 and B2p at t0 and 30 days, both kinds; test rows predicted alone vs with the calibration rows:
  largest difference 6e-8 (float noise) in all eight.
- `points_s0/`: `python -m src.predict.points --models tpfnt_dyn_xg_px_cons tpfnt_dyn_xg --seed 0`, one run per fold year
  (`run_<year>.json`, `metrics_<year>.json`; prediction tables stay on the member's machine: built from licensed data).
- `b2select_s0_*.json`: `python -m src.predict.b2select` over the six runs and the M4-11 run `m411_dyn_base_20261117_r3` (B0).
- `between/`: checks A and B again (`between run` on three fold groups, `between report`).
- `freeze_check/`: `python -m src.predict.freeze check --years 2024 --runs <points_s0 2024 run>`: B2 largest difference 6e-8, B2p 1e-6.
