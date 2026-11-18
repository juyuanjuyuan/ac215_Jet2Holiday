# M4-12 step 2: direction-only non-GAAP guidance verified from the company's own earnings release

- **What:** step 1's reader (`docs/experiments/m4-12-nongaap-full.md`) over every eligible development non-GAAP claim that states a direction
  and no magnitude (tier 2), in all 11 extraction record files; the reader returns the reported year-over-year change, and ADR-0027's
  directional predicate decides. ADR-0032 step 2.
- **Not published.** Nothing is written to the bucket, no label run changes, and no model uses these verdicts. The method spec (M4-12.1),
  the label-store columns (M4-12.2) and the label run (M4-12.6) are still open.
- **Inputs:** the same as step 1: `ext_doc_v1` shards 1-5, `ext_doc_v1_d25` shards 1-5, `ext_doc_v1_d25b` shard 1, and `proc_20261104_r1`
  `sentences.parquet` (sha256 of each in `summary.json`).
- **Code:** `src/resolve/nongaap_pilot.py` at `59d361d` (`claims: direction`), config `src/resolve/config/nongaap_direction_v1.yaml`
  (prompt `nongaap_actual_v1.md`, model, effort, flags, release choice and split as step 1).
- **Reader:** `claude-sonnet-5-5`, effort medium, `claude -p` on paranxia919's Claude Code login. Config, prompt and output-schema sha256
  in `summary.json`.
