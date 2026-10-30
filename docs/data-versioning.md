# Data versioning

What "data version" means for each layer, where the current versions are recorded, and how to check them.
Plan: M2-02 (`docs/plans/milestone2/02-data-versioning.md`); course item C2.4. Decision D2 = option (a) of ADR-0002: ids and hashes in
`data_versions.yaml`, **no DVC**. Versions are **recorded, not enforced**: no code refuses to run on a different version.

| File | Holds |
|---|---|
| `data_versions.yaml` (repo root) | the current version of every layer, and per container and compose profile which layers it reads and writes |
| `docs/pipeline.md` | the table "container -> data version it uses" (the course minimum) |
| `scripts/data_version_line.py` | prints a container's one-line `DATA_VERSION ...` start-up message from the yaml; `--check` checks the yaml; `--tree` hashes git-tracked files |
| `scripts/raw_digest.py` | recomputes the digest of `raw/` (or `pilot/`) prefixes from the bucket listing (read-only) |
| `tests/scripts/test_data_versions.py` | checks the yaml's structure and recomputes the hashes of the git-tracked layers; runs in CI |

## 1. One version per layer

Every layer has an `id` (human-readable) and a `hash` (one sha256 that changes when the data change). The start-up line shows `layer:id@<first 12 hex>`.

| Layer | `id` | `hash` is the sha256 of | Recompute it with |
|---|---|---|---|
| `universe` | `data/universe` | the tree of `universe.csv`, `universe_ingest.csv`, `universe_ingest_all.csv` and `d25/added.csv` (formula in section 2; the 350 companies of ADR-0020) | `python scripts/data_version_line.py --tree data/universe/universe.csv data/universe/universe_ingest.csv data/universe/universe_ingest_all.csv data/universe/d25/added.csv` |
| `raw_edgar`, `raw_kenfrench`, `raw_crsp` | fetcher version (`edgar-v0.3`; `market-v0.1/<fetch date>`) | the object digest of the prefix (section 2) | `uv run --project src/ingest python scripts/raw_digest.py raw/edgar/ raw/edgar-index/ raw/edgar-xbrl/` |
| `raw_macro` | `macro-v0.1/macro_20261015_r1` | object digest of `raw/macro/` | `uv run --project src/ingest python scripts/raw_digest.py raw/macro/` |
| `macro_derived` | `macro_20261015_r1` | code-generated Treasury 5Y breakeven CSV | verify its SHA-256 against the snapshot manifest and object metadata |
| `pilot` | `pilot-2026-09-28` | the object digest of `pilot/` | `... scripts/raw_digest.py pilot/` |
| `audit_inputs` | `ingest_outputs/audit` | the tree of the six `AUDIT_FILES` of `src/process/common.py` | `python scripts/data_version_line.py --tree <the six paths>` |
| `processed` | the run id (`proc_20261002_r2`) | `manifest.json` of the run; the object's own `sha256` metadata holds the same value | `gcloud storage ls -L gs://claimledger/processed/<run_id>/manifest.json` (look for `"sha256"`) |
| `annotations_seed` | the export id (`seed_v0`) | `seed_candidates.jsonl`; also in the object's `sha256` metadata | `gcloud storage ls -L gs://claimledger/annotations/seed_v0/seed_candidates.jsonl` |
| `sample` | set when built (M2-01.4) | the tree of every file under `data/sample/` | `python scripts/data_version_line.py --tree data/sample` |
| `extractions` | the extract run id (`ext_doc_v1`; earlier local runs `ext_<date>_<tag>`) | sha256 of the published records file(s); per-record `extractor` holds the model, prompt, examples, schema and input sha256 | each shard's `manifest.json`; `gs://claimledger/extractions/<run_id>/` (all 5 shards, 2026-10-16; layer digest over the five records files) |
| `verdicts`, `model` | planned | artifact/manifest hashes with provenance defined below; artifacts wait for M2-06 and MS3 | |

A manifest is the version of a processed run because it already holds everything else:
- per-table sha256 and row counts;
- the text tree hash;
- the raw input digest and object count;
- the code hash, the parameters and the 34 gate results.

One hash of it pins all of that. The `id` alone is not enough: a run id is only a name, and the hash proves which bytes it names.

### Planned extraction and outcome metadata (ADR-0005)

These fields define future version manifests. They are not completed runs, new data hashes or new registered containers:

