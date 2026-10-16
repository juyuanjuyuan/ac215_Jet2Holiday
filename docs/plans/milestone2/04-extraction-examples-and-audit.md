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
proposal_refs: ["ADR-0005: extraction examples and independent preprocessing audit", "ADR-0006: document-context extraction with LLM-drafted, human-reviewed examples", "ADR-0010: humans verify the LLM output instead of labelling an audit set"]
created: 2026-10-08
updated: 2026-10-15
---

# M2-04 Extraction examples and an independent quality audit

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decisions: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md), [ADR-0006](../../decisions/ADR-0006-document-context-extraction-rules.md) (examples), [ADR-0010](../../decisions/ADR-0010-human-verification-of-llm-extraction.md) (verification).

## Goal

Two human contributions to the extraction step, both references and never outcome labels: (1) a versioned set of few-shot examples, drafted by an LLM from document excerpts and reviewed by a person (ADR-0006, `examples_v1` frozen 2026-10-15); (2) **human verification of the extraction run's output** (ADR-0010): a random sample of the run's propositions checked field by field against the whole source document, plus whole-document recall reads, reported with sample sizes and intervals. Outcome labels come from subsequent first-reported XBRL facts through the resolver.

## Requirement trace

- Supports data quality and early experiment evidence in C2.5 through a pilot, reviewed prompt examples and a verification of the run output with stated sample sizes and uncertainty.
- Reviewed examples enter the prompt; verified rows measure the run. Annotation exports are append-only; publish each export under a new version.

## Current state (as of 2026-10-15)

- `annotations/seed_v0/seed_candidates.jsonl` contains 500 rule-flagged candidates with previous/next sentences and empty labels. Of the frozen manifest `m2_04_v1`, the 30 `prompt_example` rows (the pilot) and the 8 `guideline_example` rows are in use; the `development_audit` and `final_audit` rows are not exported (ADR-0010).
- Pilot: annotator A imported 30/30, annotator B pending (PR 26). These readings are the blind set of the anchoring check (ADR-0010).
- `examples_v1`: 13 LLM-drafted, human-reviewed examples frozen on 2026-10-15 (`data/annotation/examples_v1.jsonl`, `docs/annotation/examples.md` section 6); used by `ext_doc_v1`.
- `ext_doc_v1` (M2-05.4): shard 1 run and uploaded (808 filings, 9,098 records), shard 3 run and uploaded (808 filings, 8,755 records), shard 4 run and uploaded (808 filings, 8,231 records), shard 2 running. Nothing of its output has been verified by a person yet.
- The seed frame is restricted to rule-flagged sentences and misses most outlook-table rows (13.1% flagged); verification samples are therefore drawn from the run output, not from the seed.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-04.1 | Guideline: forward-looking status, metric, direction, target fiscal period, comparison base, magnitude and unit, stated/imputed source, GAAP basis, conditionality and unscorable reason. Include worked examples and map to proposition schema v0 | `docs/annotation/guideline.md` | none | done: `docs/annotation/guideline.md` v1 with 8 real negatives and 11 illustrative positives ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.2 | Label/export schema adds comparison_base, basis, target_period, source offsets and dataset_role (`prompt_example`, `development_audit`, `final_audit`). Record ids, accession groups, hashes and annotation provenance | `docs/annotation/label_set.md` | none | done: `docs/annotation/label_set.md`; frozen sampling manifest `data/annotation/m2_04_manifest_v1.json` (30 / 40 / 110 + 8 guideline rows, accession-disjoint, pre-2025 only) ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.3 | Spreadsheet export/import with enumeration validation; hide rule outputs from annotators; retain two raw readings when double-checked | `src/extract/annotate/` + offline tests | none | done: `src/extract/annotate/` (xlsx/csv export with dropdowns and no rule outputs, validated import, compare/adjudicate, schema-v0 conversion) ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.4 | Pilot on 30 development sentences, read independently by A and B and adjudicated: the **blind set** of the anchoring check in M2-04.5 (labels made without seeing model output; ADR-0010). The few-shot examples come from M2-04.10 | adjudicated pilot readings + pilot report | people-hours | in progress: A imported 30/30, B pending (PR 26); adjudication todo |
| M2-04.5 | **Verification sample of the run output (ADR-0010).** From `ext_doc_v1`, draw a random sample of propositions stratified by form, section and metric family, pre-2025 filings only, accession-disjoint from `examples_v1`: a *development* part (errors may change prompt or rules) and a *final* part (untouched until the run is reported), 100-150 propositions each; oversample rows where the verifier call said fix / drop / missed. Each verifier sees the proposition, the verifier call's verdict, the quote and the whole document, and marks every field correct or wrong with the corrected value. The 30 pilot rows are also verified so blind and verified labels can be compared | frozen verification manifest + verified rows | people-hours | todo (waits for shards 2-4 and the export tooling in ADR-0010) |
| M2-04.6 | Double-verify a subset (40 rows of the final part) and adjudicate disagreements on every field the resolver needs: period, comparison, magnitude, basis. Keep raw readings; record which rows were double-verified | adjudicated verified rows | people-hours | todo |
| M2-04.7 | Report, per field: precision on the verification sample with n and filing-bootstrap intervals; recall from the whole-document reads (M2-04.10) with n; agreement of the verifier call with the human verdicts; blind-vs-verified agreement on the 30 pilot rows; development and final parts separately. Call it "agreement with human verification", not accuracy against an independent gold set | `docs/evidence/ms2/annotation_report.md` | none | tooling partly done (`report`, `score`, kappa on double reads, accession bootstrap from PR 24); export/import of run records for verification is a follow-up (ADR-0010) |
| M2-04.8 | Publish examples, audit export and guideline under a new timestamped annotations prefix; never overwrite seed_v0 | append-only GCS export | **[SIDE EFFECT]** bucket write; owner approval | todo |
| M2-04.9 | Small offline fixture with anonymized annotator ids | `tests/extract/fixtures/` | none | done: `tests/extract/fixtures/annotate_seed_rows.jsonl` (12 public sentences in no role) + synthetic labels with codes A/B/ADJ ([entry](../../worklog/longtimenos/1010.md), PR 24) |
| M2-04.10 | Few-shot examples v1 for document-context extraction (ADR-0006): LLM-drafted excerpts with propositions and rationale from pre-2025 filings outside the seed set, human-reviewed, frozen for the prompt; plus the **whole-document recall read**: 10-20 development-period documents (8-K releases first) read end to end by a person who lists every forward-looking claim, compared with the run's output for those documents | `docs/annotation/examples.md`, `data/annotation/examples_v1*.jsonl`, recall-read sheet | people-hours (review, reading) | examples done: 13 reviewed and frozen 2026-10-15 (`examples_v1.jsonl`, sha256 `cfee92d1...`; [entry](../../worklog/longtimenos/1015.md), PR 32); recall read todo |

