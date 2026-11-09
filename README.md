# ac215_Jet2Holiday

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings and resolve
them against XBRL facts.

## Architecture

![Claim Ledger architecture: data, models, product and operations layers](docs/design/architecture.png)

Four layers: **data** (ingest SEC filings into the write-once `raw/` layer, process them into `processed/<run id>`), **models**
(LLM few-shot extractor -> resolver against first-reported XBRL -> label store -> outcome predictor, with the baselines used for evaluation only),
**product** (API and web app, track records, selection correction, explanation; trading test and recommendation are research-only extensions),
and **operations** (incremental updates, retraining on Vertex AI, a promotion gate, serving on Cloud Run and later GKE, CI/CD).
Source: [`docs/design/architecture.pdf`](docs/design/architecture.pdf). The status dots are a snapshot taken when the diagram was added
(2026-10-28); the current state of each stage is in [`docs/STATUS.md`](docs/STATUS.md), and the stage contracts are in
[`docs/architecture.md`](docs/architecture.md).

## Layout

```
AGENTS.md            rules for every agent and teammate (CLAUDE.md imports it)
skills/              task playbooks: log-first (plan-first), data stage, model experiment, service/deploy, verify, handoff
docs/                shared project memory
  STATUS.md          stage board, data-layer state, known data caveats, open decisions
  architecture.md    pipeline map and stage contracts
  plans/             only plans: README.md = roadmap for course milestones MS2-MS5; milestone2/ ... milestone5/ = detailed plans
  worklog/           what was done: <handle>/MMDD.md = one directory per person, one file per day, one entry per task
  decisions/         ADRs
  requirements/      the project proposals
src/                 code, one directory per pipeline stage
  ingest/            SEC EDGAR -> GCS raw layer (ingest_edgar.py, rebuild_manifest.py)
  process/           raw -> cleaned text, sentence features, XBRL periods (the processed/ layer)
  resolve/           SKELETON (M2-01): reads the sample tables, resolves nothing; the resolver is M2-06
  predict/           uv project only (M2-01); the outcome baseline is M2-09
  api/               SKELETON (M2-01): FastAPI /health and /version; the endpoints are M2-07
  frontend/          SKELETON (M2-01): nginx placeholder page that calls the API
tests/               pytest tests, one directory per stage (tests/scripts/ covers the work log check)
scripts/             repo tooling (check_worklog.py, data_version_line.py, make_sample.py)
docker-compose.yml   the pipeline as containers; Makefile = `make run` (M2-01); deploy/ = container entrypoint wrapper and a helper image
ingest_outputs/      reports, their scripts and the audit inputs src/process reads (selectively tracked, see .gitignore);
                     raw_cache/ and processed_local/ are large, local and rebuilt by code
data/                small versioned data files only, no code
  universe/          2015-12-31 Nasdaq top-50 company universe (universe_ingest.csv is the ingest input)
.github/             PR template and the worklog-check workflow
```

Filings themselves live in GCS (`claimledger` bucket), not in this repo; see `src/ingest/README.md`.

## Run the pipeline (Milestone 2)

```bash
make run     # needs only Docker and make: extract (replay) -> resolve -> predict -> api :9000 -> frontend :3000
make down
```

As of 2026-10-18 all eight images are built and `make run` ran green from a fresh local clone after a no-cache rebuild on the owner's Mac (`docs/evidence/ms2/run.log`), and on teammates' Macs and one real `linux/amd64` host; one claim is traced from its sentence to the API response in `docs/evidence/ms2/sample_trace.md`. It was **not** run on a clean machine (M2-08.5), and the extraction itself does not run in a container: it ran on the team's hosts through the Claude Code CLI, and the `extract` container only checks the committed sample of its output. `make run-full` (owner's Mac, needs credentials, `SEC_USER_AGENT` and the raw cache) ran once, on 2026-10-10: ingest as `--dry-run`, `process` reproduced `proc_20261002_r2` (`docs/evidence/ms2/run_full_check.md`). The committed sample `data/sample/` is the first five companies of `proc_20261002_r2` (7.5 MB) and their `ext_doc_v1` extraction records.
What exists, the build state and the data version each container uses: `docs/pipeline.md`. Setting up a machine: `docs/setup.md`.

## Train the outcome predictor (Milestone 3)
Vertex AI custom job and pipeline (prepare -> train -> evaluate -> export), W&B tracking, and how to reproduce a training run:
`deploy/vertex/README.md`.

## Working on this repo (people and agents)

Several people work on different stages from different machines, each with their own AI agent. The repo is the only shared memory.
Read `AGENTS.md` first. In short: read `docs/STATUS.md` and the roadmap `docs/plans/README.md`, add an entry to your own day file `docs/worklog/<handle>/MMDD.md`
(Goal, Plan, Verification) **before** changing anything outside `docs/`, work on a branch `<handle>/<stage>-<slug>`, verify, finish the entry with its Outcome and Handoff,
and open a PR. One person, one directory, one file per day; same-day updates go in the same file (`docs/worklog/README.md`).
The `worklog-check` workflow fails a PR that changes code, config or data without a valid entry in the author's own directory. Run it locally with
`python scripts/check_worklog.py --base origin/main --branch <your-branch>`.
