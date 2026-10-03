# docs/

Shared project memory. Agents on different machines read and write here; nothing in this folder is private to one person's session.

| Path | What it is | Who writes it |
|---|---|---|
| `STATUS.md` | Stage board, data-layer state, known data caveats, open decisions, reproducibility gaps | Whoever changes a stage, in the same PR |
| `architecture.md` | Pipeline map and the index of stage contracts | Whoever changes a contract |
| `plans/` | One file per task, `YYYY-MM-DD-<handle>-<slug>.md`, written **before** the work and closed with Outcome and Handoff | The agent doing the task |
| `decisions/` | ADRs: contested or hard-to-reverse choices, including rejected options | Whoever raises the decision |
| `requirements/` | The project proposals: source of truth for scope | The team, by agreement |

Start with `STATUS.md`, then `plans/` newest first. The rules are in `../AGENTS.md`; the playbooks are in `../skills/`.
Plans are append-only history: never delete or rewrite another person's plan, add a dated note to its Progress log.
