# M4-13 full run: one shard per teammate

**Tell your Claude Code:**

> Read `docs/resolve/m4_13_shard_runbook.md` and run shard **i** exactly as it says. Do not read, judge or label any claim yourself;
> the script does all of it.

Every development GAAP non-numeric statement (37,036 on `labels_20261106_r1`) goes through the M4-13 v3 method
(`src/resolve/config/non_numeric_v3_full.yaml`; results of the pilot in `docs/experiments/m4-13-non-numeric-pilot.md`):
- the **SEC step** for every statement: one `claude -p` call, no tools, over the company's later `processed/` sentences;
- the **web step** for statements of the nine event strata that the SEC step leaves without a verdict: one call with WebSearch and
  WebFetch only; the script fetches the page itself and checks the quote and the date.

The statements are split by company into 5 shards (sha256 of the CIK, mod 5): all of a company's claims are in one shard, and every
claim is in exactly one. Every shard uses the same settings: `claude-sonnet-5-5`, effort `medium`, the same prompts and output schemas;
every answer records their sha256 and the code commit, and `merge` refuses answers made under different ones.

| Shard | Statements | Companies | Event strata | Who (`shards.assignees`) | Time, about | Cost at list price, about |
|---|---|---|---|---|---|---|
| 0 | 6,922 | 58 | 1,896 | longtimenos | 6.7 h | $214 |
| 1 | 6,770 | 71 | 1,866 | juyuanjuyuan | 6.5 h | $211 |
| 2 | 7,636 | 80 | 2,155 | ewu18 | 7.5 h | $238 |
| 3 | 7,242 | 66 | 2,181 | paranxia919 | 7.3 h | $229 |
| 4 | 8,466 | 63 | 2,361 | emilyyyliuu | 8.2 h | $263 |

Times and costs come from the pilot's rates (SEC step 1.9 s and $0.025 a claim with 3 calls in parallel; web step 17 s and $0.072 a
claim asked, a third of the event-strata claims). On a subscription the cost counts toward your plan's usage, not a bill; how many
5-hour windows a shard spans depends on your plan. Assignees follow the extraction shards; to swap, change `shards.assignees` in a PR.

