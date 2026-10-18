---
title: Extraction guideline and reviewed few-shot examples
plan_id: M2-04
milestone: 2
stage: annotate
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-10-14
depends_on: []
course_reqs: [C2.5]
proposal_refs: ["ADR-0005: extraction examples and independent preprocessing audit", "ADR-0006: document-context extraction with LLM-drafted, human-reviewed examples", "ADR-0010 (rejected 2026-10-17): no human verification of the LLM output"]
created: 2026-10-08
updated: 2026-10-17
---

# M2-04 Extraction guideline and reviewed few-shot examples

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decisions: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md), [ADR-0006](../../decisions/ADR-0006-document-context-extraction-rules.md) (examples), [ADR-0010](../../decisions/ADR-0010-human-verification-of-llm-extraction.md) (human verification, rejected 2026-10-17).

## Goal

The human contribution to the extraction step, a reference and never an outcome label: a guideline that maps every field to proposition schema v0, the annotation tools, and a versioned set of few-shot examples drafted by an LLM from document excerpts and reviewed by a person (ADR-0006, `examples_v1` frozen 2026-10-15). Nobody verifies or audits the extraction output (ADR-0010 rejected 2026-10-17). Outcome labels come from subsequent first-reported XBRL facts through the resolver.

## Requirement trace

- Supports the C2.5 data-quality documentation through the guideline and the reviewed, frozen prompt examples. MS2 has no human-measured extraction accuracy, and the submission says so (M2-08).
- The reviewed examples are in the prompt of every shard of `ext_doc_v1` (M2-05.4).

## Current state (as of 2026-10-17)

- Plan `done` 2026-10-17. Delivered: guideline v1 (.1), label set and frozen manifest `m2_04_v1` (.2), annotation tools (.3), offline fixture (.9) and `examples_v1`, 13 LLM-drafted, human-reviewed examples frozen on 2026-10-15 (`data/annotation/examples_v1.jsonl`, `docs/annotation/examples.md` section 6; .10). Every shard of `ext_doc_v1` used them; the run is complete (M2-05.4, PR 47).
- Cut on 2026-10-17 by team decision: the pilot (.4; only annotator A labelled, PR 26 closed unmerged), human verification of the run output and its report (.5-.7, ADR-0010 rejected), the whole-document recall read (part of .10) and the GCS publication (.8).
- `annotations/seed_v0/seed_candidates.jsonl` (500 rule-flagged candidates, labels empty) stays as published. The frozen manifest and the tools stay in the repo, so a human check can still be run later (ADR-0010 rollback plan).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-04.1 | Guideline: forward-looking status, metric, direction, target fiscal period, comparison base, magnitude and unit, stated/imputed source, GAAP basis, conditionality and unscorable reason. Include worked examples and map to proposition schema v0 | `docs/annotation/guideline.md` | none | done: `docs/annotation/guideline.md` v1 with 8 real negatives and 11 illustrative positives ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.2 | Label/export schema adds comparison_base, basis, target_period, source offsets and dataset_role (`prompt_example`, `development_audit`, `final_audit`). Record ids, accession groups, hashes and annotation provenance | `docs/annotation/label_set.md` | none | done: `docs/annotation/label_set.md`; frozen sampling manifest `data/annotation/m2_04_manifest_v1.json` (30 / 40 / 110 + 8 guideline rows, accession-disjoint, pre-2025 only) ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.3 | Spreadsheet export/import with enumeration validation; hide rule outputs from annotators; retain two raw readings when double-checked | `src/extract/annotate/` + offline tests | none | done: `src/extract/annotate/` (xlsx/csv export with dropdowns and no rule outputs, validated import, compare/adjudicate, schema-v0 conversion) ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.4 | Pilot on 30 development sentences, read independently by A and B and adjudicated: the **blind set** of the anchoring check in M2-04.5 (labels made without seeing model output; ADR-0010). The few-shot examples come from M2-04.10 | adjudicated pilot readings + pilot report | people-hours | **cut** 2026-10-17 (team decision): only annotator A labelled (30/30); B was never imported and PR 26 was closed unmerged on 2026-10-15. The blind set has no use without human verification (ADR-0010 rejected) |
| M2-04.5 | **Verification sample of the run output (ADR-0010).** From `ext_doc_v1`, draw a random sample of propositions stratified by form, section and metric family, pre-2025 filings only, accession-disjoint from `examples_v1`: a *development* part (errors may change prompt or rules) and a *final* part (untouched until the run is reported), 100-150 propositions each; oversample rows where the verifier call said fix / drop / missed. Each verifier sees the proposition, the verifier call's verdict, the quote and the whole document, and marks every field correct or wrong with the corrected value. The 30 pilot rows are also verified so blind and verified labels can be compared | frozen verification manifest + verified rows | people-hours | **cut** 2026-10-17 (team decision; ADR-0010 rejected): no human verification of `ext_doc_v1` |
| M2-04.6 | Double-verify a subset (40 rows of the final part) and adjudicate disagreements on every field the resolver needs: period, comparison, magnitude, basis. Keep raw readings; record which rows were double-verified | adjudicated verified rows | people-hours | **cut** 2026-10-17 (with M2-04.5) |
| M2-04.7 | Report, per field: precision on the verification sample with n and filing-bootstrap intervals; recall from the whole-document reads (M2-04.10) with n; agreement of the verifier call with the human verdicts; blind-vs-verified agreement on the 30 pilot rows; development and final parts separately. Call it "agreement with human verification", not accuracy against an independent gold set | `docs/evidence/ms2/annotation_report.md` | none | **cut** 2026-10-17 (with M2-04.5): no verified rows to report. The `report` and `score` tooling of PR 24 stays in `src/extract/annotate/` |
| M2-04.8 | Publish examples, audit export and guideline under a new timestamped annotations prefix; never overwrite seed_v0 | append-only GCS export | **[SIDE EFFECT]** bucket write; owner approval | **cut** 2026-10-17 (team decision): examples, guideline and manifest are versioned in git (`data/annotation/`, `docs/annotation/`); no new `annotations/` prefix |
| M2-04.9 | Small offline fixture with anonymized annotator ids | `tests/extract/fixtures/` | none | done: `tests/extract/fixtures/annotate_seed_rows.jsonl` (12 public sentences in no role) + synthetic labels with codes A/B/ADJ ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.10 | Few-shot examples v1 for document-context extraction (ADR-0006): LLM-drafted excerpts with propositions and rationale from pre-2025 filings outside the seed set, human-reviewed, frozen for the prompt; plus the **whole-document recall read**: 10-20 development-period documents (8-K releases first) read end to end by a person who lists every forward-looking claim, compared with the run's output for those documents | `docs/annotation/examples.md`, `data/annotation/examples_v1*.jsonl`, recall-read sheet | people-hours (review, reading) | examples done: 13 reviewed and frozen 2026-10-15 (`examples_v1.jsonl`, sha256 `cfee92d1...`; [entry](../../worklog/longtimenos/1015.md), PR 32); the recall read is **cut** 2026-10-17 (team decision, with M2-04.5) |

