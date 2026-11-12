# ADR-0039: D5 and D10 for MS4 and MS5: a USD 100 cap on LLM API calls, and a GKE line when it is needed

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: the roadmap register, D5 (inference caps) and D10 (the GKE line)
- Decided by: the team, 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`)
- Related: ADR-0015 (the USD 10 cap of the gpt-oss-120b held-out run); ADR-0017 (extraction); ADR-0026 (the Vertex line); D19
  (deferred); M4-02.8, ADR-0032, M5-01

## Context
- **Rules.** Since PR #145, AGENTS.md no longer asks for approval before spending. The register still had two open lines: D5's cap
  for outcome inference, and D10's GKE line.
- **Past cost.** The gpt-oss-120b held-out run (174 claims) and its smoke test cost about USD 0.10 together, at list price, under a
  USD 10 cap (`docs/worklog/ewu18/1019.md`).
- **MS4 LLM calls on the team project:**
  - the M4-02.8 rerun of gpt-oss-120b on the final claim set;
  - any LLM step in the ADR-0032 verification runs.

  The explanation calls of M4-10 wait for D19.

## Decision
1. **D5.**
   - **Cap.** USD 100 in total, at list price, for LLM API calls billed to the team project in MS4.
   - **Logging.** Every run logs its model, tokens and cost in its run record.
   - **Stop.** A run that would take the total past USD 100 stops and asks the team.
   - **Scope.** Extraction is not covered: it runs on the team's Claude school accounts (ADR-0017).
2. **D10, the GKE line.** It is approved when M5-01 needs the cluster, on these conditions:
   - a total cap, set at that time;
   - the smallest configuration that meets the course requirement;
   - shutdown after the showcase;
   - a named owner who shuts it down.

   The Cloud Run and Vertex lines stay as decided.

## Consequences
- **D5:** M4-02.8 and the ADR-0032 runs can start without another budget decision while they stay under USD 100.
- **D10:** M5-01.1 sets the GKE cap and the teardown date before the cluster is created.

## Rollback plan
A later ADR can change the amount. This ADR spends nothing.