| Layer | Version manifest records | Implemented by |
|---|---|---|
| `extractions` | provider/model id and release date; prompt, few-shot example, schema and processed-input hashes; output hash and run id | M2-05 / M3-02 few-shot preprocessing; no trained extraction artifact |
| `verdicts` | resolver/config/schema versions; extraction and XBRL input hashes; first-report accession/time and numerical target definition; output hash | M2-06 / M3-01 |
| `baselines` | input `verdicts` sha256, processed run, rule version, claim key, folds, seed, bootstrap count and code commit, all in `metrics.json` | M2-09 numeric baselines; registered as `local-only` (not published) |
| `outcome_llm_baseline` | pretrained model id and release date (before 2025-01-01); prompt/input/output hashes; target, feature and evaluation-split versions; later XBRL actual-label version | M2-09.3, scored once in M4-02; not registered in `data_versions.yaml` yet |
| `model` | trained outcome predictor artifact hash; target/features; training/calibration data and split versions; config, seed and code commit | M3-03 / M3-04 |

M2-09 registered the `baselines` layer and the `predict` container (2026-10-17); the LLM baseline cache is added with M2-09.3. Model and baseline input versions pin information available at claim issue time; actual-label versions separately pin later first-reported XBRL facts. Prompt-example/audit annotations measure extraction quality and do not supply outcome training labels. Existing local extraction input hashes and current data hashes remain as recorded above.

## 2. Two hash formulas

- **Object digest** (raw and pilot prefixes). sha256 over the lines `name|generation|sha256|size\n` of every object, sorted by name.
  - `sha256` is the object's own metadata, written by the fetcher at upload; `generation` is the GCS object generation.
  - This is exactly `inputs.digest_sha256_of_name_generation_sha256_size` in a processed manifest (`src/process/manifest.py`, `input_summary`), so a raw version and the raw input of a processed run can be compared directly.
  - Computing it reads only the bucket listing (about five list requests for 4,192 objects). No object is downloaded.
- **Tree hash** (git-tracked files and the sample). sha256 over the lines `<repo-relative posix path>\t<file sha256>\n`, sorted by path.
  - This is the formula of the processed text tree (`text.tree_sha256_of_path_and_file_sha256`).

## 3. Current versions (macro addition verified 2026-10-15; earlier layers keep their stated check dates)

The values are in `data_versions.yaml`. How each was checked on 2026-10-09 (`raw_edgar`, `audit` and `processed` on 2026-10-30 UTC):

| Layer | Version | Checked by |
|---|---|---|
| `raw_edgar` | `edgar-v0.5`, 37,883 objects, 60,981,808,106 bytes, digest `e4523131...` (2026-10-30 UTC) | `raw_digest.py` on the bucket (`docs/evidence/d25_ingest/raw_digest.log`): the 2026-10-29 state (6,236 objects, digest `70fd9a28...`) plus 31,647 objects of the ingest of the 350 companies of ADR-0020 (`docs/evidence/d25_ingest/ingest.log`). The 6,236 earlier objects alone still give `70fd9a28...`. That state was r2's raw plus 3 filings added on 2026-10-10 (`docs/evidence/ms2/raw_add_3_filings.log`; that state was `edgar-v0.3`, 4,195 objects, digest `d71655d8...`), 61 8-Ks of the D14 release scan (ADR-0018, `docs/evidence/d14/backfill_upload.log`; that state was `edgar-v0.4`, 4,256 objects, digest `3b83dcba...`) and 1,980 EDGAR filing-index pages of the ADR-0019 backfill (`docs/evidence/adr0019/backfill_upload.log`, `docs/evidence/adr0019/raw_digest.log`) |
| `raw_edgar_r2` | `edgar-v0.3`, 4,192 objects, 7,806,285,704 bytes, digest `bc87d4c2...`, superseded | `raw_digest.py` on the bucket gave the same digest as r2's manifest on 2026-10-09 and again on 2026-10-10 before the three filings were added, so **`raw/edgar*` had not changed since r2 was built**. Raw objects are only added, never replaced, so this state is a subset of the current `raw_edgar`; `processed` reads this layer
| `raw_kenfrench` | `market-v0.1/2026-10-09`, 6 objects, 433,764 bytes, digest `fdad6b1c...` | `raw_digest.py raw/kenfrench/` |
| `raw_crsp` | `market-v0.2/2026-10-14`, 151 objects, 49,239,399 bytes, digest `e1b171a1...`; daily to 2026-06-30 (`crsp_q_stock`) | `raw_digest.py raw/crsp/` (2026-10-14) |
| `raw_macro` | `macro-v0.1/macro_20261015_r1`, 52 objects, 30,323,837 bytes, digest `b0ce59c6...` | all source/manifest hashes read back; idempotent rerun leaves raw digest unchanged ([evidence](evidence/macro/macro_20261015_r1.json)); historical vintages incomplete |
| `macro_derived` | `macro_20261015_r1`, one CSV, 3,947 rows, sha256 `c4bfba72...` | exact-decimal Treasury nominal/real 5Y difference; published hash matches local bytes |
| `pilot` | 449 objects, digest `39f64c07...`, stale | `raw_digest.py pilot/` |
| `audit` | `audit_20261030_r1` (`audit-0.3.0`), manifest sha256 `610b7448...`, raw digest `e4523131...` | its `upload.json` (7 objects created) read back with the stage's ADC: generation, size and `sha256` metadata (`docs/evidence/d25_run/audit_upload_readback.log`) |
| `processed` | `proc_20261030_r2` (`process-0.3.0`, 298 of the 350 companies, 52 held), manifest sha256 `4e4527b5...` | every one of its 21,881 objects read back against the local run: size, `sha256` metadata and crc32c; `qc/gates.json` differs only by gate `U`, which the upload stage records after uploading it (`docs/evidence/d25_run/process_upload_r2_readback.log`) |
| `processed_20261002_r2` | `proc_20261002_r2`, manifest sha256 `4e2ba10f...`, superseded; still the input of `ext_doc_v1`, `resolve_v0`, the sample and the M2-09 baselines | `shasum -a 256` of a local copy equals the object's `sha256` metadata |
| `annotations_seed` | `seed_v0`, 500 rows, sha256 `00540d93...`, labels empty | local copy and object metadata agree; `proc_20261030_r2` did not rewrite it (caveat 2) |
| `universe`, `audit_inputs` | tree hashes `672c1e6d...` (since 2026-10-29, ADR-0020; the 50 alone were `1244bee5...`), `92ffe44e...` | recomputed in CI by `tests/scripts/test_data_versions.py` |
| `sample` | not built | M2-01.4 |

