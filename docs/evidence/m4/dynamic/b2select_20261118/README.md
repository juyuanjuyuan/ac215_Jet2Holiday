# M4-11.4: choice of B2 (2026-11-18)

Aggregates only. The prediction tables stay in `ingest_outputs/predict_local/` on the member's machine, because rows are built from
licensed data. Write-up: `docs/experiments/m4-11-dynamic-probability.md`, section "M4-11.4". Work log:
`docs/worklog/longtimenos/1118.md`.

| Path | What |
|---|---|
| `metrics.json`, `run.json` | `python -m src.predict.b2select`, run `b2select_20261118_r3`: every candidate per point, B2, B2p, the by-group breakdown and the seed check. `<RUNS>` stands for the hill-climb's scratch folder, which holds the stack predictions `stack_x` (reproduced exactly by `stacks.py`, see `port_check_stack.json`). |
| `candidates/<run>/` | `metrics.json` and `run.json` of the TabPFN candidate runs of 2026-11-18 (`python -m src.predict.points`, seed 0). `tpfnt_dyn_px` and `tpfnt_both` come from the runs of 2026-11-17 (`docs/evidence/m4/analyst/points_20261117_r1/`). |
| `seed_check/<run>/` | B2 and B2p rerun with seeds 20261104, 20261105 and 20261106; each seed's fold years are split over two runs. |
| `vs_consensus.json` | Descriptive, after the rule: B2 and B2p against ADR-0041's consensus-only models on claims with a consensus. |
| `port_check_xguide.json`, `port_check_stack.json` | The ported `xguide.py` and `stacks.py` against the hill-climb's outputs: largest difference 0. |

Every run read development data only; the held-out access log has 0 lines before and after each run.
