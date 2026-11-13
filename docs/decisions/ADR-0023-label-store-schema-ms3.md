# ADR-0023: Label store schema for MS3 (resolver v0 columns plus provenance, split and company weights)

- Status: accepted (2026-11-12) by the M3-01 owner; confirmed on 2026-11-12 by the predict owner (longtimenos), a consumer:
  every column `src/predict` reads is in the schema
- Date: 2026-11-05
- Raised by: ewu18, in `docs/worklog/ewu18/1105.md` (M3-01.7 / M3-01.11)
- Decided by: ewu18 (M3-01 owner), 2026-11-12 (`docs/worklog/ewu18/1112.md`). The consumers built on `label_store_v1` before this:
  the predictor (longtimenos, M3-04, `src/predict/dataset.py`) and the API (juyuanjuyuan, M3-05, `src/api/main.py`) cite this ADR and
  read `labels_20261106_r1`; the pipeline (emilyyyliuu, M3-03) trains on it. Their review of the close-out PR confirms it.

## Context
M3-01.7 asks for a label store with a schema frozen by an ADR, published create-only under `gs://claimledger/labels/<run_id>/` (D17,
ADR-0017 C2). Three facts shape it:

- The predictor on `longtimenos/predict-asof-research` and `src/predict/data.py` (M2-09) read the resolver v0 output as it is
  (`src/resolve/README.md`). Renaming those columns now would break both for no gain.
- Several fields the plan lists for M3-01.7 come from tasks that are not done: `lineage_id` (M3-01.2), the tier ladder (M3-01.3), the
  horizon in quarters (M3-01.4), the annotation export id (M3-01.8/.9). Waiting for them would leave M3-03.5, M3-04.2 and M3-05.2 (course
  minimum) without labels.
- Labels come from three extraction runs (`ext_doc_v1`, `ext_doc_v1_d25`, `ext_doc_v1_d25b`) that read different processed runs. The
  resolver takes t0 from each record (`source.t0_date`); `ext_doc_v1` records carry the t0 of `proc_20261002_r2`, before ADR-0019 made t0
  the EDGAR acceptance time. One label store must use one t0 rule.

## Options
1. **Resolver v0 columns unchanged, plus added columns (this ADR).** Consumers keep working; new fields are additive. Cost: some names
   differ from the plan's list (`proposition_id` for claim_id, `doc_type` for form).
2. Rename to the plan's field list now. Breaks M2-09 and the as-of predictor; fields from M3-01.2-.4 would still be empty.
3. Wait for resolver v1 (M3-01.2-.5) and freeze the schema once. No label store for MS3's course-minimum tasks.

## Decision
Option 1. Schema `label_store_v1`, built by `src/resolve/label_store.py build`, one row per extraction record, sorted by `proposition_id`:

1. **The resolver v0 columns, unchanged and in their order** (`processed_run` ... `withdrawal_checked`, `src/resolve/README.md`).
2. **Added columns, in this order:**

| column | meaning |
|---|---|
| `label_run_id` | `labels_YYYYMMDD_rN`; also the GCS folder; used once |
| `schema_version` | `label_store_v1` |
| `extraction_run` | the extraction run the record came from |
| `sent_id`, `section`, `char_start`, `char_end` | link to the source sentence (from the record's `source`) |
| `metric_family`, `metric_basis`, `direction` | from the record (extractor fields, not resolver output) |
| `extractor_tier` | the record's `resolvability_tier` (the extractor's tier, not the M3-01.3 tier ladder) |
| `quarters_ahead` | the record's `target_period.quarters_ahead` (not the M3-01.4 horizon) |
| `t0_record` | the record's own `source.t0_date` |
| `t0_from` | `processed_run` when `t0_date` was replaced by the label run's processed `filings.parquet` value for that accession, else `record` |
| `split` | `development` / `purged` / `heldout` / `live` from `src/resolve/split.py` (M3-01.6) |
| `company_group` | `original_50`, `added_300` (ADR-0020), or `other` |
| `inclusion_prob` | 1.0 for the 50, the draw probability from `data/universe/d25/added.csv` for the 300 (for Horvitz-Thompson weights) |
| `claim_key` | short hash of (cik, target_label, quantity, op, guided_low, guided_high): rows with the same key are one claim restated (the de-duplication of `run.py summary`); empty when quantity or op is missing |

3. **t0 rule:** `t0_date` is the label run's processed-run t0 for the record's accession (ADR-0019), so every extraction run is resolved
   with one t0 rule; the old value stays in `t0_record`. The manifest counts how many changed.
4. **Files** under `labels/<label_run_id>/`: `labels.parquet`, `manifest.json` (input sha256s, processed run, rule version, code commit and
   whether `src/` had uncommitted changes, counts, coverage of the 350 with the 11 `still_held` companies listed as missing), `counts.md`.
5. **Held-out counts:** the manifest and `counts.md` show the held-out split's row total only, not its verdict counts; the verdict mix of
   held-out rows is read only by the final evaluation (AGENTS.md 6.6, ADR-0015). The rows themselves are in `labels.parquet`, read through
   `split.read_split`.
6. **Publish:** `label_store.py publish` uploads with `gcloud storage cp --no-clobber`, stops if the prefix already has objects or cannot be
   listed, and reads back the listing and the `labels.parquet` sha256. Create-only writes under `labels/` are approved in advance
   (ADR-0017 C1).

Fields the plan lists that need M3-01.2-.4 or M3-01.8/.9 (`lineage_id`, tier ladder, horizon in quarters, annotation export id) are not
in `label_store_v1`. They come with resolver v1 as added columns under a new schema version and a new label run id; the columns above stay.

## Consequences
- The predictor reads `labels.parquet` with the same columns as `resolved_v0.parquet`, plus `split` and the weights; it should read rows
  with `split.read_split` instead of its own filter (predict owner's change).
- A label run is pinned by its id: retraining on a new label run is a new model version (M3-01 decision "when the label store includes the
  41").
- Register each published label run in `data_versions.yaml` (layer `labels`) in the PR that publishes it.
- `withdrawn` verdicts (ADR-0022) arrive with resolver v1; `withdrawal_checked` stays false in `label_store_v1`.

## Rollback plan
Nothing reads `label_store_v1` yet. Rolling back means not publishing it and pointing consumers back to `labels/resolve_v0/`; published label
runs are never deleted (bucket owner's call), only superseded by a later run id.

## Acceptance note (2026-11-12)
- In use: the deployed API reports `reads=labels:labels_20261106_r1@d95536c6b68b` on `/v1/version` (checked 2026-11-12); the M3-04
  model `m304_v0_base_20261108_r1` was trained on the same label run.
- Decision 5 still holds for the label store's own files (`manifest.json`, `counts.md`). ADR-0025 (accepted by the M3-05 owner on 2026-11-08, now in AGENTS.md section 5) lets the API
  show held-out claims and their verdicts, so held-out verdict counts can now be computed from the public API; ADR-0025 records that
  conflict, and model work still reads held-out rows only through `split.read_split(..., final_evaluation=True)` (AGENTS.md section 5).
- The fields this ADR left for later now exist as modules, outside the label store: claim identity and lineage (`src/resolve/lineage.py`,
  M3-01.2) and the directional verdict across tiers (`src/resolve/tiers.py`, M3-01.3, ADR-0027 proposed). They join the label store as
  `label_store_v2` with resolver v1, under a new label run id; the `label_store_v1` columns stay.
