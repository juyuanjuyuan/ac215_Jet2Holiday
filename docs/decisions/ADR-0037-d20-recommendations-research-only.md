# ADR-0037: D20, a recommendation is a research statistic, never shown as advice

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: the roadmap register (D20); ADR-0008 (the ultimate goal); task M5-09.1
- Decided by: the team, 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`)
- Related: AGENTS.md section 5 ("Not investment advice"); ADR-0008; ADR-0031 (the M4-04 trading test); M5-09; D22 (ADR-0040)

## Context
The ultimate goal (ADR-0008, M5-09) is an LLM that turns the predicted probability, stock data and macro data into an investment
recommendation. AGENTS.md section 5 and the team proposal say the project gives no investment advice.

## Options
(a) A research-only signal, reported as statistics and never shown as advice.
(b) A labelled recommendation in the app, after a change to AGENTS.md section 5.
(c) Drop M5-09.

## Decision
**Option (a).**
- **Reporting.** The outputs of M5-09 and the M4-04 trading results are research results. They are reported as statistics, such as
  accuracy, Brier score and returns with intervals.
- **No advice.** The app, the API and the showcase never show a recommendation for a company or a stock.
- **AGENTS.md.** Section 5 is unchanged.

## Consequences
- **M5-09.1** is done by this ADR. Nothing is published as advice, so the course staff need not be asked.
- **D22** (fine-tuning) is decided separately: no fine-tuning for now (ADR-0040).
- **API and frontend:** M4-05 and M4-06 add no recommendation field and no recommendation screen.

## Rollback plan
Switching to option (b) needs a new ADR and a change to AGENTS.md section 5, in its own PR.
