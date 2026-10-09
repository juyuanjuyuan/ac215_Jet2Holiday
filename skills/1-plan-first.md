---
name: plan-first
description: Mandatory start of every task. Sync with the remote, check for overlap, write the Goal/Plan/Verification of your entry in docs/worklog/<handle>/MMDD.md before any non-doc change, and claim the work.
---

# 1. Plan first (in your work log)

Your entry in today's work log file is both your design note and the permanent record of the task. Other people's agents read it to learn what
you did and why; your own agent reads it to resume after a crash. **Write the Goal, Plan and Verification before the work, not after.**
The forward-looking plans of the team (roadmap and milestone plans) are in `docs/plans/`; do not write your task there. Format and rules: `docs/worklog/README.md`.

## 1.1 Steps

1. **Sync.** `git fetch --all --prune`. Branch from up-to-date `main` unless you are deliberately stacking on another branch
   (say which in the entry).
2. **Orient.** Read `docs/STATUS.md` (stage board, data caveats, open decisions), the roadmap `docs/plans/README.md` and the milestone
   plan for your stage (`docs/plans/milestoneN/`; cite its task id, for example `M3-02.4`, in your entry's `refs:`), the README of every stage you will touch,
   and ADRs in `docs/decisions/` that mention it. Skim teammates' newest day files in `docs/worklog/*/` for the same stage.
3. **Check overlap.** Look at open branches and PRs for the same stage or the same files (`git branch -r`,
   `git log origin/<branch> --oneline -5`, `gh pr list` if available) and at other people's recent entries. Someone else's entry or PR in the same area means
   stop and tell your human; do not start a parallel implementation.
4. **Write the entry.** Open `docs/worklog/<handle>/MMDD.md` for today (your lowercase GitHub handle; today's local month and day; create the file with the
   line `# MMDD · <handle>` if it does not exist). Copy the entry from `docs/worklog/TEMPLATE.md` to the end of the file. Fill the metadata lines and the sections
   `Goal`, `Plan`, `Verification`; add `Context read`, `Scope and non-goals` and `Risks and open questions` only when they help. Set `status: in-progress`
   (or `planned` if you are not starting yet). Leave `Outcome` and `Handoff` as `_TBD_`.
5. **Mark side effects.** Every step that writes to GCS, starts a cloud/GPU job, calls a paid API in bulk, or changes
   shared state is tagged **[SIDE EFFECT]** with the approval you have. No approval means ask the human first (AGENTS.md section 6).
6. **Branch and claim.** `git switch -c <handle>/<stage>-<slug>`. Commit the entry alone (`log: <slug>`), push, and open a
   **draft PR** containing only the entry. That is how teammates' agents see the work is taken. The branch prefix must be your handle: CI checks
   that the entry is in your own directory.
7. **Then start.** Add `### Log` lines (`HH:MM what happened, what is next`) as you go; if the approach changes, edit the Plan section and note why in the log.
   Another task the same day is a new `##` entry in the same file, never a second file.

## 1.2 How big should an entry be

- Typo-level code fix: Goal (1 line), Plan (2-3 lines), Verification (1 command). Still required. One entry per branch/PR, not per commit.
- Anything that changes a stage contract, a QC gate, a GCS layer, a model setup, or the held-out test: a full entry, plus an ADR
  if the choice is contested or hard to reverse.
- A task that only reads data and reports findings still gets an entry; its Outcome is the findings. Findings that others
  rely on go into the Outcome and `docs/STATUS.md`, not only into a gitignored report.

## 1.3 Changing course, and tasks that last more than a day

- Scope grows or a surprise appears: stop, add a `### Log` line, edit the Plan, and ask if it touches an "ask first" item.
- Task abandoned: set `status: abandoned`, fill Outcome with why and what was learned, and keep the entry.
- Not finished at the end of the day: set `status: continued` and write a Handoff (what is done, what is half-done, what to run next). Tomorrow,
  start a new entry in tomorrow's file with `refs:` pointing to the earlier entry. Do not reopen an earlier day's file: days are closed.
- Never delete or rewrite anyone's entries. Add a dated line instead. Write only in your own directory.

## 1.4 Anti-patterns

- Writing the entry after the code to satisfy CI. The value is the check for overlap and the explicit Verification step.
- A Goal like "improve process". Name the artifact and the observable result.
- A Verification section with no commands.
- One file per task, or one entry per commit: the log is one file per day, one entry per branch/PR.
- Recording finished work in `docs/plans/`, or writing in another person's directory.
- Starting from an old local `main`: you will plan against stale state.
