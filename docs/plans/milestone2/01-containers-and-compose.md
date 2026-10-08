---
title: Containerize every pipeline component and run the pipeline with one command
plan_id: M2-01
milestone: 2
stage: mlops
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-02]
course_reqs: [C2.2, C2.3]
proposal_refs: ["team proposal MS2: one-command containerized pipeline with data versioning; app skeleton", "detailed proposal MS2: ingestion containers"]
created: 2026-10-08
updated: 2026-10-08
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

## Current state (as of 2026-10-08)
- `src/ingest/` has `pyproject.toml` and `uv.lock` (and a stale `requirements.txt`) but **no Dockerfile**. `src/process/` has `Dockerfile`, `pyproject.toml`, `uv.lock`; the Dockerfile **has never been built** ("no Docker on the dev machine", `src/process/README.md`).
- `src/extract`, `src/resolve`, `src/api`, `src/frontend` do not exist.
- `src.process` has no company-subset flag; it stops if `data/universe/universe.csv`, the six `AUDIT_FILES` under `ingest_outputs/audit/` or the raw cache are missing (`src/process/common.py`). The six files are untracked on `main` pending PR #4; the owner decided D9 in ADR-0001. A full run reads the 7.8 GB local raw cache and takes about 100 s once the cache exists (`fetch_raw` pulls it from the bucket once).
- `gcloud` and `uv` are installed on the owner's machine; `docker` and `gh` are not.
- The root has no `Makefile` or `docker-compose.yml`.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-01.1 | Inventory every container: name, entrypoint, inputs, outputs, uv project path, data version variable, profile (`sample` / `full`) | table in `docs/pipeline.md` (new) | none | todo |
| M2-01.2 | uv per container: keep `src/ingest` and `src/process` projects; create `src/extract`, `src/resolve`, `src/api` projects with `uv.lock`; remove or mark `src/ingest/requirements.txt` as stale (owner of ingest decides) | `pyproject.toml` + `uv.lock` per stage; `uv sync --frozen` passes in each | none | todo |
| M2-01.3 | One Dockerfile per container, built from the repo root, `uv sync --frozen`, credentials and large inputs mounted not baked in (copy the `src/process/Dockerfile` pattern). `frontend` = static files behind nginx for MS2 | `src/<stage>/Dockerfile` (+ `Dockerfile.dockerignore`) | none | todo |
| M2-01.4 | Sample slice per decision D3. **Variant A:** `data/sample/raw/` (2-3 companies, a few 10-K/10-Q/8-K, matching companyfacts) so `process` runs for real; needs a minimal `process` change (input root / CIK filter flag) and a separate `config/expectations_sample.yaml`; the production `expectations.yaml` is not edited. **Variant B:** `data/sample/processed/` (parquet subset of `proc_20261002_r2` for the same companies) and the `process` container runs only in the `full` profile | `data/sample/` (< 5 MB) + the build script `scripts/make_sample.py` | none (reads the local raw cache; no bucket write) | todo |
| M2-01.5 | `docker-compose.yml` with profiles `sample` (default; no credentials, no network) and `full` (needs mounted ADC and the raw cache); batch stages as one-shot services chained with `depends_on: condition: service_completed_successfully`; api and frontend long-running with health checks; `Makefile` targets `run`, `down`, `logs`, `test`, `clean` | `docker-compose.yml`, `Makefile` | none | todo |
| M2-01.6 | Build and run every image on a **real Docker host** (teammate with Docker Desktop, or the VM from M2-03); fix what breaks (the process Dockerfile has never been executed); record image tags, sizes, build date, commit | build log in `docs/evidence/ms2/` and the table in `docs/pipeline.md` | spend only if the VM is used (D10) | todo |
| M2-01.7 | Determinism in containers: two consecutive `make run` give byte-identical process/resolve outputs (`--compare-with` for process; hash for the rest) | a test or a make target `check-determinism` | none | todo |
| M2-01.8 | Evidence: trimmed run log; one sample trace from a source sentence to its proposition and verdict | `docs/evidence/ms2/run.log`, `docs/evidence/ms2/sample_trace.md` | none | todo |
| M2-01.9 | Docs: `docs/pipeline.md` (DAG, run, troubleshooting), root README "Run the pipeline", each stage README's Docker section updated. Say "built <date> at <commit>" only for images that were really built | docs | none | todo |

## Acceptance
Fill in the actual output when done.
- Clean clone on a machine with only Docker and make: `make run` exits 0. `docker compose ps` shows api and frontend healthy. `curl -s localhost:9000/health` returns OK; the frontend answers on `localhost:3000`.
- Sample artifact exists and traces: sentence id -> proposition -> verdict -> API response.
- `make check-determinism` passes.
- `uv sync --frozen --project src/<stage>` succeeds for every stage; `uv run --project src/<stage> pytest tests/<stage> -q` per stage with skipped counts quoted.
- The README states which images were built and run, and which were not.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | `process` cannot take a subset today | `grep -n add_argument src/process/run.py` (verified 2026-10-08: no subset flag) |
| 2 | The six audit files are required and untracked | `git ls-files ingest_outputs/audit` (empty on `main`); `src/process/common.py` `AUDIT_FILES` |
| 3 | `python -m src.ingest.ingest_edgar` works as a container entrypoint (no `__init__.py` in `src/` or `src/ingest/`) | build the image and run `--help` |
| 4 | A sample fits in 5 MB and still exercises the t0-override path and an 8-K with `EX-99.1` | pick CIKs from `src/process/config/t0_overrides.yaml`; measure the size |
| 5 | Teammates on Apple Silicon and the VM on amd64 both build | build with `--platform linux/amd64` on both |
| 6 | Python 3.13 base image is compatible with `requires-python >= 3.12` and with pyarrow/pandas wheels | the build itself |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Sample strategy (D3) | A real raw sample through `process`; B processed sample | A if M2-01.4 lands by 10-13, else B | A touches the process stage (its owner must agree); B is honest but starts the chain later |
| Audit files (D9) | share after redaction; keep local; share as-is in private repo | share as-is in the private repository (ADR-0001; PR #4) | after merge, the audit inputs are reproducible; new SEC request scripts must read the contact from an environment variable |
| Compose vs Makefile only | compose + thin Makefile; Makefile only | compose + Makefile | the course accepts either; compose gives health checks and ordering |
| Frontend base image | nginx static; node dev server | nginx static | React comes in M4-06 |
| `ingest` in the `sample` profile | fixture loader only; real `--dry-run` | fixture loader | `--dry-run` calls sec.gov (reads only, rate limited) and makes the demo network-dependent; keep it in `full` |

## Risks and fallbacks
- A first-ever Docker build of `process` may fail on dependency or path issues. Fallback: build and fix on the VM early (by 10-13), not on the last day.
- Variant A may expand into a refactor of `process`. Time-box M2-01.4 to 2 days; if not done, switch to B and say so in the README.
- Image size from pandas/pyarrow/lxml is modest; torch for FinBERT (M2-05) is not: use a separate `extract` image and keep it out of `sample` if the build takes too long (fallback: baseline results shipped as an artifact and only the scoring step in compose).
- Bucket credentials must never end up in an image or in the repo (AGENTS.md section 3).

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-08 | juyuan (owner) | modify | D9 decided in ADR-0001: share the existing whitelist as-is in the private repository; keep ignored local data excluded. |
| | | | |
