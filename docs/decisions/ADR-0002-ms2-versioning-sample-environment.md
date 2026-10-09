# ADR-0002: MS2 data versioning, sample strategy and container environment (D2, D3, D10 for MS2)

- Status: accepted
- Date: 2026-10-08
- Raised by: juyuan, in `docs/worklog/juyuan/1008.md#align-the-milestone-plans-with-the-course-pages`
- Decided by: repository owner, in chat on 2026-10-08

## Context
The MS2 course page asks for the data version each container uses to be documented, for a pipeline that runs with one command, and for an environment that supports containers with a screenshot of running instances ("cloud or local").

## Options
1. D2 data versioning: (a) run ids and manifest hashes recorded in `data_versions.yaml`; (b) (a) plus DVC pointer files; (c) full DVC with a remote in the shared bucket.
2. D3 sample: A, a raw sample run through `process` (needs a subset flag and a separate QC configuration; the QC stage downloads `pilot/` from GCS and expects the full universe); B, a processed-layer sample with the `process` container only in the `full` profile.
3. Environment: local Docker Desktop only; or local plus one GCE VM.

## Decision
- D2 = (a). Each container logs one `DATA_VERSION` line at start; `docs/pipeline.md` has the table of the data version each container uses.
- D3 = B. `data/sample/processed/` is a parquet subset of `proc_20261002_r2`.
- D10, MS2 part: local Docker Desktop only; no cloud spend, no VM. The GPU quota request is an MS3 task (M3-03.9).

## Consequences
- DVC is not used; (c) would put remote writes in the shared bucket.
- The `process` container runs only where the 7.8 GB raw cache exists (the `full` profile).
- `docs/pipeline.md`, `data_versions.yaml` and the sample are created by M2-01 and M2-02.

## Rollback plan
Adopting DVC or a raw sample later is a new ADR that supersedes this one; nothing here blocks it.
