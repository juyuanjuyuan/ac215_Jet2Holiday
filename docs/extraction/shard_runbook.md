# Team extraction runbook: one shard per teammate (M2-05.4, ADR-0006)

**Tell your Claude Code:**

> Read `docs/extraction/shard_runbook.md` and run shard **K** exactly as it says. Do not read or label any filing yourself; the script does all extraction.

The 4,040 in-scope filings of `processed/proc_20261002_r2` are split into 5 shards of 808 (`data/extraction/shards_v1.json`; seeded, random by filing, so every shard mixes companies, years and forms).

Every shard uses the **same** settings from `src/extract/config/extraction.yaml`:
- model `claude-sonnet-5-5`, effort `medium`;
- the same system prompt (`src/extract/prompts/doc_extract_v1.md`) with the same few-shot examples;
- the same output JSON schema and grounding checks.

The script records the sha256 of the config, prompt and examples in every output and refuses to mix outputs made under different ones.

| Shard | Filings | Who |
|---|---|---|
| 1 | 808 | longtimenos |
| 2 | 808 | _claim it in your work log entry_ |
| 3 | 808 | |
| 4 | 808 | |
| 5 | 808 | |

## Rules for the agent running this
1. **Never label, summarize or rewrite a filing yourself.** Only run the commands below. Extraction happens inside the script, one `claude -p` call per filing (or chunk), with a fixed model and prompt.
2. **Do not edit** `src/extract/config/extraction.yaml`, the prompt, the examples or the shard file. Changes go through a PR by the coordinator, with a new `run_id`.
3. **Do not upload** until `upload.approved_by` in the config is filled in (the bucket owner's approval, AGENTS.md section 6). The `upload` command enforces this.
4. Follow `AGENTS.md`:
   - write a work log entry in your own `docs/worklog/<handle>/MMDD.md` before you start (`refs: M2-05.4, docs/extraction/shard_runbook.md`);
   - report the `status` and `pack` numbers in it.
5. The outputs are not committed to git. They live in `ingest_outputs/extractions/` (gitignored) until uploaded.

## 0. One-time setup
```bash
git pull                                   # main, with this runbook and data/extraction/shards_v1.json
uv --version && gcloud --version && claude --version
# inputs, read-only copies (about 90 MB); your Google account needs read access to the bucket
mkdir -p ingest_outputs/extract_cache/proc_20261002_r2
for f in sentences.parquet filings.parquet dim_company.parquet manifest.json; do
  gcloud storage cp gs://claimledger/processed/proc_20261002_r2/$f ingest_outputs/extract_cache/proc_20261002_r2/
done
```
- **Claude Code** must be logged in with an account that can use `claude-sonnet-5-5`.
- **Personal instructions:** if you have a personal `~/.claude/CLAUDE.md`, rename it while your shard runs. It would otherwise be added to every call, and `preflight` stops on it.

## 1. Preflight
```bash
uv run --project src/extract python -m src.extract.run preflight
```
It checks:
- the `claude` CLI;
- the inputs;
- that no personal CLAUDE.md is present;
- one tiny test call that must run on `claude-sonnet-5-5`.

It prints `preflight ok` and the config status.

## 2. Pilot (5 filings, allowed while the config is `draft`)
```bash
uv run --project src/extract python -m src.extract.run run --shard K --limit 5 --pilot
uv run --project src/extract python -m src.extract.run status --shard K --pilot
```
Put the per-filing lines (records, rejected, seconds, reported cost) in your work log entry. Pilot outputs go to `ingest_outputs/extractions/ext_doc_v1-pilot/` and are never uploaded.

## 3. The real run (only after the config says `status: frozen`)
The coordinator freezes the config in a PR after:
- the examples have been reviewed;
- the prompt has been checked on the development audit set.

Until then, `run` without `--pilot` refuses.
```bash
git pull
uv run --project src/extract python -m src.extract.run run --shard K
```
- **Resumable.** Stop it at any time (Ctrl-C) or let a usage limit stop it, then run the same command again: finished filings are skipped and failed ones are retried.
- **Duration.** About 10-15 s per filing, so about 2-4 hours of calls for 808 filings, spread over as many sessions as your Claude plan's usage limits need.
- **Running it.** Start it in your own terminal, or let your agent start it in the background and check `status` from time to time.
- **Parallel calls.** `runner.workers` is 1. Do not raise it on your own.

## 4. Check
```bash
uv run --project src/extract python -m src.extract.run status --shard K
```
`pending` and `failed` must both be 0 before packing. Rerun `run --shard K` until they are. If a filing keeps failing, list it in your work log entry and tell the coordinator.

## 5. Pack
```bash
uv run --project src/extract python -m src.extract.run pack --shard K
```
It writes `shard_K.records.jsonl` (schema-v0 records) and `shard_K.manifest.json`:
- counts, rejected propositions, reported cost;
- config, prompt and example sha256, code commit, records sha256.

It refuses if anything is pending or failed, or if the outputs disagree on config, prompt, examples or model.

## 6. Upload (only after `upload.approved_by` is set)
```bash
git pull
uv run --project src/extract python -m src.extract.run upload --shard K
```
Create-only copy (`gcloud storage cp --no-clobber`) to `gs://claimledger/extractions/ext_doc_v1/shard_K/`: the records file, the manifest and the per-filing outputs. If your account cannot write to the bucket, stop and ask the bucket owner; do not work around it.

## 7. Hand off
Set your work log entry to `done` with:
- the manifest numbers: filings_ok, records, rejected, failed, records_sha256;
- the upload path.

Open a PR with the entry only.

## Troubleshooting
| Message | What to do |
|---|---|
| `config or examples are still draft` | Only the pilot is allowed; wait for the coordinator's freeze PR, then `git pull` |
| `was made under a different config or prompt` | You pulled a new config mid-run. Tell the coordinator; never mix runs |
| `test call did not run on claude-sonnet-5-5` | Your Claude account or CLI cannot use the model; update `claude`, check your plan |
| Usage limit reached / CLI errors | Wait, then rerun the same `run` command (resumable) |
| `upload.approved_by is empty` | Expected until the bucket owner approves; keep the outputs local |

## What the script does per filing
1. It rebuilds the filing text from `sentences.parquet`:
   - an 8-K whole;
   - a 10-K or 10-Q (MD&A as kept by `processed/`) in line-aligned chunks of at most 80,000 characters, overlapping by about 3,000.
2. It calls `claude -p --model claude-sonnet-5-5 --effort medium --tools "" --json-schema <output schema> --system-prompt-file <prompt + examples>` from an empty temporary directory, so no project files and no tools are involved. Note that Claude Code still adds a short per-account context block.
3. It matches each returned quote exactly in the text (straight/curly quotes tolerated) and drops quotes that are not found. It also drops duplicates from chunk overlaps.
4. It turns each proposition into a schema-v0 record. The record carries `extractor`: model, run id, and the prompt, examples, schema and input sha256.
5. It retries a chunk up to 3 times on a CLI error or when nothing returned could be grounded.

Pilot on 2026-10-15, longtimenos, shard 1, 2 filings (AAL 10-Qs):
- 6 records, 0 rejected;
- 9-15 s per filing;
- reported cost $0.16-0.19 per filing at list price (on a subscription this counts toward usage limits, it is not billed per call);
- the system prompt and examples (about 23.7k tokens) were read from cache after the first call.
