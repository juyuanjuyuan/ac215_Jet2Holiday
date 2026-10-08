# ac215_Jet2Holiday

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings and resolve
them against XBRL facts.

## Layout

```
AGENTS.md            rules for every agent and teammate (CLAUDE.md imports it)
skills/              task playbooks: plan-first, data stage, model experiment, service/deploy, verify, handoff
docs/                shared project memory
  STATUS.md          stage board, data-layer state, known data caveats, open decisions
  architecture.md    pipeline map and stage contracts
  plans/             README.md = roadmap for course milestones MS2-MS5; milestone2/ ... milestone5/ = detailed plans;
                     flat YYYY-MM-DD-*.md = one file per task, written before the work (the execution record)
  decisions/         ADRs
  requirements/      the project proposals
src/                 code, one directory per pipeline stage
  ingest/            SEC EDGAR -> GCS raw layer (ingest_edgar.py, rebuild_manifest.py)
  process/           raw -> cleaned text, sentence features, XBRL periods (the processed/ layer)
tests/               pytest tests, one directory per stage (tests/scripts/ covers the plan check)
scripts/             repo tooling (check_plan.py)
ingest_outputs/      reports, their scripts and the audit inputs src/process reads (selectively tracked, see .gitignore);
                     raw_cache/ and processed_local/ are large, local and rebuilt by code
data/                small versioned data files only, no code
  universe/          2015-12-31 Nasdaq top-50 company universe (universe_ingest.csv is the ingest input)
.github/             PR template and the plan-check workflow
```

Filings themselves live in GCS (`claimledger` bucket), not in this repo; see `src/ingest/README.md`.

## Working on this repo (people and agents)

Several people work on different stages from different machines, each with their own AI agent. The repo is the only shared memory.
Read `AGENTS.md` first. In short: read `docs/STATUS.md` and the roadmap `docs/plans/README.md`, write a plan in `docs/plans/` **before** changing anything outside `docs/`,
work on a branch `<handle>/<stage>-<slug>`, verify, close the plan with its Outcome and Handoff, and open a PR.
The `plan-check` workflow fails a PR that changes code, config or data without a valid plan file. Run it locally with
`python scripts/check_plan.py --base origin/main`.
