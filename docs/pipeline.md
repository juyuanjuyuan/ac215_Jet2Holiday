# Pipeline

The containers of the Claim Ledger pipeline, how to run them, and the data each one uses. The data-version table is M2-02.6 (course item C2.4);
the inventory, the DAG and the run instructions are M2-01.1/.8 (course items C2.2, C2.3). **What was built and run (as of 2026-10-18):**
all eight images (versions, extract, resolve, predict, api, frontend, ingest, process) were rebuilt with `--no-cache` from a fresh local clone at `62d9ad3` and the sample stack (`make run`: extract replay -> resolve -> predict -> api -> frontend) ran green on the owner's Mac (`docs/evidence/ms2/run.log`); teammates ran the sample stack on two more Macs and on a real `linux/amd64` host (ewu18, 2026-10-19 at `9ce1a01`: all eight images built as `amd64`, ingest and process started with `--help`). `make run-full` ran once, on 2026-10-10 (ingest-edgar and ingest-market with `--dry-run`, then `process --stage all` under the run id `proc_compose_dev`; its tables equal `proc_20261002_r2`: `docs/evidence/ms2/run_full_check.md`). `extract` runs in the stack as a replay of the committed `ext_doc_v1` sample (no LLM call); the extraction run itself was made on the team's hosts. Details, sizes and gaps: "Build state" and "Known gaps" below.

Definitions of every version and how to check it: `docs/data-versioning.md`. The values come from `data_versions.yaml` (as of 2026-10-09).

## Data version each container uses

`layer:id@hash` gives the first 12 hex characters of the layer's sha256. Profiles follow M2-01:
- `sample` is the default and runs without credentials or network;
- `full` needs mounted credentials and the raw cache.

