---
name: plan-first
description: Mandatory start of every task. Sync with the remote, check for overlap, write docs/plans/<date>-<handle>-<slug>.md before any non-doc change, and claim the work.
---

# 1. Plan first

The plan file is both your design note and the permanent record of the task. Other people's agents read it to learn what
you did and why; your own agent reads it to resume after a crash. **Write it before the work, not after.**

## 1.1 Steps

1. **Sync.** `git fetch --all --prune`. Branch from up-to-date `main` unless you are deliberately stacking on another branch
   (say which in the plan).
2. **Orient.** Read `docs/STATUS.md` (stage board, data caveats, open decisions), the roadmap `docs/plans/README.md` and the milestone
   plan for your stage (`docs/plans/milestoneN/`; cite its task id, for example `M3-02.4`, in your plan's `related:`), the README of every stage you will touch,
   and ADRs in `docs/decisions/` that mention it. List `docs/plans/` newest first and read plans for the same stage.
3. **Check overlap.** Look at open branches and PRs for the same stage or the same files (`git branch -r`,
   `git log origin/<branch> --oneline -5`, `gh pr list` if available). Someone else's plan in the same area means
   stop and tell your human; do not start a parallel implementation.
4. **Create the plan.** Copy `docs/plans/TEMPLATE.md` to `docs/plans/YYYY-MM-DD-<handle>-<slug>.md` (today's date, your GitHub
   handle, 2-5 word slug, all lowercase). Fill the header and the sections `Goal`, `Context read`, `Scope and non-goals`,
   `Plan`, `Verification`, `Risks and open questions`. Leave `Outcome` and `Handoff` as `_TBD_`.
5. **Mark side effects.** Every step that writes to GCS, starts a cloud/GPU job, calls a paid API in bulk, or changes
   shared state is tagged **[SIDE EFFECT]** with the approval you have. No approval means ask the human first (AGENTS.md section 6).
6. **Branch and claim.** `git switch -c <handle>/<stage>-<slug>`. Commit the plan alone (`plan: <slug>`), push, and open a
   **draft PR** containing only the plan. That is how teammates' agents see the work is taken.
7. **Then start.** Update the plan's Progress log as you go; if the approach changes, edit the Plan section and note why in the log.

## 1.2 How big should a plan be

- Typo-level code fix: Goal (1 line), Plan (2-3 lines), Verification (1 command). Still required.
- Anything that changes a stage contract, a QC gate, a GCS layer, a model setup, or the held-out test: full plan, plus an ADR
  if the choice is contested or hard to reverse.
- A task that only reads data and reports findings still gets a plan; its Outcome is the findings. Findings that others
  rely on go into the Outcome and `docs/STATUS.md`, not only into a gitignored report.

## 1.3 Changing course

- Scope grows or a surprise appears: stop, add a Progress log line, edit the plan, and ask if it touches an "ask first" item.
- Task abandoned: set `status: abandoned`, fill Outcome with why and what was learned, and keep the file.
- Never delete or rewrite someone else's plan. Add a dated note to its Progress log instead.

## 1.4 Anti-patterns

- Writing the plan after the code to satisfy CI. The value is the check for overlap and the explicit Verification step.
- A Goal like "improve process". Name the artifact and the observable result.
- A Verification section with no commands.
- Starting from an old local `main`: you will plan against stale state.
