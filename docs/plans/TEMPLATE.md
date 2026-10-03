<!--
Copy this file to docs/plans/YYYY-MM-DD-<handle>-<slug>.md and fill it in BEFORE you touch any file outside docs/.
  <handle> = your GitHub handle, lowercase.  <slug> = 2-5 lowercase words joined by '-'.
A plan can be short (a 5-line plan is fine for a small fix) but the three headings Goal / Plan / Verification
must exist; scripts/check_plan.py fails the PR without them. Delete these comments in your copy.
Lifecycle: draft -> in-progress -> done | abandoned. Keep `status` and `updated` current; the Progress log is
how another agent resumes if your session dies.
-->
---
title: <one line, what this task achieves>
owner: <github-handle>
agent: <claude-code | codex | cursor | human | ...>
stage: <universe | ingest | process | annotate | extract | resolve | predict | selection | eval | api | web | mlops | docs | infra>
status: draft
branch: <handle>/<stage>-<slug>
created: YYYY-MM-DD
updated: YYYY-MM-DD
related: []   # other plans, ADRs, PRs, e.g. [docs/plans/2026-10-02-juyuan-process-layer.md, ADR-0003]
---

# <title>

## Goal
What will be true when this task is done, in 1-3 sentences. Name the stage and the artifact (code, GCS prefix, table, model, doc).

## Context read
What you read before planning: STATUS rows, stage READMEs, ADRs, earlier plans, overlapping branches/PRs found. If you found overlap with someone else's open work, say so and who you coordinated with.

## Scope and non-goals
- In scope:
- Not doing (and why):

## Plan
Numbered, small steps. Mark the ones with side effects outside git (GCS writes, cloud jobs, GPU or API spend) with **[SIDE EFFECT]** and say what approval you have.
1.

## Verification
Exact commands and the result that means "done" (tests, gates, counts, byte-identical rerun, leakage checks). Fill in actual results at the end.

## Risks and open questions
What could go wrong, what you are unsure of, what needs a human or teammate decision (record decisions as an ADR).

## Progress log
- YYYY-MM-DD HH:MM  what happened, what is next.

## Outcome
_TBD_ — filled when status becomes `done`: what changed, what was verified (commands + numbers), what was NOT done or NOT verified.

## Handoff
_TBD_ — for the next agent: the first file to read, the next step, remaining risks, GCS run ids or object paths you created.
