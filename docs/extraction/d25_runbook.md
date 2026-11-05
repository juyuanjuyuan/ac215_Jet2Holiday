# D25 extraction runbook: `ext_doc_v1_d25`, one shard per person (ADR-0020 item 5)

**Tell your Claude Code:**

> Read `docs/extraction/d25_runbook.md` and run shard **K** of `ext_doc_v1_d25` exactly as it says. Do not read or label any filing yourself; the script does all extraction.

This run extracts:
- the 300 companies added by ADR-0020;
- the 50's filings that `ext_doc_v1` did not extract.

It is the `ext_doc_v1` run again: the same frozen model, prompts, examples, verifier, schema and runner settings. One runner change,
approved by the owner on 2026-10-30 (`docs/worklog/juyuanjuyuan/1030.md`): `filing_meta` leaves out in-scope filings without a fiscal
year, which `proc_20261002_r2` did not have; on `proc_20261002_r2`'s inputs it returns the same 4,040 filings with identical fields. The general
rules are in `docs/extraction/shard_runbook.md` (rules for the agent, what the verifier does, the usage-limit auto-resume). This page
lists only what is different.

| | `ext_doc_v1` | `ext_doc_v1_d25` |
|---|---|---|
| Config | `src/extract/config/extraction.yaml` | `src/extract/config/extraction_d25.yaml`: pass `--config` to **every** command |
| Processed run (inputs) | `proc_20261002_r2` | `proc_20261030_r2` |
| Shards | random by filing | by company: your companies in `data/extraction/claims_d25.csv` |
| Shard file | `data/extraction/shards_v1.json` | `data/extraction/shards_d25.json`; your list is `data/extraction/shards_d25/shard_K.csv` |
| Upload | `extractions/ext_doc_v1/` | `extractions/ext_doc_v1_d25/`, create-only, approved by juyuanjuyuan (bucket owner) |

## Who runs which shard
| Shard | Who (`--handle`) | What | Filings (10-K / 10-Q / 8-K) | Companies |
|---|---|---|---|---|
| 1 | longtimenos | your companies of `claims_d25.csv` | 4,343 (522 / 1,522 / 2,299) | 61 of 75 |
| 2 | juyuanjuyuan | your companies of `claims_d25.csv` | 4,363 (525 / 1,530 / 2,308) | 62 of 75 |
| 3 | ewu18 | your companies of `claims_d25.csv` | 4,326 (541 / 1,586 / 2,199) | 65 of 75 |
| 4 | paranxia919 | your companies of `claims_d25.csv` | 3,936 (489 / 1,432 / 2,015) | 60 of 75 |
| 5 | emilyyyliuu | the 50's in-scope filings of `proc_20261030_r2` that are not in `shards_v1.json`: the release-scan 8-Ks of ADR-0018 and the filings accepted after 2026-10-02 | 106 (1 / 17 / 88) | 33 of the 50 |

The counts are in `shards_d25.json` (`counts`, `companies`). Two kinds of filings are not in any shard:
- **52 claimed companies held by `proc_20261030_r2`'s gates** (ADR-0017 D2), listed under `claimed_without_filings`. The reasons per company
  are in `docs/evidence/d25_run/proc_20261030_r1_held.csv` and STATUS data caveat 13. They are extracted after a later processed run brings them back.
- **17 in-scope filings without a fiscal year** (fiscal-year transition periods: GPN 10, TISI 2, HCHC, NGS, RYAM, GWB, TPHS 1 each), listed
  under `not_extracted_no_fiscal_year`. The runner leaves them out (`filing_meta`), because the prompt's "the filing reports FY..." line needs one.

## 0. Setup
```bash
git pull                                   # main, with this runbook, the config and data/extraction/shards_d25.json
export DISABLE_AUTOUPDATER=1               # ADR-0020 item 5: a Claude Code auto-update restarts a running shard
mkdir -p ingest_outputs/extract_cache/proc_20261030_r2
for f in sentences.parquet filings.parquet dim_company.parquet manifest.json; do
  gcloud storage cp gs://claimledger/processed/proc_20261030_r2/$f ingest_outputs/extract_cache/proc_20261030_r2/
done
```
- Set `DISABLE_AUTOUPDATER=1` in the shell that runs the shard (or in `~/.zshrc`).
- The same as before: Claude Code logged in with an account that can use `claude-sonnet-5-5`, and a personal `~/.claude/CLAUDE.md`
  renamed while the shard runs.

