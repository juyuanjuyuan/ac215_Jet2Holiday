# Team extraction runbook: one shard per teammate (M2-05.4, ADR-0006)

**Tell your Claude Code:**

> Read `docs/extraction/shard_runbook.md` and run shard **K** exactly as it says. Do not read or label any filing yourself; the script does all extraction.

The 4,040 in-scope filings of `processed/proc_20261002_r2` are split into 5 shards of 808. Each filing is in **exactly one** shard. The assignment is seeded and random by filing, so every shard mixes companies, years and forms.
- The partition is `data/extraction/shards_v1.json`.
- **Your list of filings** is `data/extraction/shards_v1/shard_K.csv` (accession, ticker, form, filing date, period).
- **One person per shard.** The config field `shards.assignees` names who runs each shard. `run` refuses unless `--handle` equals that name, so no shard is run twice. Uploads are create-only, so nobody can overwrite another shard.

Every shard uses the **same** settings from `src/extract/config/extraction.yaml`:
- model `claude-sonnet-5-5`, effort `medium`;
- the same prompts and few-shot examples;
- the same output JSON schemas and grounding checks.

Two agents work on every chunk:
1. **The extractor** (`prompts/extract_task_v1.md`) lists the propositions.
2. **The verifier** (`prompts/verify_task_v1.md`) reads the same text and the extractor's list, marks each item keep / fix / drop with a reason, and adds missed propositions.

Both read the same shared rules (`prompts/rules_v1.md`) and the same examples. Every change the verifier makes is kept in the per-filing output (`chunks[].review.changes`). Each record says whether it was kept, fixed or added (`extractor.parameters.origin`).

The script records the sha256 of the config, prompt and examples in every output and refuses to mix outputs made under different ones.

| Shard | Filings | Who (`shards.assignees` in the config) |
|---|---|---|
| 1 | 808 | longtimenos |
| 2 | 808 | juyuanjuyuan |
| 3 | 808 | ewu18 |
| 4 | 808 | paranxia919 |
| 5 | 808 | emilyyyliuu |

Assigned 2026-10-15 by longtimenos from the repository's five collaborators (handle = GitHub login, lower case). To swap, change `shards.assignees` in a PR. Pass your handle as `--handle` exactly as written here.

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

## 3. The real run (the config says `status: frozen`)
**The config was frozen on 2026-10-15 by longtimenos.**
- The examples were frozen as `examples_v1.jsonl` (agent self-check plus longtimenos' decisions).
- The prompt was **not** first checked on the development audit set; that check is done afterwards, on the run's outputs.
- From now on, any change to the prompt, examples or config means a new `run_id` and a full rerun, so nobody edits them mid-run.

`run` without `--pilot` works only for your own shard (`--handle`).
```bash
git pull
caffeinate -i uv run --project src/extract python -m src.extract.run run --shard K --handle <your handle>   # macOS; elsewhere drop `caffeinate -i`
```
- **Usage limits are handled.** When your plan's usage window (e.g. the 5-hour limit) is used up, the script waits by itself:
  - it waits until the reset time in the message (plus 3 minutes), or tries one tiny call every 15 minutes if no reset time is given;
  - it then continues with the same call, so no attempt is used up and no filing is marked failed;
  - every stop and resume is written to `limit_events.jsonl` in the shard's output folder;
  - after 30 hours of waiting (e.g. a weekly limit) it stops cleanly. Run the same command again later.
- **Keep the computer awake.** `caffeinate -i` keeps a Mac from sleeping while the run lasts. A sleeping laptop pauses the run but loses nothing.
- **Resumable.** Stop it at any time (Ctrl-C) or let a usage limit stop it, then run the same command again: finished filings are skipped and failed ones are retried.
- **Duration.** With both agents, a 10-Q took 22-60 s in the pilot. A shard of 808 filings (about 424 8-Ks, 284 10-Qs, 100 10-Ks) needs roughly 6-8 hours of calls in total. How many usage windows that spans depends on your plan; `limit_events.jsonl` shows it after the first stop.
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
gcloud auth list                                   # the ACTIVE account must have bucket access (e.g. your Harvard Google account)
gcloud config set account <that account>           # if needed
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
1. It rebuilds the filing text from `sentences.parquet` (only filings of your shard):
   - an 8-K whole;
   - a 10-K or 10-Q (MD&A as kept by `processed/`) in line-aligned chunks of at most 80,000 characters, overlapping by about 3,000.
2. It calls `claude -p --model claude-sonnet-5-5 --effort medium --tools "" --json-schema <output schema> --system-prompt-file <prompt + examples>` from an empty temporary directory, so no project files and no tools are involved. Note that Claude Code still adds a short per-account context block.
3. It matches each returned quote exactly in the text (straight/curly quotes tolerated) and drops quotes that are not found. It also drops duplicates from chunk overlaps.
4. It sends the text and the grounded list to the verifier and applies its verdicts:
   - a fix or an addition is kept only if its quote is found and the record is schema-valid; otherwise the original stays and the rejected change is logged;
   - a filing counts as `ok` only when every chunk was verified.
5. It turns each proposition into a schema-v0 record. The record carries `extractor`: model, verifier model, run id, the prompt, verifier prompt, examples, schema and input sha256, and the origin.
6. It retries a call up to 3 times on a CLI error, or when nothing the extractor returned could be grounded. Usage-limit waits do not count as attempts.

**Pilot with both agents** (2026-10-15, shard 1, 3 AAL 10-Qs, 1-2 chunks each):
- 19 records, 0 rejected; the verifier made 5 fixes and 1 addition;
- 22-59 s per filing, reported $0.31-0.41 per filing at list price;
- per filing: about 80-165k input tokens (most of them cache reads and writes) and 3-8k output tokens.

Earlier pilot without the verifier (same day, 2 filings):
- 6 records, 0 rejected;
- 9-15 s per filing;
- reported cost $0.16-0.19 per filing at list price (on a subscription this counts toward usage limits, it is not billed per call);
- the system prompt and examples (about 23.7k tokens) were read from cache after the first call.
