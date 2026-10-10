---
title: Containerize every pipeline component and run the pipeline with one command
plan_id: M2-01
milestone: 2
stage: mlops
status: in-progress
owner: juyuan
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-02]
course_reqs: [C2.2, C2.3]
proposal_refs: ["team proposal MS2: one-command containerized pipeline with data versioning; app skeleton", "detailed proposal MS2: ingestion containers"]
created: 2026-10-08
updated: 2026-10-10
---

# M2-01 Containers and one-command compose

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

`make run` on a clean clone, on a machine with only Docker and make, builds and runs every component on a small committed sample and leaves a traceable sample input -> output artifact, a running API and a running skeleton UI.
Each component has its own Dockerfile, `pyproject.toml` and `uv.lock`. Evidence is logs plus the artifact.

## Requirement trace

- C2.2: containerize each component; Dockerfiles and build instructions; `pyproject.toml` (uv) per container; compose or scripts; run docs; logs and a sample input -> output artifact.
- C2.3: one command (`docker compose up` or `make run`).
- Project: "ingestion + baseline track: one-command containerized pipeline with data versioning; app skeleton" (team proposal MS2). Skills: `skills/2-data-stage.md` 2.6, `skills/4-service-and-deploy.md` 4.3.

## Current state (as of 2026-10-10)

