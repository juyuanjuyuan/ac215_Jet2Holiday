---
name: handoff-and-pr
description: Close a task so another person's agent can pick it up: finish your work log entry, update STATUS and READMEs, record decisions, open a PR from a task branch.
---

# 6. Handoff and PR

The next reader has none of your context. Write for them.

## 6.1 Close your entry

In your entry in `docs/worklog/<handle>/MMDD.md` (today's file, your own directory; days are closed, so do not reopen an earlier day):

- `status: done` (or `abandoned`, or `continued` if you stop mid-way; see 6.4).
- **Outcome**: what changed (files, GCS paths, run ids, tables), what was verified with the exact commands and results, what was **not** done or **not** verified, surprises and why they happened.
- **Handoff**: the first file the next agent should read, the next concrete step, open risks, anything waiting on a human or teammate, and every GCS object path or run id you created.
- If you changed what is possible downstream (a new column, a stricter rule, a superseded run), say which stages are affected.

## 6.2 Update the shared record

- `docs/STATUS.md`: your stage's row (state, current run id or model version, latest work log entry), any new data caveat, any new open decision, any new reproducibility gap. Put an "as of" date on facts that can go stale.
- The stage `README.md`: inputs, outputs, schemas, how to run, gates, known gaps. It is the contract other stages read.
- `docs/decisions/`: an ADR for any contested or hard-to-reverse choice, including options rejected and a rollback plan.
- If your task is a task of a milestone plan: set its row to `done` (link your entry and PR), roll the plan's status up, and mirror it in the milestone index and the roadmap in the same PR (AGENTS.md section 9). A decided D-item gets its ADR number in the roadmap register.
- Never leave a finding only in an untracked file (most of `ingest_outputs/` is untracked), agent memory or chat. Summarise it in the repo and, if the full report matters, say where the copy lives (for example a GCS path) in STATUS.

## 6.3 Open the PR

- Branch `<handle>/<stage>-<slug>`, one task, based on current `main`. If a draft PR with your entry already exists, mark it ready.
- Fill `.github/pull_request_template.md`: work log entry link, what changed, verification with results, side effects outside git, contract changes, open risks.
- Keep unrelated changes out. If you found a separate problem, record it in your entry or STATUS and leave it for its own task.
- Contract-changing PRs need approval from the consumer stage's owner. Otherwise ask a teammate or the human to review before merge; do not merge your own PR unless the human says to.
- The `worklog-check` workflow must pass (an entry in your own directory, valid structure; the branch name starts with your handle). If it fails, fix the entry, do not bypass the check.

## 6.4 Handoff states

Use these words in the entry's `- status:` line and in STATUS: `planned`, `in-progress`, `done`, `continued` (not finished at the end of the day; continues in a new entry the
next day with `refs:` back to this one), `abandoned`. If you stop mid-way, make the Handoff precise (what is finished, what is half-done, what to run next) and push
your branch so the work is not stranded on your machine.
