# ADR-0031: D12, the trading-strategy test is "go" for MS4

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: roadmap D12 (trading test: core in the detailed proposal, extension goal in the team proposal)
- Decided by: the team, 2026-11-12, relayed by paranxia919 in the agent session (`docs/worklog/paranxia919/1112.md`)
- Related: M4-04, ADR-0003 (market and industry data sources), AGENTS.md section 6 items 1 and 7

## Context

D12 was to be decided on 2026-11-17, with "no-go" as the default if M4-01 or M4-02 ran late. The team decided earlier, while
assigning the MS4 plans, that the test is in scope and that juyuanjuyuan owns it.

## Decision

**Go.** M4-04 is part of MS4 project work, owner juyuanjuyuan.

1. The rules of M4-04 stay: entry strictly after acceptance, point-in-time probabilities, only claims issued from 2025-01-01 as evidence,
   every variant reported, a null result is a finding, not investment advice.
2. The price source is still ask-first (AGENTS.md section 6 items 1 and 7; M4-04.2): CRSP and Ken French data under ADR-0003.
3. M4-04 runs after M4-02 (it joins the held-out probabilities to returns); if M4-02 is late, M4-04 moves with it.

## Consequences

- M4-04 status stays `proposed` until its owner starts; M4-04.1 (the go / no-go note) is done by this ADR.
- The roadmap D12 row, the MS4 index and the scope-tier text name M4-04 as project work, not a stretch.

## Rollback plan

A later team decision can mark M4-04 `dropped` with a reason in its Audit log and a new ADR superseding this one.

## Amendments
- 2026-11-12 (team decision, relayed by longtimenos): AGENTS.md section 6 item 7 (licensing) was removed by PR #145, so the price
  source is ask-first under item 1 (a new data source) only.
