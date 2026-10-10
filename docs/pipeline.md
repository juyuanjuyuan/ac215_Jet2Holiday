# Pipeline

The containers of the Claim Ledger pipeline, how to run them, and the data each one uses. The data-version table is M2-02.6 (course item C2.4);
the inventory, the DAG and the run instructions are M2-01.1/.8 (course items C2.2, C2.3). **Nothing below has been built or run yet** (as of 2026-10-10):
the Dockerfiles, `docker-compose.yml` and `Makefile` are written and statically checked (`docker compose config`), and M2-01.6 builds and runs them on the owner's Mac.

Definitions of every version and how to check it: `docs/data-versioning.md`. The values come from `data_versions.yaml` (as of 2026-10-09).

## Data version each container uses

`layer:id@hash` gives the first 12 hex characters of the layer's sha256. Profiles follow M2-01:
- `sample` is the default and runs without credentials or network;
- `full` needs mounted credentials and the raw cache.

| Container | Image (state on 2026-10-09) | Profile | Reads | Writes |
|---|---|---|---|---|
| `ingest-edgar` | `src/ingest/Dockerfile`, never built | full | `universe:data/universe@1244bee56152` | `raw_edgar:edgar-v0.3@bc87d4c2d6a7` |
| `ingest-market` | `src/ingest/Dockerfile`, never built | full | `universe:data/universe@1244bee56152` | `raw_kenfrench:market-v0.1/2026-10-09@fdad6b1c2758`, `raw_crsp` (not fetched) |
| `process` | `src/process/Dockerfile`, never built | full | `raw_edgar:edgar-v0.3@bc87d4c2d6a7`, `pilot:pilot-2026-09-28@39f64c07e236`, `universe:data/universe@1244bee56152`, `audit_inputs:ingest_outputs/audit@92ffe44eb130` | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` |
| `extract` | planned on main (M2-05); a local image was built on one Mac on 2026-10-09 | full | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` | `extractions:ext_20261009_r2` (local only) |
| `extract` | same | sample | `sample:sample-5co-r2@fa88066a500d` | `extractions` |
| `resolve` | `src/resolve/Dockerfile`, skeleton, never built (resolver: M2-06) | full / sample | `processed:proc_20261002_r2@4e2ba10f6d35` or `sample:sample-5co-r2@fa88066a500d`; `extractions` | `verdicts` (planned) |
| `api` | `src/api/Dockerfile`, skeleton, never built (endpoints: M2-07) | full / sample | `verdicts` | none |
| `frontend` | `src/frontend/Dockerfile`, skeleton, never built (pages: M2-07) | full / sample | none (calls the api) | none |

