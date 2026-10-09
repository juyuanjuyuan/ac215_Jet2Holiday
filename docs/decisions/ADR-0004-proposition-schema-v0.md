# ADR-0004: Proposition schema v0 (the record extract hands to resolve and predict)

- Status: proposed (draft; needs the resolve and predict owners, both TBD on 2026-10-09, or the team, to agree in the PR)
- Date: 2026-10-09
- Raised by: longtimenos, in `docs/worklog/longtimenos/1009.md` (entry "M2-05: extraction baselines ...") for task M2-05.2
- Decided by: _pending_

## Context
`docs/architecture.md` lists the proposition record as a contract with no file behind it: "example record in the detailed proposal; freeze it as an ADR plus a schema file when extract starts".
Extract starts now (M2-05). Resolve v0 (M2-06.3) reads "propositions JSONL (M2-05.2 schema)", and predict will train on the same fields.
Without a fixed schema, each consumer would guess field names and enums, and the zero-shot and LoRA extractors (M2-05.4, M3-02) would have nothing to be constrained against.

## Options
1. **JSON Schema file versioned in the repo (`v0`), validated on every prediction.** Cheap to check, works for structured LLM output and for constrained decoding later. A field change is a new version and an ADR.
2. Pydantic models in Python only. Convenient in code, but not readable by non-Python tools or an LLM's structured-output API without an export step, and easy to change silently.
3. No schema until the LoRA model exists (M3-02). Resolve and predict would start without a contract; that is what the architecture doc warns against.

## Decision
Option 1. `src/extract/schema/proposition.schema.json` (JSON Schema 2020-12, `schema_version: "v0"`), validated by `src/extract/schema.py`. Its fields:
- **The detailed proposal's example record:** `cik`, `source`, `raw_span`, `metric` (`family`, `concept`, `basis`), `direction`, `target_period`, `comparison` (`type`, `base_period`),
  `magnitude` (`op`, `value`, `low`, `high`, `unit`, `source`), `conditionality`, `hedge_strength`, `resolvability_tier`.
- **Additions:**
  - `proposition_id` (`<sent_id>#<n>`);
  - `source.sent_id`, `source.char_start`, `source.char_end`, `source.t0_date`, which tie the record to `processed/` and to the point-in-time rule;
  - `is_forward_looking` and `fls_specificity`, the T1 decision;
  - `target_period.kind` and `target_period.quarters_ahead`;
  - `extractor` (`name`, `version`, `model_id`, `model_revision`, optional `scores`), the provenance of every record.
- **Enums:**
  - `metric.family` ∈ revenue | gross_margin | capex | other | none (scope: revenue first, gross margin, capex fallback, AGENTS.md section 5);
  - `direction` ∈ increase | decrease | flat | none;
  - `comparison.type` ∈ yoy | qoq | sequential | level | unspecified;
  - `magnitude.source` ∈ stated | imputed | none, so that imputed magnitudes support directional scoring only, as in the proposal;
  - `metric.basis` ∈ GAAP | non_GAAP | unclear. Non-GAAP claims are logged, not scored.
- **Period labels** use fiscal periods `FY2024`, `FY2024Q3`, `FY2023H2` (the fiscal year is the calendar year in which it ends, as in `src/process`).

Applies from MS2. A change to a field name, an enum or a required field is `v1` with a new ADR and the consumers' owners in the PR.

## Consequences
- Resolve v0 can be written against fixed field names. It decides itself how to map `metric.family` + `basis` to XBRL concepts (`metric.concept` may be null).
- `unspecified` comparisons and null `target_period.label` are allowed. The resolver must turn them into `indeterminate` with a reason; it must not guess (AGENTS.md section 5).
- The rule baseline fills `comparison.type` only from explicit words: 460 of the 500 seed sentences come out `unspecified`. This is the main gap for M3-02.
- Every baseline's output is checked: 1,000 of 1,000 B0/B1 records on the seed set were valid on 2026-10-09.

## Rollback plan
The schema is a file in git. Rolling back means keeping `v0` and not adopting a later version. Nothing downstream exists yet, so the cost of changing v0 before resolve is written is a few lines.
