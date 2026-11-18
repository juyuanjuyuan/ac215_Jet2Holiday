# M4-11 checks before the freeze, as run (2026-11-18)

Checks A (which point model serves a snapshot between the evaluation points) and B (calibration at t0) for B2
(`tpfnt_dyn_xg_px_cons`) and B2p (`tpfnt_dyn_xg`), development only, rolling folds 2019-2024. Rules: `docs/worklog/longtimenos/1118.md`
(fixed before any result). Results and reading: `docs/experiments/m4-11-dynamic-probability.md`, section "Before the freeze".

- `run_a.json`, `run_b.json`, `run_c.json`: `python -m src.predict.between run` on folds 2019-2020, 2021-2022 and 2023-2024 (code
  `0d00dfb`, src clean, labels `labels_20261106_r1`, processed `proc_20261104_r1`; held-out access log unchanged). They ran with
  TabPFN's default inference, before `TabPFNKind(stable=True)` existed (`stable` is not recorded in them).
- `report_run.json`, `metrics.json`: `python -m src.predict.between report` over the three runs (aggregates only; the prediction
  tables stay on the member's machine because they are built from I/B/E/S and CRSP).

Choices by the rules: A -> R2 (next point); B -> no calibration, for both models.
