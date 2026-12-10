# Repository structure pass, 2026-12-10 (M5-08.2)

The structure check of plan M5-08.2, made on the code-freeze day at `main` `8ad6647d` plus PR #293. Work log:
`docs/worklog/longtimenos/1210.md`, entry "M5-08.2".

## 1. Stage shape

The stage shape (AGENTS.md section 4) is `README.md`, `pyproject.toml`, `uv.lock`, `Dockerfile`, `config/` and tests in `tests/<stage>/`.

| Stage | README | pyproject + uv.lock | Dockerfile | config/ | tests | Reason for a gap |
|---|---|---|---|---|---|---|
| `src/ingest` | yes | yes | yes | yes | `tests/ingest` | |
| `src/audit` | yes | yes | yes | yes | `tests/audit` | |
| `src/process` | yes | yes | yes | yes | `tests/process` | |
| `src/extract` | yes | yes | yes | yes | `tests/extract` | |
| `src/resolve` | yes | yes | yes | yes | `tests/resolve` | |
| `src/predict` | yes | yes | yes | yes | `tests/predict` | |
| `src/api` | yes | yes | yes | no | `tests/api` | Configured by environment variables only (`src/api/README.md`, "Configuration") |
| `src/eval` | yes | yes | no | yes | `tests/eval` | Offline evaluation, run with `uv run --project src/eval` on a host; nothing is served from it |
| `src/selection` | yes | yes | no | no | `tests/selection` | Offline estimates; the API bundle reads the committed results (`docs/evidence/ms4/m4-03_selection/`). Settings are command arguments |
| `src/explain` | yes | yes | no | yes | `tests/explain` | Offline generation; the API bundle reads its published run (`explain_20261130_r1_p2`) |
| `src/frontend` | yes | npm: `package.json` + `package-lock.json` | yes | no | Vitest beside the code (`src/frontend/src/**/*.test.*`); browser tests in `tests/system` | A React app: Vite settings in `vite.config.ts`, nginx in `nginx.conf.template` |

Other test directories: `tests/scripts` (repo tooling in `scripts/`), `tests/system` (the stack over HTTP and in a browser), `tests/vertex`
(`deploy/vertex`). Which CI job tests each image: `docs/testing.md` section 1 (`scripts/check_containers_tested.py`).

## 2. Dead code and scratch

- Every Python file in `scripts/` and `src/` is named in at least one other tracked file (a `git grep` of its module name, work logs
  excluded). So nothing is deleted as unreferenced.
- No tracked editor or backup files (`*.bak`, `*.orig`, `*~`, `.DS_Store`, `__pycache__`, notebooks).
- Names that look like scratch but are in use: `deploy/k8s/overlays/scratch/` (the scratch namespace for the second-person redeploy,
  M5-01.6), `data/annotation/examples_v1_drafts.jsonl` (the extraction examples' drafts), and `rows_only_in_old.csv` (evidence of a
  processed-run diff).

## 3. Stale text fixed

| File | Was | Now |
|---|---|---|
| `AGENTS.md` section 4 | only ingest and process exist; extract, resolve, predict, api and a frontend are "planned and not yet created" | the eleven stages that exist |
| `src/ingest/README.md` "Status" | "Next: run the full ingest ..." | the full ingest finished on 2026-09-29 |
| `src/predict/README.md` | title "M2-09 baselines now; trained predictor in MS3"; "Not yet: the M4-02 comparison with gpt-oss-120b" | title lists what the stage holds; the M4-02 comparison is done (`docs/experiments/ms4-heldout.md` section 6) |
| `docs/plans/README.md` | the course template link is "[ADD LINK]" | the MS5 page of 2026-12-10 names no template repository |

The root `README.md` is rewritten under M5-08.1 (due 2026-12-12). One sentence there is stale: "loading from GCS is planned for MS5".

## 4. Course template

The MS5 course page (fetched 2026-12-10) links no template repository and names no folder layout. Its repository requirements are a
"well-structured and modular codebase" on `main` and a README with prerequisites and setup, deployment, usage with examples, and
known issues and limitations (M5-08.1). There is nothing to map.

## 5. Coding style

- Python: `uvx ruff@0.17.5 check .` from the root: all checks passed. It covers `src/`, `tests/`, `scripts/` and `deploy/` (325 Python files in
  this run). It excludes `ingest_outputs`, `docs`, `out` and `data` (`ruff.toml`). CI runs the same check (`lint (ruff)` in `ci.yml`).
- Frontend: ESLint and Vitest in the CI job `frontend (eslint, vitest)`.