## Rules for the agent running this
1. **Never judge a claim yourself.** Only run the commands below. The script makes every LLM call with a fixed model and prompt.
2. **Do not edit** the config, the prompts or the code. Changes go through the coordinator (longtimenos) in a PR, with a new `run_id`.
3. **Do not upload** until `upload.approved_by` in the config is filled in (the bucket owner's approval, AGENTS.md section 6); `upload`
   enforces it.
4. Follow `AGENTS.md`: a work log entry in your own `docs/worklog/<handle>/MMDD.md` before you start (`refs: M4-13.3, M4-13.4,
   docs/resolve/m4_13_shard_runbook.md`), with the manifest numbers at the end.
5. Outputs are not committed. They stay in `ingest_outputs/` (gitignored); the fetched page text is never uploaded.

## 0. One-time setup
```bash
git fetch origin && git checkout longtimenos/resolve-m4-13-non-numeric && git pull   # until it is merged; then main
uv --version && gcloud --version && claude --version
mkdir -p ingest_outputs/labels/labels_20261106_r1 ingest_outputs/processed_gcs/proc_20261104_r1 \
  ingest_outputs/extractions_gcs/ext_doc_v1 ingest_outputs/extractions_gcs/ext_doc_v1_d25 ingest_outputs/extractions_gcs/ext_doc_v1_d25b
gcloud storage cp gs://claimledger/labels/labels_20261106_r1/labels.parquet ingest_outputs/labels/labels_20261106_r1/
gcloud storage cp gs://claimledger/processed/proc_20261104_r1/sentences.parquet \
  gs://claimledger/processed/proc_20261104_r1/dim_company.parquet ingest_outputs/processed_gcs/proc_20261104_r1/
for r in ext_doc_v1 ext_doc_v1_d25; do for k in 1 2 3 4 5; do
  gcloud storage cp gs://claimledger/extractions/$r/shard_$k/shard_$k.records.jsonl ingest_outputs/extractions_gcs/$r/
done; done
gcloud storage cp gs://claimledger/extractions/ext_doc_v1_d25b/shard_1/shard_1.records.jsonl ingest_outputs/extractions_gcs/ext_doc_v1_d25b/
```
- **Claude Code** must be logged in with an account that can use `claude-sonnet-5-5`.
- **Personal instructions:** rename `~/.claude/CLAUDE.md` while your shard runs; it would be added to every call (`preflight` stops on it).
- **sec.gov contact:** the web step fetches sec.gov pages with a declared contact (SEC fair access):
  `export SEC_USER_AGENT="ClaimLedger AC215 <your contact email>"`. It goes only into sec.gov requests, never into a file.

The commands below use:
```bash
CFG=src/resolve/config/non_numeric_v3_full.yaml
OUT=ingest_outputs/non_numeric_pilot/v3_full
LAB=ingest_outputs/labels/labels_20261106_r1/labels.parquet
EXT='ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl'
PROC=ingest_outputs/processed_gcs/proc_20261104_r1
NN="uv run --project src/resolve python -m src.resolve.non_numeric_pilot"
```

## 1. Preflight
```bash
$NN preflight --config $CFG --labels $LAB --extraction "$EXT" --processed-dir $PROC
```
It checks the `claude` CLI, that no personal CLAUDE.md is present, every input file against the sha256 in the config, `SEC_USER_AGENT`,
and one tiny call that must run on `claude-sonnet-5-5`. It prints `preflight ok`, or every problem it found.

## 2. Select (the same output on every machine)
```bash
$NN select --config $CFG --labels $LAB --extraction "$EXT" --processed-dir $PROC --out-dir $OUT
shasum -a 256 $OUT/sample.csv              # 038f6d930759d00b31f9a8cdce991af08aac0111cce9cc8f8afa55ce24e5835f
```
`sec` and `web` refuse to run unless `sample.csv` has this sha256 (`expected_sample_sha256` in the config).
It reads development rows only (`split.read_split`); the printed funnel shows `"statements": 37036` and `"sample": 37036`.

## 3. SEC step, your shard only
```bash
caffeinate -i $NN sec --config $CFG --processed-dir $PROC --out-dir $OUT --shard i/5 --handle <your handle>   # macOS; else drop caffeinate -i
```
- **Resumable.** Stop it at any time; run the same command again and answered claims are skipped (a failed call is asked again).
- **Usage limits.** When your plan's usage window is used up, the script stops with `STOP (usage limit or sign-in; rerun later to
  resume)` and exit code 2. Run the same command again after the window resets.
- **Your shard only.** `--shard` and `--handle` must match `shards.assignees`; the script refuses anything else.

## 4. Web step, your shard only
```bash
caffeinate -i $NN web --config $CFG --out-dir $OUT --shard i/5 --handle <your handle>
```
Same rules as step 3. It asks only the claims of the nine event strata that the SEC step left without a verdict.

## 5. Upload (only after `upload.approved_by` is set)
```bash
git pull
gcloud auth list                           # the ACTIVE account must have bucket access
$NN upload --config $CFG --out-dir $OUT --shard i/5 --handle <your handle>
```
Create-only copy (`gcloud storage cp --no-clobber`) of `sec_answers.jsonl`, `web_answers.jsonl` and `shard_i.manifest.json` (counts,
cost, sha256, config and code commit) to `gs://claimledger/runs/m4_13/non_numeric_v3_full/shard_i/`. It refuses while any claim of
the shard has no SEC answer. If your account cannot write to the bucket, stop and ask the bucket owner; do not work around it.

## 6. Hand off
Set your work log entry to `done` with the manifest numbers (`claims_in_shard`, `sec_answered`, `sec_status`, `web_status`, `cost_usd`)
and the upload path. Open a PR with the entry only.

## Coordinator: merge and score
```bash
for i in 0 1 2 3 4; do mkdir -p ingest_outputs/non_numeric_pilot/v3_full_shards/$i
  gcloud storage cp gs://claimledger/runs/m4_13/non_numeric_v3_full/shard_$i/* ingest_outputs/non_numeric_pilot/v3_full_shards/$i/
  cp $OUT/sample.csv $OUT/funnel.json $OUT/statements.parquet ingest_outputs/non_numeric_pilot/v3_full_shards/$i/; done
$NN merge --from ingest_outputs/non_numeric_pilot/v3_full_shards/{0,1,2,3,4} --out-dir ingest_outputs/non_numeric_pilot/v3_full_merged
$NN score --config $CFG --out-dir ingest_outputs/non_numeric_pilot/v3_full_merged --evidence-dir docs/evidence/m4/non_numeric_pilot/v3_full
gzip -n -9 docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv   # committed gzipped; hand_check.csv stays local (size)
```
`merge` refuses if the shards' samples differ, a claim is answered twice, or the answers come from different configs, prompts, schemas
or models.

## Troubleshooting
| Message | What to do |
|---|---|
| `preflight FAILED` with a sha256 problem | Download that input again from the path in step 0; do not run on other data |
| `shard i is assigned to ...` | Use your own shard and handle, as in the table |
| `STOP (usage limit or sign-in ...)` | Wait for the window to reset (or run `claude auth login`), then rerun the same command |
| `upload.approved_by is empty` | Expected until the bucket owner approves; keep the outputs local |
| `gcloud storage cp failed` / `403` | Stop and ask the bucket owner (AGENTS.md section 3) |

Not investment advice. A missed claim is not an accusation of bad faith.
