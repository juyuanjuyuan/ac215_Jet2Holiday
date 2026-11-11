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

## MS3 runs and handoff (M3-02.6, 2026-11-11)

Three extraction runs, all with the one frozen configuration of `ext_doc_v1` (model `claude-sonnet-5-5`, effort `medium`, the same
prompts, the 13 frozen examples of `data/annotation/examples_v1.jsonl`, the verifier call per chunk, schema v0). Only the run id, the
processed run, the shards and the upload prefix differ between the three config files.

| Run | Config | Processed run | Shards (runners) | Filings | Records |
|---|---|---|---|---|---|
| `ext_doc_v1` (MS2) | `config/extraction.yaml` | `proc_20261002_r2` | 5 (PRs #38, #44, #45, #47) | 4,040 | 43,236 |
| `ext_doc_v1_d25` | `config/extraction_d25.yaml` | `proc_20261030_r2` | 5: longtimenos #92, juyuanjuyuan #90, ewu18 #93, paranxia919 #91, emilyyyliuu #96 | 17,074 | 149,989 |
| `ext_doc_v1_d25b` | `config/extraction_d25b.yaml` | `proc_20261104_r1` | 1: juyuanjuyuan, PR #101 | 2,860 | 17,610 |

- **Where:** `gs://claimledger/extractions/<run>/shard_<k>/`: `shard_<k>.records.jsonl`, `shard_<k>.manifest.json` and the per-filing
  outputs (chunks, verifier verdicts, rejected changes, cost, time). Uploads are create-only; the runner's entry for each shard records
  its upload check (for example shard 2, shard 4 and `ext_doc_v1_d25b`: remote names, sizes and sha256 equal to the local files). Local copies: `ingest_outputs/extractions/<run>/` on each runner's machine (gitignored).
- **How the next stage reads them:** the label store `labels_20261106_r1` (M3-01.11, `docs/worklog/ewu18/1106.md`) reads all 11 shards:
  210,835 records, no duplicate `proposition_id`, every t0 equal to `proc_20261104_r1`'s. Its manifest holds each shard file's sha256,
  which is how a label run traces back to the exact extraction files. Only `ext_doc_v1` is registered in `data_versions.yaml`;
  `ext_doc_v1_d25` and `ext_doc_v1_d25b` are traceable through the label store manifest.
- **Left out on purpose:**
  - 17 in-scope filings without a fiscal year (fiscal-year transitions; the prompt's fiscal-context line needs one):
    `docs/extraction/d25_runbook.md`;
  - the 11 companies still held by the processed run (ESS, FCFS, FF, GNE, IPAR, KNDI, MANH, MGPI, NPO, PDLI, SRNE): M3-02.10, after D7.
- **What a record carries:** the `extractor` block (model, verifier model, run id, prompt, verifier prompt, examples, schema and input
  sha256, origin) and the source offsets (`sent_id`, `char_start`, `char_end`). A rerun of a shard with another config or prompt stops
  (`was made under a different config or prompt`).
- **Not recorded by the configuration:** the model's release date and the provider's terms (the runs used each teammate's Claude Code
  login under ADR-0017 A1-A4); the CLI exposes no temperature, so `effort` is the only decoding setting. There is no cache shared across
  runs: idempotency is per filing within a run.
- **Quality:** the automated checks are schema validity, quote grounding (a quote must be found in the text, else it is dropped) and
  the verifier's counts (kept / fixed / dropped / added; for example shard 2 of `ext_doc_v1_d25`: 36,645 / 1,088 / 65 / 4,557). The
  `ext_doc_v1` output was reviewed by team members, but the review is not documented yet (ADR-0016), so no accuracy figure exists.
  The independent quality set (M3-02.2) is deferred to MS4, next to M4-02.4.
- **Open for the extract owner:** registering `ext_doc_v1_d25` and `ext_doc_v1_d25b` in `data_versions.yaml`; M3-02.2 (MS4);
  M3-02.10 (after D7).
