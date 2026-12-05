---
title: Final evaluation on the prospective set, and the final report that every other deliverable quotes
plan_id: M5-05
milestone: 5
stage: eval
status: proposed
owner: longtimenos
reviewers: []
internal_due: 2026-12-09
depends_on: [M4-02, M4-03, M5-04]
course_reqs: []
proposal_refs: ["team proposal MS5: final evaluation adding Q3 2026 claims resolved during the semester", "AGENTS.md section 5: every layer evaluated separately; naive rate next to IPW and bounds"]
created: 2026-10-08
updated: 2026-12-06
---

# M5-05 Final evaluation and report

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

The final numbers exist, each with its sample size and interval, computed on data nobody tuned on: the M4-02 held-out result stands as it was, the claims whose outcomes arrived after it (the prospective set) are evaluated once, and one report holds every number that the video, the blog and the booth will quote.

## Requirement trace

- Project (no course item): **team extension** (team proposal MS5: final evaluation with the Q3-2026 claims); it supports the repository grade (technical depth), the video and the blog, which must not contradict each other.
- AGENTS.md section 5: held-out used once per frozen candidate; LLMs only on claims resolved after their documented pretraining cutoff (ADR-0013; release date when none is published); report the naive rate beside IPW and bounds; a miss is not an accusation of bad faith; not investment advice.
- Decision D13 (decided 2026-11-12, ADR-0036): prospective claims are reported separately, never merged into the 2025+ held-out score.

## Current state (as of 2026-10-08)

- Nothing exists. M4-02 produces the held-out result and the evaluation harness with its access log; M5-04 produces the data cut-off (the weekly refresh of 2026-12-07), the new label-store version and the frozen prospective manifest.
- Expected sizes are small (the held-out set has on the order of 100-190 tier-3 revenue sentences before de-duplication; the prospective set probably tens of claims). The report must be built to say "insufficient" rather than to inflate.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-05.1 | Freeze: candidates are the ones hashed in M4-02, or any model promoted by M5-03 (a new hash needs its own entry in the access log and an ADR). Write the final protocol (short): which sets, which metrics, which breakdowns, the minimum cell size, and the rule for reporting nulls. Commit it before reading any new outcome | `docs/experiments/ms5-final-protocol.md` | none | in-progress (draft): `docs/experiments/ms5-final-protocol.md`, `src/eval/config/ms5_prospective.yaml` and `ms5_prospective_families.yaml` (status draft, freeze fields empty; the M4-02 and M4-15 candidates with their frozen hashes); `heldout.py` window fields (`outcome_after`, `training_labels`); team review and four open questions before the freeze. [Entry](../../worklog/longtimenos/1205.md) "M5-05.1 final protocol (draft)" |
| M5-05.2 | Evaluate the **prospective set** (D13) once per frozen candidate through the harness with the explicit flag. Definition, used everywhere: claims issued from 2025-01-01 whose outcome was first reported after the M4-02 data cut-off and by the final cut-off 2026-12-04 (mostly Q3-2026 targets guided in 2026); manifest frozen in M5-04.7. The M4-02 rows are not re-evaluated. Small n in the table header; below the minimum cell size show counts and verdicts only | tables + access log entries | none | todo |
| M5-05.3 | Pooled view: M4-02 held-out and the prospective set side by side, plus a pooled total clearly marked as pooled, with the two parts alongside | table | none | todo |
| M5-05.4 | Repeat the selection-correction tables (naive, ladder, IPW, bounds) on the extended resolved population, by family; state the assumption beside IPW | tables | none | todo |
| M5-05.5 | Include the trading result if M4-04 was a go, with every variant; otherwise one sentence saying it was not run and why | section | none | todo |
| M5-05.6 | Final report `docs/report/final-report.md`: problem, data and its caveats (the nine-CIK timezone issue, missed 8-Ks, concept switches), methods per layer (few-shot extraction as preprocessing, XBRL labels, the sole trained outcome task), numerical outcome results plus preprocessing/resolver audits with intervals, calibration and coverage by year and family, comparison with baselines and with existing models, selection bias, limitations (50 large firms, small n, period), wording rules, reproduction commands and run ids, costs, model cards; nulls stated plainly | report | none | todo |
| M5-05.7 | `docs/report/numbers.md`: one table of every number quoted outside the report (name, value, interval, n, source file, commit); the video script and the blog take numbers only from here; a script checks that each number in the blog draft appears in the table | table + `scripts/check_numbers.py` | none | todo |
| M5-05.8 | Figures for the video and the blog exported from the report scripts (reliability diagram, coverage by year, ladder, an example ledger) with alt text; no figure shows a statistic without n | `docs/report/figures/` | none | todo |
| M5-05.9 | Report section for the goals added by ADR-0008 (written by paranxia919, the M4-10 owner). **Explanation layer (M4-10):** automated check rates over all served explanations, the development human audit and the ship decision. A spot audit of explanations for 2025+ claims is reported separately, and only if it was done after M4-02. **Ultimate goal (M5-09):** one paragraph on the D20-D22 decisions, what ran and what did not, any results with every variant, and what continues after the course. It is not presented as advice | report section | none | todo |

