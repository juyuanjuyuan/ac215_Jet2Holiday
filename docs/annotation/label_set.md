# M2-04 label set: roles, files, ids and provenance (M2-04.2)

How the human-checked references are sampled, stored and versioned. The labelling rules are in `docs/annotation/guideline.md`; the code is in `src/extract/annotate/` (`python -m src.extract.annotate --help`).
Plan: `docs/plans/milestone2/04-extraction-examples-and-audit.md`.

**Change of 2026-10-15 (ADR-0010).** The `development_audit` and `final_audit` sheets are **not exported or labelled**: the team verifies the extraction run's output instead of labelling an independent audit set. Of the frozen manifest only the 30 `prompt_example` rows (the pilot, now the blind set of the anchoring check) and the 8 `guideline_example` rows are used. Two roles are added for the verification work and need tooling (follow-up in ADR-0010):

| Role | Rows | Read by | Use |
|---|---|---|---|
| `llm_verification` | 100-150 per part (development, final) | one verifier; a 40-row subset of the final part by two | Propositions sampled from a run (first `ext_doc_v1`), shown with the verifier call's verdict, the quote and the whole document; each field marked correct or wrong with the corrected value. The final part is untouched until the run is reported. |
| `recall_read` | 10-20 documents | one reader each | Whole-document reads: every forward-looking claim in the document is listed and compared with the run's output (M2-04.10). |

Sections 1-3 below describe the frozen manifest `m2_04_v1` as designed; the audit roles in it are kept for the record and for the rollback in ADR-0010.

## 1. Sampling and roles (frozen manifest)

`data/annotation/m2_04_manifest_v1.json` (in git) is produced by `python -m src.extract.annotate sample`, seed 20261010. Reruns are byte-identical; a different manifest is refused, so a new design is a new version (`_v2`).

| Step | Rule |
|---|---|
| Pool | The 500 seed sentences of `annotations/seed_v0/seed_candidates.jsonl` (sha256 `00540d93...`, processed run `proc_20261002_r2`) with `t0_date < 2025-01-01`: **434 rows, 366 filings**. The 66 rows from 2025-2026 are the held-out period and are never selected, exported or shown (AGENTS.md section 5). |
| Strata | `form | section | rule tier` (20 strata). The tier is used only for sampling and is never shown to annotators. |
| Quotas | Each role's size is split over the strata in proportion to the pool (largest remainder). |
| Disjointness | At most one sentence per filing, and no filing in two roles. If a thin stratum runs out of unused filings, the rest of the quota is filled from the strata with the most unused rows; the manifest records how many (`shortfall_filled_from_other_strata`). |
| Weights | `weight` = the seed weight of the row (available / quota of its seed stratum, `qc/seed_strata.json`) x pool rows / role rows in its stratum. Weighted results estimate the pre-2025 rule-flagged candidate frame. They say nothing about forward-looking sentences the rules never flagged: there is no population recall. |

| Role | Rows | Read by | Use |
|---|---|---|---|
| `prompt_example` | 30 | A and B | The pilot (M2-04.4). After adjudication, a small diverse subset becomes the few-shot examples of the extractor (M2-05.4); the subset's ids are recorded with the extractor's `examples_id`. |
| `development_audit` | 40 | A or B (20 each) | Prompt iteration in M2-05: errors on these rows may change the prompt. |
| `final_audit` | 110 | 40 by both (kappa), 70 by one (35 each) | **Untouched** until the reported extraction run. Never used to choose examples or change prompts. Reported separately from `development_audit`. |
| `guideline_example` | 8 | nobody | Worked examples in the guideline; never part of another role. |

Each annotator reads **125 sentences**: 30 + 20 + 40 + 35. Row order in a sheet is a fixed shuffle, so the role is not visible.

## 2. Files

| File | Where | In git? |
|---|---|---|
| Manifest | `data/annotation/m2_04_manifest_v1.json` | yes |
| Blank sheets | `ingest_outputs/annotation_work/m2_04_v1_sheets_<UTC>/annotator_{A,B}.xlsx` (and `.csv`), `sheets.json` | no: they contain the sentence text; the export is reproducible from the manifest |
| Readings | `ingest_outputs/annotation_work/readings/{A,B,ADJ}.jsonl`: one line per sentence with `propositions` and provenance (`annotator`, `source_file`, `source_sha256`, `imported_at`, `manifest_sha256`) | no, until published (M2-04.8) |
| Adjudication sheet | `ingest_outputs/annotation_work/adjudication_<UTC>.xlsx`: disagreeing double reads, prefilled with A, with a `compare_note` naming B's values | no |
| References | `ingest_outputs/annotation_work/m2_04_v1_refs_<UTC>.jsonl`: schema-v0 records, `extractor.name = human_reference`, `extractor.version` = the export id, `extractor.parameters.annotator` = where the reference came from (`adjudicated`, `agreed (A)`, `single A/B`) | no, until published |
| Report | `docs/evidence/ms2/annotation_report.md`, from `report --out` | yes, once labels exist |

