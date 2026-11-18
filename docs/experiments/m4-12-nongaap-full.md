# M4-12 full run: non-GAAP guidance verified from the company's own earnings release

- **What:** the pilot's v1 reader (`docs/experiments/m4-12-nongaap-pilot.md`) over every eligible development non-GAAP claim with a
  magnitude in all 11 extraction record files, then resolver v0's predicate (ADR-0012). ADR-0032 step 1.
- **Not published.** Nothing is written to the bucket, no label run changes, and no model uses these verdicts. The method spec (M4-12.1),
  the label-store columns (M4-12.2), direction-only claims (step 2) and the label run (M4-12.6) are still open.
- **Inputs:** `ext_doc_v1` shards 1-5, `ext_doc_v1_d25` shards 1-5, `ext_doc_v1_d25b` shard 1 (sha256 of each in `summary.json` under
  `funnel.records_sha256`); `proc_20261104_r1` `sentences.parquet` (MD5 equal to the bucket's). Local copies on paranxia919's machine.
- **Code:** `src/resolve/nongaap_pilot.py` at `12461e3` (`select` at `a8a1130`), config `src/resolve/config/nongaap_actual_v1_full.yaml`
  (prompt, model, effort, flags, release choice and verdict rule as v1; every claim instead of a sample; 4 workers).
- **Reader:** `claude-sonnet-5-5`, effort medium, `claude -p` on paranxia919's Claude Code login. Config, prompt and output-schema
  sha256 in `summary.json`.
- **Evidence:** `docs/evidence/m4/nongaap_full/v1/` (`summary.json`; `verdicts.csv.gz`: each claim, its release accession, the actual,
  the quote and the reader's note; sha256 of the uncompressed csv `c0d016d0f82d...`).
- **Entries:** `docs/worklog/paranxia919/1116.md`, `1117.md`, `1118.md`.

## Development data only

Claims issued before 2025-01-01; a claim whose release is accepted on or after 2025-01-01 is purged (702). Latest claim used: issued
2024-12-10; latest release used: accepted 2024-12-18. No held-out row is read.

## Which claims

| | |
|---|---|
| development records (11 files) | 181,013 |
| eligible rows (selection rules of the pilot) | 17,444 |
| claims (first issue of restated guidance) | 8,755 |
| release for the target period found | 8,618 (98 %) |
| purged (release accepted from 2025-01-01) | 702 |
| **claims** | **8,053** (214 companies, issued 2016-2024) |
| of them with a release, read by the LLM | 7,916 (1,134 had more than one release; the longest is read) |

Left out by the rules: not non-GAAP 144,757, a non-GAAP measure the reader does not handle 12,144, not tier 3 or not forward-looking
4,563, another quantity 1,830, a segment hint 180, no explicit target 95.

## Results

| measure | claims | fulfilled | not fulfilled | indeterminate | fulfilled share of decided (95 % Wilson) |
|---|---|---|---|---|---|
| EPS | 3,144 | 2,382 | 451 | 311 | 84.1 % (82.7 - 85.4 %) |
| revenue | 1,728 | 796 | 202 | 730 | 79.8 % (77.2 - 82.1 %) |
| EBITDA | 1,371 | 899 | 278 | 194 | 76.4 % (73.9 - 78.7 %) |
| operating income | 782 | 477 | 151 | 154 | 76.0 % (72.5 - 79.1 %) |
| free cash flow | 583 | 372 | 133 | 78 | 73.7 % (69.7 - 77.3 %) |
| FFO | 445 | 395 | 38 | 12 | 91.2 % (88.2 - 93.5 %) |
| **all** | **8,053** | **5,321** | **1,253** | **1,479** | **80.9 % (80.0 - 81.9 %)** |

The reader answered all 7,916 claims (7,910 schema-valid with the quote in the release, 6 whose quote was not found after 3 attempts).

Why 1,479 are indeterminate:

| reason | all | revenue | EPS | EBITDA | operating income | free cash flow | FFO |
|---|---|---|---|---|---|---|---|
| the release does not state the actual on the claim's terms | 649 | 223 | 185 | 95 | 78 | 58 | 10 |
| only the GAAP figure | 502 | 442 | 33 | 0 | 27 | 0 | 0 |
| no release for the target period | 137 | 14 | 30 | 68 | 13 | 11 | 1 |
| a computed value where only growth may be computed | 80 | 19 | 2 | 20 | 33 | 6 | 0 |
| the value is not written in the quote | 74 | 22 | 40 | 7 | 3 | 1 | 1 |
| another period | 31 | 9 | 18 | 3 | 0 | 1 | 0 |
| quote not found in the release | 6 | 1 | 3 | 1 | 0 | 1 | 0 |

Revenue's 42 % indeterminate is mostly non-GAAP revenue guidance (constant currency, organic, adjusted) whose release reports only GAAP
revenue (442).

**For comparison, not a like-for-like result:** XBRL revenue claims (tier 3) are fulfilled 90.4 % of the time on development rows
(`ms3-tier-ladder.md`).

## Rerun agreement with the pilot

The pilot's 100 v1 claims are all in this run, read again with the same prompt and model (the pilot read `proc_20261030_r2`, whose 298
companies are identical in `proc_20261104_r1`). Same verdict 93 of 100: fulfilled 62, not fulfilled 15, indeterminate 16. Changed: 2
between fulfilled and not fulfilled (one each way), 4 fulfilled to indeterminate, 1 indeterminate to fulfilled, 1 indeterminate to not
fulfilled. Where both runs decided, the realized value is the same for 72 of 78. This is the reader's rerun variation, not its accuracy.

## Reproduce

```bash
uv run --project src/resolve python -m src.resolve.nongaap_pilot select --config src/resolve/config/nongaap_actual_v1_full.yaml \
  --records ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl \
  --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir ingest_outputs/nongaap_full/v1
uv run --project src/resolve python -m src.resolve.nongaap_pilot read --config src/resolve/config/nongaap_actual_v1_full.yaml \
  --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir ingest_outputs/nongaap_full/v1   # LLM calls; resumable
uv run --project src/resolve python -m src.resolve.nongaap_pilot score --config src/resolve/config/nongaap_actual_v1_full.yaml \
  --out-dir ingest_outputs/nongaap_full/v1 --evidence-dir docs/evidence/m4/nongaap_full/v1
```

`select` and `score` are deterministic. `read` stops at a usage limit (exit 2) and skips answered claims when run again; the run took
about 2.5 hours of reading spread over three 5-hour usage windows (2026-11-16 to 11-18). The raw `answers.jsonl` stays local; the
verdict table holds each answer's actual, quote and note.

Not investment advice. A missed claim is not an accusation of bad faith.
