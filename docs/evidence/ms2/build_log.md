# Build log of the project images (M2-01.6)

Written 2026-10-10 13:19 EDT on the owner's Mac (Apple Silicon, Docker Desktop 4.90.0, engine 29.7.2 `linux/arm64`, Compose 5.5.1) by an agent session.
The raw terminal output of the cold build and of the runs is in the 2026-10-10 version of [`run.log`](run.log) (git history, commit `c12effc`; the current `run.log` is the 2026-10-18 rebuild of seven images, summarised in `docs/pipeline.md` "Build state"); this file is the table. The earlier builds of the same day (first `make run` at 01:19-01:26 EDT, ingest and process at 11:20 EDT, the temporary amd64 builds) are described in [`docs/pipeline.md`](../../pipeline.md) "Build state".

## Native images (`linux/arm64`), state after the 13:15 EDT no-cache rebuild at commit `53b15eb`

Command (run in a fresh local clone of `main`, commit `53b15ebb1f9791b6cb1d58870db24c80fda97d1a`, 0 uncommitted files):

```
docker compose --profile full --profile tools build --no-cache versions resolve api frontend ingest-edgar process     # exit 0, 21 s
```

Only the two base-image `FROM` steps (`nginx:1.27-alpine`, `python:3.13-slim`, both pinned by digest) were `CACHED`; every other step, including `uv sync --frozen` for each stage, ran and downloaded its wheels.
After that the working copy's stack was restarted with `make run` (it re-tagged `resolve`, `api` and `frontend`, so their image ids differ from the ids of the cold build; the layers and the commit are the same).

| Image | Dockerfile | Image id (`docker image inspect`, first 12) | Created (`docker image inspect`, UTC) | Disk usage / content size (`docker images`) | Started as |
|---|---|---|---|---|---|
| `claimledger-versions:dev` | `deploy/versions.Dockerfile` | `0ddd16c08f7c` | 2026-10-10T17:15:11Z | 219 MB / 47.6 MB | `make versions` (helper), exit 0 |
| `claimledger-resolve:dev` | `src/resolve/Dockerfile` | `74a0fe11b8c5` | 2026-10-10T17:15:15Z | 690 MB / 170 MB | sample stack: ran, exit 0 |
| `claimledger-api:dev` | `src/api/Dockerfile` | `29a9c5b04887` | 2026-10-10T17:14:03Z | 305 MB / 72.4 MB | sample stack: healthy, `/health` 200 |
| `claimledger-frontend:dev` | `src/frontend/Dockerfile` | `65ce3b92b3fc` | 2026-10-10T17:15:10Z | 76 MB / 21.8 MB | sample stack: healthy, `/` and `/api/health` 200 |
| `claimledger-ingest:dev` | `src/ingest/Dockerfile` | `25d41bd62115` | 2026-10-10T17:15:15Z | 422 MB / 96.6 MB | ran in `make run-full` at 14:50-15:03 EDT (dry run, 0 failures); `--help` before |
| `claimledger-process:dev` | `src/process/Dockerfile` | `356924667746` | 2026-10-10T17:15:19Z | 1.04 GB / 241 MB | ran in `make run-full` (`--stage all`, run id `proc_compose_dev`, gates failed: none); `--help` before |

The `api` row's creation time (13:14:03 EDT) is earlier than the cold build because the last `make run` re-tagged it from the build cache; I did not investigate it further.
`extract` and `predict` have no Dockerfile on `main` (owners: `longtimenos` for M2-05; M2-09 has no owner) and are not in this table.

## `linux/amd64` (emulated on the same Mac)

Built and run as the **sample compose stack** at 13:16 EDT, commit `53b15eb`: `versions`, `resolve`, `api`, `frontend`, tags `claimledger-<name>:dev-amd64`, `make run` exit 0 in 24 s, api and frontend `healthy`, `uname -m` = `x86_64` inside both running containers, `/health` 200 (details at the end of [`run.log`](run.log), step 3). `docker image inspect` reported `amd64` for all four:

| Image (`:dev-amd64`) | Content size |
|---|---|
| `claimledger-versions` | 47.4 MB |
| `claimledger-resolve` | 176 MB |
| `claimledger-api` | 73.3 MB |
| `claimledger-frontend` | 21.0 MB |

The temporary `:dev-amd64` tags were deleted after the run. `ingest` and `process` were not rebuilt for amd64 in this session (their amd64 builds and `--help` runs of 11:21-11:23 EDT are in `docs/pipeline.md`).

## Not done

- No build on a second host (`longtimenos`' Mac).
- No amd64 image on a real amd64 host (all amd64 runs here are emulated on an arm64 Mac).
- `make run-full` ran on the owner's Mac at 14:50-15:03 EDT (after this log was written; the images were not rebuilt, only re-tagged by the full build from cache): [`run_full.log`](run_full.log), [`run_full_check.md`](run_full_check.md). Its attempt 2 used the uncommitted `GOOGLE_CLOUD_PROJECT` change in `docker-compose.yml`.
- This was not a clean machine: the Mac has uv and gcloud, and the base images were in the local store.