| Container | Image (state on 2026-10-18) | Profile | Reads | Writes |
|---|---|---|---|---|
| `ingest-edgar` | `src/ingest/Dockerfile`, built (last no-cache rebuild 2026-10-18); `--dry-run` run once in `make run-full` (2026-10-10) | full | `universe:data/universe@eacbcf297568` | `raw_edgar:edgar-v0.5@e4523131c2cd` |
| `ingest-market` | `src/ingest/Dockerfile`, built (2026-10-18); `kenfrench --dry-run` run once in `make run-full` (2026-10-10) | full | `universe:data/universe@eacbcf297568` | `raw_kenfrench:market-v0.1/2026-10-09@fdad6b1c2758`, `raw_crsp:market-v0.2/2026-11-18@e23b79229dac` (fetched 2026-10-14 from the host with `ingest_market.py crsp-fetch`, not from the container) |
| `process` | `src/process/Dockerfile`, built (2026-10-18); `--stage all` run once in `make run-full` under `proc_compose_dev` (2026-10-10) | full | `raw_edgar:edgar-v0.5@e4523131c2cd`, `pilot:pilot-2026-09-28@39f64c07e236`, `universe:data/universe@eacbcf297568`, `audit:audit_20261030_r1@610b74487dae` (the audit run of its raw state, ADR-0019) | `processed:proc_20261122_r1@e28947a7d50b` (M4-14.7: built on a GCP VM and uploaded from longtimenos' Mac on 2026-11-23, not in the container; before it `proc_20261120_r1@60173060398e`), `annotations_seed:seed_v0@00540d937631` (not rewritten by either run) |
| `extract` | full: `src/extract/Dockerfile.run` (2026-11-12) runs `src/extract/run.py` with the Claude Code CLI and the operator's own credential, checked on one filing (`docs/evidence/ms3/extract_container_repro.txt`); `ext_doc_v1`, `_d25` and `_d25b` were made before it on teammates' hosts (M2-05) | full | `processed:proc_20261104_r1@dc4151341538` for `ext_doc_v1_d25b` (M3-02.9, from 2026-11-04); `processed_20261030_r2:proc_20261030_r2@4e4527b5234f` for `ext_doc_v1_d25` (ADR-0020 item 5, from 2026-10-30); `ext_doc_v1` read `processed_20261002_r2:proc_20261002_r2@4e2ba10f6d35`; `annotations_seed:seed_v0@00540d937631` | `extractions:ext_doc_v1@baf1e06d547c` (all 5 shards published 2026-10-16; written on the hosts, not by a container) |
| `extract` | `src/extract/Dockerfile` (2026-10-18, M2-01.3): `src.extract.replay` checks the committed sample records (sha256 against `EXTRACTIONS.json`, schema v0, unique ids); no LLM call, no credentials; built and run in the sample stack 2026-10-18 | sample | `sample:sample-5co-r2@14c542fb2343`, `extractions:ext_doc_v1@baf1e06d547c` | none (`out/extract/stage_status.json`, `replay_summary.json`) |
| `resolve` | `src/resolve/Dockerfile`, resolver v0 (M2-06); built and run in the sample stack 2026-10-17 and 2026-10-18 | full / sample | `processed:proc_20261122_r1@e28947a7d50b` for a new run (`resolve_v0` read `proc_20261002_r2@4e2ba10f6d35`) or `sample:sample-5co-r2@14c542fb2343`; `extractions:ext_doc_v1@baf1e06d547c` | `verdicts:resolve_v0@8a6317e9b399` |
| `predict` | `src/predict/Dockerfile`, M2-09 numeric baselines; built and run in the sample stack 2026-10-17 and 2026-10-18 | full / sample | `verdicts:resolve_v0@8a6317e9b399` | `baselines:m2_09_numeric_v1(local-only)` (not published) |
| `api` | `src/api/Dockerfile`, M2-07 claim endpoints; built and run in the sample stack 2026-10-18 | full / sample | `verdicts` | none |
| `frontend` | `src/frontend/Dockerfile`, M2-07 static page; built and run in the sample stack 2026-10-18 | full / sample | none (calls the api) | none |

Regenerate the rows with `uv run --with pyyaml python scripts/data_version_line.py --all --profile full`, and `--profile sample`. The table must agree with that output.
At start-up each container prints the same information as one `DATA_VERSION ...` log line (`docs/data-versioning.md`, section 6). The wiring is written (M2-01.3/.5: `deploy/entrypoint.sh`, the nginx
`05-data-version.sh`, `make versions`) and was **run on 2026-10-10 and 2026-10-18**: `resolve`, `predict`, `api` and `frontend` print their line in the sample stack (`docs/evidence/ms2/run.log`, `make logs`); `ingest-edgar`, `ingest-market` and `process` print theirs in `make run-full` (`docs/evidence/ms2/run_full.log`) and when started with a `--help` override (`PROFILE=full make versions` first). Compose passes `DATA_VERSION_VAR` (the name of the variable that holds the container's line) and the lines come from `.data_versions.env`.

## Local macro acquisition (2026-10-15)

`src/ingest/ingest_macro.py` ran locally, outside compose: official agencies -> `raw_macro:macro-v0.1/macro_20261015_r1@b0ce59c66e1d` plus code-generated `macro_derived:macro_20261015_r1@c4bfba720489`. No existing container reads macro data yet; the macro Docker path was not built/run. The raw and derived artifacts, validation and publication commands are in [the ingest README](../src/ingest/README.md), with [coverage/gaps](macro-data.md). Revised-value feature policy remains TBD (D23); this acquisition is not model training.

## Outcome stages

ADR-0005 defines few-shot extraction as preprocessing and outcome prediction as the learned task. `predict` (M2-09) computes the four numeric outcome baselines on development rows (protocol `docs/experiments/ms2-outcome-baseline.md`); held-out rows are never read. The pretrained-LLM outcome baseline is frozen in the protocol and scored once on the held-out test in M4-02; it has no container yet. The api reads the baseline output (`PREDICTIONS_PATH`) and returns it next to the actual (M2-07).

## Container inventory (M2-01.1)

Every Python container has its own uv project (`pyproject.toml` + `uv.lock`, `uv sync --frozen`) and is built from the repository root. `frontend` is nginx with static files and has no Python, hence no `pyproject.toml`.
`extract` (owner `longtimenos`) runs in the sample profile only as a replay of the committed `ext_doc_v1` records (`src/extract/replay.py`). The image has no Claude Code CLI and no credentials, so the extraction itself (`src.extract.run`) cannot run in it; `ext_doc_v1` was produced on the team's hosts (plan M2-01, task M2-01.3, option A). Since 2026-11-12 the extraction itself runs in a second image, `src/extract/Dockerfile.run`, with each operator's own Claude credential passed at run time (`src/extract/README.md`).

| Container (compose service) | Profile | Dockerfile / uv project | Entrypoint (after `deploy/entrypoint.sh`) | Reads | Writes | Port | Line variable |
|---|---|---|---|---|---|---|---|
| `ingest-edgar` | full | `src/ingest/Dockerfile`, `src/ingest` | `python src/ingest/ingest_edgar.py ... --dry-run` | SEC EDGAR, `data/universe`, bucket (credentials mounted) | nothing (dry-run) | | `DATA_VERSION_INGEST_EDGAR` |
| `ingest-market` | full | same image | `python src/ingest/ingest_market.py kenfrench --dry-run` | Ken French site, bucket | nothing (dry-run) | | `DATA_VERSION_INGEST_MARKET` |
| `process` | full | `src/process/Dockerfile`, `src/process` | `python -m src.process.run --stage all --run-id $PROCESS_RUN_ID` | local raw cache (`ingest_outputs/raw_cache`), bucket `pilot/` (QC), the audit run of its raw state (`ingest_outputs/audit/runs/`, ADR-0019) | `ingest_outputs/processed_local/<run id>/` (never uploaded) | | `DATA_VERSION_PROCESS` |
| `extract` | sample | `src/extract/Dockerfile`, `src/extract` | `python -m src.extract.replay --records ... --manifest ... --out-dir /out/extract` | `data/sample/extractions` | `out/extract/stage_status.json`, `replay_summary.json` | | `DATA_VERSION_EXTRACT` |
| `resolve` | sample | `src/resolve/Dockerfile`, `src/resolve`, `src/process` | `python -m src.resolve.run --propositions ...` | `data/sample/extractions`, `data/sample/processed` | `out/resolve/resolved_v0.parquet`, `stage_status.json` | | `DATA_VERSION_RESOLVE` |
| `predict` | sample | `src/predict/Dockerfile`, `src/predict`, `src/resolve`, `src/process` | `python -m src.predict.run --resolved /out/resolve/resolved_v0.parquet` | `out/resolve/resolved_v0.parquet` | `out/predict/baselines_dev.parquet`, `metrics.json`, `report.md` | | `DATA_VERSION_PREDICT` |
| `api` | sample | `src/api/Dockerfile`, `src/api` | `uvicorn src.api.main:app` | `out/resolve/resolved_v0.parquet`, `out/predict/baselines_dev.parquet`, `data/sample/extractions`, `data/sample/processed`, `out/*/stage_status.json` | | 9000 | `DATA_VERSION_API` |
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
  extract (replay: sha256 = EXTRACTIONS.json, schema v0, unique ids; no LLM call) --writes--> out/extract/stage_status.json, replay_summary.json
        |  service_completed_successfully
        v
  resolve (resolver v0) --writes--> out/resolve/resolved_v0.parquet, stage_status.json
        |  service_completed_successfully
        v
  predict (M2-09 numeric baselines, development rows only) --writes--> out/predict/baselines_dev.parquet, metrics.json, report.md
        |  service_completed_successfully
        v
  api (:9000, /health healthy) --healthy--> frontend (:3000)
```

Extraction is not re-run in the chain: the sample reads the committed `ext_doc_v1` records of the five companies, and `extract` checks them before resolve reads them. resolve computes verdicts (M2-06); predict computes the numeric baseline predictions (M2-09); api serves claims with their source, verdict, actual and baselines, and frontend shows them (M2-07).
The sample trace of M2-01.7 follows one claim through every link (source sentence -> proposition -> outcome prediction -> XBRL actual and verdict -> API response): `docs/evidence/ms2/sample_trace.md` (2026-10-18).

## Run

Needs Docker (Compose v2) and `make` (GNU Make 3.81 is enough). No Python or `uv` on the host for `make run`.

```bash
make run          # builds the images, writes .data_versions.env, runs extract (replay) -> resolve -> predict, starts api -> frontend, waits until healthy
curl -s localhost:9000/health      # {"status":"ok","data_version":"DATA_VERSION container=api ..."}
open http://localhost:3000/        # the claim ledger page (M2-07), served by nginx; /api/ is proxied to the api
make logs         # first line of every container is its DATA_VERSION line
make down         # stop;   make clean = stop and delete out/ and .data_versions.env
```

`make run` reads the committed `data/sample/processed/` (built 2026-10-10 by `scripts/make_sample.py` from `proc_20261002_r2`: the first five companies by rank, 7.5 MB; `data/sample/SAMPLE.json` has the row counts and hashes) and `data/sample/extractions/` (the 2,000 `ext_doc_v1` records of those companies, `scripts/make_sample_extractions.py`, `EXTRACTIONS.json`). Without them `resolve` cannot run and the stack stops there (seen with the 2026-10-10 skeleton; not re-checked with resolver v0). If the committed records no longer hash to `EXTRACTIONS.json` or fail schema v0, `extract` exits 1 and resolve does not start.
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
| After changing code, `make run` still shows the old behaviour | `make run` uses `up --build`, so changed sources rebuild their layers. For a from-scratch rebuild: `docker compose --profile full --profile tools build --no-cache`. **Verified** on 2026-10-10 (21 s for six images) and 2026-10-18 (43 s for eight images), both with warm base images | `docs/evidence/ms2/run.log` step 1 |
| `uv run --project src/<stage> pytest ...` fails with `error: Failed to spawn: pytest` / `No such file or directory`, although `pytest` is in the stage's dev group | The stage's `.venv` was created under an older path of the checkout (here the folder was renamed from `ac215_Jet2Holidy`), so the `pytest` script's shebang points to a Python that no longer exists. `python -m pytest` avoids the script, which is what `make test` runs since 2026-10-18; or recreate the environment with `uv sync --reinstall --project src/<stage>`. **Verified** on 2026-10-18 for ingest, process, resolve and api on the owner's Mac (`head -1 src/resolve/.venv/bin/pytest`) | work log `docs/worklog/juyuanjuyuan/1018.md` |
| Compose prints `pull access denied for claimledger-versions` with the amd64 override | Harmless: `docker compose run` tries a registry pull of the `:dev-amd64` tag before it builds locally. Only seen with the local, uncommitted override of the amd64 check | 2026-10-10 version of `docs/evidence/ms2/run.log`, step 3 (git history, commit `c12effc`) |

## Build state

Tags are `claimledger-<name>:dev`. Native = `linux/arm64` (Docker Desktop on the team's Macs). Sizes are `docker images` on the owner's Mac: disk usage / content size; compare content size only (an image that was never run is not unpacked).

State after the **no-cache rebuild of 2026-10-18 19:50 EDT at commit `62d9ad3693329a6527fb3bd3e6dc352bcd6a6f94`** (a fresh local clone of branch `juyuanjuyuan/mlops-m2-01-close-out`, on top of `main` `8296c81`, 0 uncommitted files; owner's Mac, Docker Desktop 4.90.0, engine 29.7.2; `docker compose --profile full --profile tools build --no-cache`, exit 0 in 43 s; only the two digest-pinned base-image steps were cached), followed by `make run` (exit 0 in 23 s). Raw output: `docs/evidence/ms2/run.log`.

| Image | Run on the owner's Mac, 2026-10-18 (arm64) | Size | Other hosts |
|---|---|---|---|
| `claimledger-versions` | by `make versions` (helper), exit 0 | 219 MB / 47.6 MB | in every teammate's `make run` below |
| `claimledger-extract` | sample stack, Exited (0): "2000 ext_doc_v1 records, 5 companies, sha256 a7d6413c8d27 = manifest, schema v0 valid, ids unique; 368 scorable"; listed under `stages` in the api's `/version` | 967 MB / 225 MB | emilyyyliuu's Mac (arm64, Docker 29.8.0), M2-08.5 cold run 2026-10-18 at `73f784d` (`docs/evidence/ms2/cold_run_20261018/`): sample stack, Exited (0); ewu18's host (WSL2, Docker 29.6.2, **real `linux/amd64`**), 2026-10-19 at `9ce1a01` (`docs/evidence/ms2/amd64_run_20261019/`): sample stack, Exited (0), same replay line (234 MB content) |
| `claimledger-resolve` | sample stack, Exited (0): 2,000 records, verdicts fulfilled 202 / not_fulfilled 2 / indeterminate 1,796, scored 204 (122 distinct claims) | 950 MB / 222 MB | paranxia919's Mac (arm64), 2026-10-17 at `8c72ed1`; ewu18's host (WSL2, Docker 29.6.2, **real `linux/amd64`**), 2026-10-17 at `b3c321d` (same resolver code as `main`) and 2026-10-19 at `9ce1a01` (same verdict counts, 231 MB content); emilyyyliuu's Mac (arm64, Docker 29.8.0), 2026-10-18 at `5109759` and in the cold run at `73f784d` |
| `claimledger-predict` | sample stack, Exited (0): 100 development claims, 76 evaluated; `baselines_dev.parquet`, `metrics.json`, `report.md` | 950 MB / 222 MB | ewu18, real amd64, 2026-10-17 at `b3c321d` (970 MB / 231 MB) and 2026-10-19 at `9ce1a01` (same output line); emilyyyliuu, arm64, 2026-10-18 at `5109759` and in the cold run at `73f784d` |
| `claimledger-api` | sample stack, healthy; `/health` 200 on :9000 and through :3000; `/version` names `code_commit` `62d9ad3`; `/api/companies` and `/api/claims/<id>` 200 through nginx | 720 MB / 176 MB | emilyyyliuu, arm64, 2026-10-18 at `5109759` (the M2-07 version) and in the cold run at `73f784d`; ewu18's host (WSL2, Docker 29.6.2, **real `linux/amd64`**), 2026-10-19 at `9ce1a01` (`docs/evidence/ms2/amd64_run_20261019/`): the M2-07 version, healthy, `/version` `code_commit` `9ce1a01` with stages extract and resolve, claim `6da5f7e5122fd22a1cba#1` through nginx (FB FY2022Q1, fulfilled, actual 27908000000, 4 baselines), `uname -m` `x86_64` in the container (183 MB content) |
| `claimledger-frontend` | sample stack, healthy; `/` 200 (19,157 bytes) | 76 MB / 21.8 MB | emilyyyliuu, arm64, 2026-10-18 (page screenshot `docs/evidence/ms2/app.png`) and in the cold run at `73f784d` (`06-page.png`); ewu18's host (WSL2, Docker 29.6.2, **real `linux/amd64`**), 2026-10-19 at `9ce1a01` (`docs/evidence/ms2/amd64_run_20261019/`): the M2-07 page, healthy, `/` 200 (21.0 MB content) |
| `claimledger-ingest` | built only; last run in `make run-full` 2026-10-10 (`ingest-edgar --dry-run` and `ingest-market kenfrench --dry-run`, 0 failures) | 423 MB / 96.6 MB | emilyyyliuu's Mac (arm64, Docker 29.8.0), M2-08.5 cold run 2026-10-18 at `73f784d` (`docs/evidence/ms2/cold_run_20261018/`): built only (423 MB / 96.6 MB); ewu18's host (WSL2, Docker 29.6.2, **real `linux/amd64`**), 2026-10-19 at `9ce1a01` (`docs/evidence/ms2/amd64_run_20261019/`): built, `ingest_edgar.py --help` and `ingest_market.py --help` exit 0 without credentials (94.0 MB content). Not run with real arguments on any host but the owner's Mac |
| `claimledger-process` | built only; last run in `make run-full` 2026-10-10 (`process --stage all`, run id `proc_compose_dev`, `gates_failed: []`) | 1.04 GB / 241 MB | emilyyyliuu's Mac (arm64, Docker 29.8.0), M2-08.5 cold run 2026-10-18 at `73f784d` (`docs/evidence/ms2/cold_run_20261018/`): built only (1.04 GB / 241 MB); ewu18's host (WSL2, Docker 29.6.2, **real `linux/amd64`**), 2026-10-19 at `9ce1a01` (`docs/evidence/ms2/amd64_run_20261019/`): built, `--help` exit 0 without credentials, `pandas 3.0.6` and `pyarrow 25.0.1` import on `x86_64` (250 MB content). Not run with real arguments on any host but the owner's Mac |

Teammates' runs are from their work log entries: `docs/worklog/paranxia919/1017.md`, `docs/worklog/ewu18/1017.md`, `docs/worklog/emilyyyliuu/1018.md`, `docs/worklog/ewu18/1019.md`. The two second-host runs of all eight images: emilyyyliuu's Mac (arm64, 2026-10-18 cold run: all eight built, sample stack green) and ewu18's real amd64 host (2026-10-19: all eight built as `amd64`, sample stack green, ingest and process started with `--help`). The 2026-10-10 builds (six images, first green `make run`, the emulated amd64 sample stack) are in `docs/evidence/ms2/build_log.md` and in the 2026-10-10 version of `run.log` (git history, commit `c12effc`).
**Not run:** the extraction itself in a container (the `extract` image only replays the sample); ingest and process with real arguments on any host other than the owner's Mac (elsewhere: build, and `--help` on amd64); `make run-full` since 2026-10-10, and on amd64 or a second host; a run on a machine with only Docker and make (the M2-08.5 cold run had uv and gcloud installed).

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

## Known gaps (as of 2026-10-19)

- **The extraction itself is not containerized.** The `extract` image (2026-10-18, M2-01.3 option A, team decision) replays the committed `ext_doc_v1` sample: it checks the records' sha256 against `EXTRACTIONS.json`, schema v0 and unique ids, and makes no LLM call. `ext_doc_v1` was produced on teammates' hosts with `claude -p` (Claude Code CLI and each person's login); a container that re-runs it would need the CLI and credentials inside it (AGENTS.md section 6, item 6), so the full profile has no extract service. The replay was run on the owner's Mac only.
- **No clean-machine cold run** yet (M2-08.5). `docs/evidence/ms2/run.log` (2026-10-18) is a fresh local clone with a no-cache rebuild, but on the owner's Mac, which has uv and gcloud installed and already held the base images (so the base-image pull was not exercised).
- **amd64: sample stack and builds only.** On a real amd64 host (ewu18, WSL2, 2026-10-19 at `9ce1a01`, `docs/evidence/ms2/amd64_run_20261019/`) all eight images built as `amd64`, the whole sample stack ran green (extract replay, resolve, predict, the M2-07 api and frontend), and `ingest` and `process` started with `--help`. Not run on amd64: `make run-full`, i.e. ingest and process with real arguments. Assumption 4 of plan M2-01.
- **`ingest` and `process` have run with real arguments on the owner's Mac only.** They were built on two more hosts (emilyyyliuu's Mac, arm64, 2026-10-18; ewu18's amd64 host, 2026-10-19) and started with `--help` on the amd64 host; `make run-full` needs the raw cache, gcloud ADC and `SEC_USER_AGENT`, which only the owner's Mac has.
- **`make run-full` ran once (2026-10-10), with limits.** Both ingest services ran with `--dry-run` only (nothing written to the bucket), `process` ran the stages `clean`, `text`, `xbrl`, `qc` (no `upload`). Peak memory of `process`, measured afterwards in a separate run of the same image (`clean`, `text`, `xbrl`; not `qc`): at most about 1.1 GB of process memory, 5.2 GB with the file cache (`docs/evidence/ms2/process_memory.log`, `run_full_check.md`). Not run: `make run-full` on amd64, on another host, on a clean machine. The first attempt failed on a missing GCP project (see Troubleshooting).
- **No `ingest-edgar` dry run since the three filings were added to `raw/` (2026-10-10).** The repeated dry run before that (`--start 2016-01-01`, 17:18 EDT) reported `skipped_existing` 4059 and `would_create` 136 = 50 + 83 daily snapshots + 3 filings; after the addition it should report 4062 and 133, which is a prediction. Details: `docs/evidence/ms2/run_full_check.md`, `ingest_dryrun_rerun.log`, `raw_add_3_filings.log`.
- **A container run of `process` cannot record its git commit**: the `process` manifest of `proc_compose_dev` has empty `git_branch` and `git_commit` (the image has no `.git`); only `src_process_tree_sha256` identifies the code. Decision for `process`'s owner: pass the commit in as a build argument or an environment variable if run manifests must name a commit (the api already does: `GIT_COMMIT` build argument, `/version` `code_commit`).
- **The `DATA_VERSION` line of `process` names `processed:proc_20261002_r2` under `writes=`**, but a compose run writes a new run id (`proc_compose_dev`). `data_versions.yaml` is M2-02's file (`longtimenos`).
- **The sample is five companies** (the first five by rank; 2,000 extraction records, 204 scored rows, 76 development claims evaluated by `predict`). It does not exercise the t0-override path and holds rows up to t0 2026-07-31 (use the 2025-01-01 split before scoring or training on it).
- **Small observations from the 2026-10-18 run (not fixed here, api owner `emilyyyliuu`):** `/version` lists only `resolve` under `stages` (`predict` writes no `stage_status.json`); the api's structured request log drops the `#n` of a claim id (`"path": "/claims/6da5f7e5122fd22a1cba"` for `/claims/6da5f7e5122fd22a1cba%231`; the uvicorn access line has it).