**Publication (M2-04.8, needs the owner's approval).**
- Readings, references, the manifest and the guideline version go to a new prefix: proposed `gs://claimledger/annotations/m2_04_v1/<UTC stamp>/`, create-only. The prefix name is part of decision D17.
- `annotations/seed_v0/` is never touched.
- The export id is the UTC stamp; every file's sha256 goes into `data_versions.yaml` (layer to be added) in the same PR.

## 3. Label fields and their schema-v0 mapping

Spreadsheet columns, allowed values and help text are defined once in `src/extract/annotate/fields.py` (`LABEL_COLUMNS`); the sheet's dropdowns and the importer use that list.

| Label column | Schema v0 field | Notes |
|---|---|---|
| `item_id` | `source.sent_id` (+ `source.*` from the seed row) | `proposition_id` = `<sent_id>#<prop_n>` |
| `prop_n` | suffix of `proposition_id` | 1, 2, ... without gaps |
| `is_forward_looking` | `is_forward_looking` | sentence level; `no` -> `unscorable_reason = not_forward_looking` |
| `metric_text` | (kept in the reading only) | the words of the sentence |
| `metric_family`, `basis` | `metric.family`, `metric.basis` | `metric.concept` stays null (the resolver maps concepts) |
| `direction` | `direction` | |
| `target_period`, `target_period_kind` | `target_period.label`, `.kind` | `quarters_ahead` null |
| `comparison`, `base_period` | `comparison.type`, `.base_period` | |
| `magnitude_op`, `value`, `low`, `high`, `unit`, `scale`, `magnitude_source` | `magnitude.*` | `scale` is applied at import (usd in dollars); `between` gets value = midpoint |
| `conditionality` | `conditionality` | |
| `unscorable_reason` | `unscorable_reason` | |
| `span_text` | `raw_span`, `source.char_start/char_end` | offsets = sentence offset + position of the span in the sentence |
| `confidence`, `notes` | (kept in the reading only) | |
| (derived) | `resolvability_tier` | 3 direction or level + magnitude + explicit period; 2 direction + period; 1 direction + vague period; 0 otherwise |
| (none) | `hedge_strength` | null: not labelled |

## 4. Import checks (a sheet with any error is rejected)

- Every value in a dropdown column is allowed. `target_period` and `base_period` match `FY2018`, `FY2018Q2` or `FY2018H2`.
- `item_id` is in the manifest and assigned to that annotator; every assigned sentence has a row; `prop_n` is 1..k.
- `is_forward_looking` is set on `prop_n` 1.
  - A `no` sentence has one row and no other labels.
  - A `yes` proposition has metric family, basis, direction, period kind, comparison, magnitude source, conditionality, span and confidence.
- Magnitude:
  - `none` means no op, value, unit or scale.
  - `stated` / `imputed` need op and unit; `between` needs low <= high; other ops need a value.
  - `usd` / `count` need a scale.
- `basis = non_GAAP` needs an `unscorable_reason`.
- `span_text` is an exact substring of the sentence; `confidence = unsure` needs notes.

## 5. What the report compares

Agreement, and later extractor accuracy, use **proposition 1** of each sentence plus the number of propositions. The fields are:
- `is_forward_looking`, `metric_family`, `basis`, `direction`;
- `target_period`, `target_period_kind`, `comparison`, `base_period`;
- `magnitude_op`, `unit`, `magnitude_source`, `conditionality`, `unscorable_reason`, `n_propositions`.

Fields below `is_forward_looking` are compared only where both sides say forward-looking. Numeric values are not compared field by field in v1: unit, op and source are. A value check is planned for v2 if the pilot shows it matters.

Kappa is reported only on sentences read independently by A and B (30 `prompt_example` + 40 `final_audit`). Intervals come from a bootstrap over filings (seed 20261010).
