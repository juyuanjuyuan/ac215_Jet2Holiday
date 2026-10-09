---
name: handoff-and-pr
description: Close a task so another person's agent can pick it up: finish the plan, update STATUS and READMEs, record decisions, open a PR from a task branch.
---

# 6. Handoff and PR

The next reader has none of your context. Write for them.

## 6.1 Close the plan

In `docs/plans/<your plan>.md`:

- `status: done` (or `abandoned`), `updated:` today.
- **Outcome**: what changed (files, GCS paths, run ids, tables), what was verified with the exact commands and results, what was **not** done or **not** verified, surprises and why they happened.
- **Handoff**: the first file the next agent should read, the next concrete step, open risks, anything waiting on a human or teammate, and every GCS object path or run id you created.
- If you changed what is possible downstream (a new column, a stricter rule, a superseded run), say which stages are affected.

## 6.2 Update the shared record

- `docs/STATUS.md`: your stage's row (state, current run id or model version, latest plan), any new data caveat, any new open decision, any new reproducibility gap. Put an "as of" date on facts that can go stale.
- The stage `README.md`: inputs, outputs, schemas, how to run, gates, known gaps. It is the contract other stages read.
- `docs/decisions/`: an ADR for any contested or hard-to-reverse choice, including options rejected and a rollback plan.
- If your task is a task of a milestone plan: set its row to `done` (link your plan and PR), roll the plan's status up, and mirror it in the milestone index and the roadmap in the same PR (AGENTS.md section 9). A decided D-item gets its ADR number in the roadmap register.
- Never leave a finding only in an untracked file (most of `ingest_outputs/` is untracked), agent memory or chat. Summarise it in the repo and, if the full report matters, say where the copy lives (for example a GCS path) in STATUS.

## 6.3 Open the PR

- Branch `<handle>/<stage>-<slug>`, one task, based on current `main`. If a draft PR with your plan already exists, mark it ready.
- Fill `.github/pull_request_template.md`: plan link, what changed, verification with results, side effects outside git, contract changes, open risks.
- Keep unrelated changes out. If you found a separate problem, record it in the plan or STATUS and leave it for its own task.
- Contract-changing PRs need approval from the consumer stage's owner. Otherwise ask a teammate or the human to review before merge; do not merge your own PR unless the human says to.
- The `plan-check` workflow must pass. If it fails, fix the plan, do not bypass the check.

## 6.4 Handoff states

Use these words in the plan header `status` and in STATUS: `draft`, `in-progress`, `done`, `abandoned`. If you stop mid-way, leave the Progress log
precise (what is finished, what is half-done, what to run next) and push your branch so the work is not stranded on your machine.