Written 2026-10-10 in the cloud session of [the work log entry](../../worklog/juyuan/1010.md) (no Docker engine there: nothing was built or run in that session, only `docker compose config`, `make -n`, the unit tests and `uv sync --frozen` ran; the builds and runs on the owner's Mac that followed are in the task rows below and in [`docs/pipeline.md`](../../pipeline.md) "Build state"):
- uv projects with `uv.lock` for `src/resolve`, `src/api` and `src/predict` (project only); `src/ingest/requirements.txt` deleted. `src/extract` is **not** created here: it is owned by `longtimenos` and sits on `origin/longtimenos/extract-m2-05-baseline-models`.
- Dockerfiles for ingest (one image, two scripts), resolve, api, frontend (nginx); `deploy/entrypoint.sh` prints the `DATA_VERSION` line; the process Dockerfile uses it too. `docker-compose.yml` and `Makefile` exist.
- `scripts/make_sample.py` (first five included companies by rank) ran on the owner's Mac on 2026-10-10 against `proc_20261002_r2`: `data/sample/` is committed (7.5 MB, 6 files: 432 filings = 54 10-K + 161 10-Q + 217 8-K, 149,254 sentences, 582 `fin_periods`; tree hash `fa88066a500d`), registered as layer `sample` in `data_versions.yaml`.
- resolve, api and frontend are skeletons (M2-06, M2-07, M2-09 have no owners): the end-to-end trace of M2-01.7 cannot be produced from this chain yet.

As of 2026-10-08 (the starting point):

- `src/ingest/` has `pyproject.toml` and `uv.lock` (and a stale `requirements.txt`) but **no Dockerfile**. `src/process/` has `Dockerfile`, `pyproject.toml`, `uv.lock`; the Dockerfile **has never been built** ("no Docker on the dev machine", `src/process/README.md`).
- `src/extract`, `src/resolve`, `src/api`, `src/frontend` do not exist.
- `src.process` has no company-subset flag; it stops if `data/universe/universe.csv`, the six `AUDIT_FILES` under `ingest_outputs/audit/` or the raw cache (including `ingest_outputs/raw_cache/_inventory_raw.jsonl`, 3.6 MB, gitignored) are missing (`src/process/common.py`). The six audit files are tracked on `main` since PR #4 (ADR-0001); the raw cache is not, so the `process` container can only run in the `full` profile. A full run reads the 7.8 GB local raw cache and takes about 100 s once the cache exists (`fetch_raw` pulls it from the bucket once). Its `qc` stage also downloads `pilot/` from GCS (gate D2) and expects the full-universe counts in `config/expectations.yaml`.
- `gcloud` and `uv` are installed on the owner's machine; Docker Desktop 4.90.0 is installed there and its engine runs since 2026-10-09 (`docker version` shows a Server section; it did not start on 2026-10-08, see M2-03); `gh` is not installed.
- The root has no `Makefile` or `docker-compose.yml`.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-01.1 | Inventory every container: name, entrypoint, inputs, outputs, uv project path, data version variable, profile (`sample` / `full`) | table in `docs/pipeline.md` (new) | none | done 2026-10-10: [`docs/pipeline.md`](../../pipeline.md) "Container inventory" |
| M2-01.2 | uv per container: keep `src/ingest` and `src/process` projects; create `src/extract`, `src/resolve`, `src/predict` (M2-09 inference/evaluation) and `src/api` projects with `uv.lock`; remove or mark `src/ingest/requirements.txt` as stale (owner of ingest decides) | `pyproject.toml` + `uv.lock` per stage; `uv sync --frozen` passes in each | none | done for the stages M2-01 owns, 2026-10-10: `resolve`, `api`, `predict` (project only) created and locked with uv 0.12.5, `uv sync --frozen` passes for ingest, process, resolve, api, predict; `requirements.txt` deleted; `src/extract` stays with `longtimenos` |
| M2-01.3 | One Dockerfile per container, built from the repo root, `uv sync --frozen`, credentials and large inputs mounted not baked in (copy the `src/process/Dockerfile` pattern). `frontend` = static files behind nginx for MS2 | `src/<stage>/Dockerfile` (+ `Dockerfile.dockerignore`) | none | partial 2026-10-10: ingest, resolve, api, frontend written, process updated (entrypoint wrapper); all five built on the owner's Mac (see M2-01.6); extract's Dockerfile arrives with M2-05, predict's with M2-09 |
| M2-01.4 | Sample slice (D3 = B): `data/sample/processed/`, a parquet subset of `proc_20261002_r2` for 2-3 companies (include one of the nine t0-override CIKs and an 8-K with an `EX-99.*` exhibit), built by a script from the local copy of r2. The `process` container does not run on the sample; it runs only in the `full` profile. Measure the size first and keep the sample small enough to commit | `data/sample/` + the build script `scripts/make_sample.py` | none (reads the local r2; no bucket write) | done 2026-10-10: script and offline tests (4 passed), run on the owner's Mac, `data/sample/` committed, `sample` layer set in `data_versions.yaml`. Companies: the first five by rank (AAPL, GOOG, MSFT, AMZN, FB), owner's choice; none is a t0-override CIK. Content checked: all 217 8-Ks carry `EX-99.*` documents; 72 tier-3 sentences, of which 12 mention revenue (MSFT 1, FB 8, GOOG 3; AAPL and AMZN none), t0 2019-04-24 to 2023-10-25; all 582 `fin_periods` are `ok` with a first-reported revenue and none is `revenue_concept_suspect`; every one of the 12 has a later reported quarter in the sample. Rows reach t0 2026-07-31, so scoring or training on the sample applies the 2025-01-01 split |
| M2-01.5 | `docker-compose.yml` with profiles `sample` (default; no credentials, no network) and `full` (needs mounted ADC and the raw cache); batch stages as one-shot services chained with `depends_on: condition: service_completed_successfully`; api and frontend long-running with health checks; `Makefile` targets `run`, `down`, `logs`, `test`, `clean` | `docker-compose.yml`, `Makefile` | none | done 2026-10-10 for the sample profile: `make run` on the owner's Mac (not a clean clone: uv and gcloud are installed there) builds `versions`, `resolve`, `api`, `frontend`, runs `resolve` to exit, and ends with `api` and `frontend` healthy (the first attempt failed on the frontend health check, fixed by using `127.0.0.1`); `up --wait` accepts the one-shot service. **Not run:** `make run-full`, the clean-clone cold run (M2-08.5). The extract service is a commented block until its branch merges |
| M2-01.6 | Build and run every image on a **real Docker host** (Docker Desktop on the owner's Mac; a teammate's machine is the second host); fix what breaks (the process Dockerfile has never been executed); record image tags, sizes, build date, commit | build log in `docs/evidence/ms2/` and the table in `docs/pipeline.md` | none | partial 2026-10-10: `versions`, `resolve`, `api`, `frontend` built and run on the owner's Mac (native arm64). `ingest` and `process` were deferred by the owner in the morning and built the same day once it was clear an image needs no industry or stock data: both built natively and started with `--help` only (directly, and through compose with their `DATA_VERSION` line; exit 0), so the `src/process/Dockerfile` has now been executed once. One `linux/amd64` build of ingest, process, resolve, api and frontend: built; run for ingest and process (`--help`) and api (`/health` ok) under emulation. Tags, sizes, dates and commit are in the `docs/pipeline.md` table. **Not done:** `make run-full` (nothing inside the ingest or process containers has run: no sec.gov dry run, no `process` run on the raw cache, memory unmeasured); a build on the second host; the amd64 stack as compose or on a real amd64 host; the build log under `docs/evidence/ms2/` |
| M2-01.7 | Evidence: trimmed run log; one sample trace from a source sentence to its proposition, an LLM outcome prediction, and the XBRL realized label/verdict used by the scorer | `docs/evidence/ms2/run.log`, `docs/evidence/ms2/sample_trace.md` | none | partial 2026-10-10: `sample_trace.md` written (one FB guidance sentence to its later first-reported revenue; links 2, 3, 5 and 6 are named as missing); `run.log` to be captured from a clean `make run` |
| M2-01.8 | Docs: `docs/pipeline.md` (DAG, run, troubleshooting), root README "Run the pipeline", each stage README's Docker section updated. Say "built <date> at <commit>" only for images that were really built | docs | none | partial 2026-10-10: pipeline.md (inventory, DAG, run, build state, known gaps), root README, `docs/setup.md` section 5; the ingest, process and resolve READMEs now state what was built and run (predict has no container); the troubleshooting section is still to write (the only failure so far, the frontend health check on `localhost` fixed by `127.0.0.1`, is a candidate entry) |

## Acceptance

Fill in the actual output when done.
- Clean clone on a machine with only Docker and make: `make run` exits 0. `docker compose ps` shows api and frontend healthy. `curl -s localhost:9000/health` returns OK; the frontend answers on `localhost:3000`.
- Sample artifact traces sentence id -> proposition -> outcome prediction -> later XBRL realized label/verdict -> API response. The no-network sample replays versioned LLM caches; full mode explicitly opts into credentialed API calls under D5.
- `uv sync --frozen --project src/<stage>` succeeds for every stage; `uv run --project src/<stage> pytest tests/<stage> -q` per stage with skipped counts quoted.
- The README states which images were built and run, and which were not.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The six audit files are required; they are tracked on `main` since PR #4 | `git ls-files ingest_outputs/audit` (6 inputs among 58 tracked files under `ingest_outputs/`, verified 2026-10-08); `src/process/common.py` `AUDIT_FILES` |
| 2 | `python -m src.ingest.ingest_edgar` works as a container entrypoint (no `__init__.py` in `src/` or `src/ingest/`) | build the image and run `--help` |
| 3 | A processed sample for the first five companies by rank is small enough to commit (`make_sample.py --max-mb`, default 50) and contains 8-Ks with an `EX-99.*` exhibit. It does **not** exercise the t0-override path (none of the five is an override CIK; changed by the owner 2026-10-10) | run `scripts/make_sample.py --out /tmp/sample_probe` on the Mac and read the per-table sizes and `filings_by_form` |
| 4 | Apple Silicon (arm64) and amd64 both build | build once with `--platform linux/amd64` as well as the native platform. All team machines are arm64 Macs, but the owner plans a GCP server after MS2 and most GCE machine types are amd64, so an arm64-only image would fail there (owner, 2026-10-09); run the amd64 image once |
| 5 | Python 3.13 base image is compatible with `requires-python >= 3.12` and with pyarrow/pandas wheels | the build itself |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Sample strategy (D3) | A real raw sample through `process`; B processed sample | B (ADR-0002); the first five companies by rank | `process` runs only in the `full` profile; the sample profile starts at the processed layer |
| Audit files (D9) | share after redaction; keep local; share as-is in private repo | share as-is in the private repository (ADR-0001; PR #4) | after merge, the audit inputs are reproducible; new SEC request scripts must read the contact from an environment variable |
| Compose vs Makefile only | compose + thin Makefile; Makefile only | compose + Makefile | the course accepts either; compose gives health checks and ordering |
| Frontend base image | nginx static; node dev server | nginx static | React comes in M4-06 |
| `ingest` in the `sample` profile | fixture loader only; real `--dry-run` | fixture loader | `--dry-run` calls sec.gov (reads only, rate limited) and makes the demo network-dependent; keep it in `full` |

## Risks and fallbacks

- A first-ever Docker build of `process` may fail on dependency or path issues. Fallback: build and fix early on Docker Desktop (by 10-13), not on the last day.
- The sample is built from the local copy of r2: whoever rebuilds it needs that copy (or `python -m src.process.fetch_raw` plus a rerun, which is long). Commit the sample and record its tree hash so nobody has to.
- Image size from pandas/pyarrow/lxml is modest; torch for FinBERT (M2-05) is not: use a separate `extract` image and keep it out of `sample` if the build takes too long (fallback: baseline results shipped as an artifact and only the scoring step in compose).
- Bucket credentials must never end up in an image or in the repo (AGENTS.md section 3).

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-08 | juyuan (owner) | modify | D9 decided in ADR-0001: share the existing whitelist as-is in the private repository; keep ignored local data excluded. |
| 2026-10-10 | juyuan (owner), with the agent of the work log entry | modify | Followed with changes: (1) sample = the first five included companies by rank instead of 2-3 chosen to include a t0-override CIK (known gap, assumption 3). (2) The `DATA_VERSION` env file is generated inside a helper container (`make versions`), not with host Python, so "only Docker and make" holds. (3) `ingest-*` run with `--dry-run` only in compose; `process` uses its own new run id and never the `upload` stage. (4) `ingest_market.py` runs as a script (its sibling import breaks `python -m`); `data_versions.yaml` entrypoints corrected. (5) No `src/extract` here: owner `longtimenos`. (6) The `sample` profile has no ingest container: the sample starts at the processed layer, so the fixture loader the plan proposed was not needed. Ports 9000 (api) and 3000 (frontend, nginx static) as in the plan. |
| 2026-10-10 | juyuan (owner) | modify | Building the `ingest` and `process` images is deferred: the industry and stock data are not all there yet. The exit-checklist item "every container has a Dockerfile built" therefore stays open as a written gap (`docs/pipeline.md`, "Known gaps"); the owner can bring it back before the 2026-10-13 checkpoint. |
| 2026-10-10 | juyuan (owner) | modify | The deferral above is reversed the same day: an image needs none of the industry or stock data (`src/process` does not read CRSP or Ken French; compose runs `ingest-market` as `kenfrench --dry-run` only), so only `make run-full` itself depends on local data and credentials. `ingest` and `process` were built and started with `--help`, plus one amd64 build of five images (M2-01.6, [work log](../../worklog/juyuan/1010.md)). The exit-checklist item "every container has a Dockerfile built" can be ticked for the six images that exist; `extract` and `predict` have no Dockerfile on `main`. |
| | | | |
