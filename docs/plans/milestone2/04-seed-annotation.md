---
title: Label the 500-sentence seed set with two annotators per sentence and report agreement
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
updated: 2026-10-08
---

# M2-04 Seed annotation

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
`gs://claimledger/annotations/seed_v1_<UTC stamp>/` holds a gold set of up to 500 sentences, each labelled independently by two people and adjudicated, plus a recall probe of non-candidate sentences, a guideline, and an agreement report (kappa by field). It is the ground truth for M2-05 and the seed for M3-02.

## Requirement trace
- C2.5 (baseline needs a measured error rate); team proposal MS2; detailed proposal "Evaluation: Extraction: 300-500 hand-labeled sentences, two independent annotators, Cohen's kappa reported".
- `skills/3-model-experiment.md` 3.4: seed set at most 500 spans, double-annotated, kappa reported; annotation exports are append-only in `annotations/`.

## Current state (as of 2026-10-08)
- `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl`: 500 candidate sentences with `prev_sentence` / `next_sentence` and an empty `annotation` object with these fields only: `is_forward_looking, tier, metric, direction, horizon, magnitude, hedge, conditional, notes, annotator, annotated_at`. Nobody has labelled (`docs/STATUS.md`).
- **Sampling frame:** drawn only from `is_candidate_fls` sentences, equal quota per stratum `(form, section, in_scope_metric, pre_tier)`, round-robin over years, fixed seed (`src/process/seed.py`). Consequences: (1) every seed sentence is already rule-flagged, so **recall of the rules cannot be estimated from it**; (2) stratum sizes differ a lot (candidates by `pre_tier` 0/1/2/3 = 127,662 / 13,602 / 2,072 / 2,210), so any pooled precision or accuracy must be re-weighted by stratum population or reported per stratum; (3) tier-3 sentences are heavily over-represented relative to the population.
- **Schema gap:** the seed fields have no slot for the comparison base (yoy / qoq / sequential / level), the GAAP basis, or the target period, which the proposition schema needs (detailed proposal: "the comparison base must be explicit").
- `seed_strata.json` records `available` and `quota` per stratum (use it for weights).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-04.1 | Annotation guideline v1: forward-looking vs not; span boundaries; metric family (revenue, gross margin, capex, other, none); direction; target period and horizon kind; comparison base; magnitude value, unit and whether stated or imputed; GAAP / non-GAAP / unclear basis; conditionality; hedge strength; resolvability tier 0-3 as in the detailed proposal; an "unscorable reason" field. Include 3 worked examples per field taken from the 500 | `docs/annotation/guideline.md` | none | todo |
| M2-04.2 | Label set v1 = the seed fields plus `comparison_base`, `basis`, `target_period`, `unscorable_reason`; adjudicated record adds `agreement` per field. Record the mapping to the proposition schema (M2-05.2) | `docs/annotation/label_set.md` | none | todo |
| M2-04.3 | Tooling: default a spreadsheet export/import script (`src/extract/annotate/`): one sheet per annotator with sentence, previous / next sentence and dropdown fields; import validates enumerations. Label Studio is the alternative (heavier dependency: ask first) | script + tests | none | todo |
| M2-04.4 | Pilot: 30 sentences labelled by all annotators; compute kappa per field; fix the guideline; repeat until agreement is acceptable (suggested bar: kappa >= 0.6 on is_forward_looking, metric and direction; the team sets the bar) | pilot report in `docs/evidence/ms2/annotation_report.md` | none | todo |
| M2-04.5 | Recall probe: draw 150 sentences uniformly at random (fixed seed, stratified only by form) from sentences that are **not** `is_candidate_fls`, and mix them blind into the annotator queues so the annotator does not know which are probes. Script reads `sentences.parquet` of the current run; it does not create a new processed run | `seed_probe_v1.jsonl` + script | none | todo |
| M2-04.6 | Full labelling: each seed and probe sentence gets exactly two independent labels. Default assignment: five annotators, rotating pairs (650 sentences x 2 labels = 1,300 labels, about 260 per person, roughly 2 hours each at 30 s per label). Alternative: two fixed annotators label all 650 (about 5.5 hours each) | filled sheets | people-hours | todo |
| M2-04.7 | Adjudicate every disagreement on the decision fields by a third person; keep both raw labels and the final one | `gold_seed_v1.jsonl` | none | todo |
| M2-04.8 | Agreement report: Cohen's kappa per field (pooled over rotating pairs; say so), confusion tables, label distribution, stratum weights from `seed_strata.json`, and the sampling caveats above | `docs/evidence/ms2/annotation_report.md` | none | todo |
| M2-04.9 | Publish the export create-only to `gs://claimledger/annotations/seed_v1_<UTC stamp>/` (gold, raw labels, probe, guideline version, report). Never overwrite `seed_v0`. **[SIDE EFFECT]** bucket write; approval = the bucket owner | GCS objects | bucket write | todo |
| M2-04.10 | A 20-row anonymised fixture for offline tests under `tests/extract/fixtures/` (annotator ids are handles or hashes; no emails) | fixture | none | todo |

## Acceptance
- Gold file with N labelled sentences (state N; the target is 500 + 150 probe, the floor is 300 as in the proposal) and per-field kappa.
- Every gold row has two raw labels and an adjudicated label; no row has an empty required field.
- The report states the sampling frame and which metrics it supports (precision per stratum, re-weighted pooled precision; recall only from the probe).
- Export objects exist in GCS under a new prefix: `gcloud storage ls gs://claimledger/annotations/` (record the listing).

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | The candidates file has the fields listed above | read the first line of `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl` (`gcloud storage cat`) or of the local copy under `ingest_outputs/processed_local/proc_20261002_r2/annotations/seed_v0/` |
| 2 | Five people can each give about 2 hours before 10-13 | ask at the audit meeting |
| 3 | The stratum quotas are in `seed_strata.json` | same folder |
| 4 | Non-candidate sentences exist in plenty to sample from | 1,673,158 sentences, 145,546 candidates (2026-10-08, local r2) |
| 5 | SEC filing text may sit in a spreadsheet shared among teammates | it is public filing text, not licensed transcripts (AGENTS.md section 5); keep sheets private to the team anyway |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Rater design | 2 fixed raters for all; 5 raters with rotating pairs | rotating pairs | pooled kappa instead of a single pair's kappa; faster wall-clock; the detailed proposal says "two independent annotators", so say how this differs |
| Include the recall probe | yes (150); no | yes | without it the rule baseline's recall is unknowable and M2-05 can only report precision |
| Agreement bar | kappa 0.6; 0.7; none | 0.6 on the three decision fields | below the bar the guideline is revised, not the labels dropped |
| Where the gold file lives in git | only in GCS; also a copy in `data/annotations/` | only in GCS plus a 20-row fixture | a tracked copy would be a second source of truth |

## Risks and fallbacks
- Not enough labelled sentences by 10-14. Fallback: freeze at what exists (at least 300 or state the shortfall) and report the count with every metric.
- Low kappa on "tier" and "horizon" is likely (they depend on several sub-decisions). Report it; do not hide it. Tier can be derived from the other fields instead of labelled directly, which removes one source of disagreement: audit option.
- Annotators see `pre_tier` and rule outputs in the candidate file: hide them (anchoring) in the annotator sheets; keep them in the gold file for analysis.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
