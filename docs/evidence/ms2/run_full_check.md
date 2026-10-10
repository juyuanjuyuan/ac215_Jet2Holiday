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

1. **`ingest-edgar` says it would create 130 objects. Explained and confirmed on 2026-10-10: not missing data; three filings were accepted after the raw run.** First from the saved log, the local raw inventory and the code of `ingest_company` (offline), then confirmed by repeating the dry run and reading the three submissions indexes (owner asked in chat; [`ingest_dryrun_rerun.log`](ingest_dryrun_rerun.log), [`find_missing_filings.py`](find_missing_filings.py)). The 130 were:
   - **50 `companyfacts` snapshots and 77 `submissions` pages (127).** Both kinds are stored under the run date (`edgar-xbrl/companyfacts/<cik>/<date>.json`, `edgar-index/submissions/<cik>/<date>/...`); the raw layer holds them under 2026-09-29, so a run on any other day "would create" them again. This is the snapshot design, not a gap.
   - **3 filings, one each for COST, REGN and TSLA.** Named by the second step; all were accepted after the raw run (2026-09-29 00:01-00:48 UTC), so `raw/` is simply behind the SEC index by these three:

     | Ticker | Accession | Form (items) | Accepted (UTC) |
     |---|---|---|---|
     | COST | 0000909832-26-000093 | 10-K (FY ended 2026-08-30) | 2026-10-07 05:13:15 |
     | REGN | 0001104659-26-113895 | 8-K (1.01, 2.02, 8.01) | 2026-10-06 15:51:50 |
     | TSLA | 0001628280-26-064366 | 8-K (2.02, 9.01) | 2026-10-02 13:04:26 |

     They were added to `raw/` the same evening at the owner's request (3 create-only uploads, filings only, no snapshots; [`raw_add_3_filings.log`](raw_add_3_filings.log), [`add_missing_filings.py`](add_missing_filings.py)): `raw/edgar*` is now 4,195 objects, digest `d71655d8...`; the state r2 was built from (4,192 objects, `bc87d4c2...`) stays recorded as the layer `raw_edgar_r2` in `data_versions.yaml`.
   - **A defect of the dry run, now fixed.** The compose command did not pass `--start`, so `ingest_edgar.py` used its default 2018-01-01 although the raw layer was ingested with `--start 2016-01-01`: the first dry run looked at 3,245 of the 4,059 filings (`raw/` holds exactly 3,242 filings with `filing_date >= 2018-01-01`, the `skipped_existing` figure). `docker-compose.yml` now passes `--start 2016-01-01`.
   - **The repeated dry run** (17:18 EDT, same day, with the fix): 50 companies, 0 failures, expected 4,062 filings, `skipped_existing` **4,059** (every filing in `raw/`), `would_create` **136** = 50 + 83 `submissions` pages (all of `raw/`'s 83 pages) + the same 3 filings. The prediction written before the rerun (136) held. The dry run itself wrote nothing; the 3 filings were uploaded afterwards by the separate script above.
2. **The `DATA_VERSION` line of `process` says `writes=processed:proc_20261002_r2@4e2ba10f6d35`**, but the run wrote `proc_compose_dev`. `data_versions.yaml` belongs to M2-02 (`longtimenos`); the line should say that a compose run writes a new run id, or the doc should say that the line names the registered layer, not the run's output.
3. Peak memory of `process` in the VM: see the section "Peak memory of `process`" below (measured 2026-10-10, afterwards)

## Peak memory of `process` (measured afterwards, 2026-10-10 16:34 EDT)

Not measured during `make run-full`. Measured in a separate container run of the same image (`claimledger-process:dev`, built 13:15 EDT), run id `proc_mem_probe`, stages `clean`, `text`, `xbrl` one after the other, local raw cache mounted, no credentials, no network. A small stdlib script started each stage like the image does and sampled the container's cgroup every 0.5 s ([`process_memory.log`](process_memory.log) has the command and the output).

| Stage | Seconds | Largest anonymous (process) memory | Largest cgroup usage incl. page cache |
|---|---|---|---|
| `clean` | 31 | 1,068 MiB | 5,142 MiB |
| `text` | 83 | 701 MiB | 5,211 MiB |
| `xbrl` | 20 | 223 MiB | 4,922 MiB |

`memory.peak` of the whole container: 5,211 MiB, in a VM of 7,934 MiB (8,319,238,144 bytes). Reading: the stages themselves need about 1.1 GB; the 4-5 GB above that is the kernel's file cache of the raw documents, which is reclaimable, so `process` is not close to the 8 GB limit (the earlier full run did not exit 137 either). Limits: sampling every 0.5 s (a shorter spike would be missed; `memory.peak` of the container is exact but includes the cache); `qc` was not run (it downloads `pilot/`, 477 MB; the earlier full run took 11 s for it); one run, one machine. The probe wrote `ingest_outputs/processed_local/proc_mem_probe/` (870 MB, gitignored) and I deleted it afterwards; `_read_meter.json` did not change (no bucket read).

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
