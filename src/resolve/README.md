# resolve: revenue guidance -> verdicts from first-reported XBRL (resolver v0, M2-06)

Owner: paranxia919. Plan: `docs/plans/milestone2/06-resolver-v0-revenue.md`. Rule decision: ADR-0012. Rule version `resolve_v0` (`rule.py`).

## Inputs and output (contract)
| | What | Where |
|---|---|---|
| in | proposition records, schema v0 (ADR-0004), one JSON per line | `gs://claimledger/extractions/<run_id>/shard_K/shard_K.records.jsonl` (run `ext_doc_v1`) |
| in | `fin_periods.parquet`, `dim_company.parquet`, `manifest.json` of a processed run | `gs://claimledger/processed/proc_20261002_r2/` |
| out | `resolved_v0.parquet`: one row per input record, sorted by `proposition_id` | `--out-dir`; the full run is published as `gs://claimledger/labels/resolve_v0/` (layer `verdicts`) |
| out | `resolved_v0.summary.json`: verdict and reason counts, input sha256, rule version, code commit, output sha256 | same folder |

Columns of `resolved_v0.parquet`: `processed_run`, `rule_version`, `proposition_id`, `cik`, `accession`, `doc_type`, `t0_date`, `target_label`, `comparison_type`, `unit`, `op`,
`magnitude_source`, `conditionality`, `verdict`, `reason` (null iff scored), `quantity` (`level` | `yoy_pct` | `yoy_usd` | `qoq_pct`), `guided_low`, `guided_high` (signed, on the scale of
`realized`), `tolerance` (point claims), `realized`, `target_revenue`, `base_revenue`, `within_range`, `above_high`, `period_type`, `period_start`, `period_end`, `derived` (Q4 = FY - 9M), `fact_accession`,
`base_fact_accession`, `resolved_at` (the date the realized number first became public), `withdrawal_checked` (always false in v0).
Units: `level` and `yoy_usd` in dollars, growth in percent (10% -> 10).

Cross-stage import: `rule.py` reads facts only through `src.process.xbrl.as_of` and uses `src.process.fiscal` (noted in `src/process/README.md`).

## Rule v0 (ADR-0012)
1. **Scored** only if revenue, GAAP, resolvability tier 3, no `unscorable_reason`, forward-looking. Otherwise `indeterminate` with the reason.
2. **Target period**: `FY2021` -> the FY row, `FY2021Q3` -> the Q row with those fiscal labels (Q4 is the derived FY - 9M YTD row). Half years are not mapped.
3. **Realized**: level + usd -> revenue; yoy + pct -> `revenue_yoy` x 100; qoq / sequential + pct -> `revenue_qoq` x 100; yoy + usd -> revenue minus the prior year's. All first-reported.
4. **Signs**: a decline written as positive numbers ("down 2% to 3%") is compared as -3 .. -2, and `>=` / `<=` swap; levels are taken as written.
5. **Predicate**: `between` -> `fulfilled` iff realized >= low; `=` -> realized >= value - tolerance (1 % of the amount for dollars, 0.5 point for growth rates); `>=` -> realized >= value;
   `<=` -> realized <= value. Equality counts as met. `within_range`, `above_high` are diagnostics.
6. **Point in time**: `resolved_at` = known date of the realized quantity; the row is re-read through `xbrl.as_of(fin, cik, resolved_at)`. A verdict needs `period_end > t0_date` and `resolved_at > t0_date`.
7. **`withdrawn`** is never assigned in v0.

Reasons for `indeterminate`, in the order they are checked:

| Reason | Meaning |
|---|---|
| `not_forward_looking`, `out_of_scope_metric`, `non_gaap_basis`, `basis_unclear`, `tier_below_3`, `unscorable_by_extractor` | not in v0 scope (from the extractor's fields) |
| `no_target_period`, `half_year_not_mapped_v0` | no usable fiscal label |
| `comparison_not_supported_v0`, `unit_not_supported_v0`, `no_magnitude`, `base_period_not_prior_year` | the claim's comparison / unit / numbers have no v0 rule |
| `company_unknown` | CIK not in `dim_company` |
| `company_stopped_reporting` | no fact, and the company stopped SEC reporting before the period's results (acquired, private): never resolvable |
| `not_yet_reported` | no fact, and the period ends after the company's last filing in the processed run: an **open** claim |
| `fact_missing` | no fact although the company reported later |
| `target_period_ambiguous` | the fiscal label matches more than one period or an ambiguous one |
| `revenue_concept_suspect` | D7: the literal revenue rule chose a partial concept for that period |
| `target_period_ended_before_t0` | the period had ended at t0: a preliminary result, not a forecast |
| `base_fact_missing` | yoy / qoq not computable (comparison period missing) |
| `outcome_known_at_t0` | the realized number was public on or before t0 |

Run-time gates (the run stops if one fails): verdicts and reasons in the fixed sets; a reason iff `indeterminate`; every scored row has `resolved_at > t0_date` and `period_end > t0_date`;
no `proposition_id` repeats.

## Commands (from the repository root)
```bash
uv run --project src/resolve pytest tests/resolve -q -rs     # offline, inline fixtures
# inputs: copies of the bucket objects above in ingest_outputs/resolve_cache/ (gitignored)
uv run --project src/resolve python -m src.resolve.run \
    --propositions 'ingest_outputs/resolve_cache/ext_doc_v1/shard_*.records.jsonl' \
    --processed-dir ingest_outputs/resolve_cache/proc_20261002_r2 --out-dir ingest_outputs/resolve/ext_doc_v1
```
Compose runs it on the sample: `--propositions /data/sample/extractions/ext_doc_v1.records.jsonl --processed-dir /data/sample/processed --processed-run sample-5co-r2`.
The sample records are rebuilt with `scripts/make_sample_extractions.py`. Without `--propositions` the command only writes a `stage_status.json` with `"implemented": false`.

## Gross-margin rule (M3-01.4, ADR-0033): `rule_gm.py`
`run.resolve_all(recs, fin, dim, rule_version="resolve_v1")` resolves gross-margin records with `rule_gm.resolve_gm` and every other
record with rule v0; the default `resolve_v0` is unchanged (the label store `labels_20261106_r1` and its builder use it). In `resolve_v1`
every row gets `target_value`, `base_value` and `gm_reason` (null for revenue rows); revenue rows are otherwise identical to v0 (tested).
Quantities `gm_level_pct`, `gm_yoy_bps`, `gm_qoq_bps`, `gp_level_usd`, `gp_yoy_pct`; extra reasons `segment_metric`,
`unit_not_supported_v1`, `gm_unresolvable`. Not in a label store yet: that needs the next schema version (its own ADR).

## Split and purge (M3-01.6): `split.py`
The one shared implementation of AGENTS.md section 5's split; every reader of labels uses it (label store M3-01.7, predictor M3-04, Vertex
pipeline M3-03). By issue date t0 and the date the outcome became public (`resolved_at`):