- **Evidence:** `docs/evidence/m4/nongaap_direction/v1/` (`summary.json`; `verdicts.csv`: each claim, its stated direction, release, the
  reported change, quote and the reader's note; sha256 `03b4defa6b0a...`).
- **Entry:** `docs/worklog/paranxia919/1118.md`, "M4-12 step 2".

## Development data only

Claims issued before 2025-01-01; a claim whose release is accepted on or after 2025-01-01 is purged (19). Latest claim used: issued
2024-10-11; latest release used: accepted 2024-11-06. No held-out row is read.

## Which claims

A non-GAAP claim is read if it is tier 2, forward-looking, has an explicit `FYyyyy` / `FYyyyyQn` target, states `increase`, `decrease`
or `flat`, compares with the prior year (`yoy`, base the prior year or unstated), names a measure the reader handles (step 1's list), has
no segment hint, is not second-order (`tiers.SECOND_ORDER`: growth rate, accelerate, decelerate, ...) and is not about a margin. Restated
guidance is one claim: the first issue of each (company, target, measure, direction).

| | |
|---|---|
| development records (11 files) | 181,013 |
| eligible rows | 488 |
| claims (first issue) | 263 |
| release for the target period found | 256 |
| purged (release accepted from 2025-01-01) | 19 |
| **claims** | **244** (90 companies, issued 2016-2024) |
| of them with a release, read by the LLM | 237 (56 had more than one release; the longest is read) |

Left out among non-GAAP rows: no explicit target 499, a measure the reader does not handle 428, no direction 381, not compared with the
prior year 191 (`level`, `unspecified`) and 144 (`qoq`, `sequential` or another base year), a segment hint 184, a margin 81,
second-order 12. Tier 1 (no target period) is left out: ADR-0027 scores it over the next four fiscal quarters, which would need eight
releases per claim.

## Results

Predicate (ADR-0027): increase if the reported change is > 0, decrease if < 0, flat if within 2 percentage points.

| measure | claims | fulfilled | not fulfilled | indeterminate | fulfilled share of decided (95 % Wilson) |
|---|---|---|---|---|---|
| EPS | 44 | 25 | 15 | 4 | 62.5 % (47.0 - 75.8 %) |
| revenue | 113 | 36 | 16 | 61 | 69.2 % (55.7 - 80.1 %) |
| EBITDA | 46 | 28 | 12 | 6 | 70.0 % (54.6 - 81.9 %) |
| operating income | 22 | 5 | 3 | 14 | 62.5 % (30.6 - 86.3 %) |
| free cash flow | 17 | 13 | 3 | 1 | 81.2 % (57.0 - 93.4 %) |
| FFO | 2 | 2 | 0 | 0 | 100.0 % (34.2 - 100.0 %) |
| **all** | **244** | **109** | **49** | **86** | **69.0 % (61.4 - 75.7 %)** |

| stated direction | claims | fulfilled | not fulfilled | indeterminate | fulfilled share of decided (95 % Wilson) |
|---|---|---|---|---|---|
| increase | 142 | 81 | 15 | 46 | 84.4 % (75.8 - 90.3 %) |
| decrease | 43 | 17 | 9 | 17 | 65.4 % (46.2 - 80.6 %) |
| flat | 59 | 11 | 25 | 23 | 30.6 % (18.0 - 46.9 %) |

The reader answered all 237 claims with a release (all schema-valid, quote in the release). For 73 of the 158 decided claims the change
was computed from the two years' quoted values (allowed for `yoy_pct`, as in step 1).

Why 86 are indeterminate:

| reason | all | revenue | EPS | EBITDA | operating income | free cash flow |
|---|---|---|---|---|---|---|
| only the GAAP figure | 50 | 48 | 0 | 0 | 2 | 0 |
| the release does not state the actual on the claim's terms | 23 | 5 | 3 | 3 | 11 | 1 |
| no release for the target period | 7 | 2 | 1 | 3 | 1 | 0 |
| the value is not written in the quote | 6 | 6 | 0 | 0 | 0 | 0 |

- "Flat" is met only 30.6 % of the time: "approximately flat" or "in line with last year" against a reported change of more than
  2 points (comparable sales +3 %, adjusted EPS -12 %). The 2-point band is ADR-0027's, set for revenue; a wider band for more volatile
  measures (EPS) would be a change to that ADR, not made here.
- As in step 1, revenue's indeterminate share is mostly non-GAAP revenue guidance (constant currency, organic) whose release reports only
  GAAP revenue (48).
- **For comparison, not a like-for-like result:** GAAP revenue tier-2 claims are fulfilled on direction 75.3 % of the time on development
  rows (n 497, `ms3-tier-ladder.md`).

## Variants run

1. **First selection (code `0159851`): 285 claims**, 127 fulfilled, 64 not fulfilled, 94 indeterminate (66.5 % of decided, 59.5 - 72.8 %).
   Reading the not-fulfilled flat claims showed 41 claims about a **margin** ("adjusted EBITDA margins approximately flat"): the reader
   returned the measure's growth (EBITDA -5 % while the margin stayed at 27 %), which is not the claim's quantity, and the v1 prompt has
   no margin-change quantity.
2. **Margin claims left out (code `59d361d`, the result above): 244 claims.** The same answers; no new LLM call. Reading margin claims needs
   a quantity in percentage points and a new prompt version.

## Seen while reading the results (not a recorded check)

- A segment can still pass ("Investment Management EBITDA will decrease"): the segment pattern does not know every segment name.
- Extractor directions are taken as given: "adjusted EPS trends similar to revenue trends" was extracted as `flat`.

## Reproduce

```bash
uv run --project src/resolve python -m src.resolve.nongaap_pilot select --config src/resolve/config/nongaap_direction_v1.yaml \
  --records ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl \
  --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir ingest_outputs/nongaap_direction/v1
uv run --project src/resolve python -m src.resolve.nongaap_pilot read --config src/resolve/config/nongaap_direction_v1.yaml \
  --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir ingest_outputs/nongaap_direction/v1   # LLM calls; resumable
uv run --project src/resolve python -m src.resolve.nongaap_pilot score --config src/resolve/config/nongaap_direction_v1.yaml \
  --out-dir ingest_outputs/nongaap_direction/v1 --evidence-dir docs/evidence/m4/nongaap_direction/v1
```

`select` and `score` are deterministic; `read` took about 5 minutes (278 claims of the first selection, 4 workers). The raw
`answers.jsonl` stays local; the verdict table holds each answer's actual, quote and note.

Not investment advice. A missed claim is not an accusation of bad faith.
