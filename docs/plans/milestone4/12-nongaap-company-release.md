---
title: Non-GAAP claims verified from the company's own earnings release (ADR-0032 steps 1-2)
plan_id: M4-12
milestone: 4
stage: resolve
status: proposed
owner: paranxia919
reviewers: []
internal_due: 2026-11-23
depends_on: [M3-01, M3-02]
course_reqs: []
proposal_refs: ["ADR-0032 (D26): order of work, steps 1 and 2"]
created: 2026-11-12
updated: 2026-11-12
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

## Current state (as of 2026-11-12)

- Feasibility (`docs/experiments/ms3-nongaap-feasibility.md`, ewu18): 17,507 development non-GAAP claims with a magnitude (EPS 3,487,
  EBITDA 1,723, revenue 1,380, operating income 1,015, tax rate 804, free cash flow 692, FFO 579, unmatched 4,676) and 1,525 with a
  direction only. The release for the target period is in `processed/` for 98 %; a keyword match finds the right sentence for about a
  quarter (period mismatch, headers, narrative without a number, a different measure).
- No method spec, no code and no verdicts yet.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-12.1 | Method spec: how the target-period release is found (FY claims read the full-year figure, not the Q4 one), how the measure is matched (name variants, per-share vs margin vs amount), when the definition changed between guidance and release (reconciliation items) and the claim is `indeterminate`; the predicate is resolver v0's (ADR-0012) | spec in `src/resolve/README.md` or an ADR amendment | none | todo |
| M4-12.2 | Label-store schema v2 with M4-13: `verdict_source`, evidence (accession, sentence id or quote), `resolved_at`; ADR-0023 amended | ADR + schema | none | todo |
| M4-12.3 | Actual extractor: an LLM reads the release and returns the reported value, unit, period and the quoted sentence; model, prompt and parameters fixed and logged in the run manifest; the quote must appear in the release text | code + tests | **[SIDE EFFECT]** LLM calls over the releases (approved by the team, 2026-11-12) | todo |
| M4-12.4 | Verdicts for claims with a magnitude (step 1), then direction-only claims on the same actuals (step 2); counts by measure, source coverage and reasons for `indeterminate` | verdict table + counts | none | todo |
| M4-12.5 | Hand-checked sample of extracted actuals and verdicts, recorded with its sample and checks so the number is reproducible (AGENTS.md section 5) | `docs/evidence/` file | none | todo |
| M4-12.6 | New label run with the `company_release` verdicts, created with M4-13's | `labels/<run_id>/` | **[SIDE EFFECT]** create-only GCS write (ADR-0017) | todo |

## Acceptance

- Offline tests for the matcher, the quote check and the predicate pass; skipped count stated.
- The new label run's manifest lists the extractor model, prompt hash and counts per `verdict_source`; held-out rows show totals only.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The release states the full-year non-GAAP figure for FY claims | the hand-checked sample (M4-12.5) |
| 2 | The reconciliation table names the excluded items, so a definition change is detectable | the same sample |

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
