---
title: Resolver v0 - check revenue guidance against first-reported XBRL
plan_id: M2-06
milestone: 2
stage: resolve
status: done
owner: paranxia919
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-05]
course_reqs: [C2.5]
proposal_refs: ["team proposal MS2: automatically check revenue claims against XBRL", "detailed proposal: week-one checks (Tier-3 count per company-year; GAAP share of gross-margin guidance) and resolution rule"]
created: 2026-10-08
updated: 2026-10-17
---

# M2-06 Resolver v0 (revenue)

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

`src/resolve/` exists as a container that takes revenue-guidance propositions (tier 3) and returns a verdict in `{fulfilled, not_fulfilled, withdrawn, indeterminate}` with a reason, using only first-reported XBRL facts from a `processed/` run.

## Requirement trace

- Required data prerequisite for M2-09 outcome baseline: actual later first-reported XBRL numerical values are labels. The LLM must never generate or fill missing outcomes. This stage supplies factual labels for the outcome prediction task.
- C2.5 (the data pipeline reaches a first end-to-end label); team proposal MS2 "automatically check revenue claims against XBRL"; detailed proposal Layer 1 "Resolution: agreement with human audit on a stratified sample".
- AGENTS.md section 5: first-reported values; periods from fact start/end dates; Q4 = FY - 9M YTD; missing fact or broken concept = `indeterminate`; no imputation. `skills/2-data-stage.md` 2.3.
- Scope: team extension (MS2: "automatically check revenue claims against XBRL"); it supplies the verdicts that the app skeleton (M2-07) displays.

## Current state (as of 2026-10-16)

- `processed/proc_20261002_r2/fin_periods` (5,739 rows) has `revenue_first_reported`, `revenue_yoy`, `revenue_qoq`, `period_type`, `derived`, `period_status`, `revenue_concept_suspect`, `gross_margin`, `gm_status`, and `known_date_*`; `xbrl.as_of(fin_periods, cik, t0_date)` is the point-in-time reader (`src/process/README.md`). Revenue rule is the literal production rule; 8 CHTR FY2022-25 rows are `revenue_concept_suspect` and never returned by `as_of`. Open decision: D7 (`docs/STATUS.md` open decision 1).
- Candidate counts (measured 2026-10-08 on the local r2; sentences, not de-duplicated claims):

| `in_scope_metric` x `pre_tier` | tier 0 | tier 1 | tier 2 | tier 3 |
|---|---|---|---|---|
| revenue_growth, 8-K | 623 | 1,577 | 581 | 886 |
| revenue_growth, 10-Q | 531 | 3,153 | 357 | 143 |
| revenue_growth, 10-K | 224 | 1,622 | 204 | 36 |
| gross_margin, 8-K | 327 | 195 | 31 | 38 |
| gross_margin, 10-Q | 170 | 267 | 6 | 2 |
| gross_margin, 10-K | 55 | 99 | 2 | 1 |

  Tier-3 revenue sentences by section: press_release 520, press_release_outlook 364, mdna 179, body_only 2 (1,065 in total; 879 with t0 before 2025, 186 from 2025). Present in 242 of 505 company-years; median 3 per company-year. Capex has **no** lexicon / `in_scope_metric` value in `processed/` at all.
- Resolver v0 exists (`src/resolve/rule.py`, rule in `src/resolve/README.md` and ADR-0012, proposed). First run on `ext_doc_v1` (43,236 records): 2,288 rows scored, 1,998 of them in the development split; report `docs/evidence/ms2/resolver_v0_report.md`. The counts above are the 2026-10-08 rule-candidate sentences, kept as context for assumption 1.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-06.1 | Resolution rule v0 as a short spec and a draft ADR: target period from the proposition and the company's fiscal calendar (`fin_periods`); realized quantity (growth vs the comparison base, or level); predicate for point, range and "at least" guidance (suggested default: `fulfilled` iff realized >= the low end of a stated range; also store `within_range` and `above_high` as diagnostics, because "met" and "accurate" differ); reasons for `indeterminate` (fact missing, `revenue_concept_suspect`, `period_status` ambiguous, non-GAAP basis, horizon not mappable, derived Q4 inconsistent); `withdrawn` is **not** detected in v0 (always `indeterminate` with reason `withdrawal_not_checked`) | `src/resolve/README.md`, `docs/decisions/ADR-NNNN-resolution-rule-v0.md` (draft) | none | done: `src/resolve/README.md`, ADR-0012 (proposed) ([entry](../../worklog/paranxia919/1016.md)) |
| M2-06.2 | Implement the resolver: input propositions JSONL (M2-05.2 schema) + a `processed/` run (parquet); output `resolved_v0.parquet` with verdict, reason, realized value, base value, fact accession and filing date, `resolved_at` (the filing date that first reported the target period), data versions. Read facts only through the module that implements `as_of` semantics; first-reported values only | `src/resolve/` + `pyproject.toml` + `uv.lock` | none | done: `src/resolve/rule.py`, `run.py` ([entry](../../worklog/paranxia919/1016.md)) |
| M2-06.3 | Tests with tiny inline fixtures: table-driven predicate cases (point / range / at-least; boundary equality; missing fact; derived Q4; suspect concept); an assertion that `resolved_at` is after the claim's `t0` and the target period ends after `t0`; a test that `*_latest` columns are never read | `tests/resolve/` offline | none | done: `tests/resolve/`, 48 passed offline ([entry](../../worklog/paranxia919/1016.md)) |
| M2-06.4 | Run on the few-shot LLM propositions (`ext_doc_v1`) for tier-3 revenue claims; report the verdict distribution and the reason distribution on the development split; list the claims blocked by D7; state that no person checked the extraction output, so extraction errors are not separated from resolver errors | report + `resolved_v0.parquet` | none | done: run on all 43,236 `ext_doc_v1` records, report `docs/evidence/ms2/resolver_v0_report.md` ([entry](../../worklog/paranxia919/1016.md), PR 49) |
| M2-06.5 | Container `resolve` for compose: reads the sample `processed` tables, writes `resolved_v0.parquet` and logs its `DATA_VERSION` line (M2-02.2) | Dockerfile + compose service (with M2-01) | none | done: image rebuilt and run in `make run` on 2026-10-17 ([entry](../../worklog/paranxia919/1017.md)) |

