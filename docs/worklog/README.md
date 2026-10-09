# docs/worklog/ — what each person (and their agent) did, one file per day

```
docs/worklog/
  README.md        this file
  TEMPLATE.md      the entry template
  <handle>/        one directory per person, named with your lowercase GitHub handle (the same handle as in your branch names)
    MMDD.md        one file per calendar day you worked, e.g. 1008.md = 8 October; all of that day's updates go in this one file
```

This is the **execution record**. The forward-looking documents are separate: the roadmap and the milestone plans live in `docs/plans/`
(see `docs/plans/README.md`). Nothing in `docs/plans/` records what someone did, and nothing here proposes what the team should do.

| Question | Where |
|---|---|
| What should the team build, by when, in what order? | `docs/plans/README.md`, `docs/plans/milestoneN/` |
| What did I / a teammate do on a given day, what was verified, what is the handoff? | `docs/worklog/<handle>/MMDD.md` |
| What is the state of each stage right now? | `docs/STATUS.md` |
| Why was a contested choice made? | `docs/decisions/` (ADRs) |

## Rules (enforced by `scripts/check_worklog.py` where marked)

1. **Own directory only (CI).** You write only in `docs/worklog/<your-handle>/`. A PR from branch `<handle>/<stage>-<slug>` may change only files in `docs/worklog/<handle>/`.
   To comment on someone else's work, write it in your own entry and point to theirs in `refs:`. This also means two people never edit the same log file.
2. **One file per person per day (CI).** The file name is `MMDD.md` (month and day, local date), nothing else. If you work twice on the same day, or on two tasks, you add to the same file:
   a new task is a new `##` entry, an update to a task is a new line under that entry's `### Log`.
3. **One entry per branch/PR (convention).** Not one per commit, per file or per agent session. A small fix is a short entry: a one-line Goal, a one-line Plan, one verification command.
4. **Log first (CI).** A PR that changes anything outside `docs/` and `*.md` must add or update an entry in your own directory. Write the entry's Goal, Plan and Verification
   **before** you touch files outside `docs/`, before any GCS write and before any cloud or GPU spend, and mark each such step **[SIDE EFFECT]** with the approval you have.
   Commit the entry first and push it (a draft PR is the best way to claim the work).
5. **Done means documented (CI).** An entry with `status: done` has a real `### Outcome` and `### Handoff` (not `_TBD_`); `abandoned` needs an Outcome (why, what was learned);
   `continued` needs a Handoff.
6. **A day is closed when it is over (CI warns).** Do not rewrite earlier days' files (typo fixes are fine). If a task is not finished at the end of the day, set its status to `continued`
   with a Handoff, and start today's entry for it with `refs:` pointing to the earlier one. Its final state is then in the latest entry, the PR and `docs/STATUS.md`.
7. **Never delete or rewrite history.** An entry is a diary of what happened, including mistakes and failed attempts. Correct it by adding a dated line.
8. **Write down what is not in the code.** Data caveats, why a number is what it is, what you tried. Findings others rely on also go to `docs/STATUS.md` or the stage README; no
   gitignored file or agent memory is the only record.
9. **Link the plans.** If the work is a task of a milestone plan, put its id (for example `M3-02.4`) in `refs:`; when the entry reaches `done`, set that task row to `done` in the
   milestone plan and mirror it in the milestone index and the roadmap in the same PR (AGENTS.md section 9). Unknown ids make CI warn.

Docs-only PRs (anything under `docs/` or any `*.md`, including edits to the roadmap and milestone plans) do not need an entry. Log them anyway when it is more than a typo, so others can see it.

## Entry format

A day file starts with `# MMDD · <handle>` and then holds one `##` entry per task. Copy `TEMPLATE.md`.

```markdown
# 1009 · alice

## Fix t0 for one CIK
- stage: process
- status: in-progress
- agent: codex
- branch: alice/process-t0-fix
- pr: none
- refs: M2-06.3, D7

### Goal
t0 is correct for CIK 0001234567 in `filings.parquet`.

### Plan
1. Add the override to `src/process/config/t0_overrides.yaml`.
2. Rebuild locally (`--stage xbrl,qc`), compare with the previous run. **[SIDE EFFECT]** none.

### Verification
`uv run --project src/process pytest tests/process -q` all pass; `--compare-with` shows only that CIK changed.

### Log
- 14:05 override added, tests green; waiting for review.
```

| Part | Required | Notes |
|---|---|---|
| `# MMDD · <handle>` first line | yes | `MMDD` equals the file name |
| `## <title>` | yes, at least one | one line that says what the task achieves |
| `- stage:` | yes | `universe`, `ingest`, `process`, `annotate`, `extract`, `resolve`, `predict`, `selection`, `eval`, `api`, `web`, `mlops`, `docs`, `infra` (combinations such as `api/web` are fine) |
| `- status:` | yes | `planned`, `in-progress`, `done`, `continued`, `abandoned` |
| `- agent:`, `- branch:`, `- pr:`, `- refs:` | recommended | `refs:` holds milestone task ids, D-ids, ADRs, earlier entries |
| `### Goal`, `### Plan`, `### Verification` | yes, non-empty | Verification holds the exact commands and the result that means "done"; fill in the real results at the end |
| `### Outcome`, `### Handoff` | when `done` (Outcome also `abandoned`, Handoff also `continued`) | what changed, what was verified with numbers, what was NOT done or NOT verified; next step, risks, run ids and object paths you created |
| `### Context read`, `### Scope and non-goals`, `### Risks and open questions`, `### Log` | optional | use them when they help; a short task needs none |

Report results faithfully (`skills/5-verify.md`): quote commands and counts, say how many tests were skipped, and say what was not run.

## Common situations

- **A task takes three days.** Day 1: entry with status `continued` and a Handoff at the end of the day. Day 2: a new entry in `MMDD.md` of day 2 with `refs:` to day 1; same for day 3, where the status becomes `done`.
- **Two agents of mine work at the same time.** They share my day file and my directory; each adds its own entry (`agent:` tells them apart). Rebase before pushing.
- **My first day on the project.** Create `docs/worklog/<handle>/` by creating your first day file.
- **Work imported from the old flat plans.** Entries marked `imported-from:` came from `docs/plans/YYYY-MM-DD-<handle>-<slug>.md`, which was the previous convention; their text is unchanged apart from heading levels and rewritten paths.