| Split | Rule | Use |
|---|---|---|
| `development` | t0 before 2025-01-01, outcome public before 2025-01-01, or nothing to wait for (`indeterminate` for a scope reason) | fitting, model selection |
| `purged` | t0 before 2025-01-01, outcome public on or after 2025-01-01, or still `not_yet_reported` | nothing (counted only) |
| `heldout` | t0 on or after 2025-01-01, outcome public, or nothing to wait for | the final evaluation only (M4-02, M5-05) |
| `live` | t0 on or after 2025-01-01, `not_yet_reported` | the open claims the app predicts (D13) |

- `assign_split(df)` adds the `split` column (labelling a row is not a use of it); `split_counts(df)` gives the counts table.
- `read_split(path, "development")` filters t0 in the parquet reader, so no held-out row is loaded; `"live"` loads only open claims.
- `read_split(path, "heldout", final_evaluation=True, purpose="...")` is the only way to get held-out rows; each call appends a line to
  `ingest_outputs/heldout_access.jsonl` and warns. A test fails if `final_evaluation=True` appears anywhere else in `src/` (add an evaluation
  entry point to its allow-list in that entry point's PR).
- The boundary equals `src/predict/data.py` `DEV_END` (a test checks it); the predictor can switch to `read_split` without a change in rows.

## Label store (M3-01.7, M3-01.11): `label_store.py`
Schema `label_store_v1`, ADR-0023 (accepted 2026-11-12). One table over every extraction run against ONE processed run:

```bash
uv run --project src/resolve python -m src.resolve.label_store build --label-run-id labels_YYYYMMDD_rN \
    --processed-dir <processed run folder with fin_periods, dim_company, filings, manifest.json> \
    --extraction ext_doc_v1='<dir>/shard_*.records.jsonl' --extraction ext_doc_v1_d25='...' --extraction ext_doc_v1_d25b='...'
uv run --project src/resolve python -m src.resolve.label_store publish --dir ingest_outputs/labels/labels_YYYYMMDD_rN
# the sample: --processed-dir data/sample/processed --processed-run sample-5co-r2 --extraction ext_doc_v1=data/sample/extractions/ext_doc_v1.records.jsonl
```

- Columns: the resolver v0 columns above, unchanged and in order, then `label_run_id`, `schema_version`, `extraction_run`, `sent_id`,
  `section`, `char_start`, `char_end`, `metric_family`, `metric_basis`, `direction`, `extractor_tier`, `quarters_ahead`, `t0_record`,
  `t0_from`, `split`, `company_group`, `inclusion_prob`, `claim_key` (meanings in ADR-0023).
- t0: each record's `source.t0_date` is replaced by the processed run's `filings.parquet` t0 of its accession (ADR-0019), so all extraction
  runs share one t0 rule; the record's value stays in `t0_record`.
- Stops on: a run id not shaped `labels_YYYYMMDD_rN`, an output folder already used, a `proposition_id` in two runs, a row without t0,
  and the resolver's own gates.
- `manifest.json` and `counts.md`: input sha256s, code commit (and uncommitted changes under `src/`), rows by run, split and verdict
  (held-out: total only), scored rows by split and company group, t0 changes, coverage of the 350 (the 11 `still_held` listed).
- `publish`: create-only (`gcloud storage cp --no-clobber`; stops if `labels/<id>/` has objects or cannot be listed), then lists and reads
  back the `labels.parquet` sha256. Register the run in `data_versions.yaml` in the PR that publishes it.

## Label store schema v2 (ADR-0034): `label_store.py build --schema label_store_v2`
The default stays `label_store_v1` (byte-identical to before). `label_store_v2` resolves with `resolve_v1` (gross margin by
`rule_gm.py`, everything else by rule v0) and appends `target_value`, `base_value`, `gm_reason`, `verdict_source` (`xbrl`) and the lineage
columns of `lineage.py` (`claim_id`, `duplicate_of`, `lineage_id`, `lineage_seq`, `event`, `prev_proposition_id`, `days_since_prev`,
`reaffirms`, `link_status`) after the v1 columns. Publish as for v1 (`publish`, create-only).
First v2 run: `labels_20261112_r1` (2026-11-12, code 2d1367e, same inputs as `labels_20261106_r1`; `data_versions.yaml` layer
`labels_20261112_r1`, counts in `docs/evidence/ms3/labels_20261112_r1/`). Consumers still read `labels_20261106_r1` until their owners switch.
```bash
uv run --project src/resolve python -m src.resolve.label_store build --schema label_store_v2 --label-run-id labels_YYYYMMDD_rN \
    --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 \
    --extraction ext_doc_v1='ingest_outputs/resolve_cache/ext_doc_v1/shard_*.records.jsonl' \
    --extraction ext_doc_v1_d25='ingest_outputs/resolve_cache/ext_doc_v1_d25/shard_*.records.jsonl' \
    --extraction ext_doc_v1_d25b='ingest_outputs/resolve_cache/ext_doc_v1_d25b/shard_*.records.jsonl' --out-dir ingest_outputs/labels
```

## Withdrawals (M3-01.5, ADR-0022): `withdrawal_scan.py`, `withdrawal_classify.py`, `withdrawn.py`, schema `label_store_v3`
Rule `resolve_v2` = `resolve_v1` plus `withdrawn`. Three steps, all on the processed run the labels are built from:
1. `withdrawal_scan.py`: the phrase list `config/withdrawal_lexicon_v2.yaml` finds candidate sentences (`candidates.csv`, with a stable
   `candidate_id`; `counts.json`; `summary.md`). Read-only; decides nothing.
2. `withdrawal_classify.py`: one `claude -p` call per candidate (frozen model and prompt, `config/withdrawal_classify_v1.yaml`,
   `prompts/withdrawal_classify_v1.md`); writes `answers.jsonl` (resumable: a rerun skips answered candidates, a usage limit stops the run
   with exit code 3) and `summary.json`. An answer is used only if valid and its quote occurs in the text it was given.
3. `label_store.py build --schema label_store_v3 --withdrawals answers.jsonl`: `withdrawn.py` turns grounded `yes` answers into events and
   applies them (ADR-0022 item 3: same CIK, metric in scope, `t0 < withdrawn_at`, outcome not yet public, period in scope). A withdrawn row
   keeps its realized value, `verdict_without_withdrawal` and `resolved_at_without_withdrawal`; `resolved_at` becomes `withdrawn_at`;
   `verdict_source` is `sec_filing_text`. Columns added after v2's: `verdict_without_withdrawal`, `resolved_at_without_withdrawal`,
   `withdrawn_at`, `withdrawal_accession`, `withdrawal_sent_id`, `withdrawal_scope`, `withdrawal_quote`. Downstream a withdrawn claim counts
   as `not_fulfilled` (ADR-0035). First run: `labels_20261112_r2` (2026-11-12, `data_versions.yaml`; inputs and counts in
   `docs/evidence/ms3/withdrawal_cls_v1/` and `docs/evidence/ms3/labels_20261112_r2/`).
```bash
uv run --project src/resolve python -m src.resolve.withdrawal_scan \
    --processed-dir ingest_outputs/extract_cache/proc_20261104_r1 --out-dir ingest_outputs/withdrawal_scan/proc_20261104_r1
uv run --project src/resolve python -m src.resolve.withdrawal_classify \
    --candidates ingest_outputs/withdrawal_scan/proc_20261104_r1/candidates.csv \
    --processed-dir ingest_outputs/extract_cache/proc_20261104_r1 --out-dir ingest_outputs/withdrawal_cls/withdrawal_cls_v1
uv run --project src/resolve python -m src.resolve.label_store build --schema label_store_v3 --label-run-id labels_YYYYMMDD_rN \
    --withdrawals ingest_outputs/withdrawal_cls/withdrawal_cls_v1/answers.jsonl --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 \
    --extraction ...   # the same three --extraction arguments as above
```

## Directional columns (M3-01.3, ADR-0027): schema `label_store_v4`
`label_store.py build --schema label_store_v4 --withdrawals answers.jsonl` (the same arguments as v3) adds the directional verdict of
`tiers.py` (rule `direction_v1`) for every row: `dir_rule_version`, `extractor_unscorable`, `dir_verdict`, `dir_reason`, `dir_direction`,
`dir_direction_source`, `dir_quantity`, `dir_window`, `dir_realized`, `dir_resolved_at`; the withdrawals of ADR-0022 applied to it
(`dir_verdict_without_withdrawal`, `dir_resolved_at_without_withdrawal`, `dir_withdrawn_at`, `dir_withdrawal_accession`,
`dir_withdrawal_sent_id`); and `dir_split`, the shared split from the directional outcome date. A reader training on `dir_verdict` uses
`split.read_split(path, "development", resolved_col="dir_resolved_at", reason_col="dir_reason")`. The manifest's `directional` block counts
verdicts by tier on development rows only (by `dir_split`). First run: `labels_20261112_r3` (2026-11-12; `data_versions.yaml`,
`docs/evidence/ms3/labels_20261112_r3/`).

## Verdicts from other sources (M4-12.2, ADR-0042): schema `label_store_v5`
`label_store.py build --schema label_store_v5 --withdrawals answers.jsonl --company-release docs/evidence/m4/nongaap_full/v1
--company-release docs/evidence/m4/nongaap_direction/v1` (otherwise the arguments of v4) puts the verdicts from the company's earnings
release (`source_verdicts.py`; method spec "Non-GAAP verdicts from the company's earnings release" below) into the label store:
- step 1 (magnitude) in `verdict`, `reason`, `realized`, `resolved_at` (the release's acceptance date), `verdict_source` = `company_release`;
  step 2 (direction only) in `dir_verdict`, `dir_reason`, `dir_realized`, `dir_resolved_at`, `dir_verdict_source` = `company_release`;
- on the run's scored claim and every other mention of the same claim (the run's claim key) issued before 2025-01-01 and before the
  release; only where the XBRL verdict is `indeterminate`; never on a held-out row; before the withdrawals, then `split` / `dir_split` again;
- added columns: `source_run`, `verdict_xbrl`, `reason_xbrl`, `resolved_at_xbrl`, `evidence_accession`, `evidence_url`, `evidence_quote`,
  `evidence_period`, `evidence_computed`, `dir_verdict_source`, `dir_verdict_xbrl`, `dir_reason_xbrl`, `dir_resolved_at_xbrl`;
- the manifest's `sources` block (and `counts.md`) counts development rows by source and verdict and gives each run's provenance.
A local dry build on `proc_20261104_r1` (no withdrawals, 2026-11-19): 15,866 main rows from 8,053 claims (10,398 fulfilled, 2,732 not
fulfilled, 2,736 indeterminate) and 446 directional rows from 244 claims; `check.py labels`: 0 errors. The first v5 run is `labels_20261120_r5` (M4-12.6 + M4-13.6, below).

**M4-13's verdicts (M4-13.2, ADR-0042 item 8): `--non-numeric docs/evidence/m4/non_numeric_pilot/v3_full`**, optional, v5 only. It
reads a scored `non_numeric_pilot.py` run (`verdicts.csv` or `verdicts.csv.gz`, and `summary.json`, which gives the run id) with
`source_verdicts.load_non_numeric` and applies it with `apply_non_numeric`:
- Only decided statements (`fulfilled`, `not_fulfilled`). `indeterminate`, `open` and `unscorable` statements leave the row as XBRL had
  it; their reasons stay in the evidence table, and the manifest counts them.
- Rows: the statement's row, and every other mention with the same key that passes the same filter, issued before 2025-01-01 and before
  the verdict's `resolved_at`. The key is (cik, normalised sentence) and the filter is extractor tier 0, basis GAAP or unclear,
  forward-looking; both are `non_numeric_pilot`'s own (`norm`, `TIER`, `BASES`). Only over an XBRL `indeterminate`; never a held-out row.
- Columns: `verdict`; `reason` = M4-13's `rule`; `realized` NaN; `resolved_at` = the filing's acceptance date or the web page's verified
  date; `verdict_source` = `sec_filing_text` (the SEC step, or a filing the web step found) or `web`; `source_run`; the XBRL values in
  `verdict_xbrl`, `reason_xbrl`, `resolved_at_xbrl`; `evidence_accession` (the SEC step's filing; for a web-step sec.gov EDGAR URL, the
  accession in it, else null); `evidence_url` (the web page; null for the SEC step); `evidence_quote` (the SEC step's quoted sentence,
  or the web step's stated fact); `evidence_period` and `evidence_computed` null.
- Order: the release verdicts, then M4-13, then the withdrawals; then `split` again, so evidence dated from 2025 makes a row `purged`.
- Withdrawals: a withdrawal that names no metric does not reach a row with an M4-13 verdict. Only one that names the row's metric
  family does (ADR-0035 item 5, amendment of 2026-11-20, accepted 2026-11-23; `withdrawn.reaches`).
- STOP: a decided statement that is not a row of the label store; a decided XBRL verdict that would be replaced; a row that would get
  both a `company_release` and an M4-13 verdict; malformed verdicts or ids (also a table that does not match its `summary.json`).
- Gates: `source_verdicts.check` accepts `sec_filing_text` and `web` on the rows of the M4-13 run (by `source_run`), with the same rules
  as for the release: no held-out row, XBRL `indeterminate` underneath, t0 before `resolved_at`. In `check.py`'s `scored_has_evidence`,
  the quote stands in for the realized value of these rows, and a web page without an accession passes with its URL.
- Evidence (decided by longtimenos, 2026-11-19): a web verdict's retrieval time and content hash stay in the committed evidence file
  (`verdicts.csv.gz`, columns `retrieved_at` and `content_sha256`, matched by `source_run` + `proposition_id`). No new column, so the
  schema stays v5 and no new ADR is needed.
- The manifest's `sources` entry for the run gives its provenance, file sha256, statements by verdict, decided statements, rows, other
  mentions, and rows by verdict, by `verdict_source` and by split; `counts.md` has the same line.

**Later runs of one reader (M4-14.6):** `--company-release` and `--non-numeric` may be repeated with a later run of the same method
over other claims, as an extraction run gets a later run for companies the first did not have (`source_verdicts.check_runs`). Runs of
one kind must share the reader's model, effort, prompt and schema sha256, and no `proposition_id` or claim key may be in two of them;
otherwise the build stops. Each row's `source_run` names its run, and the manifest's `sources` lists every run. With one run per kind
the output is unchanged: `labels_20261120_r7` rebuilt at 3f9629d has r7's `labels.parquet` sha256.

**`labels_20261123_r2`** (2026-11-23, M4-14.8, code 84fabe3): r2's inputs on `proc_20261122_r1` (M4-14.7) plus the 5 companies it brought
back (extraction `ext_doc_v1_d25d`), with their withdrawal answer (1 candidate, appended to `withdrawal_cls_v1_d25c`'s answers), a later
`company_release` run of the magnitude reader on their claims (`docs/evidence/m4/nongaap_full/v1_d25d/`; the direction reader has no
claim of theirs) and the M4-13 run `non_numeric_v3_d25d` (421 statements). 216,908 rows, 350 of 350 companies. Against r2 the 186,054
common visible rows are equal in every column but `label_run_id` and `processed_run`; 1,158 rows are added (the 5 companies'), none
removed. `check.py labels`: 0 errors, 1 warning (82 plausibility rows, as r2). The local dry build `labels_20261123_r1` was never
published. Evidence `docs/evidence/m4/labels_20261123_r2/`.

**`labels_20261122_r2`** (2026-11-22, M4-14.6, code d37cb45): r7's inputs plus the 6 companies `proc_20261120_r1` brought back
(extraction `ext_doc_v1_d25c`), with their withdrawal answers (14 candidates classified by `withdrawal_cls_v1`'s config, appended to its
answers), a later `company_release` run of each reader on their claims (`docs/evidence/m4/nongaap_*/v1_d25c/`) and the M4-13 run
`non_numeric_v3_d25c` (953 statements; `non_numeric_v3_full`'s method, its own inputs and no shards). 215,606 rows, 345 of 350
companies. Against r7 the 182,060 common visible rows are equal in every column but `label_run_id`; 3,994 rows are added (the 6
companies'), none removed. `check.py labels`: 0 errors, 1 warning (82 plausibility rows; r7 78). Evidence `docs/evidence/m4/labels_20261122_r2/`.

**First v5 run: `labels_20261120_r5`** (2026-11-20, M4-12.6 + M4-13.6, code e8dfee4): the inputs of `labels_20261112_r3` plus both
`--company-release` runs and `--non-numeric docs/evidence/m4/non_numeric_pilot/v3_full`. Against r3, 33,358 rows that r3 left
`indeterminate` get a verdict (13,130 from the company release, 20,228 from M4-13), no decided verdict changes, and 1,186 rows move from
development to purged. `check.py labels`: 0 errors, 1 warning (r3's 78 rows). Registered in `data_versions.yaml`; counts and check in
`docs/evidence/m4/labels_20261120_r5/`.

A local dry build on `proc_20261104_r1` (2026-11-20, the 2026-11-19 inputs plus `--non-numeric`, no withdrawals, not published):
- The 16,472 decided statements set 20,228 rows (3,756 other mentions): 14,479 fulfilled and 5,749 not fulfilled. All of them were XBRL
  `indeterminate` on extractor tier 0.
- By source: 19,295 `sec_filing_text` (18,592 from the SEC step and 703 filings the web step found, 698 of them with an accession taken
  from a sec.gov URL) and 933 `web`.
- 1,186 rows move from development to purged (their evidence is from 2025 or later). Development rows: `sec_filing_text` 13,057
  fulfilled and 5,150 not fulfilled; `web` 687 fulfilled and 148 not fulfilled.
- Every other visible row equals the build without `--non-numeric`, and the held-out total is unchanged (29,244). Without the flag, the
  build is byte-identical to the code before this input.
- `check.py labels`: 0 errors and 1 warning (the 81 XBRL plausibility rows of 2026-11-19).
- The same build with the tracked withdrawal answers (`docs/evidence/ms3/withdrawal_cls_v1/answers.jsonl`, the input of
  `labels_20261112_r3`): ADR-0022's rule withdraws 80 of these rows (34 companies; 42 were fulfilled and 38 not fulfilled; metric family
  `none` 72, `other` 8). 78 are reached by withdrawals that name no metric (`all`, ADR-0035), 2 by one that names `other`.
  `check.py labels`: 0 errors.

## Capex rule (M4-14.2, M4-14.5, ADR-0045): `rule_capex.py`, rule `resolve_v5`
`label_store.py build --schema label_store_v5 ... --capex-rule` (otherwise the arguments of v5) resolves capex claims with
`rule_capex.resolve_capex`, from ADR-0044's first-reported capex columns. They exist in processed runs from `proc_20261120_r1` on; the build
stops on a run without them, and the flag with another schema stops too. The rule (ADR-0045, accepted 2026-11-23; same structure as
`rule_gm.py`):
- **Scope**, first failing check = `reason`: forward-looking; family `capex`; basis `GAAP` or `unclear` (`non_gaap_basis`, `basis_unclear`);
  tier 3; no extractor `unscorable_reason`; no segment or division in the sentence (`segment_metric`). The sentence must not name another
  measure than the cash-flow purchases of PP&E: net capex, ", net", "net of", capital or finance leases, software, "including ...
  acquisitions" (`DEFINITION_RX`, reason `capex_definition_not_supported`).
- **Quantities**:
  - `capex_level_usd` (level, usd): the period's `capex_first_reported`;
  - `capex_yoy_pct` (yoy, pct): `capex_yoy` x 100;
  - `capex_to_revenue_pct` (level, pct, the sentence names revenue or sales): capex / revenue of the same row x 100.

  Comparisons other than level and yoy are `comparison_not_supported_v0`; other units, yoy usd included, are `capex_unit_not_supported`.
- **Signs**: a level written with the cash-flow sign (every number <= 0) is negated. `capex_sign_ambiguous`: such a level with `>=` /
  `<=`, or a range across zero. `capex_zero_amount`: a level whose low end is zero. Growth: rule v0's signs.
- **Predicate and point tolerance**, two-sided (M4-14.5): capex guidance is a plan, so `between` is met when low <= realized <= high, and
  `=` when realized is within 5 % of the amount (`capex_level_usd`) or 0.5 point (the pct quantities) on either side. Above the plan
  misses like below it (`above_high` tells the side); `>=` and `<=` stay one-sided. Revenue and gross margin keep rule v0's predicate.
- **Periods and point in time**: rule v0's target rows (Q4 = FY - 9M). The row is re-read through `xbrl.as_of` at `resolved_at`, which is
  the capex value's known date, or the row's revenue known date if later (`as_of` returns a row once its revenue is public).
- **No outcome**:
  - `capex_concept_suspect`; for growth also a suspect prior year;
  - ADR-0044's unresolvable reasons as `capex_no_concept`, `capex_negative_value`, `capex_negative_derived_quarter`,
    `capex_concept_changed_within_year`, `capex_ytd_part_missing`;
  - `capex_concept_changed` for growth across two concepts;
  - `capex_not_in_processed_run` when `rule_capex` is called on a run without the columns;
  - otherwise rule v0's reasons.
- **Columns**: no new ones, so the schema stays v5.
  - Capex rows fill `quantity`, the bounds, `realized`, `target_value` (the period's capex), `base_value` (the prior year's, for growth),
    `target_revenue` (the denominator of `capex_to_revenue_pct`) and `fact_accession` (`capex_first_accn`).
  - `rule_version` is `resolve_v5` on every row (`resolve_v4`, rule v0's one-sided predicate, built `labels_20261120_r6` only). The manifest gets a `capex` block (rows by split; development verdicts by source; XBRL
    scored rows by quantity; XBRL `indeterminate` rows by reason), and `counts.md` a section.
- **Without the flag** a v5 build is `resolve_v3`. The sample builds v1-v5 have the same `labels.parquet` sha256 as before this rule.
- **With the flag** only capex rows change; every other column of every other row is equal (`tests/resolve/test_rule_capex.py`).
- **Not in this rule**: ADR-0027's directional predicate for capex (ADR-0045 item 7); capex rows keep `dir_verdict` `indeterminate`.
- **Before facts** (development rows of `labels_20261120_r5`): 5,316 of the 7,714 capex rows reach the fact (170 companies). The first
  label run with the rule is `labels_20261120_r6` (M4-14.3, on `proc_20261120_r1`, one-sided): 4,240 development capex rows scored from
  XBRL, 43.7 % fulfilled, 2,712 indeterminate with a capex reason. `labels_20261120_r7` (M4-14.5, two-sided): the same rows, 1,297
  fulfilled and 2,943 not fulfilled (30.6 %).

## Label checks (M4-14.4): `check.py` and the sample snapshot

Automated checks on the verdicts a run actually wrote (no human checking; the verdict audit M3-01.9 was cut on 2026-11-12). Rows come
only through `split.read_split` (development, purged, live); held-out rows are counted from the parquet row count and never loaded.

```
uv run --project src/resolve python -m src.resolve.check labels --labels <labels.parquet> [--previous <previous labels.parquet>] \
    [--out-dir <dir>] [--strict]          # check.md, check.json, flagged.csv; exit 1 on an error (with --strict also on a warning)
uv run --project src/resolve python -m src.resolve.check snapshot-sample   # rewrite tests/resolve/snapshots/sample_labels.csv
```

| Level | Check | Fails when |
|---|---|---|
| error | `unique_proposition_id` | a proposition id repeats |
| error | `scored_has_evidence` | a fulfilled / not_fulfilled row has no realized value (for M4-13's `sec_filing_text` and `web` verdicts, which state an event, the quote `evidence_quote` instead), source document (`fact_accession`; `evidence_accession` when the verdict is not from XBRL, v5; `evidence_url` for a web page without an accession) or outcome date |
| error | `outcome_after_t0` | a scored row's outcome date is before its t0 |
| error | `live_is_open` | a live row carries a verdict |
| error | `development_before_2025` | a development row was issued or resolved on or after 2025-01-01, or is still open (re-checks `split.py` with its own date rule) |
| warning | `realized_near_guidance` | a realized value is far from the guidance midpoint, in its quantity's unit: usd levels (`level`, `gp_level_usd`) outside 0.5x-2x; percent quantities (`yoy_pct`, `qoq_pct`, `gm_level_pct`, `gp_yoy_pct`) more than 25 points; basis points (`gm_yoy_bps`, `gm_qoq_bps`) more than 1,000 bps; usd changes (`yoy_usd`) more than 25% of the base period's revenue. A sign of a wrong fact, period, unit or extracted number. Other quantities are not judged and are counted in the report. Every flagged row is in `flagged.csv` |
| warning | `fulfilled_share_shift` | with `--previous`: the fulfilled share of a split x family cell moves by more than 5 points (cells with at least 50 scored rows in both runs) |

With `--previous`, the report also has a row-level diff keyed by `proposition_id`: rows added and removed, and per column (`split`,
`verdict`, `reason`, `realized`, `fact_accession`, `resolved_at`, and `withdrawn_at`, `dir_verdict`, `dir_split` when both runs have
them) the old -> new transitions with example ids. M4-14.3 uses it to compare a new label run with the previous one.

**Snapshot.** `tests/resolve/test_check.py` rebuilds the label store of the repository sample (`data/sample`, 5 companies, schema
`label_store_v4`, no withdrawals) and compares its 1,701 development, purged and live rows with `tests/resolve/snapshots/sample_labels.csv`
(16 columns that decide a label; no run ids or code commit). CI runs it on every PR (`ci.yml`, stage `resolve`), so a code change that
moves any sample verdict fails until the snapshot is regenerated; regenerate only for an intended change and say why in the PR, whose
CSV diff then shows every row that moved. The snapshot proves a verdict did not change, not that it is right.

## Coverage tables (M3-01.8): `coverage.py`
```bash
uv run --project src/resolve python -m src.resolve.coverage --labels <label run>/labels.parquet --manifest <label run>/manifest.json \
    --out-dir docs/evidence/ms3/<label run>/coverage
```
Writes `metric_year_tier.csv` (forward-looking rows by metric family, issue year and extractor tier), `verdict_reason.csv` (development,
purged and live rows by verdict and reason), `per_company.csv` (share of forward-looking rows that cannot be falsified: tier 0 or marked
unscorable by the extractor; share scored) and `coverage.md`. Held-out rows are counted only where extractor fields are used, never in a
verdict or reason count (AGENTS.md 6.6); a gate stops the run otherwise. Tier is the extractor's `resolvability_tier` until the M3-01.3 ladder.

## D6 count study (M3-01.10): `d6_counts.py`
`count` de-duplicates the revenue, gross-margin and capex propositions of a label store into claims (in a filing; across filings),
counts them per family x tier x basis and per company-year, says which gross-margin claims come from companies with gross margin in the
processed run (capex has no column there), and writes a blind sheet of 80 gross-margin claims (tiers 2-3, before 2025-01-01) without the
extractor's basis. `score` compares a filled `human_basis` with the extractor's `metric.basis` (agreement, Wilson interval). The sheet stays blank: the team
dropped human checks on 2026-11-12 (ADR-0029 amendment).
Commands in the module docstring.

## Count study of the `other` family: `other_counts.py`
Read-only. Which metrics inside `other` (67.5 % of the label store's rows) could be checked against GAAP XBRL facts; input for a team
decision on further metric families (AGENTS.md 6.1); it decides nothing.
```bash
uv run --project src/resolve python -m src.resolve.other_counts count \
    --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
    --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' --out-dir docs/evidence/ms3/other_counts
```
- Development rows only, through `split.read_split` (no held-out row is loaded, no verdict column is read).
- Class of an `other` row: the first match of the keyword lexicon `LEXICON` over its sentence (sha256 in `meta.json`); each class names
  the us-gaap concepts that could check it. Whether companies report those concepts is not counted (needs the raw companyfacts).
- Outputs: `summary.csv` (per class: rows, tier-3 and tier 2-3 claims not marked non-GAAP, companies), `class_tier_basis.csv`,
  `families.csv` (development rows per family), `lexicon_check.csv` (15 seeded sentences per class, to check the lexicon by eye),
  `meta.json`. Claims are de-duplicated as in `d6_counts`.

## Feasibility count for non-GAAP and non-numeric guidance: `nongaap_feasibility.py`
Exploratory and read-only; AGENTS.md section 5 still keeps non-GAAP claims unscored. Counts development claims that are non-GAAP
(with a magnitude, or direction only) or non-numeric (tier 0, by event type), and for non-GAAP claims with a magnitude and an explicit
target, whether the company's 8-K press release for that period has a candidate non-GAAP actual sentence (metric keyword, non-GAAP
marker, a number, not forward-looking). Needs the processed run's `sentences.parquet`.
```bash
uv run --project src/resolve python -m src.resolve.nongaap_feasibility count \
    --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
    --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' \
    --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir docs/evidence/ms3/nongaap_feasibility
```
Outputs: `groups.csv`, `nongaap_numeric_match.csv`, `match_check.csv` (40 seeded claim / candidate pairs to read), `non_numeric_events.csv`,
`meta.json`. A candidate sentence is not a verified actual.

## Non-GAAP verdicts from the company's earnings release (M4-12, ADR-0032 steps 1-2): `nongaap_pilot.py`
The method spec of the `company_release` claim groups (M4-12.1; ADR-0032 "before a new source's verdicts are published"). It describes the
code as it is; a rule that changes is a code change and a new `run_id`. The label-store columns are schema `label_store_v5` (M4-12.2, ADR-0042); the first label run with them is `labels_20261120_r5` (M4-12.6); the runs so
far are development only and local (`docs/experiments/m4-12-nongaap-pilot.md`, `m4-12-nongaap-full.md`, `m4-12-nongaap-direction.md`).
The company defines and may redefine a non-GAAP measure, so these verdicts are reported apart from XBRL verdicts (ADR-0032 item 5).

**1. Claims** (`select`; `claims` in the config). Every extraction record is read; a record issued on or after the first test issue date
(2025-01-01) is skipped before any other check. A record left out gets the reason of the first failed check (`funnel.json`).

| check, in order | step 1, with a magnitude (`claim_row`) | step 2, direction only (`direction_row`) |
|---|---|---|
| basis | `metric.basis = non_GAAP` | same |
| tier | `resolvability_tier = 3`, forward-looking | `resolvability_tier = 2`, forward-looking |
| extractor `unscorable_reason` | none, `non_gaap_basis` or `out_of_scope_metric` (what this reader is for) | those or `no_direction_or_magnitude` (tier 2 lacks a magnitude by definition, ADR-0027) |
| target | explicit `FYyyyy` or `FYyyyyQn` (`rule.parse_label`; half years and relative periods are left out) | same |
| quantity | `level` in usd (amounts and per-share amounts), `level` in pct (margins, rates), `yoy` in pct with base the prior year or unstated; op `between`, `=`, `>=`, `<=` with its numbers | direction `increase`, `decrease` or `flat`; comparison `yoy` with base the prior year or unstated (`qoq`, `sequential`, another base year, `level`, `unspecified` are left out) |
| measure | `measure_of`: metric family `revenue`, else the first match on the claim sentence in the order EPS, EBITDA, free cash flow, FFO, operating income, revenue; an operating-income match whose sentence says "expense" is not read (less is better) | same |
| part of the company | no `segment` or `division` in the sentence (`SEGMENT_RX`) | same; and not second-order (`tiers.SECOND_ORDER`: growth rate, accelerate, decelerate, ...) and not about a margin (a margin's direction is a change in points, which the v1 prompt does not ask for) |

Restated guidance is one claim: of the rows with the same company, target, measure, quantity, op and bounds (step 1) or company, target,
measure and direction (step 2), the first issue (earliest `t0_date`, then `proposition_id`) is kept.

**2. The release** (`release_sentences`, `match_releases`, `release_text`). Candidates: the company's 8-K sentences in section
`press_release` of the processed run (the release's results; `press_release_outlook`, new guidance, is not shown), grouped by accession,
with the fiscal year and quarter the processed run assigns. A quarter claim takes the releases of that fiscal quarter, a full-year claim
those of the fourth quarter. Only releases accepted after the claim (`t0_date` strictly later) count. Of several, the one with the most text
(`choose: longest`), so a short pre-announcement or a cover page is not used; ties go to the earlier acceptance. No release: `indeterminate`,
`no_release_for_target_period`. The text shown is the release's sentences in document order (`source_doc`, `char_start`, `sent_id`), one per
line, cut at a sentence boundary before 80,000 characters (`release_cut` is recorded). A claim whose release was accepted on or after the
first test issue date is purged (AGENTS.md section 5) and not read.

**3. The actual** (`read`; prompt `prompts/nongaap_actual_v1.md`; schema `OUTPUT_SCHEMA`). One `claude -p` call per claim with a release,
with no tools, in an empty directory. The model is told the claim sentence, its issue date and filing type, the measure, target and whether it is a full year,
the quantity, the guidance (step 2: the direction and "report the `yoy_pct` actual"), and the release text. It returns `found`, `value`,
`computed`, `period`, `basis`, `quote`, `note`. The prompt's rules:
1. the same measure and adjustment (adjusted EPS for adjusted EPS, constant currency for constant currency); a GAAP figure is not the
   actual of a non-GAAP claim unless the release says they are equal; a segment is not the actual of a company-wide claim;
2. the same period: a full-year claim needs the full-year figure, not the fourth quarter's; a quarter claim that quarter's, not year to
   date;
3. the value on the claim's scale: dollars written out, per-share in dollars, percent as a number, `yoy` as the percent change from the
   prior year's same period (negative for a decline); for `yoy` only, a change the release does not state may be computed from the two
   quoted values (`computed = true`);
4. an exact quote: one sentence or table row of the release holding the value (or both values when computed);
5. reported results only: never a value from guidance, an outlook or a preliminary range;
6. table columns read from the header rows; if the text does not show which column is the period, no actual;
7. a claim about the effect of one item (currency, an acquisition) has no actual;
8. a stock split or share-count change that makes a per-share figure not comparable, with no figure on the claim's basis: no actual;
9. otherwise `found = false` with the reason in `note`; 10. `period` in the company's fiscal calendar, `basis` `non_GAAP`, `GAAP` or
   `unclear`.

An answer counts only if it is schema-valid and, when `found`, its quote occurs in the release text shown (case, whitespace and curly quotes
normalised, `withdrawal_classify.norm`). Otherwise the call is repeated, up to 3 attempts; an answer from another model than the
configured one is an error. The last answer is recorded with its status (`ok`, `ungrounded`, `invalid`, `error`); a CLI error is asked again
by the next `read`.

**4. The verdict** (`verdict_of`). In this order, the first that applies:

| condition | verdict / reason |
|---|---|
| no release for the target period | `indeterminate`, `no_release_for_target_period` |
| the answer's status is not `ok` | `indeterminate`, `reader_ungrounded` / `reader_invalid` / `reader_error` / `reader_missing` |
| `found` is false | `indeterminate`, `actual_not_stated` |
| `period` is not the claim's target | `indeterminate`, `period_mismatch` |
| `basis` is `GAAP` (`unclear` is accepted) | `indeterminate`, `gaap_figure_only` |
| `computed` and the quantity is not `yoy_pct` (`verdict.computed_for`) | `indeterminate`, `computed_not_allowed` |
| not `computed` and the value is not written in the quote (`value_in_quote`: a number of the quote, or it times a thousand, a million or a billion, within 0.5 %) | `indeterminate`, `value_not_in_quote` |
| step 1 | resolver v0's predicate on the signed bounds (ADR-0012): a growth claim written positive with direction `decrease` is negated; `between` and `=`: actual >= low; `>=`: actual >= value; `<=`: actual <= value; a point (`=`) is met within 1 % below an amount (dollars or per share), 0.5 point below a percent (`level_pct` and `yoy_pct`) |
| step 2 | ADR-0027's predicate on the reported yoy change: increase > 0, decrease < 0, flat within 2 points |

No value is imputed. `withdrawn` is not detected here.

**5. Point in time and split.** The actual is public at the release's acceptance date, which is later than the claim's; this is the
verdict's `resolved_at` (`dir_resolved_at` for step 2) in `label_store_v5`. Claims are issued before 2025-01-01 and their releases accepted before it; the held-out
period is never read.

**6. Versioning.** A run is a config (`config/nongaap_actual_v1_full.yaml` step 1, `config/nongaap_direction_v1.yaml` step 2): prompt,
model `claude-sonnet-5-5` at effort medium, CLI flags, release choice, verdict options, split. Every answer records the run id and the
sha256 of the config, the prompt and the output schema; changing any of them is a new run id. `select` and `score` are deterministic.

**7. Not handled** (left out or `indeterminate`, never guessed):
- other non-GAAP measures (tax rate, expenses, gross margin as a non-GAAP measure, ...), segments the pattern does not name, half years;
- step 2: margins, tier 1 (no target period; ADR-0027's four-quarter window would need eight releases), quarter-on-quarter claims;
- a definition change between guidance and release: the reader compares the named adjustment (rule 1) and share changes (rule 8), not the
  reconciliation items, so a changed set of excluded items under the same name is not detected (plan assumption 2, not checked);
- the reader's accuracy is not measured (no recorded check); runs report a rerun agreement only.

Commands:

```bash
uv run --project src/resolve python -m src.resolve.nongaap_pilot select --config src/resolve/config/nongaap_actual_v1_full.yaml \
  --records ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl \
  --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir ingest_outputs/nongaap_full/v1
uv run --project src/resolve python -m src.resolve.nongaap_pilot read --config ... --processed-dir ... --out-dir ...   # LLM calls; resumable
uv run --project src/resolve python -m src.resolve.nongaap_pilot score --config ... --out-dir ... --evidence-dir docs/evidence/m4/...
```

## M4-13 pilot: non-numeric claims from later SEC filings, then the web: `non_numeric_pilot.py`
Exploratory; development claims only (`split.read_split`); writes only local files and `--evidence-dir`, and changes no label run.
- `select`: tier-0 forward-looking claims, basis GAAP or unclear, one statement per company and normalised sentence (37,036 on
  `labels_20261106_r1`); a seeded sample per event-lexicon stratum (`sample.skip_per_stratum` draws disjoint samples).
- `sec`: one `claude -p` call per claim, no tools, over the claim, its context sentences and the top 40 later `processed/` sentences
  (BM25). The model reports what a sentence states (outcome, its date, an exact quote that must occur in that sentence).
- `web`: for claims still without a verdict, one call with WebSearch and WebFetch only; our code fetches the page, keeps its text
  locally with its sha256, and checks the quote and the date (EDGAR acceptance for sec.gov filings; sec.gov requests use
  `$SEC_USER_AGENT`).
- `score`: `decide` turns outcomes and dates into verdicts (absence of evidence is `indeterminate`); `compare`: two runs claim by claim.
  Config v2: `config/non_numeric_v2*.yaml`, prompts `prompts/non_numeric_{sec,web}_v2.md`.

Results and commands: `docs/experiments/m4-13-non-numeric-pilot.md`.

## Claim lineage (M3-01.2): `lineage.py`
`python -m src.resolve.lineage build --labels <label run>/labels.parquet --extraction '<records glob>' --out-dir <dir>` writes
`lineage.parquet` (one row per proposition: `claim_id`, `duplicate_of`, `lineage_id`, `lineage_seq`, `event`, `prev_proposition_id`,
`days_since_prev`, `reaffirms`, `link_status`) and `summary.md`. It implements ADR-0006's merge step (rule 2, `duplicate_of`) and
reaffirmation linker (rule 1). A lineage is cik + metric family (revenue, gross margin, capex only) + basis + explicit target period + comparison; each filing's guidance
is `initial`, `reiterated`, `raised`, `lowered`, `narrowed`, `widened` or `not_comparable` against the previous filing only (t0 order),
so the fields are point-in-time. Decrease growth is signed as in `rule.py`. It joins on `proposition_id`;
its columns are in `label_store_v2` (first run `labels_20261112_r1`).

## Directional predicate across tiers (M3-01.3): `tiers.py`
Rule `direction_v1` (ADR-0027, proposed): a second verdict `dir_verdict` for revenue claims of tiers 1-3, "did revenue move in the
stated direction", so fulfilment can be compared across tiers. Tier 3 takes its direction from the guidance (or, for level guidance,
from the same period a year earlier as public at t0); tiers 1-2 from the stated direction; tier 1 is scored over the next four fiscal
quarters. Second-order claims ("growth rate to decelerate") are left out. `python -m src.resolve.tiers count --labels ... --processed-dir
... --extraction ... --out-dir ...` writes `directions.parquet` and a development-only `summary.md`. Not in the label store until resolver v1.

## State (2026-10-17)
- M2-06 done: rule, CLI, 57 offline tests; run on all 43,236 `ext_doc_v1` records, report `docs/evidence/ms2/resolver_v0_report.md`, rerun byte-identical.
- No person checked the extraction output (ADR-0010 rejected): extraction errors pass into the verdicts unmeasured.
- Container (M2-06.5): `make run` runs the resolver on the sample (`data/sample/extractions`, 2,000 records of the five sample companies) -> `out/resolve/`; built and run 2026-10-17 (arm64; and on a real linux/amd64 host, ewu18) and 2026-10-18 (arm64; `docs/pipeline.md`).
