# docs/

Shared project memory. Agents on different machines read and write here; nothing in this folder is private to one person's session.

| Path | What it is | Who writes it |
|---|---|---|
| `STATUS.md` | Stage board, data-layer state, known data caveats, open decisions, reproducibility gaps | Whoever changes a stage, in the same PR |
| `architecture.md` | Pipeline map and the index of stage contracts | Whoever changes a contract |
| `plans/README.md` | The roadmap (plans only, no record of finished work): course milestones MS2-MS5, dates, scope tiers, dependencies, decision register | The team; kept in sync with the milestone plans (`../AGENTS.md` section 9) |
| `plans/milestone2/` ... `milestone5/` | Detailed milestone plans: an index and one audited plan file per workstream, mapped to the course requirements | The team; each plan has an Audit log |
| `worklog/<handle>/MMDD.md` | What each person (and their agent) did: one directory per person, one file per day, one `##` entry per task, written **before** the work and closed with Outcome and Handoff | Each person, only in their own directory |
| `decisions/` | ADRs: contested or hard-to-reverse choices, including rejected options | Whoever raises the decision |
| `requirements/` | The project proposals: source of truth for scope | The team, by agreement |

Start with `STATUS.md`, then `plans/README.md` (the roadmap) and the milestone plan for your stage, then the newest files in `worklog/*/`. The rules are in `../AGENTS.md`; the playbooks are in `../skills/`.
The work log is append-only history: write only in your own directory, never delete or rewrite anyone's entries, and do not edit earlier days (`worklog/README.md`).
