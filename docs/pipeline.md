# Pipeline

The containers of the Claim Ledger pipeline, how to run them, and the data each one uses. The data-version table is M2-02.6 (course item C2.4);
the inventory, the DAG and the run instructions are M2-01.1/.8 (course items C2.2, C2.3). **What was built and run (as of 2026-10-10, owner's Mac, Docker Desktop):**
the sample stack (`make run`: resolve, api, frontend, plus the `versions` helper) was built and run; the `ingest` and `process` images were built and started with `--help` only; none of the data-processing paths inside them has been run in a container. Details, sizes and gaps: "Build state" and "Known gaps" below.

Definitions of every version and how to check it: `docs/data-versioning.md`. The values come from `data_versions.yaml` (as of 2026-10-09).

## Data version each container uses

`layer:id@hash` gives the first 12 hex characters of the layer's sha256. Profiles follow M2-01:
- `sample` is the default and runs without credentials or network;
- `full` needs mounted credentials and the raw cache.

| Container | Image (state on 2026-10-10) | Profile | Reads | Writes |
|---|---|---|---|---|
| `ingest-edgar` | `src/ingest/Dockerfile`, built; `--help` run only | full | `universe:data/universe@1244bee56152` | `raw_edgar:edgar-v0.3@bc87d4c2d6a7` |
| `ingest-market` | `src/ingest/Dockerfile`, built; `--help` run only | full | `universe:data/universe@1244bee56152` | `raw_kenfrench:market-v0.1/2026-10-09@fdad6b1c2758`, `raw_crsp` (not fetched) |
| `process` | `src/process/Dockerfile`, built; `--help` run only | full | `raw_edgar:edgar-v0.3@bc87d4c2d6a7`, `pilot:pilot-2026-09-28@39f64c07e236`, `universe:data/universe@1244bee56152`, `audit_inputs:ingest_outputs/audit@92ffe44eb130` | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` |
| `extract` | planned on main (M2-05); a local image was built on one Mac on 2026-10-09 | full | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` | `extractions:ext_20261009_r2` (local only) |
| `extract` | same | sample | `sample:sample-5co-r2@fa88066a500d` | `extractions` |
| `resolve` | `src/resolve/Dockerfile`, skeleton, built and run in the sample stack (resolver: M2-06) | full / sample | `processed:proc_20261002_r2@4e2ba10f6d35` or `sample:sample-5co-r2@fa88066a500d`; `extractions` | `verdicts` (planned) |
| `api` | `src/api/Dockerfile`, skeleton, built and run in the sample stack (endpoints: M2-07) | full / sample | `verdicts` | none |
| `frontend` | `src/frontend/Dockerfile`, skeleton, built and run in the sample stack (pages: M2-07) | full / sample | none (calls the api) | none |

Regenerate the rows with `uv run --with pyyaml python scripts/data_version_line.py --all --profile full`, and `--profile sample`. The table must agree with that output.
At start-up each container prints the same information as one `DATA_VERSION ...` log line (`docs/data-versioning.md`, section 6). The wiring is written (M2-01.3/.5: `deploy/entrypoint.sh`, the nginx
`05-data-version.sh`, `make versions`) and was **run on 2026-10-10**: `resolve`, `api` and `frontend` print their line in the sample stack; `ingest-edgar`, `ingest-market` and `process` print theirs when started with a `--help` override (`PROFILE=full make versions` first). Compose passes `DATA_VERSION_VAR` (the name of the variable that holds the container's line) and the lines come from `.data_versions.env`.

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

Tags are `claimledger-<name>:dev`. Native = `linux/arm64` (Docker Desktop on the owner's Mac). Sizes are `docker images` on that Mac: disk usage / content size; compare content size only (an image that was never run is not unpacked, so its two columns are equal).

| Image | Built (native) | Run | Size, native | `linux/amd64` (built 2026-10-10 11:21-11:23 EDT) |
|---|---|---|---|---|
| `claimledger-versions` | 2026-10-10 01:19 EDT | by `make versions` (helper) | 219 MB / 47.6 MB | not built (helper, not deployed) |
| `claimledger-resolve` | 2026-10-10 01:19 EDT | in the sample stack, exit 0 | 690 MB / 170 MB | built, not run (content 176 MB) |
| `claimledger-api` | 2026-10-10 01:26 EDT | in the sample stack, healthy | 305 MB / 72.4 MB | built; run on a spare port, `/health` returned `ok` (content 73.3 MB) |
| `claimledger-frontend` | 2026-10-10 01:19 EDT | in the sample stack, healthy | 76 MB / 21.8 MB | built, not run (content 21 MB) |
| `claimledger-ingest` | 2026-10-10 11:20 EDT, commit `30ab4c4` | `--help` only, direct and through compose (`PROFILE=full`) with its `DATA_VERSION` line; exit 0 | 422 MB / 96.6 MB | built; `--help` run (content 94 MB) |
| `claimledger-process` | 2026-10-10 11:20 EDT, commit `30ab4c4` | `--help` only, same two ways; exit 0 | 1.04 GB / 241 MB | built; `--help` run; `pandas 3.0.6` and `pyarrow 25.0.1` import on `x86_64` (content 250 MB) |

Commit `30ab4c4` is `main` at `545a1ac` plus the work log entry, so no source file differs from `545a1ac`. The other four images were built from the branch of PR #17 before it merged; their commit was not recorded at build time (a later `make run` rebuilds them at a commit you can record).
The amd64 builds used `docker buildx build --platform linux/amd64 --load -f src/<stage>/Dockerfile -t claimledger-<name>:dev-amd64 .` under emulation on Apple Silicon; the temporary tags were deleted after the check. **Not run:** the amd64 images as a compose stack, any amd64 image on a real amd64 host, `make run-full`, `ingest` against sec.gov, `process` on the 7.7 GB raw cache (its memory use in Docker Desktop's 8 GB VM is still unmeasured).

History of the sample stack (2026-10-10): the first `make run` built `resolve`, `api`, `frontend` and `versions`; `resolve` ran and exited 0, `api` reported **healthy**, `frontend` was **unhealthy** and that `make run` ended with exit 1. After the health check was changed from `localhost` to `127.0.0.1` the second `make run` finished: `resolve` Exited (0), `api` Healthy, `frontend` Healthy. The cause was inferred from the fix; the first frontend log was not captured.
The trimmed run log of the finished stack (`docs/evidence/ms2/run.log`, M2-01.7) is still to be captured.

The `ingest` and `process` builds were deferred on 2026-10-10 and brought back the same day: an image needs none of the industry or stock data (`git grep` finds no `crsp` or `kenfrench` in `src/process`; compose's `ingest-market` runs `kenfrench --dry-run` only, and the CRSP subcommands that wait for WRDS are not in compose), so the deferral reason did not apply to building or to a `--help` run (plan M2-01, Audit log).

## Known gaps (as of 2026-10-10)

- **Nothing inside the `ingest` and `process` containers has run.** Both images are built and start (`--help`, native and amd64), but `make run-full` has not been run: no ingest dry run against sec.gov, no `process` run on the 7.7 GB raw cache, no QC read of `pilot/`, and the memory use of `process` in Docker Desktop's 8 GB VM is not measured. A `--help` run proves the interpreter, the locked dependencies and the entrypoint wrapper work; it does not prove the stage code runs in the container (paths, mounts, credentials).
- **amd64 is tested only by emulation.** All five Dockerfiles built for `linux/amd64` on 2026-10-10; `ingest`, `process` (`--help`) and `api` (`/health`) were run under emulation, `resolve` and `frontend` were built and not run, the `versions` helper was not built, and no amd64 image ran as a compose stack or on a real amd64 host (assumption 4 of plan M2-01).
- **resolve, api and frontend are skeletons**; `extract` is not on `main`; `predict` has no container. The sample trace stops at the later reported figure (`docs/evidence/ms2/sample_trace.md`).
- **The sample does not exercise the t0-override path** and holds rows up to t0 2026-07-31 (use the 2025-01-01 split before scoring or training on it).
- **No clean-clone cold run** yet (M2-08.5); the green `make run` was on the owner's Mac, which has uv and gcloud installed.

