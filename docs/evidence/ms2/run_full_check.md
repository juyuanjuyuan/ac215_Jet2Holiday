# What `make run-full` showed (2026-10-10, M2-01.6)

Output: [`run_full.log`](run_full.log) (two attempts). Checked the same evening by an agent session on the owner's Mac against the run that was published as `proc_20261002_r2`. Everything below is read from that log and from the local files `ingest_outputs/processed_local/proc_compose_dev/` (873 MB, gitignored, not uploaded) and `proc_20261002_r2/`.

## What ran

| Step | Result |
|---|---|
| attempt 1 (about 14:50 EDT) | `ingest-edgar` crashed in `storage.Client()` with `OSError: Project was not passed ...` (the image has no gcloud to find a project). Fixed with `GOOGLE_CLOUD_PROJECT` in `docker-compose.yml`; see `docs/pipeline.md` "Troubleshooting" |
| `ingest-edgar --dry-run` (attempt 2, report written 15:00:53 EDT) | 50 companies, `failures: 0`, `skipped_existing: 3242`, **`would_create: 130`** (nothing was written: dry run) |
| `ingest-market kenfrench --dry-run` (15:00:56 EDT) | 6 files, all `unchanged`, `failures: 0` |
| `process --stage all --run-id proc_compose_dev` (finished 15:03:14 EDT) | `clean` 30 s (4059 filings, 0 rejects), `text` 79 s (1,673,158 sentences from 4040 filings), `xbrl` 17 s (5739 `fin_periods`, 4059 `filing_context`), `qc` 11 s: `"gates_failed": []`. No exit 137: the stage fit in the VM (8.3 GB reported by `docker info`); **the peak memory was not measured** |
| bucket | no object was created, changed or deleted (ingest is `--dry-run`; `process` ran no `upload` stage: `qc/upload_report.json` exists in r2 and not in `proc_compose_dev`) |

## The container's process output against `proc_20261002_r2`

`docker run` is not involved here: both runs were read with `uv run --project src/process python` and `pandas.read_parquet`.

| Table | r2 (native macOS run of 2026-10-02) | `proc_compose_dev` (Linux container) | Equal? |
|---|---|---|---|
| `filings` | 4059 x 47 | 4059 x 47 | `DataFrame.equals` True |
| `dim_company` | 50 x 34 | 50 x 34 | True |
| `filing_context` | 4059 x 18 | 4059 x 18 | True |
| `fin_periods` | 5739 x 40 | 5739 x 40 | True |
| `sentences` | 1,673,158 x 41 | 1,673,158 x 41 | 40 columns `Series.equals` True; `metric_candidates` (an object column of lists of dicts, on which `equals` cannot decide) compared after JSON serialisation: **0 of 1,673,158 rows differ**, sha256 of the serialised column `438bb843c725...` for both |

So the container reproduces the published processed layer's content on these five tables. This shows reproducibility across macOS and Linux with the same library versions (pandas 3.0.6, pyarrow 25.0.1, lxml 6.1.3, numpy 2.5.3, libxml2 2.14.6, pyyaml 6.0.3 in both manifests) and a different Python patch release (3.13.15 natively, 3.13.16 in the image); it does not show that r2 itself is right.
Not compared: `rejects.csv`, the `text/` directory, the `qc/` reports, `annotations/` (seed).

## Manifest differences (all explained, none is a data difference)

| Field | r2 | `proc_compose_dev` | Why |
|---|---|---|---|
| `run_id`, `created_at_utc` | `proc_20261002_r2`, 2026-10-02 | `proc_compose_dev`, 2026-10-10T19:03:14Z | a new run id by design |
| `code.git_branch`, `code.git_commit` | branch and commit recorded | **empty** | the image has no `.git`; `src_process_tree_sha256` still identifies the code (`58ad33c1...`, 48 files, against `c862...`, 45 files, at r2). A run in a container cannot record its commit; see `docs/pipeline.md` "Known gaps" |
| `environment.platform`, `environment.python` | macOS-26.6.2-arm64, Python 3.13.15 | Linux-7.0.12-linuxkit-aarch64, Python 3.13.16 | container and its base image; every library version in `environment` is identical |
| `gates` | 34 passed of 34 | 33 passed of 33, none failed | r2's `summaries` has an extra `D2_rerun` entry (the comparison with a second run, which a single `--stage all` run does not do); I did not map the missing gate to it one-to-one |
| `gcs_bytes_read` | total 8,290,121,215 | total 8,291,275,552 | only the `listing` bytes differ (+1.15 MB); `raw` (7,806,285,704) and `pilot` (477,172,872) are identical. `ingest_outputs/raw_cache/_read_meter.json` is cumulative: 8.29 GB so far against the 15 GB read budget in `src/process/gcs.py` |

## Things this run raised that are not resolved

1. **`ingest-edgar` says it would create 130 objects** (2 to 4 per company) that are not in `raw/`. Nothing was written. I did not look into what they are: they could be filings accepted after the 2026-09-29 raw layer, or objects the current fetcher fetches and the layer lacks. The dry-run report (`run_report_2026-10-10T190053Z_cfa38e.json`) was written inside the container and is gone, because `ingest-edgar` has no output mount. Next time mount a directory for it before judging. `raw/` is write-once: nothing should be uploaded because of this number without the owner of the raw layer deciding.
2. **The `DATA_VERSION` line of `process` says `writes=processed:proc_20261002_r2@4e2ba10f6d35`**, but the run wrote `proc_compose_dev`. `data_versions.yaml` belongs to M2-02 (`longtimenos`); the line should say that a compose run writes a new run id, or the doc should say that the line names the registered layer, not the run's output.
3. Peak memory of `process` in the VM is still unmeasured (it can be sampled with `docker stats` on a rerun under a new `PROCESS_RUN_ID`; a rerun downloads the pilot side again, 477 MB, per the stage's own message).

## Commands used for the table above

```python
# tables 1-4 and the 40 other columns of sentences
x = pd.read_parquet("ingest_outputs/processed_local/proc_20261002_r2/<table>.parquet").reset_index(drop=True)
y = pd.read_parquet("ingest_outputs/processed_local/proc_compose_dev/<table>.parquet").reset_index(drop=True)
x.equals(y)                      # per column for sentences
# metric_candidates
ser = lambda v: json.dumps(v, sort_keys=True, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
(x["metric_candidates"].map(ser) != y["metric_candidates"].map(ser)).sum()   # 0
```
