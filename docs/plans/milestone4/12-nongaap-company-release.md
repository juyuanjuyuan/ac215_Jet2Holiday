---
title: Non-GAAP claims verified from the company's own earnings release (ADR-0032 steps 1-2)
plan_id: M4-12
milestone: 4
stage: resolve
status: done
owner: paranxia919
reviewers: []
internal_due: 2026-11-23
depends_on: [M3-01, M3-02]
course_reqs: []
proposal_refs: ["ADR-0032 (D26): order of work, steps 1 and 2"]
created: 2026-11-12
updated: 2026-11-30
---

# M4-12 Non-GAAP claims verified from the company's earnings release

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

Every non-GAAP claim with a magnitude, then every non-GAAP claim with a direction only, gets a verdict from the actual the company itself
reported in its earnings release for the target period, with `verdict_source = company_release` and the quoted evidence; the verdicts
reach consumers in a new label run (`label_store_v2`), reported apart from XBRL verdicts.

## Requirement trace

- ADR-0032 decisions 1-3, 5 and "before a new source's verdicts are published or used to train" (method spec, versioned runs, new label
  run); order of work steps 1 and 2.
- AGENTS.md section 5: point in time (`resolved_at` = acceptance time of the release), the issue-date split and purge, held-out use,
  no imputation; every verdict links to its source text.

## Current state (as of 2026-11-30)

- Feasibility (`docs/experiments/ms3-nongaap-feasibility.md`, ewu18): 17,507 development non-GAAP claims with a magnitude and 1,525 with a
  direction only; the release for the target period is in `processed/` for 98 %; a keyword match finds the right sentence for about a
  quarter.
