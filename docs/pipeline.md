# Pipeline

The containers of the Claim Ledger pipeline, how to run them, and the data each one uses. The data-version table is M2-02.6 (course item C2.4);
the inventory, the DAG and the run instructions are M2-01.1/.8 (course items C2.2, C2.3). **What was built and run (as of 2026-10-10, owner's Mac, Docker Desktop):**
the sample stack (`make run`: resolve, api, frontend, plus the `versions` helper) was built and run; `make run-full` was run on 2026-10-10 (ingest-edgar and ingest-market with `--dry-run`, then `process --stage all` under the run id `proc_compose_dev`; its tables equal `proc_20261002_r2`: `docs/evidence/ms2/run_full_check.md`). The sample stack was also run from a fresh local clone after a no-cache rebuild of all six images (commit `53b15eb`, 13:15 EDT) and as an emulated `linux/amd64` compose stack: `docs/evidence/ms2/run.log`, `docs/evidence/ms2/build_log.md`. Details, sizes and gaps: "Build state" and "Known gaps" below.

Definitions of every version and how to check it: `docs/data-versioning.md`. The values come from `data_versions.yaml` (as of 2026-10-09).

## Data version each container uses

`layer:id@hash` gives the first 12 hex characters of the layer's sha256. Profiles follow M2-01:
- `sample` is the default and runs without credentials or network;
- `full` needs mounted credentials and the raw cache.

| Container | Image (state on 2026-10-10) | Profile | Reads | Writes |
|---|---|---|---|---|
| `ingest-edgar` | `src/ingest/Dockerfile`, built; `--dry-run` run once in `make run-full` (2026-10-10) | full | `universe:data/universe@1244bee56152` | `raw_edgar:edgar-v0.3@d71655d836ba` |
| `ingest-market` | `src/ingest/Dockerfile`, built; `kenfrench --dry-run` run once in `make run-full` (2026-10-10) | full | `universe:data/universe@1244bee56152` | `raw_kenfrench:market-v0.1/2026-10-09@fdad6b1c2758`, `raw_crsp:market-v0.2/2026-10-14@e1b171a1ce06` (fetched 2026-10-14 from the host with `ingest_market.py crsp-fetch`, not from the container) |
| `process` | `src/process/Dockerfile`, built; `--stage all` run once in `make run-full` under `proc_compose_dev` (2026-10-10) | full | `raw_edgar:edgar-v0.3@d71655d836ba`, `pilot:pilot-2026-09-28@39f64c07e236`, `universe:data/universe@1244bee56152`, `audit_inputs:ingest_outputs/audit@92ffe44eb130` | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` |
| `extract` | planned on main (M2-05); a local image was built on one Mac on 2026-10-09 | full | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` | `extractions:ext_doc_v1@baf1e06d547c` (all 5 shards published 2026-10-16; written by `src/extract/run.py` on teammates' hosts through Claude Code, not by this container) |
| `extract` | same | sample | `sample:sample-5co-r2@fa88066a500d` | `extractions:ext_doc_v1@baf1e06d547c` |
| `resolve` | `src/resolve/Dockerfile`, resolver v0 (M2-06), built and run in the sample stack 2026-10-17 | full / sample | `processed:proc_20261002_r2@4e2ba10f6d35` or `sample:sample-5co-r2@14c542fb2343`; `extractions:ext_doc_v1@baf1e06d547c` | `verdicts:resolve_v0@8a6317e9b399` |
| `predict` | `src/predict/Dockerfile`, M2-09 numeric baselines; built and run in the sample stack 2026-10-17 | full / sample | `verdicts:resolve_v0@8a6317e9b399` | `baselines:m2_09_numeric_v1(local-only)` (not published) |
| `api` | `src/api/Dockerfile`, skeleton, built and run in the sample stack (endpoints: M2-07) | full / sample | `verdicts` | none |
| `frontend` | `src/frontend/Dockerfile`, skeleton, built and run in the sample stack (pages: M2-07) | full / sample | none (calls the api) | none |

Regenerate the rows with `uv run --with pyyaml python scripts/data_version_line.py --all --profile full`, and `--profile sample`. The table must agree with that output.
At start-up each container prints the same information as one `DATA_VERSION ...` log line (`docs/data-versioning.md`, section 6). The wiring is written (M2-01.3/.5: `deploy/entrypoint.sh`, the nginx
`05-data-version.sh`, `make versions`) and was **run on 2026-10-10**: `resolve`, `api` and `frontend` print their line in the sample stack; `ingest-edgar`, `ingest-market` and `process` print theirs in `make run-full` (`docs/evidence/ms2/run_full.log`) and when started with a `--help` override (`PROFILE=full make versions` first). Compose passes `DATA_VERSION_VAR` (the name of the variable that holds the container's line) and the lines come from `.data_versions.env`.

## Local macro acquisition (2026-10-15)

`src/ingest/ingest_macro.py` ran locally, outside compose: official agencies -> `raw_macro:macro-v0.1/macro_20261015_r1@b0ce59c66e1d` plus code-generated `macro_derived:macro_20261015_r1@c4bfba720489`. No existing container reads macro data yet; the macro Docker path was not built/run. The raw and derived artifacts, validation and publication commands are in [the ingest README](../src/ingest/README.md), with [coverage/gaps](macro-data.md). Revised-value feature policy remains TBD (D23); this acquisition is not model training.

## Outcome stages

ADR-0005 defines few-shot extraction as preprocessing and outcome prediction as the learned task. `predict` (M2-09) computes the four numeric outcome baselines on development rows (protocol `docs/experiments/ms2-outcome-baseline.md`); held-out rows are never read. The pretrained-LLM outcome baseline is frozen in the protocol and scored once on the held-out test in M4-02; it has no container yet. The api does not read the baseline output yet (M2-07).

## Container inventory (M2-01.1)

Every Python container has its own uv project (`pyproject.toml` + `uv.lock`, `uv sync --frozen`) and is built from the repository root. `frontend` is nginx with static files and has no Python, hence no `pyproject.toml`.
`extract` is owned by `longtimenos` and is not on `main` yet (see the commented block in `docker-compose.yml`).

| Container (compose service) | Profile | Dockerfile / uv project | Entrypoint (after `deploy/entrypoint.sh`) | Reads | Writes | Port | Line variable |
|---|---|---|---|---|---|---|---|
| `ingest-edgar` | full | `src/ingest/Dockerfile`, `src/ingest` | `python src/ingest/ingest_edgar.py ... --dry-run` | SEC EDGAR, `data/universe`, bucket (credentials mounted) | nothing (dry-run) | | `DATA_VERSION_INGEST_EDGAR` |
| `ingest-market` | full | same image | `python src/ingest/ingest_market.py kenfrench --dry-run` | Ken French site, bucket | nothing (dry-run) | | `DATA_VERSION_INGEST_MARKET` |
| `process` | full | `src/process/Dockerfile`, `src/process` | `python -m src.process.run --stage all --run-id $PROCESS_RUN_ID` | local raw cache (`ingest_outputs/raw_cache`), bucket `pilot/` (QC), six audit files | `ingest_outputs/processed_local/<run id>/` (never uploaded) | | `DATA_VERSION_PROCESS` |
| `resolve` | sample | `src/resolve/Dockerfile`, `src/resolve`, `src/process` | `python -m src.resolve.run --propositions ...` | `data/sample/extractions`, `data/sample/processed` | `out/resolve/resolved_v0.parquet`, `stage_status.json` | | `DATA_VERSION_RESOLVE` |
| `predict` | sample | `src/predict/Dockerfile`, `src/predict`, `src/resolve`, `src/process` | `python -m src.predict.run --resolved /out/resolve/resolved_v0.parquet` | `out/resolve/resolved_v0.parquet` | `out/predict/baselines_dev.parquet`, `metrics.json`, `report.md` | | `DATA_VERSION_PREDICT` |
| `api` | sample | `src/api/Dockerfile`, `src/api` | `uvicorn src.api.main:app` (skeleton) | `out/*/stage_status.json` | | 9000 | `DATA_VERSION_API` |
| `frontend` | sample | `src/frontend/Dockerfile` (nginx) | nginx; `/api/` proxied to `api:9000` | | | 3000 | `DATA_VERSION_FRONTEND` |
| `versions` (helper, `make versions`) | tools | `deploy/versions.Dockerfile` | `scripts/data_version_line.py --env` | `data_versions.yaml` | `.data_versions.env` | | |

`ingest-*` and `process` run with `docker compose --profile full run --rm <service>` (`make run-full`). They never write to `gs://claimledger`: ingest is forced to `--dry-run` and `process` does not run its separate `upload` stage.
`process` writes a **new** run id (`proc_compose_dev` unless `PROCESS_RUN_ID` is set), never `proc_20261002_r2`.
`ingest_market.py` is started as a script because it imports its sibling `ingest_edgar` (`python -m src.ingest.ingest_market` fails with `ModuleNotFoundError`).

## DAG (sample profile, `make run`)

```
data/sample/processed/ (scripts/make_sample.py) + data/sample/extractions/ (scripts/make_sample_extractions.py), committed
        |
        v
  resolve (resolver v0) --writes--> out/resolve/resolved_v0.parquet, stage_status.json
        |  service_completed_successfully
        v
  predict (M2-09 numeric baselines, development rows only) --writes--> out/predict/baselines_dev.parquet, metrics.json, report.md
        |  service_completed_successfully
        v
  api (:9000, /health healthy) --healthy--> frontend (:3000)
```

Extraction is not re-run in the chain: the sample reads the committed `ext_doc_v1` records of the five companies. resolve computes verdicts (M2-06); predict computes the numeric baseline predictions (M2-09); api and frontend are **skeletons** (M2-07).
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
`make run-full` (owner's Mac only): `export SEC_USER_AGENT="ClaimLedger AC215 <contact>"`, gcloud ADC mounted read-only, the 7.8 GB raw cache present. Docker Desktop's VM has 8 GB by default; `process` finished in it (no exit 137) on 2026-10-10 in about 2 min 20 s; a separate measurement the same day found at most about 1.1 GB of process memory (5.2 GB with the file cache), see "Known gaps" and `docs/evidence/ms2/process_memory.log`. Results of the first full run: "Full profile" below.

## Troubleshooting

Each entry says whether the cause was verified or inferred. Docker host problems (engine does not start, Rosetta, 403 from gcloud, exit 137) are in [`docs/setup.md`](setup.md) section 9.

| Symptom | Cause and fix | Evidence |
|---|---|---|
| `make run` ends with exit 1; `docker compose ps` shows `frontend` **unhealthy** while `api` is healthy | The first compose health check used `http://localhost:3000/`. Fixed by using `127.0.0.1` (`docker-compose.yml`). **Verified:** the fix; **inferred:** the cause (busybox `wget` in the alpine image tries `::1` first and nginx here listens on IPv4 only); the first failing log was not captured. If it happens again: `docker compose logs frontend`, then `docker compose exec frontend wget -O- http://127.0.0.1:3000/` | 2026-10-10, work log `docs/worklog/juyuan/1010.md` |
| `make run` stops at `resolve`, exit 2, "no parquet tables" | `data/sample/processed/` is missing from the checkout. It is committed (7.5 MB, `data/sample/SAMPLE.json`); pull the branch. Only the owner rebuilds it (`scripts/make_sample.py` needs the local r2) | `docs/setup.md` section 9 |
| A second checkout or clone cannot start its stack | Every checkout uses the compose project name `claimledger` and ports 9000 and 3000. Run `make down` (or `make clean`) in the checkout that is running first. **Verified** as a procedure on 2026-10-10 (a fresh clone was run after `make down` in the working copy); the port-conflict error text itself was not observed | `docs/evidence/ms2/run.log` |
| `docker run` or a compose `command:` override fails with `can't open file '/app/python'` | `deploy/entrypoint.sh` already supplies `python`; start the override with the script or `-m module`, not with `python`. **Verified** on 2026-10-10 | work log entry "M2-01.6 / M2-03.2" |
| `ModuleNotFoundError` for `src.ingest.ingest_edgar` when running `python -m src.ingest.ingest_market` | `ingest_market.py` imports its sibling module and only works as a script: `python src/ingest/ingest_market.py ...` (what compose does) | plan M2-01 Audit log, item 4 |
| Containers named `claimledger-<service>-run-<hash>` stay in state `Created` | `docker compose run` was killed before it started the container (for example by piping its output into `head -1`). Remove them by name with `docker rm <name>` (list them with `docker compose ps -a`), not with a blanket `docker rm $(docker ps -aq)`. **Verified** once on 2026-10-10 | work log entry "M2-01.6 / M2-03.2" |
| `make run-full` prints `run-full: set SEC_USER_AGENT` and exits 2 | The Makefile refuses to start without the SEC fair-access user agent, which must be exported in the same terminal: `export SEC_USER_AGENT="ClaimLedger AC215 <contact>"`. **Verified:** the owner hit it on 2026-10-10 (`make: *** [run-full] Error 2`) in a shell where the variable was not set. Nothing after that guard has run yet; the user agent holds a contact address, so do not commit logs of a `run-full` without redacting it | `Makefile`, owner's terminal |
| `make run-full` stops in `ingest-edgar` with `OSError: Project was not passed and could not be determined from the environment` (traceback ends in `storage.Client()`, `ingest_edgar.py` line 95) | `src/ingest/ingest_edgar.py` calls `storage.Client()` without a project and relies on `gcloud config` to find one; the image has no gcloud (`src/process/gcs.py` passes its project explicitly and is not affected). Fix: `GOOGLE_CLOUD_PROJECT` is now set for `ingest-edgar` and `ingest-market` in `docker-compose.yml` (default `ac215-508218`, the project of `src/process/gcs.py`; `ingest_market.py` reuses `RawStore`). **Verified** on 2026-10-10: the error reproduced with `docker run` on the image and the same read-only ADC mount without the variable, and `storage.Client()` succeeds with it. **Verified** by the rerun: `ingest-edgar`, `ingest-market` and `process` then ran to the end (`docs/evidence/ms2/run_full.log`) | owner's terminal 14:50 EDT, 2026-10-10 |
| After changing code, `make run` still shows the old behaviour | `make run` uses `up --build`, so changed sources rebuild their layers. For a from-scratch rebuild: `docker compose --profile full --profile tools build --no-cache`. **Verified** on 2026-10-10 (21 s for the six images, warm base images) | `docs/evidence/ms2/run.log` step 1 |
| Compose prints `pull access denied for claimledger-versions` with the amd64 override | Harmless: `docker compose run` tries a registry pull of the `:dev-amd64` tag before it builds locally. Only seen with the local, uncommitted override of the amd64 check | `docs/evidence/ms2/run.log` step 3 |

## Build state

Tags are `claimledger-<name>:dev`. Native = `linux/arm64` (Docker Desktop on the owner's Mac). Sizes are `docker images` on that Mac: disk usage / content size; compare content size only (an image that was never run is not unpacked, so its two columns are equal).

State after the **no-cache rebuild of 2026-10-10 13:15 EDT at commit `53b15ebb1f9791b6cb1d58870db24c80fda97d1a`** (a fresh local clone of `main`, 0 uncommitted files, `docker compose --profile full --profile tools build --no-cache ...`, exit 0 in 21 s; only the two digest-pinned base-image steps were cached). Raw output: `docs/evidence/ms2/run.log` steps 1-2; image ids and creation times: `docs/evidence/ms2/build_log.md`.

| Image | Run | Size, native | `linux/amd64`, emulated on the same Mac (13:16 EDT) |
|---|---|---|---|
| `claimledger-versions` | by `make versions` (helper), exit 0 | 219 MB / 47.6 MB | built and run (content 47.4 MB) |
| `claimledger-resolve` | resolver v0 rebuilt 2026-10-17 on paranxia919's Mac (arm64): in the sample stack, exit 0 (2,000 records, 204 scored) | 950 MB / 222 MB | not rebuilt for amd64 since 2026-10-10 |
| `claimledger-predict` | M2-09 numeric baselines, built 2026-10-17 on ewu18's host (WSL2, Docker 29.6.2, `linux/amd64` native) at commit `b3c321d7e9f6565e8ec54f7a73703991fa9e0fd5`: in the sample stack (`make run`, 15:40 EDT), exit 0 (100 development claims, 76 evaluated; `baselines_dev.parquet`, `metrics.json`, `report.md` in `out/predict/`) | not built on arm64 | 970 MB / 231 MB, on a real amd64 host (not emulated) |
| `claimledger-api` | in the sample stack, healthy, `/health` 200 | 305 MB / 72.4 MB | run in the amd64 sample stack, healthy, `/health` 200 (content 73.3 MB) |
| `claimledger-frontend` | in the sample stack, healthy, `/` and `/api/health` 200 | 76 MB / 21.8 MB | run in the amd64 sample stack, healthy, `/api/health` 200 through nginx (content 21.0 MB) |
| `claimledger-ingest` | `make run-full` 2026-10-10 (finished 15:03 EDT): `ingest-edgar --dry-run` and `ingest-market kenfrench --dry-run`, 0 failures; earlier `--help` only | 422 MB / 96.6 MB | built and `--help` run at 11:21-11:23 EDT (content 94 MB); not part of the 13:16 stack |
| `claimledger-process` | `make run-full` 2026-10-10 (finished 15:03:14 EDT): `process --stage all`, run id `proc_compose_dev`, `gates_failed: []`; earlier `--help` only | 1.04 GB / 241 MB | built and `--help` run at 11:21-11:23 EDT; `pandas 3.0.6` and `pyarrow 25.0.1` import on `x86_64` (content 250 MB) |

The 13:14-13:17 EDT runs: `make run` exit 0 in 14 s on the freshly built native images (`resolve` Exited (0), `api` and `frontend` healthy, `localhost:9000/health` 200, `localhost:3000/api/health` 200 through nginx) and exit 0 in 24 s for the amd64 sample stack (`uname -m` = `x86_64` in both long-running containers). All in `docs/evidence/ms2/run.log`.
Earlier builds of the same images today (01:19-01:26 EDT for resolve, api, frontend and versions; 11:20 EDT for ingest and process at `30ab4c4`, which is `main` at `545a1ac` plus a log entry) are superseded by the rebuild above and are not repeated here; the commit of the first four was not recorded at the time.
The first amd64 builds of 11:21-11:23 EDT used `docker buildx build --platform linux/amd64 --load -f src/<stage>/Dockerfile -t claimledger-<name>:dev-amd64 .`; the 13:16 stack used a local, uncommitted compose override (`platform: linux/amd64`, `:dev-amd64` tags). All temporary `:dev-amd64` tags were deleted afterwards.
**Not run:** any amd64 image on a real amd64 host, `make run-full` on amd64, a build on the second host.

## Full profile (`make run-full`, first completed run: 2026-10-10)

Raw output: `docs/evidence/ms2/run_full.log` (two attempts); checks and the manifest comparison: `docs/evidence/ms2/run_full_check.md`. On the owner's Mac, from the working tree of branch `juyuan/mlops-m2-01-evidence` (main `53b15eb` plus the uncommitted `GOOGLE_CLOUD_PROJECT` change), with the gcloud ADC mounted read-only and the local 7.7 GB raw cache.

| Service | Result |
|---|---|
| `ingest-edgar --dry-run` | 50 companies, 0 failures, `skipped_existing` 3242, `would_create` 130 (nothing written). The 130 are 50 `companyfacts` and 77 `submissions` snapshots dated the run day (by design) plus 3 filings accepted after the raw run (COST 10-K, REGN 8-K, TSLA 8-K); the run looked back only to 2018-01-01 because compose passed no `--start`. Repeated the same evening with `--start 2016-01-01`: `skipped_existing` 4059, `would_create` 136, 0 failures. Details: `run_full_check.md`, `ingest_dryrun_rerun.log` |
| `ingest-market kenfrench --dry-run` | 6 files `unchanged`, 0 failures |
| `process --stage all --run-id proc_compose_dev` | `clean` 30 s, `text` 79 s, `xbrl` 17 s, `qc` 11 s; 4059 filings, 1,673,158 sentences, 5739 `fin_periods`; `gates_failed: []` (33 gates) |

The five processed tables equal those of the native run `proc_20261002_r2` (four by `DataFrame.equals`, `sentences` column by column, `metric_candidates` after JSON serialisation: 0 differing rows). Nothing was written to the bucket. Output directory: `ingest_outputs/processed_local/proc_compose_dev/` (873 MB, local only).

History of the sample stack (2026-10-10): the first `make run` built `resolve`, `api`, `frontend` and `versions`; `resolve` ran and exited 0, `api` reported **healthy**, `frontend` was **unhealthy** and that `make run` ended with exit 1. After the health check was changed from `localhost` to `127.0.0.1` the second `make run` finished: `resolve` Exited (0), `api` Healthy, `frontend` Healthy. The cause was inferred from the fix; the first frontend log was not captured.

The `ingest` and `process` builds were deferred on 2026-10-10 and brought back the same day: an image needs none of the industry or stock data (`git grep` finds no `crsp` or `kenfrench` in `src/process`; compose's `ingest-market` runs `kenfrench --dry-run` only, and the CRSP subcommands that wait for WRDS are not in compose), so the deferral reason did not apply to building or to a `--help` run (plan M2-01, Audit log).

## Known gaps (as of 2026-10-10)

- **`make run-full` ran once (2026-10-10), with limits.** Both ingest services ran with `--dry-run` only (nothing written to the bucket), `process` ran the stages `clean`, `text`, `xbrl`, `qc` (no `upload`). Peak memory of `process`, measured afterwards in a separate run of the same image (`clean`, `text`, `xbrl`; not `qc`): at most about 1.1 GB of process memory, 5.2 GB with the file cache (`docs/evidence/ms2/process_memory.log`, `run_full_check.md`). Not run: `make run-full` on amd64, on the second host, on a clean machine. The first attempt failed on a missing GCP project (see Troubleshooting).
- **`ingest-edgar --dry-run` reported `would_create: 130`; explained and confirmed on 2026-10-10.** 127 are the daily `companyfacts` and `submissions` snapshots (50 + 77), which any run on another day than 2026-09-29 creates again: by design. 3 are filings accepted after the raw run: COST 10-K `0000909832-26-000093` (2026-10-07), REGN 8-K `0001104659-26-113895` (2026-10-06), TSLA 8-K `0001628280-26-064366` (2026-10-02). `raw/` was therefore a few days behind the SEC index, not wrong; the three were added the same evening (create-only, filings only, no snapshots; `docs/evidence/ms2/raw_add_3_filings.log`), so `raw/edgar*` is now 4,195 objects with digest `d71655d8...`. A dry run after that has not been made; it should report `skipped_existing` 4062 and `would_create` 133 (the 50 + 83 snapshots dated the run day), which is a prediction The first dry run also looked back only to 2018-01-01 (compose passed no `--start`); fixed in `docker-compose.yml`, and the repeated dry run (17:18 EDT) reported `skipped_existing` 4059 and `would_create` 136 = 50 + 83 + 3, 0 failures. Details and logs: `docs/evidence/ms2/run_full_check.md`, `ingest_dryrun_rerun.log`.
- **A container run cannot record its git commit**: the `process` manifest of `proc_compose_dev` has empty `git_branch` and `git_commit` (the image has no `.git`); only `src_process_tree_sha256` identifies the code. Decision for `process`'s owner: pass the commit in as a build argument or an environment variable if run manifests must name a commit.
- **The `DATA_VERSION` line of `process` names `processed:proc_20261002_r2` under `writes=`**, but a compose run writes a new run id (`proc_compose_dev`). `data_versions.yaml` is M2-02's file (`longtimenos`).
- **amd64 is tested only by emulation.** All five Dockerfiles built for `linux/amd64` on 2026-10-10. The sample stack (`versions`, `resolve`, `api`, `frontend`) ran as an emulated amd64 compose stack at 13:16 EDT; `ingest` and `process` as amd64 were run with `--help` only (11:21-11:23 EDT). No amd64 image has run on a real amd64 host (assumption 4 of plan M2-01).
- **api and frontend are skeletons**; `predict` (M2-09 numeric baselines) runs in the sample stack, but the api does not read its output yet. The sample trace stops at the later reported figure (`docs/evidence/ms2/sample_trace.md`).
- **The sample does not exercise the t0-override path** and holds rows up to t0 2026-07-31 (use the 2025-01-01 split before scoring or training on it).
- **No clean-machine cold run** yet (M2-08.5). `docs/evidence/ms2/run.log` is a fresh local clone with a no-cache image rebuild, but on the owner's Mac, which has uv and gcloud installed and already held the base images (so the base-image pull was not exercised).
- **No build on a second host** (`longtimenos`' Mac, plan M2-01.6).

