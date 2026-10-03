@AGENTS.md

## Claude Code notes

- Start every task with `skills/1-plan-first.md`. The plan file in `docs/plans/` comes before any edit outside `docs/`.
- Auto-memory under `~/.claude/` is per machine and invisible to teammates. When you learn something another agent would
  need (a data caveat, a run id, a decision), write it to the repo (plan Outcome, `docs/STATUS.md`, stage README, ADR), not only to memory.
- Reply to the human in the language they write in; keep repo files in English.
- Interactive commands (`gcloud auth login`, `docker login`) are for the human to run. Tell them what to run and wait.
