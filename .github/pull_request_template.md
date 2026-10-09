## Work log entry
<!-- Required for code changes. The day file in your own directory and the entry title, e.g. docs/worklog/yourhandle/1009.md "Fix t0 for one CIK". Milestone task ids go in the entry's refs. -->
`docs/worklog/<handle>/MMDD.md`

Stage: <!-- ingest | process | extract | resolve | predict | selection | eval | api | web | mlops | docs | infra -->

## What changed
<!-- Files, tables, GCS paths, run ids. Say what is new and what is replaced. -->

## Verification
<!-- Exact commands and real results, e.g. "uv run --project src/process pytest tests/process -q: 68 passed, 0 skipped".
     Report skipped tests and anything NOT run or NOT verified (image not built, data-level checks skipped, ...). -->

## Side effects outside git
<!-- GCS objects written or deleted (paths, run id), cloud/GPU jobs and cost, API calls in bulk. Write "none" if none. -->

## Contracts and shared record
- [ ] No stage contract changed, or the producer README, `docs/architecture.md` and an ADR are updated and the consumer's owner is tagged
- [ ] `docs/STATUS.md` updated (stage row, data caveats, open decisions, reproducibility gaps)
- [ ] The entry's status is `done` with Outcome and Handoff filled, or this PR is a draft and the entry's Log is current
- [ ] Roadmap and milestone plans: the task row / plan header / index / roadmap row were updated together (AGENTS.md section 9), or this PR touches none of them

## Ask-first items touched
<!-- Scope, destructive actions, spend, new heavy dependencies, held-out test set, credentials. Link the approval. Write "none" if none. -->

## Risks and handoff
<!-- What the next person should know before building on this. -->
