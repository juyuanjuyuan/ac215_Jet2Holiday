# ADR-0039: D5 and D10 for MS4 and MS5: USD 100 for LLM API calls, USD 10 for cloud experiment jobs, a GKE line when needed

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: the roadmap register, D5 (inference caps) and D10 (the GKE line)
- Decided by: the team, 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`)
- Related: ADR-0015 (the USD 10 cap of the gpt-oss-120b held-out run); ADR-0017 (extraction); ADR-0026 (the Vertex line); D19
  (deferred); M4-02.8, ADR-0032, M5-01

## Context
- **Rules.** Since PR #145, AGENTS.md no longer asks for approval before spending. The register still had three open lines: D5's
  cap for outcome inference, D10's line for MS4 outcome experiments, and D10's GKE line.
- **MS3 cloud cost.** The MS3 Vertex line was USD 10 (ADR-0026); about USD 0.31 was spent (`docs/experiments/ms3-costs.md`).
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
2. **D10, MS4 outcome experiments.** USD 10 in total for cloud training jobs and pipeline runs in MS4, CPU only, at most 30 minutes
   per job, as in MS3 (ADR-0026). Most experiments run locally at no cost. A job that would take the total past USD 10 stops and asks
   the team.
3. **D10, the GKE line.** It is approved when M5-01 needs the cluster, on these conditions:
   - a total cap, set at that time;
   - the smallest configuration that meets the course requirement;
   - shutdown after the showcase;
   - a named owner who shuts it down.

   The Cloud Run and Vertex lines stay as decided.

## Consequences
- **D5:** M4-02.8 and the ADR-0032 runs can start without another budget decision while they stay under USD 100.
- **D10, MS4:** M4-01 can run its cloud jobs within USD 10 without another budget decision.
- **D10, GKE:** M5-01.1 sets the GKE cap and the teardown date before the cluster is created.

## Rollback plan
A later ADR can change the amount. This ADR spends nothing.
