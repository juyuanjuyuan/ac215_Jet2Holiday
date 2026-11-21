# ADR-0042: Label store schema v5 (verdicts from the company's earnings release, evidence, outcome date)

- Status: accepted 2026-11-19 by the M4-12 owner (paranxia919); the resolve owner and the consumers are tagged in the PR (AGENTS.md section 3)
- Date: 2026-11-19
- Raised by: paranxia919, M4-12.2 / M4-13.2 (`docs/worklog/paranxia919/1119.md`, "M4-12.2: label store schema v5")
- Decided by: paranxia919 (M4-12 owner), 2026-11-19
- Related: ADR-0032 (D26: every verdict carries its source and evidence; a new source reaches consumers in a new label run), ADR-0023
  (schema v1: columns are only ever added, under a new schema version), ADR-0034 (v2: `verdict_source`), ADR-0022 (v3: withdrawals),
  ADR-0027 (v4: directional verdict), ADR-0012 (resolver v0's predicate), the method spec in `src/resolve/README.md` ("Non-GAAP verdicts
  from the company's earnings release", M4-12.1)

## Context
- M4-12 scored the development non-GAAP claims from the company's own earnings release: step 1, claims with a magnitude (8,053 claims,
  `docs/evidence/m4/nongaap_full/v1/`); step 2, direction-only claims with ADR-0027's predicate (244 claims,
  `docs/evidence/m4/nongaap_direction/v1/`). These verdicts exist only as evidence tables. The label store has `verdict_source` (`xbrl`
  and, for withdrawals, `sec_filing_text`), but no column for another source's document, quote or outcome date, so no consumer can read them.
- M4-13 (non-numeric claims from later SEC filing text and web pages) needs the same: a source, the document, the quote and the date the
  outcome became public. M4-12.2 and M4-13.2 share this schema.

## Options
1. Separate tables per source next to `labels.parquet`: every consumer joins and chooses a verdict itself; two places to read one claim.
2. **The source's verdict in the label store's own verdict columns where XBRL could not decide, the XBRL verdict kept beside it** (chosen):
   one row per claim mention as now; rates per source come from `verdict_source`.
3. Replace decided XBRL verdicts too when the release disagrees: XBRL first-reported facts come first (ADR-0032), so no.

## Decision
`label_store_v5`, built by `label_store.py build --schema label_store_v5 --withdrawals <answers.jsonl> --company-release <run dir>
[--company-release <run dir>]` (rule `resolve_v3` = `resolve_v2` plus the release verdicts; the default schema stays `label_store_v1`; v1-v4
builds are unchanged):

1. **Input.** A scored `nongaap_pilot.py` run as kept in `docs/evidence/` (`verdicts.csv` or `verdicts.csv.gz`, `summary.json` with the
   reader's model, effort and config / prompt / schema sha256); one run per kind (magnitude, direction). Development claims and releases
   only (a gate stops otherwise).
2. **Rows.** The run's scored claim (its first development mention) and every other mention of the same claim (the run's claim key,
   recomputed from the record) issued before 2025-01-01 and before the release was accepted. Only rows whose XBRL verdict is
   `indeterminate` change; a held-out row never does. Every scored claim of the run must be a row of the label store (else STOP).
3. **Where.** Step 1 (magnitude) fills `verdict`, `reason`, `realized`, `resolved_at` (= the release's acceptance date), `verdict_source`
   = `company_release`. Step 2 (direction only) fills `dir_verdict`, `dir_reason`, `dir_realized`, `dir_resolved_at` and
   `dir_verdict_source` = `company_release`. The two sets of rows are disjoint (tier 3 vs tier 2).
4. **Order.** Release verdicts are applied before the withdrawals of ADR-0022 (a withdrawn claim becomes `withdrawn` with source
   `sec_filing_text`, `verdict_without_withdrawal` keeps the release verdict); `split` and `dir_split` are recomputed from the new outcome
   dates.
5. **Columns added after every `label_store_v4` column, in this order:**

   | column | meaning |
   |---|---|
   | `source_run` | run id of the non-XBRL source that set the verdict (main or directional); null on XBRL-only rows |
   | `verdict_xbrl`, `reason_xbrl`, `resolved_at_xbrl` | the rule's XBRL verdict before a non-XBRL source replaced it (main columns); null otherwise |
   | `evidence_accession` | the document the verdict comes from (the earnings release's 8-K accession) |
   | `evidence_url` | a web page's URL (M4-13's `web` source); null for `company_release` |
   | `evidence_quote` | the quoted sentence that states the actual |
   | `evidence_period` | the period the source states for the actual |
   | `evidence_computed` | True when the actual was computed from stated figures (allowed by the method spec) |
   | `dir_verdict_source` | `xbrl`, `company_release` or, for a withdrawn directional verdict, `sec_filing_text` |
   | `dir_verdict_xbrl`, `dir_reason_xbrl`, `dir_resolved_at_xbrl` | the directional XBRL verdict before a non-XBRL source replaced it |
6. **Manifest:** as v4, plus `columns.added_v5` and `sources`: per run its provenance, input sha256, claims, rows and other mentions, and
   development rows by source and verdict, main and directional (ADR-0032: rates per source). `counts.md` has the same.
7. **Checks.** `check.py`'s `scored_has_evidence` reads `evidence_accession` instead of `fact_accession` for rows whose source is not XBRL.
8. **M4-13** fills the same columns with `verdict_source` `sec_filing_text` or `web` when its verdicts are ready (an added input, the same
   schema); it does not need another schema version unless it adds columns.

## Consequences for consumers (they switch by choosing the label run id they read)
- **Predictor (M4-01 / M4-11, ewu18 / longtimenos):** v5 adds about 13,100 decided development rows of non-GAAP measures (EPS, EBITDA,
  operating income, free cash flow, FFO, revenue) next to about 7,500 XBRL ones (local dry build on `proc_20261104_r1`, no withdrawals).
  Base rates per metric family and per source (`verdict_source`); filter `verdict_source == "xbrl"` to reproduce a v4-like training set.
- **API (M4-05, juyuanjuyuan):** a claim detail can link to the release (`evidence_accession`) and show `evidence_quote`; the deployed
  service reads its label run id until redeployed.
- **Label checks (M4-14.4):** a v5 run passes `check.py labels` (dry build: 0 errors).

## Rollback plan
Consumers keep or return to a `label_store_v4` run (create-only, unchanged). The builder keeps `label_store_v1` as its default and v1-v4
builds are byte-for-byte what they were.