## Acceptance

- The final protocol commit is older than the first access-log line for M5.
- The report contains no number without n and an interval, and no claim the data does not support; reviewers outside the author list read it once.
- `scripts/check_numbers.py` passes against the blog and video script drafts.
- Everything reproduces from the commands and run ids in the report appendix on a clean checkout (record who did it).

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The prospective set contains enough resolved claims for at least some cells | M5-04.6 diff report |
| 2 | The M4-02 access log shows no tuning on held-out | the log and W&B filters |
| 3 | The candidate hashes did not change since M4-02 (or changes are logged) | `data_versions.yaml` history |
| 4 | LLM baselines have a documented pretraining cutoff (or release date), and the report says no knowledge probe was run (ADR-0013) | M4-02.8 table |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D13 | prospective set separate; merged | decided 2026-11-12 (team): separate, ADR-0036 | cleaner statement of what each number means |
| Pooled total | show; hide | show with parts alongside | a pooled number is easy to quote and easy to over-read |
| Null result prominence | in the abstract; in the body only | in the abstract | the blog and video follow suit |
| D27 analysts' consensus as the benchmark (ADR-0041, accepted 2026-11-23: the default) | keep the required baselines only; the consensus as a research benchmark | benchmark; I/B/E/S and CRSP features may feed the served model, which shows only its probability | the prospective-set comparison is the headline, against B1 (TabPFN on the consensus features) with B0 also reported, fixed before the set is read; it needs a WRDS pull dated after the cut-off |

## Risks and fallbacks

- No evidence of an edge over the base rate: the report says so and the product framing stays "a ledger and an honest uncertainty", which the proposals already allow.
- A late data issue found after the cut-off: record it in the report's limitations, do not rerun silently.
- Schedule: if the report is late, the video and blog wait; the booth does not.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, agent session) | modify | Goals added by ADR-0008 (proposed): new task M5-05.9 reports the explanation layer (M4-10) and the state of the ultimate-goal stretch (M5-09). Dependencies and status unchanged. |
| 2026-10-17 | ewu18 (M2-09 owner; team discussion) | modify | LLM eligibility wording and assumption 4 follow ADR-0013 (proposed). |
| 2026-10-18 | ewu18 (M2-09 owner; team decision) | modify | Assumption 4: knowledge probe cancelled (ADR-0013 option 4 rejected); the report states that no probe was run. |
| 2026-11-12 | longtimenos (team decisions; agent session) | follow | D13 decided (ADR-0036): the prospective set stays separate. Tasks, owner, dates and dependencies unchanged. |
| 2026-11-17 | longtimenos (agent session) | modify | D27 (ADR-0041, proposed) added to Decisions for the auditor. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (agent session) | modify | D27 revised (ADR-0041, still proposed): licensed features may feed the served model, which shows only its probability; the prospective-set headline is against B1, with B0 also reported. Tasks, dates and owner unchanged. |
| 2026-11-23 | longtimenos (agent session) | follow | D27 decided: ADR-0041 accepted by longtimenos after asking the team; the decision row says so. Tasks, dates and owner unchanged. |
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: video 50% and blog 30% of the grade, due Tue 2026-12-15. Owner longtimenos (was TBD); M5-05.9 written by paranxia919; internal due 2026-12-09 (was 2026-12-06). `numbers.md` (.7) and the figures (.8) come first on 12-09, because the video and the blog quote only them; the report (.6) may stay short. Index and roadmap rows synced. |
| 2026-12-05 | longtimenos (agent session; the team agreed to start MS5 work) | follow | M5-05.1 in progress: the draft protocol and its two YAML files, for team review before the freeze. Plan status and owner unchanged (`proposed`, TBD). |
