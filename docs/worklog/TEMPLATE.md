<!--
Copy the entry below into docs/worklog/<your-handle>/MMDD.md (today's local date, e.g. 1009.md).
  * New file for the day? Start it with the line "# MMDD · <handle>" and then paste the entry.
  * File already exists for today? Paste the entry at the end (a new task) or add lines under that task's "### Log" (an update).
  * Write only in your own directory. One entry per branch/PR. Rules: docs/worklog/README.md. Checked by scripts/check_worklog.py.
  * Goal, Plan and Verification must be non-empty. Write them BEFORE you touch files outside docs/.
  * Delete these comments in your copy and replace every <placeholder>.
-->

# MMDD · <handle>

## <one line: what this task achieves>
- stage: <universe | ingest | process | annotate | extract | resolve | predict | selection | eval | api | web | mlops | docs | infra>
- status: planned          # planned | in-progress | done | continued | abandoned
- agent: <claude-code | codex | cursor | human>
- branch: <handle>/<stage>-<slug>
- pr: none
- refs: none               # milestone task ids (M3-02.4), decisions (D7), ADRs (ADR-0001), earlier entries (docs/worklog/<handle>/MMDD.md)

### Goal
What will be true when this is done, in 1-3 sentences. Name the stage and the artifact (code, GCS prefix, table, model, doc).

### Plan
Numbered, small steps. Mark steps with side effects outside git (GCS writes, cloud jobs, GPU or API spend) with **[SIDE EFFECT]** and say what approval you have.
1.

### Verification
Exact commands and the result that means "done" (tests, gates, counts, byte-identical rerun, leakage checks). Fill in the actual results at the end.

### Outcome
_TBD_ - required when status is `done` or `abandoned`: what changed, what was verified (commands + numbers), what was NOT done or NOT verified.

### Handoff
_TBD_ - required when status is `done` or `continued`: the first file to read, the next step, remaining risks, GCS run ids or object paths you created.

### Log
- HH:MM  what happened, what is next (optional; use it for same-day updates).