## 4. Caveats a reader of the versions needs

1. **The code that built r2 is in no commit.** r2's manifest records:
   - `code.git_commit = f206be6` on branch `universe-2015-nasdaq-top50`, with `src/process` untracked at the time;
   - `src_process_tree_sha256 = c862c099...` over 45 files.

   The code on `main` hashes differently: `24aa17e1...` over 48 files, computed on 2026-10-09 with `src.process.manifest.code_tree_sha256`. The revenue-audit tools of PR 3 came later, and PR 3 kept the production rule. The data are what the manifest says. "Rerun r2 from a commit" means: rerun from the current code and compare the table hashes.
2. **The seed object says it came from r1.** `annotations/seed_v0/seed_candidates.jsonl` was created by the r1 upload; its metadata says `run_id: proc_20261002_r1`. The r2 upload produced a byte-identical file and found the object already there (`seed.status = exists_same` in `processed/proc_20261002_r2/qc/upload_report.json`). Same bytes, so the seed belongs to r2 as well. `proc_20261030_r2` (2026-10-30) drew a different seed over its 298 companies; its upload found the object and left it as it is (`seed.status = exists_DIFFERENT`, so gate `U` failed on that item alone). `seed_v0` is still the 50's seed. Since then `upload` writes `seed_v0` only for a run over exactly the 50 and records `not_written_other_companies` otherwise (owner's decision 2026-10-30); a seed over other companies needs its own annotation id.
3. **`raw/` is not one version any more.** Since 2026-10-09 it also holds `raw/kenfrench/`, which no processed run reads. Versions are therefore per source prefix. The r2 digest covers exactly `raw/edgar/`, `raw/edgar-index/` and `raw/edgar-xbrl/`.
4. **The audit inputs entered git after r2.** The r2 manifest does not record their hashes, so the tracked files cannot be proven to be the bytes r2 read. Gate D5 (`differences_vs_audit = 0`) shows the outputs agree with them.
5. **Extraction runs are published under `extractions/<run_id>/`.** D17 is decided (ADR-0017 C2, 2026-10-27): derived layers keep separate top-level prefixes (`extractions/`, `labels/`). A run's `metrics.json` records the processed run id and the sha256 of every input.

## 5. Bumping a version

Every version bump is one PR that changes, together:
- `data_versions.yaml` (`id`, `hash`, counts, `status`; the old processed run becomes `superseded`; the `updated` date);
- `docs/pipeline.md`, if a row changes;
- `docs/STATUS.md` (data layers).

Bumps happen when:
- a new processed run is published (always a new run id; `processed/` is create-only);
- a new raw fetch or fetcher version lands;
- a new annotation export is made;
- the sample is rebuilt.

`python scripts/data_version_line.py --check` and `tests/scripts` must pass. CI recomputes the git-tracked hashes, so editing `data/universe/` without bumping the yaml fails.

## 6. The start-up line

```text
DATA_VERSION container=extract profile=full reads=processed:proc_20261002_r2@4e2ba10f6d35,annotations_seed:seed_v0@00540d937631 writes=extractions:ext_20261009_r2(local-only) file_updated=2026-10-09
```

How M2-01 wires it into `make run` (M2-01.3 and .5):
1. The Makefile runs `python scripts/data_version_line.py --env --profile <profile>` into a git-ignored env file.
2. Compose passes that file to every service.
3. Each entrypoint first runs `echo "$DATA_VERSION_<CONTAINER>"`. This works for the nginx frontend too.

The API's `data_version` field is M2-07.2.
