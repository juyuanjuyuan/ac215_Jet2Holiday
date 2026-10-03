---
title: Add a remote multi-agent collaboration framework (AGENTS.md, skills, docs/plans, PR check)
owner: juyuan
agent: claude-code
stage: infra
status: done
branch: (not created; changes left uncommitted in the working tree on universe-2015-nasdaq-top50)
created: 2026-10-03
updated: 2026-10-03
related: []
---

# Add a remote multi-agent collaboration framework

## Goal
Teammates (5 authors) each run their own AI agent on their own machine. Make the GitHub repo the only shared memory so
those agents can work on different pipeline stages without stepping on each other, by adapting the
`juyuanjuyuan/Production-Workflow` framework to Claim Ledger. New hard rule from the owner: every task starts by
writing a plan file in `docs/plans/`, which is kept as the record of that task.

## Context read
- Reference repo `Production-Workflow` (AGENTS.md, README, 6 skills). Written for to-B business software: Electron
  delivery, dual database, same-origin SPA, `constraints/` from clients, a strictly sequential 6-phase waterfall.
- Both pasted proposals (a detailed 2026-09-24 draft and a 5-author team version). They agree on scope, data rules and
  evaluation protocol; they differ on tooling (DVC/vLLM/GKE vs Vertex AI/W&B/Cloud Run) and on whether the
  trading-strategy test is core or an extension goal.
- Repo state: `src/ingest`, `src/process` (uncommitted), `data/universe`, `tests/process` (68 tests pass with
  `uv run --project src/process pytest tests/process -q`). `gh` is not installed. (Correction 2026-10-03: this line first said "`main` is 2 commits behind this branch";
  that was the stale **local** `main`. `origin/main` is at `f206be6`, identical to this branch.)
- Local-only state that teammates cannot see: gitignored `ingest_outputs/` (audit, reports, raw cache) and the owner's
  agent memory (processed-layer run id, data caveats, open decisions).

## Scope and non-goals
- In scope: `AGENTS.md`, `CLAUDE.md`, `skills/`, `docs/` skeleton (plans, decisions, STATUS, architecture, requirements),
  PR template, a PR check that enforces "code change => plan file", `.gitignore` secret guards, README layout update.
- Kept from the reference: docs-first, ask-before-assuming red lines, small verified steps, handoff state, release gate.
- Dropped as not applicable: Electron/desktop rules, dual-database parity, SPA catch-all, `constraints/`, client-brief,
  the 6-phase waterfall (stages here run in parallel, one owner each), per-change changelog (plans carry that history).
- Not doing: committing or pushing anything, changing GitHub settings (branch protection), scaffolding empty stage
  directories, a Claude Code hook that blocks edits (the CI check is the enforcement; a hook is a possible follow-up).

