---
title: Extraction examples and an independent quality audit
plan_id: M2-04
milestone: 2
stage: annotate
status: in-progress
owner: longtimenos
reviewers: []
internal_due: 2026-10-14
depends_on: []
course_reqs: [C2.5]
proposal_refs: ["ADR-0005: extraction examples and independent preprocessing audit"]
created: 2026-10-08
updated: 2026-10-13
---

# M2-04 Extraction examples and an independent quality audit

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

A versioned set of human-checked proposition examples supports few-shot extraction and an independent audit of the LLM preprocessing step. These are extraction references, not outcome training labels. Outcome labels come from subsequent first-reported XBRL facts through the resolver.

## Requirement trace

- Supports data quality and early experiment evidence in C2.5 through a pilot, prompt examples and an independent audit with stated sample sizes and uncertainty.
- Human-checked propositions support prompt examples and a separate audit set. Annotation exports are append-only; publish each export under a new version.

## Current state (as of 2026-10-09)

- `annotations/seed_v0/seed_candidates.jsonl` contains 500 rule-flagged candidates with previous/next sentences and empty labels. No completed gold set is recorded.
- The seed omits comparison base, GAAP basis and target period. Rule features are heuristics, not gold.
- Sampling is restricted to rule-flagged candidates and over-represents high tiers. It supports weighted candidate-frame metrics, not population recall.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-04.1 | Guideline: forward-looking status, metric, direction, target fiscal period, comparison base, magnitude and unit, stated/imputed source, GAAP basis, conditionality and unscorable reason. Include worked examples and map to proposition schema v0 | `docs/annotation/guideline.md` | none | done: `docs/annotation/guideline.md` v1 with 8 real negatives and 11 illustrative positives ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.2 | Label/export schema adds comparison_base, basis, target_period, source offsets and dataset_role (`prompt_example`, `development_audit`, `final_audit`). Record ids, accession groups, hashes and annotation provenance | `docs/annotation/label_set.md` | none | done: `docs/annotation/label_set.md`; frozen sampling manifest `data/annotation/m2_04_manifest_v1.json` (30 / 40 / 110 + 8 guideline rows, accession-disjoint, pre-2025 only) ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.3 | Spreadsheet export/import with enumeration validation; hide rule outputs from annotators; retain two raw readings when double-checked | `src/extract/annotate/` + offline tests | none | done: `src/extract/annotate/` (xlsx/csv export with dropdowns and no rule outputs, validated import, compare/adjudicate, schema-v0 conversion) ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.4 | Pilot on about 30 development sentences. Select a small, diverse subset as few-shot examples covering hard fields; use only filings available in the development period and record exact ids. Double-check ambiguous examples | prompt example export + pilot report | people-hours | todo |
| M2-04.5 | Independent quality audit, initially about 100-150 development sentences disjoint by accession from the prompt examples; freeze before the reported run. Expand the audit if intervals are too wide; keep the remaining 500-candidate pool for later checks | frozen audit manifest | people-hours | todo |
| M2-04.6 | Adjudicate discrepancies on every field needed for resolver inputs, including period, comparison, magnitude and basis. Keep raw readings; record which rows were double-checked | human-checked reference propositions | people-hours | todo |
| M2-04.7 | Report field accuracy, sample size, uncertainty and stratum weights; kappa only where two independent readings exist. Distinguish prompt development from untouched audit results | `docs/evidence/ms2/annotation_report.md` | none | tooling done (`report`, `score`; kappa only on double reads, accession bootstrap, stratum weights); the report itself waits for labels ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.8 | Publish examples, audit export and guideline under a new timestamped annotations prefix; never overwrite seed_v0 | append-only GCS export | **[SIDE EFFECT]** bucket write; owner approval | todo |
| M2-04.9 | Small offline fixture with anonymized annotator ids | `tests/extract/fixtures/` | none | done: `tests/extract/fixtures/annotate_seed_rows.jsonl` (12 public sentences in no role) + synthetic labels with codes A/B/ADJ ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.10 | Few-shot examples v1 for document-context extraction (ADR-0006): agent-drafted excerpts with propositions and rationale from pre-2025 filings outside the seed set, human-reviewed, 10-12 frozen for the prompt; plus a small whole-document recall read, because the audit frame (rule-flagged sentences) misses outlook tables | `docs/annotation/examples.md`, `data/annotation/examples_v1*.jsonl` | people-hours (review) | in progress: 28 drafts (106 propositions) checked and exported for review ([entry](../../worklog/longtimenos/1013.md)); review, freeze and recall read todo |

## Acceptance

- Prompt examples and reported audit rows have no shared accessions. No 2025+ outcome-heldout claim is used to choose examples or revise prompts.
- Audit includes the hard fields required by resolution, not just T1-T3; counts and caveats are explicit.
- Export validation and offline tests pass; report skips. Publication is verified only after owner-approved upload.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Enough pre-2025 examples cover 8-K and 10-K/10-Q | candidate counts by issue date and accession |
| 2 | Independent audit is informative at 100-150 rows | bootstrap intervals and error categories; increase n if needed |
| 3 | References can be mapped to schema v0 | export validation against proposition schema v0 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Annotation scope | annotate all 500; pilot plus independent audit | pilot plus about 100-150 audit rows | state actual n and uncertainty; expand if needed |
| Double checks | all rows; ambiguous rows plus overlap sample | all prompt examples and an overlap audit sample | kappa only on genuinely independent overlap |

## Risks and fallbacks

- Prompt examples drawn from the evaluation set invalidate the reported result. Keep accession-disjoint roles and freeze manifests.
- Poor period/basis extraction corrupts resolver labels. Retain a manual review queue; do not treat schema validity as correctness.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-10 | longtimenos (owner) | modify | Followed the plan with these concrete choices: (1) pool = seed rows with t0_date < 2025-01-01 (434 rows, 366 filings); the 66 held-out-period rows are never selected or shown. (2) Roles 30 prompt_example (pilot, all double-read), 40 development_audit (single), 110 final_audit (40 double-read for kappa), plus 8 guideline_example rows used only in the guideline; one sentence per filing, roles accession-disjoint, quotas by form/section x rule tier; weights back to the candidate frame. Each annotator reads 125 sentences. (3) Agreement and accuracy compare proposition 1 plus the number of propositions; numeric values are not compared field by field in v1. (4) Publication prefix proposed as `annotations/m2_04_v1/<UTC>/` (D17, owner approval). |
| 2026-10-13 | longtimenos (owner) | modify | Added M2-04.10 after the whole-document trial (`docs/evidence/ms2/doc_level_trial.md`) and ADR-0006: few-shot examples become agent-drafted, human-reviewed document excerpts (`docs/annotation/examples.md`); the pilot rows can still join them. The audit sets are unchanged, but their frame cannot see outlook-table rows (13.1% rule-flagged), so a whole-document recall read is added. |
