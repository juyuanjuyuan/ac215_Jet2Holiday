# Pipeline

The containers of the Claim Ledger pipeline and the data each one uses. **This file is started by M2-02.6** with the data-version table (course item C2.4).
M2-01.1 (owner juyuan) extends it:
- the container inventory with entrypoints and inputs;
- the DAG;
- run instructions and troubleshooting.

Definitions of every version and how to check it: `docs/data-versioning.md`. The values come from `data_versions.yaml` (as of 2026-10-09).

## Data version each container uses

`layer:id@hash` gives the first 12 hex characters of the layer's sha256. Profiles follow M2-01:
- `sample` is the default and runs without credentials or network;
- `full` needs mounted credentials and the raw cache.

| Container | Image (state on 2026-10-09) | Profile | Reads | Writes |
|---|---|---|---|---|
| `ingest-edgar` | none yet (M2-01.3) | full | `universe:data/universe@1244bee56152` | `raw_edgar:edgar-v0.3@bc87d4c2d6a7` |
| `ingest-market` | none yet (M2-01.3) | full | `universe:data/universe@1244bee56152` | `raw_kenfrench:market-v0.1/2026-10-09@fdad6b1c2758`, `raw_crsp` (not fetched) |
| `process` | `src/process/Dockerfile`, never built | full | `raw_edgar:edgar-v0.3@bc87d4c2d6a7`, `pilot:pilot-2026-09-28@39f64c07e236`, `universe:data/universe@1244bee56152`, `audit_inputs:ingest_outputs/audit@92ffe44eb130` | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` |
| `extract` | planned on main (M2-05); a local image was built on one Mac on 2026-10-09 | full | `processed:proc_20261002_r2@4e2ba10f6d35`, `annotations_seed:seed_v0@00540d937631` | `extractions:ext_20261009_r2` (local only) |
| `extract` | same | sample | `sample` (not built, M2-01.4) | `extractions` |
| `resolve` | planned (M2-06) | full / sample | `processed:proc_20261002_r2@4e2ba10f6d35` or `sample`; `extractions` | `verdicts` (planned) |
| `api` | planned (M2-07) | full / sample | `verdicts` | none |
| `frontend` | planned (M2-07) | full / sample | none (calls the api) | none |

Regenerate the rows with `uv run --with pyyaml python scripts/data_version_line.py --all --profile full`, and `--profile sample`. The table must agree with that output.
At start-up each container prints the same information as one `DATA_VERSION ...` log line (`docs/data-versioning.md`, section 6). The wiring into the images and compose is M2-01.3 and M2-01.5.

## Planned outcome stages

ADR-0005 defines few-shot extraction as preprocessing and outcome prediction as the learned task. M2-01/M2-09 will add the outcome baseline container and cached predictions, then extend the API's reads and the matching `data_versions.yaml` profiles/table in one PR. The existing table records the currently registered containers; it does not claim that baseline inference, resolver execution or an API is already implemented. The baseline and future trained predictor use later first-reported XBRL numerical actuals as labels. Planned version fields are defined in `docs/data-versioning.md`.