## Acceptance

- Prompt examples and verified rows have no shared accessions. No claim issued from 2025-01-01 is sampled for verification or used to choose examples or revise prompts.
- Verification covers the hard fields the resolver needs (period, comparison, magnitude, basis), not just forward-looking yes/no; counts, intervals and caveats are explicit; development and final parts are reported separately.
- The recall read exists for at least 10 documents and its result is in the report.
- Export validation and offline tests pass; report skips. Publication is verified only after owner-approved upload.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Verifiers do not just accept filled-in fields | blind-vs-verified agreement on the 30 pilot rows (ADR-0010); tighten the protocol if hard fields disagree beyond the stated share |
| 2 | 100-150 verified propositions per part give usable intervals | filing bootstrap; widen the sample if the interval on a hard field is wider than 10 points |
| 3 | The run's records map to the verification sheet and back | export/import round trip on a 12-record fixture |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Verification sample size | 100; 150; 300 propositions per part | 100-150, widen if needed | state actual n and intervals |
| Double verification | all rows; a 40-row subset of the final part | the 40-row subset | agreement only on genuinely independent double reads |
| Blind set | the 30 pilot rows; a fresh 30 | the pilot rows (A done, B pending) | no extra labelling before the first comparison |

## Risks and fallbacks

- Anchoring: a verifier accepts a wrong period because the field is already filled. The blind comparison measures it; if it is large, the final part is read blind for the hard fields.
- Verification measures only what the model produced. Misses are measured by the recall read, which is small; say so in the report.
- Prompt examples drawn from the verified set invalidate the reported result. Keep accession-disjoint roles and freeze manifests.
- Poor period/basis extraction corrupts resolver labels. Retain a manual review queue; do not treat schema validity as correctness.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-10 | longtimenos (owner) | modify | Followed the plan with these concrete choices: (1) pool = seed rows with t0_date < 2025-01-01 (434 rows, 366 filings); the 66 held-out-period rows are never selected or shown. (2) Roles 30 prompt_example (pilot, all double-read), 40 development_audit (single), 110 final_audit (40 double-read for kappa), plus 8 guideline_example rows used only in the guideline; one sentence per filing, roles accession-disjoint, quotas by form/section x rule tier; weights back to the candidate frame. Each annotator reads 125 sentences. (3) Agreement and accuracy compare proposition 1 plus the number of propositions; numeric values are not compared field by field in v1. (4) Publication prefix proposed as `annotations/m2_04_v1/<UTC>/` (D17, owner approval). |
| 2026-10-13 | longtimenos (owner) | modify | Added M2-04.10 after the whole-document trial (`docs/evidence/ms2/doc_level_trial.md`) and ADR-0006: few-shot examples become agent-drafted, human-reviewed document excerpts (`docs/annotation/examples.md`); the pilot rows can still join them. The audit sets are unchanged, but their frame cannot see outlook-table rows (13.1% rule-flagged), so a whole-document recall read is added. |
| 2026-10-15 | ewu18 (team decision of 2026-10-14; owner longtimenos to confirm in the PR) | modify | ADR-0010: the independent audit sets (M2-04.5-.7) are replaced by human verification of the `ext_doc_v1` output (random sample + recall reads); the pilot becomes the blind set; M2-04.10's examples are done (13 frozen). Goal, current state, acceptance, assumptions, decisions and risks replaced in place (AGENTS.md section 9 rule 10). Header unchanged, so index and roadmap rows keep their values. |