## Acceptance

- `uv run --project src/resolve pytest tests/resolve -q` passes offline; quote passed / failed / skipped.
- `resolved_v0.parquet` for the full r2 tier-3 revenue claims: verdict counts by reason.
- A leakage test exists and passes: no resolver output uses a fact first filed after its `resolved_at`.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Tier-3 sentences collapse to meaningfully fewer claims (press-release headline and outlook table repeat the same guidance) | M3-01.10; compare 1,065 sentences with the de-duplicated count |
| 2 | Fiscal-calendar mapping from "second quarter of fiscal 2018" to `period_end` is available in `fin_periods` (`fiscal_year`, `fiscal_quarter`) | read `src/process/fiscal.py` and sample 20 propositions |
| 3 | Revenue guidance is almost always GAAP (so basis rarely blocks) | hand-classify 30 tier-3 revenue sentences |
| 4 | `xbrl.as_of` can be reused unchanged from the resolver | read `src/process/xbrl.py`; a cross-stage import is a contract: document it in both READMEs |
| 5 | Gross-margin guidance is too sparse for a scored second family (41 tier-3 sentences, 16 company-years) | M3-01.10 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D6 second family | gross margin (tier 3 + direction-only); capex; both as direction-only | decide from M3-01.10 by 2026-10-27; lean capex scored, gross margin direction-only | capex needs a lexicon and a new processed run id: schedule in M3-01 |
| D7 revenue rule | keep literal; CHTR override; priority guard | keep the literal rule for MS2 | CHTR FY2022-25 claims come out `indeterminate`; list them |
| Range predicate | `>= low end`; within range; both stored | `>= low end` as the verdict, both diagnostics stored | affects every number downstream; ADR 0003 records the rejected option |
| Import of `process` code | import `xbrl.as_of`; re-implement | import (same repo, one logic) | a stage-contract note in `src/process/README.md` |

## Risks and fallbacks

- Extraction errors can corrupt period/basis mapping. Compare against human-audited references and report extraction and resolver errors separately; ambiguous rows remain indeterminate.
- Cross-company comparability of "revenue" is a concept problem, not a rule problem: 31 companies switch revenue concept at the 2018 standard (`docs/STATUS.md` caveat 8). The resolver compares like with like within a company.
- If the schema from M2-05.2 slips, define a private input format in `src/resolve/` and adapt later; record it.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-16 | paranxia919 (new owner) | claim | Owner set to paranxia919 (was TBD) in this header, the milestone 2 index, the roadmap and `docs/STATUS.md`. Status, tasks and due date unchanged; the owner's follow / modify / reject audit of the task text comes with the first implementation PR. |
| 2026-10-16 | paranxia919 (owner) | follow | Status `in-progress`. Decisions for the auditor taken at the plan's defaults: D7 keep the literal rule; range predicate `>= low end` with `within_range` / `above_high` stored; import `xbrl.as_of`. Recorded in ADR-0012 (proposed), which also lists the open point-guidance tolerance and the rejected predicate options (the plan's reference to ADR 0003 was wrong: ADR-0003 is about market data). M2-06.4 text: the human-verified sample of ADR-0010 replaces the M2-04 audit references, and the B0 comparison is dropped (B0 cut, ADR-0011). M2-06.1-.3 done; M2-06.4 run done, the human-verified comparison pending. |
| 2026-10-17 | paranxia919 (owner) | modify | ADR-0010 rejected by the team (no human verification of the extraction output): M2-06.4's separate resolution of human-verified propositions is cut and the task is `done`; the report says no person checked the extraction output. Team decision of 2026-10-17 relayed by paranxia919: point guidance gets a rounding tolerance (ADR-0012 option 3). |
| 2026-10-17 | paranxia919 (owner) | follow | M2-06.5 done (resolver in the sample stack); all tasks done, plan `done`. |
