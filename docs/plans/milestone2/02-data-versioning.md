---
title: Record the data version every container reads and writes
plan_id: M2-02
milestone: 2
stage: mlops
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-10-13
depends_on: []
course_reqs: [C2.4]
proposal_refs: ["detailed proposal: processed layers versioned with DVC", "team proposal MS2: data versioning, tool not named"]
created: 2026-10-08
updated: 2026-10-10
---

# M2-02 Data versioning

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

For every container, the repo states which data version it reads and writes, and the container logs it in one line at start-up. The mechanism is the lightest one that is truthful: identifiers and manifest hashes in `data_versions.yaml` (decision D2 = option a, ADR-0002).

## Requirement trace

- C2.4: "basic data/version tracking: dataset snapshot IDs, file versions, or a lightweight tool such as DVC. At minimum, document which data version each container uses."
- Project: detailed proposal "processed layers are versioned with DVC"; AGENTS.md section 5 "every run logs config, seed, data version (processed run id), code commit and metrics". `docs/requirements/README.md` lists data versioning as a proposal disagreement; ADR-0002 records the choice and the rejected options.

## Current state (as of 2026-10-10)

- PR 15 provides `data_versions.yaml`, per-layer definitions in `docs/data-versioning.md`, the container table in `docs/pipeline.md`, `scripts/data_version_line.py`, `scripts/raw_digest.py` and offline tests. Versions are ids and hashes; DVC is not used (ADR-0002).
- Current processed run: `proc_20261002_r2`; `r1` superseded. Raw versions are per source prefix. On 2026-10-09, longtimenos verified the raw EDGAR digest and manifest/seed hashes ([entry](../../worklog/longtimenos/1009.md)). Existing object hashes are preserved.
- M2-02.2 remains partial: the host script can generate the start-up line, but M2-01.3/.5 still need to wire it into the containers. The sample, resolver outputs and trained outcome model remain planned. Future extraction/outcome metadata definitions follow ADR-0005 in `docs/data-versioning.md`; their artifacts and runtime registration are not implemented here.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-02.1 | Define "data version" per layer: `raw` = fetcher version + object count + per-source object digest (`scripts/raw_digest.py`); `processed` = run id + manifest sha256; `annotations` = export id + file sha256; `sample` = tree hash of `data/sample/`; later `extractions` = provider/model + prompt/example/schema/input hashes; `model` = outcome predictor artifact hash + target/features + training/calibration data versions; `outcome_llm_baseline` = model/release date + prompt/input hashes | `docs/data-versioning.md` | none | done: current layer definitions ([entry](../../worklog/longtimenos/1009.md), PR 15); planned outcome/extraction definitions recorded in PR 16; stage artifacts remain future work |
| M2-02.2 | `data_versions.yaml` at the repo root: the current version of every layer and, per container, what it reads and writes. Each container logs one line `DATA_VERSION ...` at start (a `print` of the values it was given; no validation). The API's `data_version` field is part of M2-07.2 | `data_versions.yaml`; one log line per container | none | done: `data_versions.yaml` and `scripts/data_version_line.py` ([entry](../../worklog/longtimenos/1009.md), PR 15); wired by M2-01 (Makefile `versions` -> `.data_versions.env` -> compose). Lines seen at start for resolve, api, frontend (`docs/evidence/ms2/run.log`; second host `docs/worklog/longtimenos/1010.md`) and ingest-edgar, ingest-market, process (`docs/evidence/ms2/run_full.log`); `/health` returns `data_version`. Close-out: [entry](../../worklog/longtimenos/1010.md) |
| M2-02.6 | Table "container -> data version it uses" in `docs/pipeline.md` (this is the course-minimum deliverable) | doc | none | done: `docs/pipeline.md` ([entry](../../worklog/longtimenos/1009.md), PR 15); M2-01.1 extends the file |
| M2-02.7 | ADR for D2 with the rejected options | `docs/decisions/ADR-0002-ms2-versioning-sample-environment.md` | none | done: [ADR-0002](../../decisions/ADR-0002-ms2-versioning-sample-environment.md) |

## Acceptance

- `docs/pipeline.md` has the table; each row's version exists (`gcloud storage ls gs://claimledger/processed/<run_id>/manifest.json` for the full profile; the tree hash for the sample).
- `make run` logs one `DATA_VERSION` line per container; the API returns `data_version` (M2-07.2).
- ADR written (ADR-0002) and its number is in the roadmap's D2 row.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | `manifest.json` has the fields listed above | `python3 -c "import json;print(list(json.load(open('ingest_outputs/processed_local/proc_20261002_r2/manifest.json'))))"` (verified 2026-10-08: `code, tables, text, inputs, universe, run_id, ...`) |
| 2 | A reader can get `r2`'s manifest hash without downloading 4,193 objects | `gcloud storage ls -L gs://claimledger/processed/proc_20261002_r2/manifest.json`; verified by longtimenos on 2026-10-09: object sha256 metadata equals local file sha256 ([entry](../../worklog/longtimenos/1009.md)) |
| 3 | Teammates have bucket read access | the owner granted it to the teammates on 2026-10-08 (recorded in `docs/setup.md` by M2-03.2) |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D2 mechanism | (a) ids + manifests + `data_versions.yaml`; (b) (a) + DVC pointer files; (c) full DVC with a remote | (a) (ADR-0002) | (b) and (c) are rejected; (c) would put DVC remote writes in the shared bucket |
| Commit `data_versions.yaml` churn | edit by hand; generate from manifests | hand-edited, one PR per version bump | generation adds code; revisit in MS5 (M5-03) when retraining changes versions automatically |

## Risks and fallbacks

- Versions are recorded, not enforced by code.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-09 | longtimenos (new owner; handed over by juyuan) | modify | Followed the plan with three changes. (1) The raw version is per source prefix (`raw/kenfrench/` arrived after r2), with the digest formula of the processed manifest, recomputed from the bucket listing by `scripts/raw_digest.py`; this replaces running `rebuild_manifest.py`. (2) The start-up line is generated by `scripts/data_version_line.py --env` so compose can pass it to every container, including the nginx frontend. (3) CI recomputes the hashes of git-tracked layers (`tests/scripts/test_data_versions.py`); the CI install line gains `pyyaml`. Assumption 2 verified: the manifest object's `sha256` metadata equals the local file's sha256. |
| 2026-10-10 | longtimenos (owner) | follow | Close-out: every acceptance item checked on 2026-10-10, so M2-02.2 and the plan are `done`. (1) `make run` logs one `DATA_VERSION` line per container: sample on the owner's Mac and the second host, full in `run_full.log`. (2) `/health` returns `data_version`. (3) `--check` passes: 13 layers, 7 containers. (4) The raw EDGAR digest recomputed from the bucket (4,195 objects, `d71655d8...`) equals the yaml. `extract` stays `planned` (PR 14 closed); the next `extractions` version bump belongs to M2-05. |
