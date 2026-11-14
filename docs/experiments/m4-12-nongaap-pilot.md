# M4-12 pilot: non-GAAP guidance verified from the company's own earnings release

- **What:** a first end-to-end slice of M4-12 (ADR-0032 steps 1-2). For non-GAAP claims with a magnitude, find the company's earnings
  release for the target period, let an LLM read the reported actual with a quote that must occur in the release, and apply resolver v0's
  predicate (ADR-0012).
- **Exploratory.** Nothing is published to the bucket, no label run changes, and these verdicts are not used by any model. The method
  spec, the label-store columns and a label run are still M4-12.1, .2 and .6.
- **Inputs:** `ext_doc_v1_d25` shard 4 records (60 companies; sha256 `e67751ce30f1...`), `proc_20261030_r2` `sentences.parquet` (sha256
  `a1f05ec6a921...`), both local copies on paranxia919's machine.
- **Code:** `src/resolve/nongaap_pilot.py` (`select`, `read`, `score`), configs `src/resolve/config/nongaap_actual_v0.yaml` and
  `nongaap_actual_v1.yaml`, prompts `src/resolve/prompts/nongaap_actual_v0.md` and `v1.md`, tests `tests/resolve/test_nongaap_pilot.py`.
  v0 ran on commit `d977f20`, v1 on `b29d1a8`.
- **Reader:** `claude-sonnet-5-5`, effort medium, through `claude -p` on paranxia919's Claude Code login (the extraction runs' model and
  flags). Every answer records the config, prompt and output-schema sha256.
- **Evidence:** `docs/evidence/m4/nongaap_pilot/v0/` and `v1/` (`funnel.json`, `summary.json`, `verdicts.csv` with each claim, its
  release accession, the actual, the quote and the reader's note).
- **Entries:** `docs/worklog/paranxia919/1113.md`, `docs/worklog/paranxia919/1114.md`.

## Development data only

Claims issued before 2025-01-01, and a claim whose release is accepted on or after 2025-01-01 is purged (AGENTS.md section 5). The
latest claim in either sample was issued 2024-10-11 and the latest release used was accepted 2024-12-05. No held-out row is read.

## Which claims

From the 31,027 development records of shard 4: non-GAAP basis, tier 3, forward-looking, an explicit `FYyyyy` or `FYyyyyQn` target, a
quantity the reader handles (`level` in USD, `level` in percent, `yoy` in percent), and a measure where more is better, read from the claim
sentence: EPS, EBITDA, free cash flow, FFO, operating income or margin, revenue. Restated guidance is counted once (first issue).

| | v0 | v1 |
|---|---|---|
| eligible rows | 2,857 | 2,828 |
| claims (first issues) | 1,410 | 1,397 |
| release for the target period found | 1,383 (98 %) | 1,370 (98 %) |
| purged (release accepted from 2025-01-01) | 109 | 109 |
| claims left | 1,301 | 1,288 |
| sample (seed 20261113) | 100 | 100 |

v1 has 13 fewer claims, mostly because operating-expense claims are no longer read as operating income (operating income 120 -> 106
claims; below). By measure (v1): EPS 366, revenue
268, EBITDA 252, FFO 163, free cash flow 133, operating income 106. Left out by the rules (v1): other non-GAAP measures (tax rate, expenses,
margins of other lines and so on) 1,657 rows, other quantities 227, no explicit target 15, a segment hint 19.

## Results

| | v0 | v1 |
|---|---|---|
| sampled claims | 100 | 100 |
| release found | 98 | 97 |
| actual found, quote in the release, value in the quote | 77 | **82** |
| fulfilled | 59 | **66** |
| not fulfilled | 18 | **16** |
| indeterminate | 23 | 18 |
| fulfilled share of decided claims (95 % Wilson) | 76.6 % (66.0 - 84.7 %) | **80.5 %** (70.6 - 87.6 %) |

v1 by measure (fulfilled / not fulfilled / indeterminate): EPS 21 / 5 / 4, FFO 16 / 0 / 1, free cash flow 10 / 2 / 0, EBITDA 9 / 2 / 4,
revenue 7 / 4 / 8, operating income 3 / 3 / 1.

Why v1 left 18 claims indeterminate: the release does not state the actual on the claim's terms 10 (only the GAAP figure, a preliminary
range, a stock split, a pro forma or ex-special measure the release does not report, an impact claim), the reader returned a GAAP figure 4,
no release for the target period 3, a margin the reader computed itself 1.

The two samples share 8 claims. v1's rules were written after reading v0's answers, so v1 is measured on a sample it was not designed on.

**For comparison, not a like-for-like result:** XBRL revenue claims (tier 3) are fulfilled 90.4 % of the time on development rows
(`ms3-tier-ladder.md`). The non-GAAP claims here are fewer, from 60 companies, and counted as claims, not rows.