## Plan
1. Write this plan and `docs/plans/TEMPLATE.md` first (done).
2. `AGENTS.md` (rules, collaboration protocol, project invariants, ask-first list) and `CLAUDE.md` (imports AGENTS.md).
3. `skills/1..6`: plan-first, data-stage, model-experiment, service-deploy, verify, handoff-and-pr.
4. `docs/README.md`, `docs/STATUS.md` (seeded from verified repo files and the owner's notes, with as-of dates),
   `docs/architecture.md`, `docs/decisions/TEMPLATE.md`, `docs/requirements/` (both proposals, no author emails).
5. `.github/pull_request_template.md`, `scripts/check_plan.py` + `tests/scripts/`, `.github/workflows/plan-check.yml`.
6. Update `README.md` layout, append secret patterns to `.gitignore`.
7. Verify (below), then fill Outcome and Handoff.

## Verification
- `scripts/check_plan.py` unit tests pass (`pytest tests/scripts`).
- Script negative test: a simulated PR touching `src/` with no plan file exits non-zero; with a valid plan exits 0;
  a doc-only PR exits 0.
- The existing suite still passes: `uv run --project src/process pytest tests/process -q` (68 passed before this task).
- Workflow YAML parses. It cannot be run here: it only runs on GitHub once pushed.
- Every path mentioned in AGENTS.md / skills exists or is explicitly marked "proposed".

## Risks and open questions
- Language: repo files are written in English (matches README, code, and the course deliverables). Say if the team wants Chinese.
- Two proposal versions conflict on tooling; recorded in `docs/requirements/README.md` as needing a team decision.
- Teammates' ownership of stages is unknown; STATUS.md leaves it TBD rather than guessing.
- The CI check only protects `main` if branch protection requires it. That is a GitHub setting for the owner to turn on.

## Progress log
- 2026-10-03  Plan written; starting with AGENTS.md.
- 2026-10-03  Found while reading the repo: committed `ingest_edgar.py` is v0.2 but `raw/` was produced by uncommitted v0.3;
  `tests/process/test_run_outputs.py` skips on machines without a local processed run. Both recorded in STATUS / AGENTS.md.
- 2026-10-03  All files written; verification below run; plan closed.
- 2026-10-03  Correction while recording the unpushed work (`2026-10-03-juyuan-record-unpushed-work.md`): the "main is 2 commits behind" statement was about the stale local `main`; `origin/main` is current. Context read and Handoff item 2 fixed.

## Outcome
Created (all uncommitted, in the working tree of `universe-2015-nasdaq-top50`):
- `AGENTS.md`, `CLAUDE.md` (imports AGENTS.md).
- `skills/1-plan-first.md`, `2-data-stage.md`, `3-model-experiment.md`, `4-service-and-deploy.md`, `5-verify.md`, `6-handoff-and-pr.md`.
- `docs/README.md`, `docs/STATUS.md`, `docs/architecture.md`, `docs/plans/TEMPLATE.md`, this plan, `docs/decisions/TEMPLATE.md`,
  `docs/requirements/{README.md, proposal-detailed-2026-09-24.md, proposal-team-5-authors.md}`.
- `.github/pull_request_template.md`, `.github/workflows/plan-check.yml`, `scripts/check_plan.py`, `tests/scripts/test_check_plan.py`.
- Edited: `README.md` (layout and working agreement), `.gitignore` (appended secret and per-machine config patterns).

Verified (on this machine):
- `uv run --project src/process pytest tests/scripts -q`: 21 passed.
- `uv run --project src/process pytest tests -q`: 89 passed (68 existing + 21 new), no skips because a local processed run exists here.
- `check_plan.py --base main` in a scratch git repo: code with no plan exits 1; code plus this plan exits 0; doc-only change exits 0;
  plan without `## Verification` exits 1; `status: done` with `_TBD_` Outcome exits 1; plan added then deleted in the same PR exits 1.
- `plan-check.yml` parses as YAML; no tracked file is hit by the new `.gitignore` patterns; every path cited in the docs exists,
  except `src/api`, `src/extract`, `src/predict`, `src/resolve`, which the docs label as proposed/not created.

NOT verified or not done:
- The workflow has never run on GitHub (it only runs on a PR once pushed). Its `git diff origin/<base>...HEAD` logic was only exercised locally.
- No other person's agent has tried to follow AGENTS.md yet.
- `docs/STATUS.md` data-layer counts and caveats were copied from the owner's local notes of 2026-09-29 and 2026-10-02; I did not re-query the bucket (`gcloud`) today.
- Nothing committed or pushed; no GitHub settings changed.

## Handoff
Read first: `AGENTS.md`, then `docs/STATUS.md`. Actions for the owner, in order:
1. Review, then commit. Keep two commits apart: the framework (`AGENTS.md CLAUDE.md skills docs .github scripts tests/scripts README.md .gitignore`)
   and the process-layer work that was already uncommitted (`src/process`, `tests/process`, `src/ingest/ingest_edgar.py`). Committing `ingest_edgar.py`
   closes the v0.3 provenance gap listed in STATUS; then update that STATUS row and the "not committed" notes.
2. ~~`main` is 2 commits behind `universe-2015-nasdaq-top50`; merge it through a PR.~~ **Wrong, corrected 2026-10-03:** `origin/main` already equals this branch (`f206be6`); only the owner's local `main` is stale.
   Do not `git switch main` with uncommitted changes (the stale local `main` has a different `src/ingest` layout). Branch from the current `HEAD`, which equals `origin/main`
   (for example `git switch -c juyuan/infra-agent-workflow`), and fast-forward the local `main` separately with `git fetch origin main:main`.
3. After the first PR has run `plan-check`, turn on branch protection for `main` in GitHub (require a PR and the `plan-check` check); the workflow cannot protect `main` on its own.
4. Tell teammates to point their agents at `AGENTS.md` (Claude Code reads `CLAUDE.md`, which imports it) and to fill the Owner column in `docs/STATUS.md`.
5. Team decisions waiting: which proposal version governs tooling (table in `docs/requirements/README.md`), and the five open data decisions in STATUS (record as ADRs).
6. Make the process layer reproducible for others: decide where the gitignored audit artifacts and reports live. **Resolved 2026-10-03:** shared through git with a `.gitignore` whitelist, see `2026-10-03-juyuan-share-ingest-outputs.md`.
Possible follow-up, not built: a Claude Code hook that blocks edits outside `docs/` until a plan for the branch exists.
