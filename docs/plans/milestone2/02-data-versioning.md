---
title: Record the data version every container reads and writes
plan_id: M2-02
milestone: 2
stage: mlops
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-13
depends_on: []
course_reqs: [C2.4]
proposal_refs: ["detailed proposal: processed layers versioned with DVC", "team proposal MS2: data versioning, tool not named"]
created: 2026-10-08
updated: 2026-10-08
---

# M2-02 Data versioning

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
For every container, the repo states which data version it reads and writes, the container logs it at start-up and stamps it on its outputs, and an unknown version fails fast. The mechanism is the lightest one that is truthful (decision D2); DVC is an optional layer on top.

## Requirement trace
- C2.4: "basic data/version tracking: dataset snapshot IDs, file versions, or a lightweight tool such as DVC. At minimum, document which data version each container uses."
- Project: detailed proposal "processed layers are versioned with DVC"; AGENTS.md section 5 "every run logs config, seed, data version (processed run id), code commit and metrics". `docs/requirements/README.md` lists data versioning as a proposal disagreement, so the choice gets an ADR.

## Current state (as of 2026-10-08)
- Versions already exist as identifiers, just not as one record: `raw/` is write-once with per-object `sha256` metadata and `runs/` reports; `processed/<run_id>/manifest.json` holds `run_id`, `code.git_commit`, per-table `sha256`, `text.tree_sha256_of_path_and_file_sha256`, `inputs.by_source_type` and `universe`; `annotations/seed_v0/` holds the candidates.
- Current processed run: `proc_20261002_r2` (current); `r1` superseded.
- DVC is not configured (`docs/STATUS.md`). `src/ingest/README.md` mentions "Parquet + DVC" as the intended stand-in for a database, so the intent exists but nothing was built.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-02.1 | Define "data version" per layer: `raw` = fetcher version + object count + manifest hash (from `rebuild_manifest.py`); `processed` = run id + manifest sha256; `annotations` = export id (UTC stamp) + file sha256; `sample` = tree hash of `data/sample/`; later `model` = base model id + adapter hash + training data versions | `docs/data-versioning.md` | none | todo |
| M2-02.2 | `data_versions.yaml` at the repo root: the current version of every layer and, per container, what it reads and writes. Containers read it, log one line `DATA_VERSION ...` at start, and write `provenance.json` next to their outputs; the API returns `data_version` in every response | `data_versions.yaml`; logging in each container | none | todo |
| M2-02.3 | Reader helper (about 20 lines): either copied into each stage or a tiny `src/common/` package (D15). Unknown or missing version -> exit non-zero with a message that names the file | helper + tests | none | todo |
| M2-02.4 | Time-boxed spike (max 1 day): `dvc init`, then pointer files for the sample and, read-only, for `gs://claimledger/processed/proc_20261002_r2/manifest.json` via `dvc import-url --no-download` (verify the flag in the installed DVC version). No `dvc push` to the bucket | spike notes in this file's Audit log; `.dvc` files only if it works | none if no push; any push is a bucket write and needs approval | todo |
| M2-02.5 | Offline test: `data_versions.yaml` parses; every container in `docker-compose.yml` has an entry; every referenced run id has the expected format `proc_YYYYMMDD_rN` | `tests/scripts/` or `tests/common/` | none | todo |
| M2-02.6 | Table "container -> data version it uses" in `docs/pipeline.md` (this is the course-minimum deliverable) | doc | none | todo |
| M2-02.7 | ADR for D2 with the rejected options | `docs/decisions/ADR-NNNN-data-versioning.md` | none | todo |

## Acceptance
- `docs/pipeline.md` has the table; each row's version exists (`gcloud storage ls gs://claimledger/processed/<run_id>/manifest.json` for the full profile; the tree hash for the sample).
- `make run` logs one `DATA_VERSION` line per container; `provenance.json` exists beside each output; the API returns `data_version`.
- Negative test: set an unknown run id -> the container exits non-zero with a clear message.
- ADR written and the number put in the roadmap's D2 row.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | `manifest.json` has the fields listed above | `python3 -c "import json;print(list(json.load(open('ingest_outputs/processed_local/proc_20261002_r2/manifest.json'))))"` (verified 2026-10-08: `code, tables, text, inputs, universe, run_id, ...`) |
| 2 | A reader can get `r2`'s manifest hash without downloading 4,193 objects | `gcloud storage ls -L gs://claimledger/processed/proc_20261002_r2/manifest.json` (needs bucket access: AGENTS.md section 3) |
| 3 | `dvc import-url --no-download` is available and records the GCS etag without copying | `dvc --version`; try on a scratch branch |
| 4 | Teammates have bucket read access | M2-03.2 table |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| D2 mechanism | (a) ids + manifests + `data_versions.yaml`; (b) (a) + DVC pointer files; (c) full DVC with a remote | (b) if M2-02.4 works in a day, else (a) | (c) would put DVC remote writes in the shared bucket: not without approval and an ADR |
| Where the helper lives | per stage copy; `src/common/` | per stage copy | a shared package is a new cross-stage contract |
| Commit `data_versions.yaml` churn | edit by hand; generate from manifests | hand-edited, one PR per version bump | generation adds code; revisit in MS5 (M5-03) when retraining changes versions automatically |

## Risks and fallbacks
- A version string that is not checked against the bucket is decoration. Fallback: the `full` profile verifies the manifest hash against GCS at start; the `sample` profile verifies the local tree hash.
- DVC adds a tool for little gain at this size. Reject it in the ADR if the spike does not show a concrete benefit (reproducing the sample from a pointer).

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