## What v0 taught, and what v1 changed

The agent session that ran the pilot read v0's 77 decided rows next to their quotes. This is indicative only, not a recorded check. About
8 were clearly wrong, mostly in five ways (one more took a table row of another scale):
1. **Guidance read as the actual.** An outlook table inside the release (a range for a coming period) was taken as the result.
2. **Stock split.** Per-share FFO guidance of USD 4.09-4.19 was compared with USD 2.11 after a two-for-one split.
3. **Impact claims.** "Currency to reduce EPS growth by about 1 point" and "the divestiture reduces operating profit by about 1 %" were
   compared with the measure's total growth.
4. **Measure.** "Operating expense, excluding other operating income, up about 10 %" was read as operating income.
5. **Computed margins.** The reader divided two numbers it did not quote together.

v1 changes:
- **Prompt rules 5-8** (`nongaap_actual_v1.md`): reported results only, never a guidance, outlook or preliminary range; table columns
  read from the header rows, named in the note; an impact claim has no actual; a per-share figure across a split has no actual.
- **Release choice.** Of several releases for the period, the longest, so a short pre-announcement is not used. 16 of v1's 100 claims
  had more than one.
- **Measure.** An operating expense is not read as operating income.
- **Computed values** are accepted only for growth rates.
- **Sampling.** The `hash` method: membership depends only on the claim id.

In v1, those failure kinds show up as `indeterminate` with the reason in the reader's note (for example "adjusted for a stock split",
"only as a preliminary range", "the effect of foreign currency on net sales"). Still seen in v1's decided rows:
- a table row whose columns the text does not label clearly;
- the same company with two different ranges for one measure and year (likely a segment or an older outlook);
- a few lines the measure rule reads as revenue that are other income lines ("Sales and marketing, gross" at a REIT).

## Three examples (v1)

| Claim (issued) | Release sentence | Verdict |
|---|---|---|
| "Adjusted earnings per share - diluted $2.63 to $2.68" (FY2022) | "Excluding these impacts, adjusted earnings per share was $2.53 in 2022 compared to $3.05 in 2021." | not fulfilled |
| "Free Cash Flow \| $207 million or more" (FY2021) | "Non-GAAP adjusted free cash flow in fiscal 2021 was $213.4 million compared to $206.8 million in the prior year." | fulfilled |
| constant-currency adjusted diluted EPS growth (FY2021) | the release gives only reported EPS growth, 8 %, not constant currency | indeterminate (`actual_not_stated`) |

## What this means for M4-12

- **The source is there.** 98 % of these claims have a release for their target period in `processed/`, as ewu18's feasibility count found
  over all shards. An LLM reader with a quote check turns that into an actual for about 8 in 10 sampled claims. A keyword match found the
  right sentence for about a quarter.
- **The method spec (M4-12.1) should carry v1's rules.** Reported results only; table columns from headers; impact claims and splits have
  no actual; the longest release for the period; computed values for growth only; a GAAP figure is not the actual of a non-GAAP claim.
- **Next:**
  - run over all 11 extraction shards on `proc_20261104_r1` (needs the bucket copies);
  - split each indeterminate reason into its own column;
  - the label-store columns (`verdict_source = company_release`, the quote, `resolved_at` = the release's acceptance time; ADR-0034
    already added `verdict_source`);
  - a label run (M4-12.6).

## Reproduce

```bash
uv run --project src/resolve python -m src.resolve.nongaap_pilot select \
  --records ingest_outputs/extractions/ext_doc_v1_d25/shard_4.records.jsonl \
  --processed-dir ingest_outputs/extract_cache/proc_20261030_r2 --out-dir ingest_outputs/nongaap_pilot/v1
uv run --project src/resolve python -m src.resolve.nongaap_pilot read --processed-dir ingest_outputs/extract_cache/proc_20261030_r2 \
  --out-dir ingest_outputs/nongaap_pilot/v1          # LLM calls on your own Claude Code login
uv run --project src/resolve python -m src.resolve.nongaap_pilot score --out-dir ingest_outputs/nongaap_pilot/v1 \
  --evidence-dir docs/evidence/m4/nongaap_pilot/v1
```

- `select` and `score` are deterministic: the same inputs give the same sample and, from the same `answers.jsonl`, the same verdicts.
- `read` is an LLM call, so a rerun can answer differently. The answers used here are summarised in `verdicts.csv`; the raw
  `answers.jsonl` stays local.
- v0: check out `d977f20` and pass `--config src/resolve/config/nongaap_actual_v0.yaml`.

Not investment advice. A missed claim is not an accusation of bad faith.
