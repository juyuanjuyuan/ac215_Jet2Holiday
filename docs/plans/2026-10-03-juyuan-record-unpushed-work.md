---
title: Record the earlier unpushed work (raw ingest, raw audit, processed layer) in docs/
owner: juyuan
agent: claude-code
stage: docs
status: done
branch: juyuan/infra-publish-unpushed-work (PR #2)
created: 2026-10-03
updated: 2026-10-03
related: [docs/plans/2026-10-03-juyuan-agent-workflow-framework.md]
---

# Record the earlier unpushed work in docs/

## Goal
Teammates and their agents cannot see what was done before `docs/plans/` existed: the raw-layer ingest (2026-09-28/29), the independent
audit of it (2026-09-29 to 10-01), and the processed-layer build (2026-10-02). Their detailed reports are gitignored in `ingest_outputs/`,
and the code behind two of them is uncommitted. Write retroactive plan records for the three pieces of work and a precise list of what is
unpushed, so the shared record matches reality.

## Context read
- `git status` / `git log`: local branch equals `origin/universe-2015-nasdaq-top50` (no unpushed commits). Unpushed work is the working tree:
  modified `src/ingest/ingest_edgar.py` (v0.2 to v0.3), `.gitignore`, untracked `src/process/` and `tests/process/`, plus the framework files from the previous plan.
- Local reports (gitignored): `ingest_outputs/ingest_report.md`, `ingest_outputs/audit/audit_report.md`, `ingest_outputs/process_report_en.md`.
- `docs/STATUS.md` (seeded earlier from the owner's notes), `src/process/README.md`, `src/ingest/README.md`, `data/universe/README.md`.
- Not re-queried today: the GCS bucket (counts below are the reports' numbers).

## Scope and non-goals
- In scope: three retroactive plans, an "Unpushed work" section and refreshed rows in `docs/STATUS.md`, one added note in `docs/requirements/README.md`.
- Each retroactive plan says plainly that it was written after the fact and from which sources. No claim is upgraded beyond what the reports state.
- Not doing: copying the full reports into git (60 KB + 100 KB + 20 KB with per-company tables; they stay local until the team decides where to host them),
  committing, pushing, touching GCS, re-running any pipeline, writing ADRs for the open decisions (they are listed in STATUS and in the process plan).
- No email addresses or account names in the records.

## Plan
1. Write this plan (done).
2. `docs/plans/2026-09-28-juyuan-raw-layer-ingest.md`: ingest_edgar v0.3, pilot, full ingest, phase-3 exhibit heuristics.
3. `docs/plans/2026-09-29-juyuan-raw-layer-audit.md`: the audit verdicts, findings F1-F8, reconciliation with the ingest report, limits.
4. `docs/plans/2026-10-02-juyuan-processed-layer.md`: build, gates, tables, r1 superseded by r2, open decisions, what is not verified.
5. `docs/STATUS.md`: link the plans in the stage board, add the universe-definition note, add an "Unpushed work" section.
6. `docs/requirements/README.md`: note that the universe actually built differs in wording from the proposals.
7. Validate every plan with `scripts/check_plan.py`; re-run the full test suite to confirm nothing else changed.

## Verification
- `python3 scripts/check_plan.py --files docs/plans/*.md` passes (structure, status, Outcome/Handoff present).
- Every number in the records traced to one of the three local reports or to `git` output seen today; spot-check by grep.
- `uv run --project src/process pytest tests -q` unchanged (89 passed expected).
- `git status --short` shows only documentation additions or edits from this task.

## Risks and open questions
- Retroactive records can be wrong where the reports were. They are labelled retroactive and cite their source; the bucket was not re-queried.
- The full reports remain only on the owner's machine. Where to host them (a GCS `reports/` prefix or `docs/reports/`) is a team decision.

## Progress log
- 2026-10-03  Read git state and the three local reports; plan written.
- 2026-10-03  Wrote the three retroactive plans; verified dates against local file times (audit finished 2026-09-29, report finalised 2026-10-01; corrected an invented date).
- 2026-10-03  Found that `origin/main` already equals this branch (`f206be6`); the "main is 2 commits behind" claim made in the previous task was about the stale local `main`. Corrected in STATUS and in the framework plan.
- 2026-10-03  `check_plan.py` rejected the retroactive plans (non-standard headings `## Plan (what was done)`); headings normalised.
- 2026-10-03  Hosting question resolved by the owner: share the reports, scripts and six audit inputs through git (`2026-10-03-juyuan-share-ingest-outputs.md`). Statements below that these live only on the owner's machine were true when written.

## Outcome
Added: `docs/plans/2026-09-28-juyuan-raw-layer-ingest.md`, `docs/plans/2026-09-29-juyuan-raw-layer-audit.md`, `docs/plans/2026-10-02-juyuan-processed-layer.md` (all `retroactive: true`, status done).
Edited: `docs/STATUS.md` (plan links, raw-audit row, caveats 9 and 10, new "Unpushed work" section, corrected `main` status), `docs/requirements/README.md` (universe wording differs from the proposals),
`docs/plans/2026-10-03-juyuan-agent-workflow-framework.md` (correction of the `main` claim).

Findings surfaced by writing the records (all now in STATUS):
- There are no unpushed commits; the unpushed work is the uncommitted working tree (`ingest_edgar.py` v0.3, `src/process/`, `tests/process/`, `.gitignore`, the framework files).
- The universe is "Nasdaq-listed US companies", not "Nasdaq-100 constituents" as both proposals say (CME is not a member).
- Local `main` is stale; `origin/main` is current.

Verified: `python3 scripts/check_plan.py --files <all plans>` passes after the heading fix (see Verification run below); `uv run --project src/process pytest tests -q`: 89 passed, 0 skipped; `git status` shows only documentation, framework and the already-uncommitted code;
no email address or account name appears in `docs/`, `skills/`, `AGENTS.md`, `CLAUDE.md`, `README.md` or `.github/`.
Not verified: the records' numbers were not re-derived from the bucket or the raw data; they are the local reports' numbers (the plans say so). Nothing committed or pushed.

## Handoff
- Read `docs/STATUS.md`, section "Unpushed work", then the three retroactive plans.
- The framework and records, `src/process/` + `tests/process/`, and `src/ingest/ingest_edgar.py` are committed as separate changes in PR #2. Review the PR and its CI before merging.
- Team decisions raised: ~~where the full reports and the audit artifacts live~~ (decided: tracked in `ingest_outputs/` via the whitelist); align the proposal wording with the actual universe; the five processed-layer decisions (ADRs).
- Not written: ADR drafts for the five open decisions; they are listed in the processed-layer plan with evidence and proposed fixes.
- 2026-10-03 publication update: the work listed above is now on `juyuan/infra-publish-unpushed-work` (PR #2). Selected `ingest_outputs/` artifacts are still awaiting the owner's privacy choice before they can be added.