## Acceptance

- The guideline maps every field to proposition schema v0 and has worked examples.
- `examples_v1` is reviewed by a person and frozen with its sha256. Its examples come from filings with `t0_date` before 2025-01-01 outside the seed set, so no claim issued from 2025-01-01 is used to choose examples or revise prompts.
- The offline tests of the annotation and examples tooling pass; skips are reported.
- Every report of the extraction says that no person verified its output.

## Assumptions to verify

None open. The assumptions about the verification sample went with tasks .4-.7.

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Human check of the extraction output | verification sample plus recall read (ADR-0010); independent audit sets; none | decided 2026-10-17: none (team decision, ADR-0010 rejected) | no human-measured precision or recall for `ext_doc_v1`; extraction is reported with automated checks only (M2-05) |

## Risks and fallbacks

- No person has checked `ext_doc_v1` against its source documents. Schema validity, quote grounding and the verifier call's keep / fix / drop counts are not accuracy; no report may call them that.
- Poor period or basis extraction corrupts resolver labels. The resolver keeps ambiguous rows `indeterminate`; schema validity is not correctness.
- If a reviewer or the course staff asks for a human-measured number, the seed candidates, the frozen manifest and the export/import tools still exist for a verification sample or the independent audit (ADR-0010 rollback plan).

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-10 | longtimenos (owner) | modify | Followed the plan with these concrete choices: (1) pool = seed rows with t0_date < 2025-01-01 (434 rows, 366 filings); the 66 held-out-period rows are never selected or shown. (2) Roles 30 prompt_example (pilot, all double-read), 40 development_audit (single), 110 final_audit (40 double-read for kappa), plus 8 guideline_example rows used only in the guideline; one sentence per filing, roles accession-disjoint, quotas by form/section x rule tier; weights back to the candidate frame. Each annotator reads 125 sentences. (3) Agreement and accuracy compare proposition 1 plus the number of propositions; numeric values are not compared field by field in v1. (4) Publication prefix proposed as `annotations/m2_04_v1/<UTC>/` (D17, owner approval). |
| 2026-10-13 | longtimenos (owner) | modify | Added M2-04.10 after the whole-document trial (`docs/evidence/ms2/doc_level_trial.md`) and ADR-0006: few-shot examples become agent-drafted, human-reviewed document excerpts (`docs/annotation/examples.md`); the pilot rows can still join them. The audit sets are unchanged, but their frame cannot see outlook-table rows (13.1% rule-flagged), so a whole-document recall read is added. |
| 2026-10-15 | ewu18 (team decision of 2026-10-14; owner longtimenos to confirm in the PR) | modify | ADR-0010: the independent audit sets (M2-04.5-.7) are replaced by human verification of the `ext_doc_v1` output (random sample + recall reads); the pilot becomes the blind set; M2-04.10's examples are done (13 frozen). Goal, current state, acceptance, assumptions, decisions and risks replaced in place (AGENTS.md section 9 rule 10). Header unchanged, so index and roadmap rows keep their values. |
| 2026-10-17 | juyuanjuyuan (team decision; agent session; plan owner longtimenos) | modify | Plan closed as `done`. The team changed the plan while working and delivered the guideline, tools and `examples_v1`; it decided not to verify the extraction output in any form (ADR-0010 rejected). M2-04.4-.8 and the recall read of .10 cut with reasons. Title, goal, requirement trace, current state, acceptance, assumptions, decisions and risks replaced in place (AGENTS.md section 9 rule 10); file name kept so links stay valid. Header, MS2 index and roadmap rows synchronized. |
