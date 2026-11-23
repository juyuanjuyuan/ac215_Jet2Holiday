# M4-13 full run: non-numeric claims over all development statements

- **What:** the v3 method of the pilot (`docs/experiments/m4-13-non-numeric-pilot.md`) run over all 37,036 development GAAP or
  unclear-basis non-numeric statements of `labels_20261106_r1`. Five teammates ran one company shard each; the coordinator (longtimenos)
  merged and scored the shards on 2026-11-19.
- **Not published.** This step writes nothing to the bucket, no label run changes, and no model uses these verdicts. The label-store
  columns and the label run are M4-13.2 and M4-13.6, done together with M4-12.
- **Method:** `src/resolve/config/non_numeric_v3_full.yaml` (`config_sha256` `aeebb5fc...`), `claude-sonnet-5-5` with effort medium.
  The SEC step runs for every statement; the web step runs only for the nine event strata. All 37,036 SEC answers and 3,148 web answers
  have the same config, prompt and schema sha256 (`merge` checks this).
  - Code: shards 1-4 ran `70ebcda`. Shard 0 ran `3468f5b` (967 answers) and `7764b43`, which changes only how a usage-limit stop is
    handled.
  - `funnel.json` comes from `select`, which ran before the sample hash and the upload approval were added to the config
    (`6dbb4f2a...`). `sample.csv` has the expected sha256, `038f6d93...`.
- **Shards** (answers in `gs://claimledger/runs/m4_13/non_numeric_v3_full/shard_{0..4}/`):
  - 0: longtimenos, 6,922 statements, PR #162;
  - 1: juyuanjuyuan, 6,770, PR #161;
  - 2: ewu18, 7,636, PR #159;
  - 3: paranxia919, 7,242, PR #175;
  - 4: emilyyyliuu, 8,466, PR #160.
- **Evidence:** `docs/evidence/m4/non_numeric_pilot/v3_full/`:
  - `summary.json` and `funnel.json`;
  - `verdicts.csv.gz`: one row per statement, with its verdict, rule, source, evidence accession or URL, and the quote.
  - `hand_check.csv` is not committed, because of its size; its columns are a subset of `verdicts.csv`.
- **Entry:** `docs/worklog/longtimenos/1119.md`.

## Results

These are development statements issued from 2016-01-04 to 2024-12-27, by 338 companies.

| verdict | statements |
|---|---|
| fulfilled | 12,123 |
| not fulfilled | 4,349 |
| indeterminate | 9,204 |
| open (deadline after `as_of` 2026-11-16, nothing stated yet) | 344 |
| unscorable (not checkable) | 11,016 |
| all | 37,036 |

- **Scored:** 16,472 statements are fulfilled or not fulfilled (44.5 %).
  - 875 of them are purged: their evidence became public on or after 2025-01-01.
  - That leaves 15,597 for development use: 11,552 fulfilled and 4,045 not fulfilled. The naive fulfilled share is 74.1 %, with no
    selection correction (that is M4-03).
- **Source of the 15,597:**
  - The SEC step gives 14,329: later SEC filing text in `processed/`, dated by acceptance time.
  - The web step gives 1,268: 568 sec.gov filings, 462 news pages, 215 company pages and 23 regulator pages.
  - So `verdict_source` is `sec_filing_text` for 14,897 verdicts and `web` for 700.
- **Not checkable (11,016):**
  - financial metric: 5,546;
  - vague, or no observable outcome: 4,237;
  - ongoing policy: 724;
  - already happened: 177;
  - conditional: 157;
  - other: 175.
- **Indeterminate (9,204):**
  - 7,441 are `other_event` statements that the SEC step left without a verdict; the web step skips that stratum.
  - In 1,224, the web step found no source that states the outcome.
  - 538 have another web-step reason, for example not shown by the deadline (146), a page kind that is not used (122), or an ungrounded
    quote (113). One has an invalid SEC answer.
- **The pilot's projection held:** it projected about 45 % with a verdict, nine in ten from the SEC step, at about $1,160. The full run
  gives 44.5 % with a verdict, 91.6 % of them from the SEC step, at $1,138.92.

| stratum | statements | scored, not purged | fulfilled share |
|---|---|---|---|
| other_event | 26,577 | 9,697 | 72.4 % |
| investment_or_capacity | 2,634 | 1,125 | 67.7 % |
| regulatory_or_legal | 1,790 | 1,294 | 73.0 % |
| launch_or_opening | 1,581 | 1,004 | 77.2 % |
| deal_closing | 1,333 | 1,157 | 77.4 % |
| financing | 934 | 507 | 89.9 % |
| restructuring_or_cost_program | 887 | 234 | 86.8 % |
| capital_return_policy | 852 | 379 | 91.3 % |
| environmental_or_esg | 245 | 55 | 76.4 % |
| spin_off_or_divestiture | 203 | 145 | 76.6 % |

`summary.json` also counts verdicts by event type, deadline basis, rule and outcome.

## Cost

These are Claude Code's list-price figures; each teammate's calls counted against their own subscription.
- SEC step: $896.48. Web step: $242.44. Total: $1,138.92.
- The five manifests sum to $896.48 and $242.43; they round per shard.

## Checks

- **Downloads:** each downloaded answer file has the sha256 in its manifest.
- **Merge:** one method across the shards and no statement answered twice. It gives 37,036 SEC answers and 3,148 web answers, the sum of
  the five manifests.
- **Score:** 37,036 rows, with the same `proposition_id`s as `sample.csv`. `sec_status` (ok 37,027, ungrounded 8, invalid 1) and
  `web_status` (ok 3,027, ungrounded 113, invalid 8) equal the sums of the manifests. No `t0_date` is on or after 2025-01-01.
- **Rerun:** running `score` twice gives byte-identical `verdicts.csv` and `summary.json`.
- **No hand reading:** no claim was read or judged by hand.

## Caveats

- **Accuracy is not measured.** The verdicts come from an LLM reader (Claude Sonnet 5.5), and our code checks every quote and date. No
  sample of the full run has been hand-checked (M4-13.5).
- **`other_event` is SEC-only.** This stratum is 72 % of the statements and gets the SEC step only, so most of its unresolved statements
  are indeterminate.
- **Selected subset.** The shares are naive: the scored statements are a selected 44.5 % of all statements.
- **No held-out statements.** Statements issued from 2025-01-01 are not part of this run.

## Reproduce

These are the coordinator commands of `docs/resolve/m4_13_shard_runbook.md`, after each shard directory has its answers from the bucket
and the `select` output:

```bash
NN="uv run --project src/resolve python -m src.resolve.non_numeric_pilot"
D=ingest_outputs/non_numeric_pilot/v3_full_shards
$NN merge --from $D/0 $D/1 $D/2 $D/3 $D/4 --out-dir ingest_outputs/non_numeric_pilot/v3_full_merged
$NN score --config src/resolve/config/non_numeric_v3_full.yaml --out-dir ingest_outputs/non_numeric_pilot/v3_full_merged \
  --evidence-dir docs/evidence/m4/non_numeric_pilot/v3_full
gzip -n -9 docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv     # hand_check.csv stays local
```

Not investment advice. A missed claim is not an accusation of bad faith.
