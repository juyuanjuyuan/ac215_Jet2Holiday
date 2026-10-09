---
title: Extraction examples and an independent quality audit
plan_id: M2-04
milestone: 2
stage: annotate
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-14
depends_on: []
course_reqs: [C2.5]
proposal_refs: ["team proposal MS2: hand-label 300-500 sentences to measure baseline errors", "detailed proposal: double-annotated seed set of at most 500 spans, Cohen's kappa reported"]
created: 2026-10-08
updated: 2026-10-09
---

# M2-04 Extraction examples and an independent quality audit

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

A versioned set of human-checked proposition examples supports few-shot extraction and an independent audit of the LLM preprocessing step. These are extraction references, not outcome training labels. Outcome labels come from subsequent first-reported XBRL facts through the resolver.

## Requirement trace

- Supports the data quality and early experiment evidence in C2.5. The course page does not prescribe 300-500 extraction labels or a two-rater design; those were proposal choices, not course requirements.
- ADR-0005 replaces the extraction training seed with prompt examples and a separate audit set. Keep annotations append-only and retain the original seed export.

## Current state (as of 2026-10-09)

- `annotations/seed_v0/seed_candidates.jsonl` contains 500 rule-flagged candidates with previous/next sentences and empty labels. No completed gold set is recorded.
- The seed omits comparison base, GAAP basis and target period. Rule features are heuristics, not gold.
- Sampling is restricted to rule-flagged candidates and over-represents high tiers. It supports weighted candidate-frame metrics, not population recall.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-04.1 | Guideline: forward-looking status, metric, direction, target fiscal period, comparison base, magnitude and unit, stated/imputed source, GAAP basis, conditionality and unscorable reason. Include worked examples and map to proposition schema v0 | `docs/annotation/guideline.md` | none | todo |
| M2-04.2 | Label/export schema adds comparison_base, basis, target_period, source offsets and dataset_role (`prompt_example`, `development_audit`, `final_audit`). Record ids, accession groups, hashes and annotation provenance | `docs/annotation/label_set.md` | none | todo |
| M2-04.3 | Spreadsheet export/import with enumeration validation; hide rule outputs from annotators; retain two raw readings when double-checked | `src/extract/annotate/` + offline tests | none | todo |
| M2-04.4 | Pilot on about 30 development sentences. Select a small, diverse subset as few-shot examples covering hard fields; use only filings available in the development period and record exact ids. Double-check ambiguous examples | prompt example export + pilot report | people-hours | todo |
| M2-04.6 | Independent quality audit, initially about 100-150 development sentences disjoint by accession from the prompt examples; freeze before the reported run. Expand the audit if intervals are too wide; keep the remaining 500-candidate pool for later checks | frozen audit manifest | people-hours | todo |
| M2-04.7 | Adjudicate discrepancies on every field needed for resolver inputs, including period, comparison, magnitude and basis. Keep raw readings; record which rows were double-checked | human-checked reference propositions | people-hours | todo |
| M2-04.8 | Report field accuracy, sample size, uncertainty and stratum weights; kappa only where two independent readings exist. Distinguish prompt development from untouched audit results | `docs/evidence/ms2/annotation_report.md` | none | todo |
| M2-04.9 | Publish examples, audit export and guideline under a new timestamped annotations prefix; never overwrite seed_v0 | append-only GCS export | **[SIDE EFFECT]** bucket write; owner approval | todo |
| M2-04.10 | Small offline fixture with anonymized annotator ids | `tests/extract/fixtures/` | none | todo |

## Acceptance

- Prompt examples and reported audit rows have no shared accessions. No 2025+ outcome-heldout claim is used to choose examples or revise prompts.
- Audit includes the hard fields required by resolution, not just T1-T3; counts and caveats are explicit.
- Export validation and offline tests pass; report skips. Publication is verified only after owner-approved upload.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Enough pre-2025 examples cover 8-K and 10-K/10-Q | candidate counts by issue date and accession |
| 2 | Independent audit is informative at 100-150 rows | bootstrap intervals and error categories; increase n if needed |
| 3 | References can be mapped to schema v0 | export validation; reconcile field meanings with PR #14 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Annotation scope | annotate all 500; pilot plus independent audit | pilot plus about 100-150 audit rows | smaller workload; state actual n, not the former 300-label floor |
| Double checks | all rows; ambiguous rows plus overlap sample | all prompt examples and an overlap audit sample | kappa only on genuinely independent overlap |

## Risks and fallbacks

- Prompt examples drawn from the evaluation set invalidate the reported result. Keep accession-disjoint roles and freeze manifests.
- Poor period/basis extraction corrupts resolver labels. Retain a manual review queue; do not treat schema validity as correctness.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-09 | juyuanjuyuan (Codex; team decision reported by owner) | modify | ADR-0005: outcome prediction is the only learned task; extraction uses LLM few-shot inference. Preserve existing implementation and evaluate preprocessing quality separately. |