Regenerate the rows with `uv run --with pyyaml python scripts/data_version_line.py --all --profile full`, and `--profile sample`. The table must agree with that output.
At start-up each container prints the same information as one `DATA_VERSION ...` log line (`docs/data-versioning.md`, section 6). The wiring is written (M2-01.3/.5: `deploy/entrypoint.sh`, the nginx
`05-data-version.sh`, `make versions`) and **not run yet**. Compose passes `DATA_VERSION_VAR` (the name of the variable that holds the container's line) and the lines come from `.data_versions.env`.

## Planned outcome stages

ADR-0005 defines few-shot extraction as preprocessing and outcome prediction as the learned task. M2-01/M2-09 will add the outcome baseline container and cached predictions, then extend the API's reads and the matching `data_versions.yaml` profiles/table in one PR. The existing table records the currently registered containers; it does not claim that baseline inference, resolver execution or an API is already implemented. The baseline and future trained predictor use later first-reported XBRL numerical actuals as labels. Planned version fields are defined in `docs/data-versioning.md`.

## Container inventory (M2-01.1)

Every Python container has its own uv project (`pyproject.toml` + `uv.lock`, `uv sync --frozen`) and is built from the repository root. `frontend` is nginx with static files and has no Python, hence no `pyproject.toml`.
`predict` has a uv project only: its code, Dockerfile and compose service arrive with M2-09. `extract` is owned by `longtimenos` and is not on `main` yet (see the commented block in `docker-compose.yml`).

| Container (compose service) | Profile | Dockerfile / uv project | Entrypoint (after `deploy/entrypoint.sh`) | Reads | Writes | Port | Line variable |
|---|---|---|---|---|---|---|---|
| `ingest-edgar` | full | `src/ingest/Dockerfile`, `src/ingest` | `python src/ingest/ingest_edgar.py ... --dry-run` | SEC EDGAR, `data/universe`, bucket (credentials mounted) | nothing (dry-run) | | `DATA_VERSION_INGEST_EDGAR` |
| `ingest-market` | full | same image | `python src/ingest/ingest_market.py kenfrench --dry-run` | Ken French site, bucket | nothing (dry-run) | | `DATA_VERSION_INGEST_MARKET` |
| `process` | full | `src/process/Dockerfile`, `src/process` | `python -m src.process.run --stage all --run-id $PROCESS_RUN_ID` | local raw cache (`ingest_outputs/raw_cache`), bucket `pilot/` (QC), six audit files | `ingest_outputs/processed_local/<run id>/` (never uploaded) | | `DATA_VERSION_PROCESS` |
| `resolve` | sample | `src/resolve/Dockerfile`, `src/resolve` | `python -m src.resolve.run` (skeleton) | `data/sample/processed` | `out/resolve/stage_status.json` | | `DATA_VERSION_RESOLVE` |
| `api` | sample | `src/api/Dockerfile`, `src/api` | `uvicorn src.api.main:app` (skeleton) | `out/*/stage_status.json` | | 9000 | `DATA_VERSION_API` |
| `frontend` | sample | `src/frontend/Dockerfile` (nginx) | nginx; `/api/` proxied to `api:9000` | | | 3000 | `DATA_VERSION_FRONTEND` |
| `versions` (helper, `make versions`) | tools | `deploy/versions.Dockerfile` | `scripts/data_version_line.py --env` | `data_versions.yaml` | `.data_versions.env` | | |

`ingest-*` and `process` run with `docker compose --profile full run --rm <service>` (`make run-full`). They never write to `gs://claimledger`: ingest is forced to `--dry-run` and `process` does not run its separate `upload` stage.
`process` writes a **new** run id (`proc_compose_dev` unless `PROCESS_RUN_ID` is set), never `proc_20261002_r2`.
`ingest_market.py` is started as a script because it imports its sibling `ingest_edgar` (`python -m src.ingest.ingest_market` fails with `ModuleNotFoundError`).

## DAG (sample profile, `make run`)

```
data/sample/processed/ (committed, scripts/make_sample.py)
        |
        v
  resolve (skeleton) --writes--> out/resolve/stage_status.json
        |  service_completed_successfully
        v
  api (:9000, /health healthy) --healthy--> frontend (:3000)
```

The extract stage is not in the chain yet (`longtimenos`, M2-05), and no stage computes a verdict, a prediction or a label: resolve, api and frontend are **skeletons** (M2-06, M2-07, M2-09 have no owners yet).
The sample trace of M2-01.7 (source sentence -> proposition -> outcome prediction -> XBRL label -> API) therefore cannot be produced from this chain today; `docs/evidence/ms2/sample_trace.md` will say which links exist.

## Run

Needs Docker (Compose v2) and `make` (GNU Make 3.81 is enough). No Python or `uv` on the host for `make run`.

```bash
make run          # builds the images, writes .data_versions.env, starts resolve -> api -> frontend, waits until healthy
curl -s localhost:9000/health      # {"status":"ok","data_version":"DATA_VERSION container=api ..."}
open http://localhost:3000/        # the placeholder page calls /api/health and /api/version
make logs         # first line of every container is its DATA_VERSION line
make down         # stop;   make clean = stop and delete out/ and .data_versions.env
```

`make run` reads the committed `data/sample/processed/` (built 2026-10-10 by `scripts/make_sample.py` from `proc_20261002_r2`: the first five companies by rank, 7.5 MB; `data/sample/SAMPLE.json` has the row counts and hashes). Without it `resolve` exits 2 and the stack stops there.
`make run-full` (owner's Mac only): `export SEC_USER_AGENT="ClaimLedger AC215 <contact>"`, gcloud ADC mounted read-only, the 7.8 GB raw cache present; Docker Desktop's VM has 8 GB by default, the memory use of `process` in a container is not measured.

## Build state

| Image | State |
|---|---|
| `claimledger-resolve:dev`, `claimledger-api:dev`, `claimledger-frontend:dev` | built natively (`linux/arm64`, Docker Desktop on the owner's Mac) by the first `make run` on 2026-10-10 (commit: from `git rev-parse HEAD` on that Mac, to be added with the evidence). `resolve` ran and exited 0; `api` reported **healthy**; `frontend` was reported **unhealthy** and that first `make run` ended with exit 1. After the health check was changed from `localhost` to `127.0.0.1` the second `make run` finished: `resolve` Exited, `api` Healthy, `frontend` Healthy, `docker compose ps` shows both healthy (owner's report, same day; the cause was inferred from the fix, the first frontend log was not captured) |
| `claimledger-versions:dev` | built and run by the same `make run` (`make versions` is its first step and the stack started, so `.data_versions.env` was written); image size and tag output not captured |
| `claimledger-ingest:dev`, `claimledger-process:dev` | **not built, not run** (full profile). Deferred by the owner on 2026-10-10 because the industry and stock data are not all there yet; see "Known gaps" below |

## Known gaps (as of 2026-10-10)

- **`ingest` and `process` images are not built** and `make run-full` has not been run. The owner deferred them on 2026-10-10 (industry and stock data are still missing: `raw/crsp/` does not exist, WRDS account pending, ADR-0003). Consequence: the `src/process/Dockerfile` has still never been executed, and the exit-checklist item "every container has a Dockerfile built" of the milestone 2 index cannot be ticked; it stays a written gap until someone builds them.
- **No `linux/amd64` build** has been made (assumption 4 of plan M2-01), so the claim that the images also work on a future GCE amd64 host is untested.
- **resolve, api and frontend are skeletons**; `extract` is not on `main`; `predict` has no container. The sample trace stops at the later reported figure (`docs/evidence/ms2/sample_trace.md`).
- **The sample does not exercise the t0-override path** and holds rows up to t0 2026-07-31 (use the 2025-01-01 split before scoring or training on it).
- **No clean-clone cold run** yet (M2-08.5); the green `make run` was on the owner's Mac, which has uv and gcloud installed.

