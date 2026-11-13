# ADR-0036: D13, claims whose outcomes arrive after the M4-02 cut-off form a separate prospective set

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: the roadmap register, D13 (blocks M4-02 and M5-05)
- Decided by: the team, 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`)
- Related: AGENTS.md section 5 (the split and the use of the held-out set); M4-02.2, M5-04.7, M5-05.2; M4-11 (its Decisions
  table)

## Context
- M4-02 evaluates the frozen candidates once. It uses claims issued from 2025-01-01 whose outcomes are reported by its data
  cut-off.
- Claims guided in 2026, mostly with Q3-2026 targets, get their outcomes after that cut-off.
- D13 asked whether these claims join the held-out score or are reported apart.

## Options
1. Add them to the held-out test as their outcomes arrive. The held-out score would then change after the freeze.
2. **Report them as a separate prospective set**, next to the 2025+ held-out test.

## Decision
**Option 2.**
- **Definition.** The prospective set is every claim issued from 2025-01-01 whose outcome is first reported after the M4-02 data
  cut-off.
- **Use.** It is defined once (M5-04.7), evaluated once per frozen candidate (M5-05.2) and reported on its own.
- **Never merged.** It is never merged into the M4-02 held-out score.
- **Same rules.** The split, purge and held-out access rules of AGENTS.md section 5 apply to it unchanged.

## Consequences
- **M4-02:** the M4-02.2 manifest leaves these claims out, so the M4-02 score keeps one meaning after the freeze.
- **M4-11:** its open decision (evaluate the dynamic model on the prospective set only) uses this definition.
- **Small samples:** at first the set is small, so every result gives n and an interval.

## Rollback plan
A later ADR, written before M5-05 runs. Nothing is merged before then.