- **Pilot (2026-11-13/14, PR #155, `docs/experiments/m4-12-nongaap-pilot.md`):** reader `src/resolve/nongaap_pilot.py`
  (`claude-sonnet-5-5`, quote must occur in the release) on 100 sampled shard-4 claims; v0's failure kinds became v1's prompt rules.
- **Full run, step 1 (2026-11-16/18, paranxia919, `docs/experiments/m4-12-nongaap-full.md`):** v1 over all 11 extraction shards on
  `proc_20261104_r1`, development only: 8,053 claims (214 companies), release found for 7,916, all answered; 5,321 fulfilled, 1,253
  not fulfilled, 1,479 indeterminate (80.9 % fulfilled of decided; revenue 730 indeterminate, 442 of them because the release reports only
  GAAP revenue). Rerun agreement with the pilot: 93 of 100 same verdict. Local outputs and `docs/evidence/m4/nongaap_full/v1/`; the
  verdicts reach consumers in `labels_20261120_r5` (M4-12.6).
- **Step 2, direction only (2026-11-18, paranxia919, `docs/experiments/m4-12-nongaap-direction.md`):** tier-2 claims with an explicit
  target, a stated direction and a year-over-year comparison, read for the reported change and judged with ADR-0027's predicate: 244
  claims (90 companies), 109 fulfilled, 49 not fulfilled, 86 indeterminate (69.0 % of decided; "flat" 30.6 %). Margin claims (a change in
  points), tier 1 (no target period) and `qoq` claims are left out. Nothing published.
- **Method spec (M4-12.1, 2026-11-18):** `src/resolve/README.md`, section "Non-GAAP verdicts from the company's earnings release".
- **Label-store schema (M4-12.2, 2026-11-19, ADR-0042):** `label_store_v5` puts the step-1 verdicts in the main verdict columns and the step-2 verdicts in the directional ones (`verdict_source` / `dir_verdict_source` = `company_release`, `evidence_accession`, `evidence_quote`, `resolved_at` = the release's acceptance date, the XBRL verdict kept beside it); M4-13 fills the same columns. Local dry build: 15,866 main rows (8,053 claims and their earlier mentions) and 446 directional rows.
- **Label run (M4-12.6, 2026-11-20):** `labels_20261120_r5`, one v5 run with M4-13's verdicts (13,130 rows from the company release).
- **Plan `done` (2026-11-30):** every task is `done` or `cut` (M4-12.5); no accuracy of the release reader is claimed.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-12.1 | Method spec: how the target-period release is found (FY claims read the full-year figure, not the Q4 one), how the measure is matched (name variants, per-share vs margin vs amount), when the definition changed between guidance and release (reconciliation items) and the claim is `indeterminate`; the predicate is resolver v0's (ADR-0012) | spec in `src/resolve/README.md` or an ADR amendment | none | done: the spec is `src/resolve/README.md`, "Non-GAAP verdicts from the company's earnings release" (claims, release, actual, verdict, point in time, versioning, what is not handled), checked against `nongaap_pilot.py` ([1118](../../worklog/paranxia919/1118.md), PR #174) |
| M4-12.2 | Label-store schema v2 with M4-13: `verdict_source`, evidence (accession, sentence id or quote), `resolved_at`; ADR-0023 amended | ADR + schema | none | done: ADR-0042, schema `label_store_v5` (`source_verdicts.py`, `label_store.py --company-release`), 9 offline tests; evidence columns shared with M4-13 ([1119](../../worklog/paranxia919/1119.md), PR #181) |
| M4-12.3 | Actual extractor: an LLM reads the release and returns the reported value, unit, period and the quoted sentence; model, prompt and parameters fixed and logged in the run manifest; the quote must appear in the release text | code + tests | **[SIDE EFFECT]** LLM calls over the releases (approved by the team, 2026-11-12) | done: `src/resolve/nongaap_pilot.py` (`config/nongaap_actual_v1_full.yaml`, `prompts/nongaap_actual_v1.md`), 45 offline tests; run over all 7,916 development claims with a release, every answer with config, prompt and schema sha256 ([1118](../../worklog/paranxia919/1118.md)); the run manifest of the label run is M4-12.6 |
| M4-12.4 | Verdicts for claims with a magnitude (step 1), then direction-only claims on the same actuals (step 2); counts by measure, source coverage and reasons for `indeterminate` | verdict table + counts | none | done: step 1 (5,321 fulfilled, 1,253 not fulfilled, 1,479 indeterminate of 8,053; `docs/experiments/m4-12-nongaap-full.md`, [1118](../../worklog/paranxia919/1118.md), PR #167); step 2 (109 fulfilled, 49 not fulfilled, 86 indeterminate of 244 direction-only claims; `docs/experiments/m4-12-nongaap-direction.md`, [1118](../../worklog/paranxia919/1118.md), PR #168) |
| M4-12.5 | Hand-checked sample of extracted actuals and verdicts, recorded with its sample and checks so the number is reproducible (AGENTS.md section 5) | `docs/evidence/` file | none | cut for MS4 (owner, 2026-11-30): no human checks (team decision 2026-11-12), as for M4-13.5; assumptions 1 and 2 stay unchecked and no accuracy is claimed. The automated checks stand: every quote occurs in its release, and 93 of the pilot's 100 claims get the same verdict on rerun (`docs/experiments/m4-12-nongaap-full.md`) |
| M4-12.6 | New label run with the `company_release` verdicts, created with M4-13's | `labels/<run_id>/` | **[SIDE EFFECT]** create-only GCS write (ADR-0017) | done: `labels_20261120_r5`, built and published by longtimenos with M4-13.6 on the owner's agreement ([entry](../../worklog/longtimenos/1120.md), PR #190) |

## Acceptance

- Offline tests for the matcher, the quote check and the predicate pass; skipped count stated.
- The new label run's manifest lists the extractor model, prompt hash and counts per `verdict_source`; held-out rows show totals only.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The release states the full-year non-GAAP figure for FY claims | unchecked (M4-12.5 cut) |
| 2 | The reconciliation table names the excluded items, so a definition change is detectable | unchecked (M4-12.5 cut) |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Train on `company_release` verdicts in the 2026-11-23 freeze | yes, as a separate family; not before MS5 | decided by the M4-01 owner in the experiment matrix | if the label run is late, the freeze uses XBRL verdicts only |

## Risks and fallbacks

- Matching is harder than the extractor's quote check shows: start with EPS, EBITDA and free cash flow, report the rest as not yet covered.
- Step 2 is late: ship step 1 in MS4 and step 2 in MS5.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-12 | paranxia919 (agent session) | follow | Plan created from the team's MS4 split v8; owner paranxia919. |
| 2026-11-14 | paranxia919 (owner; agent session) | modify | Status `in-progress` after the pilot (PR #155): Current state replaced; M4-12.1 to .4 `doing` with what the pilot delivered. Dates and dependencies unchanged. |
| 2026-11-18 | paranxia919 (owner; agent session) | modify | Full run of step 1: Current state replaced; M4-12.3 `done`, M4-12.4 step 1 done. Status, dates and dependencies unchanged. |
| 2026-11-18 | paranxia919 (owner; agent session) | modify | Step 2 (direction-only) run: Current state extended; M4-12.4 `done`. Status, dates and dependencies unchanged. |
| 2026-11-18 | paranxia919 (owner; agent session) | modify | M4-12.1 `done`: method spec written in `src/resolve/README.md`. Status, dates and dependencies unchanged. |
| 2026-11-19 | paranxia919 (owner; agent session) | modify | M4-12.2 `done`: ADR-0042, schema `label_store_v5`; Current state updated. Status, dates and dependencies unchanged. |
| 2026-11-20 | longtimenos (M4-13 owner; agent session, on the M4-12 owner's agreement) | modify | M4-12.6 `done`: `labels_20261120_r5`, one v5 run with M4-13 (M4-13.6); current state updated. Status, dates and dependencies unchanged. |
| 2026-11-30 | paranxia919 (owner; agent session) | modify | M4-12.5 cut for MS4 (no human checks, as M4-13.5); every task is `done` or `cut`, so the plan is `done`; current state updated; index and roadmap rows synced. Dates and dependencies unchanged. |
