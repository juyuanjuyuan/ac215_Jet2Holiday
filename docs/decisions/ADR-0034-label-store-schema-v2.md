# ADR-0034: Label store schema v2 (gross margin, verdict source, claim lineage)

- Status: accepted 2026-11-12 by the M3-01 owner (ewu18); consumers are tagged in the PR (AGENTS.md section 3)
- Date: 2026-11-12
- Raised by: ewu18, M3-01.4 / M3-01.7 (`docs/worklog/ewu18/1112.md` "M3-01.4 / M3-01.7: label store schema v2 (ADR-0034)")
- Decided by: ewu18 (M3-01 owner), 2026-11-12
- Related: ADR-0023 (schema v1: columns are only ever added, under a new schema version and label run id), ADR-0033 (gross-margin rule),
  ADR-0032 (D26: every verdict carries its source), ADR-0006 (merge step and reaffirmation linker), ADR-0027 (directional predicate,
  proposed), ADR-0028 (predictor), ADR-0021 / ADR-0025 (API)

## Context
- `label_store_v1` (`labels_20261106_r1`) holds resolver v0 verdicts: revenue only. ADR-0023 left lineage, tiers and further families to a
  later schema version.
- Resolver v1 (`rule_gm.py`, ADR-0033) scores gross margin; claim lineage (`lineage.py`, M3-01.2) is built and tested; D26 (ADR-0032) asks
  every verdict to carry `verdict_source`.

## Decision
`label_store_v2`, built by `python -m src.resolve.label_store build --schema label_store_v2` (the default stays `label_store_v1`; its
output is byte-identical to before):
1. **Rule** `resolve_v1`: gross-margin records by ADR-0033, every other record by rule v0 (revenue rows equal to v1's, tested).
2. **Columns:** every `label_store_v1` column, in its order and meaning (`rule_version` = `resolve_v1`, `schema_version` =
   `label_store_v2`), then, in this order:

   | column | meaning |
   |---|---|
   | `target_value`, `base_value` | gross-margin rows: the target and comparison period's margin (ratio) or gross profit (USD); null for revenue |
   | `gm_reason` | process's `gm_reason` when a gross-margin row is `gm_unresolvable` |
   | `verdict_source` | `xbrl` for every row of rule v0 / v1 (ADR-0032); other sources come with their own rules |
   | `claim_id`, `duplicate_of`, `lineage_id`, `lineage_seq`, `event`, `prev_proposition_id`, `days_since_prev`, `reaffirms`, `link_status` | claim identity and lineage from `lineage.build` over the same records, with the label store's t0 (M3-01.2, ADR-0006) |
3. **Not in v2:** the directional verdict of ADR-0027 (proposed); capex (after M3-01.1); sources other than XBRL. Each comes as added
   columns or rows under a later schema version.
4. **Manifest:** as v1, plus `columns.added_v2`, scored rows by metric family outside the held-out split, the held-out scored total only,
   the number of lineages and in-filing duplicates.

## Consequences for consumers (they switch by choosing the label run id they read)
- **Predictor (M3-04 / M4-01, longtimenos / ewu18):** gross-margin rows carry new `quantity` values, so `NUMERIC_QUANTITIES` (`level`,
  `yoy_pct`) leaves them unmodelled; but `build_claims` and the fold base rates count every scored claim. Before training on a v2 run,
  filter `metric_family == "revenue"` or compute base rates per family (AGENTS.md: base rate per metric family).
- **API (M3-05 / M4-05, juyuanjuyuan):** the ledger groups by metric family, so gross-margin rows appear as their own family; the claim
  detail has no gross-margin wording for `target_value` yet. The deployed service keeps reading `labels_20261106_r1` until redeployed.
- Lineage columns allow counting claims instead of mentions (the API ledger note on M3-01.2).

## Rollback plan
Consumers keep or return to a `label_store_v1` run (create-only, unchanged). The builder keeps `label_store_v1` as its default.
