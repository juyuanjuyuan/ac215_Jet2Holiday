# src/extract/: sentences -> proposition records

Turns candidate sentences from `processed/<run_id>/` into proposition records in a fixed schema. ADR-0005: a versioned few-shot LLM does the extraction (plan M2-05). Human-checked references from M2-04 give the prompt examples and an independent audit.

State on `main` (2026-10-10):
- **Present:** the schema contract and its validator (M2-05.2).
- **Not present:** the extractor, the rule baselines B0/B1 (M2-05.3; code exists on the unmerged branch `longtimenos/extract-m2-05-baseline-models`) and a container.

## Proposition schema v0 (contract; consumers: resolve M2-06, predict)

`schema/proposition.schema.json` is JSON Schema 2020-12, `schema_version: "v0"`. The fields and the reasoning are in ADR-0004 (proposed). `schema.py` validates a record:
- `schema.errors(record)` returns `[]` for a valid record;
- on top of JSON Schema it checks `char_end > char_start`, consistent `magnitude` fields, and that `proposition_id` starts with `source.sent_id`.

Changing a field name, an enum or a required field means `v1`: write an ADR and tag the consumers' owners. Adding an optional field is allowed in v0, recorded in ADR-0004's change list.

## Commands (from the repository root)

```bash
uv run --project src/extract pytest tests/extract -q -rs     # offline
```