## 1. Preflight
```bash
uv run --project src/extract python -m src.extract.run --config src/extract/config/extraction_d25.yaml preflight
```
It must print `preflight ok ... config status frozen, examples frozen`.

## 2. Run your shard
```bash
uv run --project src/extract python -m src.extract.run --config src/extract/config/extraction_d25.yaml run --shard K --handle <your handle>
uv run --project src/extract python -m src.extract.run --config src/extract/config/extraction_d25.yaml status --shard K
```
- **No pilot is needed.** The settings are `ext_doc_v1`'s, and preflight makes one test call.
- **The run is resumable**, and it waits by itself when it hits the 5-hour usage window. If it stops, rerun the same `run` command.
- Two machines can split one shard with `--start N`, as in `shard_runbook.md`.

## 3. USD 40 per company (ADR-0020 item 6)
The runner does not enforce this limit, so your agent checks it while the shard runs, about every hour:
```bash
python3 -c "import json,glob,collections; c=collections.Counter()
for p in glob.glob('ingest_outputs/extractions/ext_doc_v1_d25/shard_K/*.json'):
    d=json.load(open(p)); c[d['meta']['ticker']]+=d.get('cost_usd') or 0
for t,v in c.most_common(): print(f'{t:8} {v:7.2f}' + ('  OVER 40' if v>40 else ''))"
```
- A company over USD 40 (reported cost at list price): tell juyuanjuyuan, and let the other companies continue.
- Skipping the rest of that company's filings is a change of the shard list. It goes through a PR, by the coordinator.

## 4. Pack and upload
```bash
uv run --project src/extract python -m src.extract.run --config src/extract/config/extraction_d25.yaml pack --shard K
uv run --project src/extract python -m src.extract.run --config src/extract/config/extraction_d25.yaml upload --shard K
```
`pack` refuses while filings are pending or failed. `upload` is create-only, to `gs://claimledger/extractions/ext_doc_v1_d25/shard_K/`.

## Rules (in addition to `shard_runbook.md`)
- **Never run `run shards` with this config.** The D25 shards come from `scripts/d25_shards.py`, and only the coordinator rebuilds
  them, in a PR.
- **Do not edit** the config, the prompts, the examples or the shard file. A change means a new `run_id`.
- **Work log:** before you start, write an entry in your own `docs/worklog/<handle>/MMDD.md`:
  - `refs: ADR-0020, docs/extraction/d25_runbook.md`;
  - report the `status` and `pack` numbers, and the per-company cost check, in it.

## `ext_doc_v1_d25b`: the 41 companies PR #97 brought back (M3-02.8, M3-02.9)
`proc_20261030_r2` held 52 claimed companies (`claimed_without_filings` above). PR #97 lets 41 of them through; the processed run
`proc_20261104_r1` (M3-02.7) has them. `ext_doc_v1_d25b` is their first extraction, under the same frozen settings; only the run id, the processed
run, the shard and the upload change, so it is a new run id without a comparison run (ADR-0017 A2). juyuanjuyuan runs all 41 in one shard
(their decision of 2026-11-04, PR #100), with the steps of sections 0-4 above and these values:

| | `ext_doc_v1_d25` | `ext_doc_v1_d25b` |
|---|---|---|
| Config | `src/extract/config/extraction_d25.yaml` | `src/extract/config/extraction_d25b.yaml` |
| Processed run (inputs) | `proc_20261030_r2` | `proc_20261104_r1`; download its four files to `ingest_outputs/extract_cache/proc_20261104_r1/` |
| Shards | 5, by company claim | 1: the in-scope filings of the 41 `recovered` CIKs of `docs/evidence/d25_run/proc_20261030_r2_held_after_pr97.csv` that are in neither `shards_v1.json` nor `shards_d25.json` (`data/extraction/shards_d25b.json`, list `data/extraction/shards_d25b/shard_1.csv`) |
| Who | five claimants | shard 1: juyuanjuyuan (`--handle juyuanjuyuan`) |
| Upload | `extractions/ext_doc_v1_d25/` | `extractions/ext_doc_v1_d25b/shard_1/`, create-only |

The shard file is built by `scripts/d25_shards.py --config src/extract/config/extraction_d25b.yaml --only
docs/evidence/d25_run/proc_20261030_r2_held_after_pr97.csv`. It stops if an in-scope filing outside the two earlier shard files belongs to a
company outside the 41 (a new or changed filing of a published company, which this run does not extract). The USD 40 per company check
(section 3) reads `ingest_outputs/extractions/ext_doc_v1_d25b/shard_1/*.json`. The 11 companies still held wait for D7 (M3-02.10).
