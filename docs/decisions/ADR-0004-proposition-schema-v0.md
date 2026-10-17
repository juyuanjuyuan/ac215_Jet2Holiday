# ADR-0004: Proposition schema v0 (the record extract hands to resolve and predict)

- Status: accepted 2026-10-17 (team decision, recorded by juyuanjuyuan: `ext_doc_v1` is written in schema v0 and the M2-06 resolver v0 reads it; the predict owner is TBD). Proposed 2026-10-10
- Date: 2026-10-09; revised 2026-10-10 for ADR-0005
- Raised by: longtimenos, first in the closed PR 14 (`docs/worklog/longtimenos/1009.md`, entry "M2-05: extraction baselines ..."), re-landed in `docs/worklog/longtimenos/1010.md` (entry "M2-05.2: proposition schema v0 ...") for task M2-05.2
- Decided by: the team, recorded 2026-10-17 by juyuanjuyuan (plan M2-05, task M2-05.2)

## Context
`docs/architecture.md` lists the proposition record as a contract with no file behind it: "example record in the detailed proposal; freeze it as an ADR plus a schema file when extract starts".
Extract starts now (M2-05). ADR-0005 (2026-10-09) makes a versioned few-shot LLM the extractor; human-checked propositions (M2-04) give its examples and an independent audit. Resolve v0 (M2-06) reads the propositions, and the outcome predictor uses the same structured fields as inputs.
Without a fixed schema, each consumer would guess field names and enums, the few-shot extractor (M2-05.4) would have nothing to constrain its output against, and the M2-04 guideline would have nothing to map to.

## Options
1. **JSON Schema file versioned in the repo (`v0`), validated on every prediction.** Cheap to check, works for structured LLM output and for constrained decoding later. A field change is a new version and an ADR.
2. Pydantic models in Python only. Convenient in code, but not readable by non-Python tools or an LLM's structured-output API without an export step, and easy to change silently.
3. No schema until the few-shot extractor exists. Resolve, predict and the M2-04 guideline would start without a contract; that is what the architecture doc warns against.

## Decision
Option 1. `src/extract/schema/proposition.schema.json` (JSON Schema 2020-12, `schema_version: "v0"`), validated by `src/extract/schema.py`. Its fields:
- **The detailed proposal's example record:** `cik`, `source`, `raw_span`, `metric` (`family`, `concept`, `basis`), `direction`, `target_period`, `comparison` (`type`, `base_period`),
  `magnitude` (`op`, `value`, `low`, `high`, `unit`, `source`), `conditionality`, `hedge_strength`, `resolvability_tier`.
- **Additions:**
  - `proposition_id` (`<sent_id>#<n>`);
  - `source.sent_id`, `source.char_start`, `source.char_end`, `source.t0_date`, which tie the record to `processed/` and to the point-in-time rule;
  - `is_forward_looking` and `fls_specificity`, the T1 decision;
  - `target_period.kind` and `target_period.quarters_ahead`;
  - `extractor`: the provenance of every record.
    - Required: `name`, `version`.
    - Optional: `model_id`, `model_revision`, `scores`.
    - Optional, added 2026-10-10 for ADR-0005: `provider`, `parameters`, and the sha256 of `prompt`, `examples` (with `examples_id`), `schema` and `input`. Together with the model these are the cache key and the version of an LLM extraction (`docs/data-versioning.md`, layer `extractions`).
  - `unscorable_reason` (optional, added 2026-10-10 for M2-04.1): why a claim cannot be scored against XBRL; the first applicable of `not_forward_looking`, `out_of_scope_metric`, `non_gaap_basis`, `no_target_period`, `no_direction_or_magnitude`, `no_comparison_base`, `other`.
- **Enums:**
  - `metric.family` ∈ revenue | gross_margin | capex | other | none (scope: revenue first, gross margin, capex fallback, AGENTS.md section 5);
  - `direction` ∈ increase | decrease | flat | none;
  - `comparison.type` ∈ yoy | qoq | sequential | level | unspecified;
  - `magnitude.source` ∈ stated | imputed | none, so that imputed magnitudes support directional scoring only, as in the proposal;
  - `metric.basis` ∈ GAAP | non_GAAP | unclear. Non-GAAP claims are logged, not scored.
- **Period labels** use fiscal periods `FY2024`, `FY2024Q3`, `FY2023H2` (the fiscal year is the calendar year in which it ends, as in `src/process`).

Applies from MS2. A change to a field name, an enum or a required field is `v1` with a new ADR and the consumers' owners in the PR. Adding an optional field stays `v0` and is listed under "Changes" below.

## Consequences
- Resolve v0 can be written against fixed field names. It decides itself how to map `metric.family` + `basis` to XBRL concepts (`metric.concept` may be null).
- `unspecified` comparisons and null `target_period.label` are allowed. The resolver must turn them into `indeterminate` with a reason; it must not guess (AGENTS.md section 5).
- The rule baseline fills `comparison.type` only from explicit words: 460 of the 500 seed sentences come out `unspecified`. This is the main gap the few-shot extractor (M2-05.4) has to close.
- Every extractor's output is checked: 1,000 of 1,000 B0/B1 records on the seed set were valid on 2026-10-09; two of them are kept as a test fixture so the v0 additions cannot break them.
- The few-shot extractor can ask for schema-constrained output and record `extractor.schema_sha256`.

## Rollback plan
The schema is a file in git. Rolling back means keeping `v0` and not adopting a later version. Nothing downstream exists yet, so the cost of changing v0 before resolve is written is a few lines.

## Changes
| Date | Change | Why |
|---|---|---|
| 2026-10-09 | v0 drafted in PR 14 (closed unmerged on 2026-10-10 by the ADR-0005 replan) | M2-05.2 |
| 2026-10-10 | Re-landed alone (no baselines). Optional `extractor.provider`, `parameters`, `prompt_sha256`, `examples_id`, `examples_sha256`, `schema_sha256`, `input_sha256`; optional `unscorable_reason`; validator checks magnitude consistency and `proposition_id` prefix | ADR-0005 (few-shot LLM provenance), M2-04.1 (unscorable reason) |
| 2026-10-13 | Optional `general_caveat`, `reaffirmation` (`refers_to`, `linked_proposition_ids`) and `duplicate_of`. Validator: a reaffirmation record has magnitude source `none`; `duplicate_of` points to another record | ADR-0006 (document-context extraction rules) |
