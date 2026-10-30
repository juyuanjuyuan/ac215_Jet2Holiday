# D25 extraction runbook: `ext_doc_v1_d25`, one shard per person (ADR-0020 item 5)

**Tell your Claude Code:**

> Read `docs/extraction/d25_runbook.md` and run shard **K** of `ext_doc_v1_d25` exactly as it says. Do not read or label any filing yourself; the script does all extraction.

This run extracts:
- the 300 companies added by ADR-0020;
- the 50's filings that `ext_doc_v1` did not extract.

It is the `ext_doc_v1` run again, unchanged: the same frozen model, prompts, examples, verifier, schema and runner settings. The general
rules are in `docs/extraction/shard_runbook.md` (rules for the agent, what the verifier does, the usage-limit auto-resume). This page
lists only what is different.

| | `ext_doc_v1` | `ext_doc_v1_d25` |
|---|---|---|
| Config | `src/extract/config/extraction.yaml` | `src/extract/config/extraction_d25.yaml`: pass `--config` to **every** command |
| Processed run (inputs) | `proc_20261002_r2` | `proc_20261030_r1` |
| Shards | random by filing | by company: your companies in `data/extraction/claims_d25.csv` |
| Shard file | `data/extraction/shards_v1.json` | `data/extraction/shards_d25.json`; your list is `data/extraction/shards_d25/shard_K.csv` |
| Upload | `extractions/ext_doc_v1/` | `extractions/ext_doc_v1_d25/`, create-only, approved by juyuanjuyuan (bucket owner) |

## Who runs which shard
| Shard | Who (`--handle`) | What |
|---|---|---|
| 1 | longtimenos | your 75 companies of `claims_d25.csv` |
| 2 | juyuanjuyuan | your 75 companies of `claims_d25.csv` |
| 3 | ewu18 | your 75 companies of `claims_d25.csv` |
| 4 | paranxia919 | your 75 companies of `claims_d25.csv` |
| 5 | emilyyyliuu | the 50's in-scope filings of `proc_20261030_r1` that are not in `shards_v1.json`: the release-scan 8-Ks of ADR-0018 and the filings accepted after 2026-10-02 |

Filing and company counts per shard are in `shards_d25.json` (`counts`, `companies`). A claimed company with no in-scope filing in the
processed run, for example one held by a gate, is listed under `claimed_without_filings`.

## 0. Setup
```bash
git pull                                   # main, with this runbook, the config and data/extraction/shards_d25.json
export DISABLE_AUTOUPDATER=1               # ADR-0020 item 5: a Claude Code auto-update restarts a running shard
mkdir -p ingest_outputs/extract_cache/proc_20261030_r1
for f in sentences.parquet filings.parquet dim_company.parquet manifest.json; do
  gcloud storage cp gs://claimledger/processed/proc_20261030_r1/$f ingest_outputs/extract_cache/proc_20261030_r1/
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
