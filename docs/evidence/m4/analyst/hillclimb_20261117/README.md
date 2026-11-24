# Analyst-benchmark hill-climb, 2026-11-17 (research, development only)

Results and reading: `docs/experiments/analyst-benchmark.md`, section "Hill-climb on development". No licensed value is in this
folder: every file holds aggregates (Brier scores, differences, intervals, counts).

| File | What it holds |
|---|---|
| `metrics_selection.json`, `metrics_confirmation.json` | Per-point table (TabPFN and LightGBM models, stacks): every group and point (t0, 90, 30, 7 days), Brier, differences against B0 (`consensus`) and B1 (`tpf_cons`) with company-clustered 95% intervals, the 30-day decomposition and the 30-day Brier by year |
| `lgbm_metrics_selection.json`, `lgbm_metrics_confirmation.json` | LightGBM snapshot models and stacks (`run_stack2.py`), including 180 days and AUCs |
| `tabpfn_t15_metrics_selection.json` | The fixed-horizon TabPFN and LightGBM variants of experiment T1-5 (28, plus 6 seed checks) |
| `variants_selection.csv` | Every variant scored by the shared harness on the selection folds (187 rows from 35 runs) |
| `scenarios/` | Scenario grids on the selection folds (claim kind x dispersion, analysts, size, revised, consensus age), with Benjamini-Hochberg q |
| `lab_notebook.md` | Every result with its time, and both declarations (17:20 and 19:11) before the confirmation read (19:29) |
| `task.md`, `literature/` | The hill-climb task and the four literature reviews it drew on |
| `code/` | The scripts as run. Only absolute paths were replaced: `<RUNS>` is the scratch root, `<REPO>` the repository. `code/experiments/*/CHANGES.md` describe each Tier 1 experiment and every variant it tried |
| `run.json` | Commit, data, protocol, seeds, environments and the sha256 of every file here |

To rerun: build the cache with `code/bench/cache_build.py` (it needs the local I/B/E/S and CRSP pulls, so only members with WRDS
access can rerun it), then the scripts in the order of the notebook; each script's docstring gives its command. TabPFN ran in
its own environment (`code/experiments/tabpfn/env.sh`). The price block and the per-point models are since ported to
`src/predict/` (`price.py`, `points.py`; TabPFN in the dependency group `research`).
