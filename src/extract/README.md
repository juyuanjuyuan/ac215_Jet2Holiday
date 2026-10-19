# src/extract/: filing text -> proposition records

Turns a filing's text from `processed/<run_id>/` (a whole 8-K release; a 10-K/10-Q MD&A in chunks) into proposition records in a fixed schema, grounded to sentence ids by exact quotes. ADR-0005 and ADR-0006: a versioned few-shot LLM does the extraction with LLM-drafted, human-reviewed examples, and a second LLM call verifies every chunk (plan M2-05). Nobody verifies the run output and no audit sheets are labelled (ADR-0010 rejected 2026-10-17).

State on `main` (2026-10-17; container line 2026-10-18):
- **Present:** the schema contract and its validator (M2-05.2); the annotation tools (M2-04); the examples tooling and `examples_v1` (M2-04.10); the team shard runner `run.py` with the frozen run `ext_doc_v1` (M2-05.4), complete since 2026-10-16: 5 shards, 4,040 filings, 43,236 records in `gs://claimledger/extractions/ext_doc_v1/` (PR 47).
- **Container (M2-01.3, 2026-10-18):** `Dockerfile` runs `replay.py`, the first service of `make run`: it checks the committed `data/sample/extractions/` records (sha256 against `EXTRACTIONS.json`, record count, schema v0, unique ids, run id) and writes `out/extract/stage_status.json` and `replay_summary.json`. No LLM call and no credentials: the image has no Claude Code CLI, so `run.py run|preflight` cannot work in it; `ext_doc_v1` itself was made on the team's hosts. Tests: `tests/extract/test_replay.py`.
- **Not present:** the duplicate merge and the reaffirmation linker (ADR-0006).
- **Cut (ADR-0011):** the extraction baselines B0 rules / B1 FinBERT-FLS and the zero-shot prompt variant; only the outcome predictor has baselines. B0/B1 code stays unmerged on `longtimenos/extract-m2-05-baseline-models`.

## Proposition schema v0 (contract; consumers: resolve M2-06, predict)

`schema/proposition.schema.json` is JSON Schema 2020-12, `schema_version: "v0"`. The fields and the reasoning are in ADR-0004 (accepted). `schema.py` validates a record:
- `schema.errors(record)` returns `[]` for a valid record;
- on top of JSON Schema it checks `char_end > char_start`, consistent `magnitude` fields, and that `proposition_id` starts with `source.sent_id`.

Changing a field name, an enum or a required field means `v1`: write an ADR and tag the consumers' owners. Adding an optional field is allowed in v0, recorded in ADR-0004's change list.

## Commands (from the repository root)

```bash
uv run --project src/extract pytest tests/extract -q -rs     # offline
```

## Annotation tools (M2-04, `annotate/`)

Sample, export, import, adjudicate and report tools for the M2-04 sheets. Annotator A labelled the 30-row pilot (`prompt_example`) with them; the pilot, the audit sheets and human verification of the run output are cut (M2-04, ADR-0010 rejected 2026-10-17). The tools stay for a later rollback. Guideline: `docs/annotation/guideline.md` (section 1 has the verification mode). Roles, files and provenance: `docs/annotation/label_set.md`. Frozen sampling manifest: `data/annotation/m2_04_manifest_v1.json`.

```bash
uv run --project src/extract python -m src.extract.annotate sample      # rebuilds the manifest; refuses to change a frozen one
uv run --project src/extract python -m src.extract.annotate export --roles prompt_example   # pilot sheets (30 rows each) first
uv run --project src/extract python -m src.extract.annotate import --annotator A --file <pilot.xlsx> --roles prompt_example
uv run --project src/extract python -m src.extract.annotate export --roles development_audit final_audit   # then the audit sheets (95 rows each)
uv run --project src/extract python -m src.extract.annotate export      # or everything at once (125 rows each)
uv run --project src/extract python -m src.extract.annotate import --annotator A --file <filled.xlsx>   # validates; writes nothing on error
uv run --project src/extract python -m src.extract.annotate compare     # adjudication sheet for disagreeing double reads
uv run --project src/extract python -m src.extract.annotate import --annotator ADJ --file <adjudicated.xlsx>
uv run --project src/extract python -m src.extract.annotate report --out docs/evidence/ms2/annotation_report.md
uv run --project src/extract python -m src.extract.annotate score --predictions <schema-v0 records.jsonl> --roles final_audit
```

The tools read local copies in `ingest_outputs/extract_cache/proc_20261002_r2/`:
- `annotations/seed_v0/seed_candidates.jsonl`;
- `qc/seed_strata.json`;
- `filings.parquet` and `dim_company.parquet`.

Get them read-only with `gcloud storage cp` from the same paths under `gs://claimledger/` (`processed/proc_20261002_r2/...` and `annotations/seed_v0/...`). Nothing is uploaded: publication is M2-04.8 and needs the owner's approval.

## Few-shot examples v1 (M2-04.10, `examples/`) and the whole-document trial (`trial/`)

Document-context extraction (ADR-0006) uses agent-drafted, human-reviewed examples. Spec: `docs/annotation/examples.md`.

```bash
uv run --project src/extract python -m src.extract.examples.select      # candidate anchors per coverage cell -> data/annotation/examples_v1_candidates.json
uv run --project src/extract python -m src.extract.examples.show P01    # print candidate windows for the drafter
uv run --project src/extract python -m src.extract.examples.check <drafts.jsonl>   # excerpt, quotes, schema v0 -> data/annotation/examples_v1_drafts.jsonl
uv run --project src/extract python -m src.extract.examples.review      # review sheet in ingest_outputs/annotation_work/
```

`trial/` holds the exploration of 2026-10-13 (`docs/evidence/ms2/doc_level_trial.md`):
- `doc_text.py` rebuilds a filing's text with sentence offsets;
- `ground.py` maps quotes back to sentence ids and builds schema-v0 records.

All of these read the same local copies of `processed/` as the annotation tools.

## Team extraction run (M2-05.4, `run.py`)

Each teammate runs one of 5 shards (`data/extraction/shards_v1/shard_K.csv`, assignee in the config) with their own Claude Code login. Every chunk is extracted and then reviewed by a second agent (same rules and examples). Every shard uses the same config: model `claude-sonnet-5-5`, prompt, examples and output schema (`config/extraction.yaml`). **Runbook: `docs/extraction/shard_runbook.md`.**

```bash
uv run --project src/extract python -m src.extract.run preflight
uv run --project src/extract python -m src.extract.run run --shard K --handle H [--limit N] [--pilot]   # resumable; waits out usage limits
uv run --project src/extract python -m src.extract.run status --shard K
uv run --project src/extract python -m src.extract.run pack --shard K
uv run --project src/extract python -m src.extract.run upload --shard K                      # create-only, needs upload.approved_by
```

`run` refuses a non-pilot run while the config or examples are `draft`. Outputs: `ingest_outputs/extractions/<run_id>/shard_K/` (gitignored).
