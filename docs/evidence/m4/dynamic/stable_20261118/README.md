# B2 and B2p with `TabPFNKind(stable=True)`: reruns on a GCP VM (2026-11-18)

Development only. VM `claimledger-m411-freeze` (n2-standard-32), code by git archive with `GIT_COMMIT` set, so
`uncommitted_changes_in_src` is null: `eadb3ff` for the seed-0 runs and the checks, `c4289c0` for the seed-20261104 runs. Inputs as
in M4-11.4: labels `labels_20261106_r1`, processed `proc_20261104_r1`, CRSP to 2026-06-30, I/B/E/S development pull. These are
checks of the code, not the M4-01 run (that waits for the protocol's decision D-1). Held-out access log 0 before and after in every
run. Results and reading: `docs/experiments/m4-11-dynamic-probability.md`, section "Before the freeze".

- `batch_check.txt`: fold 2024, B2 and B2p at t0 and 30 days, both kinds; test rows predicted alone vs with the calibration rows:
  largest difference 6e-8 (float noise) in all eight.
- `points_s0/`: `python -m src.predict.points --models tpfnt_dyn_xg_px_cons tpfnt_dyn_xg --seed 0`, one run per fold year
  (`run_<year>.json`, `metrics_<year>.json`; prediction tables stay on the member's machine: built from licensed data).
- `points_s20261104/`: the same with `--seed 20261104`, the protocol's seed.
- `b2select_s0_*.json`: `python -m src.predict.b2select` over the six seed-0 runs and the M4-11 run `m411_dyn_base_20261117_r3` (B0).
- `b2select_s20261104_*.json`: the same over the six seed-20261104 runs, with `--seed-runs` for both models at seeds 0 and 20261104.
- `between/`: checks A and B again (`between run` on three fold groups, `between report`).
- `freeze_check/`: `python -m src.predict.freeze check --years 2024 --runs <the 2024 run>`, all 654 rows. Against `points_s0`
  (`B2_*`, `B2p_*`): largest difference 6e-8 (B2) and 1e-6 (B2p). Against `points_s20261104` (`*_s20261104_*`): 5e-7 and 7e-7.
