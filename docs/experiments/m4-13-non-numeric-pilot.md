# M4-13 pilot: non-numeric claims verified from later SEC filings, then official sources and news

- **What:** a first end-to-end slice of M4-13 (ADR-0032 steps 3-4) for GAAP or unclear-basis claims with no magnitude to test against
  XBRL ("the deal is expected to close in Q3", "we expect to launch X in 2023"). An LLM reads the company's later SEC sentences, then
  searches the web; our code checks every quote and date and decides the verdict.
- **Exploratory.** Development claims only. Nothing is published to the bucket, no label run changes, and no model uses these verdicts.
  The method spec, the label-store columns and a label run are still M4-13.1, .2 and .6.
- **Inputs:** `labels_20261106_r1` (sha256 `d95536c6b68b...`, read through `split.read_split(..., "development")`), the `ext_doc_v1*`
  extraction records, `proc_20261104_r1` `sentences.parquet` (sha256 `bea2c92dabae...`); local copies on longtimenos' machine.
- **Code:** `src/resolve/non_numeric_pilot.py` (`select`, `sec`, `web`, `score`, `compare`), configs
  `src/resolve/config/non_numeric_v*.yaml`, prompts `src/resolve/prompts/non_numeric_{sec,web}_v{0,1,2}.md`, tests
  `tests/resolve/test_non_numeric_pilot.py`. Each answer records its code commit and the config, prompt and output-schema sha256.
- **Reader:** `claude-sonnet-5-5`, effort medium, through `claude -p` on longtimenos' Claude Code login (Harvard enterprise account), the
  extraction runs' and M4-12's model; one comparison on `claude-haiku-5-5`. Costs below are Claude Code's list-price figures.
- **Evidence:** `docs/evidence/m4/non_numeric_pilot/<run>/` (`funnel.json`, `summary.json`, `verdicts.csv`, `hand_check.csv`) and
  `compare_sonnet_haiku/`. Web page text stays local; the repository keeps the URL, retrieval time, sha256 and a one-line fact.
- **Entry:** `docs/worklog/longtimenos/1116.md`.

## Development data only

Claims issued before 2025-01-01, read only through `split.read_split`. A verdict whose evidence became public on or after 2025-01-01 is
marked `purged` (AGENTS.md section 5). No held-out row is read.

## Which claims

| step (`labels_20261106_r1`, development) | count |
|---|---|
| development rows | 180,356 |
| extractor tier 0 | 51,250 |
| basis GAAP or unclear, forward-looking | 50,008 |
| statements: first issue of a company's normalised sentence | **37,036** |

The feasibility note's 13,874 (`ms3-nongaap-feasibility.md`) counts claim keys; with no magnitude a key merges different statements of
one company, class and period (up to 332 rows in one key). The feasibility event lexicon only stratifies the samples: 26,577 statements
(72 %) match no event type (`other_event`). Three disjoint samples, 10 statements per stratum each, ranked by sha256(seed:proposition id):
**dev** (ranks 1-10; v1 was written from its v0 answers), **check** (ranks 11-20; v2 was written after reading v1 on dev and check) and
**fresh** (ranks 21-30; first read after v2 was fixed).

## Method (v2)

1. **SEC step.** One `claude -p` call per claim, no tools. It sees the claim, the 3 sentences before it in its own filing, and the top 40
   of the company's later `processed/` sentences (8-K releases, 10-Q / 10-K MD&A) accepted after t0, ranked by BM25 on the claim's words.
   It answers: checkable or not (reasons include `financial_metric`, left to the XBRL methods), the event, whether it is one specific
   event, the deadline and its basis, and what one sentence states: `outcome` (happened, missed, cancelled, delayed, pending, revised,
   none), the date or period that sentence gives, and an exact quote. Kept only if schema-valid and the quote is in the named sentence.
2. **Web step**, for checkable claims without a verdict whose deadline is not after `as_of` (2026-11-16): one call with only WebSearch
   and WebFetch, company and sec.gov sources first, then regulators and exchanges, then news. Our code fetches the URL itself, keeps the
   text locally with its sha256, and needs the quote on the page and a checked date: the EDGAR acceptance date for a sec.gov filing,
   otherwise the stated publication date found on the page. Pages of kind `other` (app stores, blogs) give no verdict.
3. **Verdict, by code (`decide`).** `happened` is fulfilled when reported or dated by the deadline and not fulfilled when dated after
   it, except for a claim with no stated date (deadline two years after t0) or one occurrence of a recurring kind of event; `missed`,
   `cancelled` and `delayed` are not fulfilled; `pending` is not fulfilled after the deadline; `revised` and `none` give nothing; a date
   equal to the evidence's own date counts as no date. Nothing stated anywhere is `indeterminate` (`open` if the deadline is after
   `as_of`); absence of evidence is never `not_fulfilled` (ADR-0032).

## Results (100 claims per run)

| run (sample) | model | checkable | fulfilled | not fulfilled | indeterminate | open | unscorable | by SEC step | by web step | cost |
|---|---|---|---|---|---|---|---|---|---|---|
| v0 (dev) | Sonnet 5.5 | 80 | 53 | 11 | 13 | 3 | 20 | 49 | 15 | $4.64 |
| v1 (dev) | Sonnet 5.5 | 77 | 44 | 10 | 18 | 5 | 23 | 39 | 15 | $4.76 |
| v1 (check) | Sonnet 5.5 | 83 | 43 | 15 | 18 | 7 | 17 | 48 | 10 | $4.31 |
| v2 (dev) | Sonnet 5.5 | 75 | 45 | 8 | 17 | 5 | 25 | 39 | 14 | $4.63 |
| v2 (check) | Sonnet 5.5 | 82 | 44 | 13 | 18 | 7 | 18 | 49 | 8 | $4.40 |
| **v2 (fresh)** | Sonnet 5.5 | 83 | 46 | 19 | 14 | 4 | 17 | 50 | 15 | $4.58 |
| v2 (dev) | Haiku 5.5 | 76 | 42 | 10 | 19 | 5 | 24 | 36 | 16 | $2.11 |
| v2 (check) | Haiku 5.5 | 77 | 35 | 17 | 19 | 6 | 23 | 42 | 10 | $1.51 |
| v2 (fresh) | Haiku 5.5 | 80 | 38 | 21 | 17 | 4 | 20 | 49 | 10 | $1.70 |
| **v3 (ranks 31-40)** | Sonnet 5.5 | 79 | 41 | 12 | 18 | 8 | 21 | 46 | 7 | $4.30 |

**Pooled estimate** (Sonnet v2, 300 claims, each stratum weighted by its statement count, 95 % intervals): checkable 60 % ± 13, a verdict
45 % ± 12 (about 16,500 of the 37,036 statements), 40 % from the SEC step and 4 % from the web step. Of the decided claims, 77 % are
fulfilled (fresh alone 71 %). For comparison only: revenue tier-3 claims are fulfilled 90.4 % on direction (`ms3-tier-ladder.md`).

## What each version changed

- **v0 → v1**, after reading all 100 v0 answers. v0 asked the model for the verdict; 4 done verdicts had no date showing the event on
  time, 2 rested on indirect signs, 1 not done was a raised estimate. v1: the model reports the outcome and its date and the code
  decides; the context sentences name "the transaction"; `financial_metric` claims leave; web dates are checked by the code.
- **v1 → v2**, after reading v1 on dev and check. About 5 of v1's 22 not-done verdicts were wrong or unfair: a claim with no date called
  late against a one-year default (a spin-off done in 13 months), a filing date taken as the event date, a later refinancing taken for
  the claimed one. v2 adds the three exceptions in step 3, `missed` for any final result short of the claim, no verdict from `other`
  pages, and a retry of the EDGAR index fetch. On dev and check, v2 reverses each of those verdicts.
- **v2 → v3**, after the model comparison. The SEC prompt marks intentions to explore, trends with no number, adjective-only amounts
  and decisions with nothing left to happen as not checkable (standard closing conditions stay checkable) and converts deadline words
  to days ("early 2025": 2025-04-30; "on or about March 26": April 2); the web step runs only for the nine event strata (in v2 the web
  step decided 0 of 30 `other_event` claims). On its own sample (ranks 31-40, read after v3 was fixed): the SEC step's 11 not-done
  verdicts all hold and about 32 of its 35 done verdicts (a vague claim, a partial store list, a table header); 4-5 of the 7 web-step
  verdicts are right (a partial project list; a restructuring-charge claim kept as checkable and misread).
- **Retrieval**, tested offline and left as v2's. Of 19 web answers whose sentence is already in `processed/`, 7 were among the 40
  shown, 2 ranked 41-80, 5 beyond 80, 5 share no claim word. Adding the context sentences to the query found 4 more but pushed 83 of
  184 SEC evidence sentences out of the top 40; weighting the context words 0.1-0.3 found 1-2 more for 2-11 lost.
- **v2 on fresh** (an agent read; indicative, not a recorded check): of the SEC step's verdicts, 11 of 14 not done are clearly right and 3
  uncertain, and the 36 done match the filings, but about 5 of them are vague claims taken as checkable; 13 of the 15 web-step verdicts
  are right.

## Model comparison: the same v2 method on Haiku 5.5

Same configs except `model.id` (`non_numeric_v2_haiku*.yaml`), same 300 claims (`compare_sonnet_haiku/<sample>/`).

| sample | same verdict | decided by both / same verdict | fulfilled vs not fulfilled | cost Sonnet / Haiku (SEC + web) |
|---|---|---|---|---|
| dev | 88 | 48 / 46 | 2 | $4.63 / $2.11 |
| check | 76 | 47 / 42 | 5 | $4.40 / $1.51 |
| fresh | 79 | 55 / 51 | 4 | $4.58 / $1.70 |
| all | 243 of 300 | 150 / 139 | 11 | $13.61 / $5.32 |

- **Cost.** Haiku's SEC step costs 6 % of Sonnet's ($0.0016 against $0.0246 a claim). Its web step costs 78 % of Sonnet's, since the
  search fee ($10 per 1,000 searches) and page reading do not depend on the model.
- **Quality** (an agent read of every disagreement; indicative, not a recorded check). In 10 of the 11 claims one model calls fulfilled
  and the other not fulfilled, Sonnet is right and the eleventh is ambiguous. Haiku misreads amounts (net debt for the debt repaid, net
  store count for stores opened), reverses a negative claim ("no plans to repurchase" read as missed when nothing was bought), and takes
  another period's or facility's event; six of its not-fulfilled verdicts are wrong this way. Where Haiku is better, it is stricter:
  vague claims Sonnet scores as fulfilled are unscorable in Haiku.
- **Reading.** Sonnet is the safer reader. Haiku is not a drop-in replacement; it could serve as a cheap screen for checkability.

## Cascade test: Haiku first, a Sonnet verifier, Sonnet for the rest

Haiku answers every claim. A Sonnet verifier (`verify`, `non_numeric_verify_v1.yaml`) reads only the evidence of each Haiku verdict: the
claim, its context, and the quoted sentence or the kept page text around the quote. A rejected verdict and an `indeterminate` claim take
Sonnet's full v2 answer; `unscorable` stays (`cascade`, evidence in `cascade*/` and `compare_sonnet_cascade/`). Sonnet's answers are the
v2 runs replayed, so the verifier was the only new spend: 162 calls, $1.39.

| Haiku's decided verdict, against Sonnet's | verifier confirms | verifier rejects |
|---|---|---|
| same verdict (139) | 126 | 13 |
| opposite verdict (11) | 5 | 6 |
| Sonnet decides nothing (13) | 6 | 7 |

- **What it catches** (agent read; indicative). Of the 10 opposite verdicts where Sonnet is right, it rejects 6 (amounts read on another
  measure, a later step taken for the claimed event) and misses 4 (a reversed negative claim, another deal or facility, a deadline the
  first reader set). Of the 13 same-verdict rejections, 3-4 are claims both readers got wrong (a partial divestiture, one of two games
  launched); the rest are stricter than the decision rules (for the verifier a stated delay is not an outcome).
- **As run**, Haiku's web step included: $13.58 for the 300 claims against $13.60 for Sonnet alone, 170 decided against 175. No saving:
  the claims passed to Sonnet are the ones that need the web step, which Haiku had already paid for.
- **Replayed with Haiku's SEC step only** (its SEC verdicts verified, every other checkable claim to Sonnet's full answer): 166 decided,
  279 of 300 verdicts equal to Sonnet's, weighted coverage 41 % against 45 %. Full development run, estimated: $850 with the web step on
  every claim sent on, $660 with it on the event strata only, against $1,350 and $1,160 for Sonnet alone. Accuracy about the same: the
  cascade drops Sonnet's lenient verdicts on vague claims (Haiku marks them unscorable) and keeps the Haiku errors the verifier misses
  (about 4 in 300).

## Known problems

1. **Vague claims taken as checkable** ("we intend to expand our footprint", "expect to continue to incur pre-opening costs"): easy to
   call fulfilled, so they raise the fulfilled share. Haiku is stricter here.
2. **Event identity** when the claim names no event ("the transaction", "this facility"): the context sentences fix most cases, not all.
3. **Fuzzy deadlines** ("early March", "around the beginning of 2022") are read by the model, and two runs read "early March"
   differently.
4. **Web step:** aggregator pages labelled news (MarketScreener), an FDA action other than the claimed one taken as the outcome, and
   WebFetch reads only part of a long filing.
5. **SEC sources the SEC step missed:** 47 web answers in v1 and v2 quote a sec.gov filing. For 19 the sentence is in `processed/`
   (MD&A or a release) but was not among the 40 shown or was missed; for 11 the filing is in `processed/` without that sentence
   (financial-statement notes are not kept); 17 filings are not in `processed/` (other 8-K items, offering documents).
6. **No stated date:** such a claim is fulfilled if it happens within two years and never late, which raises the fulfilled share;
   `summary.json` counts verdicts by deadline basis.

## What this means for M4-13

- **Coverage.** About 45 % of the 37,036 statements get a verdict, nine in ten of them from the SEC step.
- **Cost of a full development run** at list price, from v2's unit costs and the weighted share of claims sent to the web (16 %):
  Sonnet 5.5 about $1,350 (SEC step $910, web step $440), $1,160 with the web step on the nine event strata only, $910 without it;
  Haiku 5.5 about $530. The web step gives about 9 % of the verdicts for about a third of the cost.
- **Retrieval and data.** Better retrieval over `processed/` (more than 40 sentences, or a second pass) and keeping the 10-K / 10-Q notes
  and the other 8-K items (an ingest / process change) would move most web-step SEC verdicts to the cheaper, acceptance-dated SEC step.
- **Decided by longtimenos (2026-11-16):** the reader is Claude Sonnet 5.5 alone (the cascade saves about a third but does not improve
  accuracy); the web step runs for the nine event strata only; the full run is v3 split among the team.
- **Full run:** `src/resolve/config/non_numeric_v3_full.yaml`, five company shards (6,770-8,466 statements, about 6.5-8 h and $210-260
  each, $1,160 in all at list price), runbook `docs/resolve/m4_13_shard_runbook.md`. Merged and scored on 2026-11-19:
  `docs/experiments/m4-13-non-numeric-full.md`. The label-store columns with M4-12 (M4-13.2) follow.
- **Open:** whether to hand-check a sample (M4-13.5; not a gate under the ADR-0032 amendment; `hand_check.csv` is ready).

## Reproduce

```bash
uv run --project src/resolve python -m src.resolve.non_numeric_pilot select --config src/resolve/config/non_numeric_v2_fresh.yaml \
  --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
  --extraction 'ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl' \
  --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 --out-dir ingest_outputs/non_numeric_pilot/v2_fresh
uv run --project src/resolve python -m src.resolve.non_numeric_pilot sec --config src/resolve/config/non_numeric_v2_fresh.yaml \
  --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 --out-dir ingest_outputs/non_numeric_pilot/v2_fresh  # LLM calls
SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/resolve python -m src.resolve.non_numeric_pilot web \
  --config src/resolve/config/non_numeric_v2_fresh.yaml --out-dir ingest_outputs/non_numeric_pilot/v2_fresh      # LLM calls, web
uv run --project src/resolve python -m src.resolve.non_numeric_pilot score --config src/resolve/config/non_numeric_v2_fresh.yaml \
  --out-dir ingest_outputs/non_numeric_pilot/v2_fresh --evidence-dir docs/evidence/m4/non_numeric_pilot/v2_fresh
```

- `select`, `score` and `compare` are deterministic; `sec` and `web` are LLM calls, so a rerun can answer differently. Raw answers and
  page text stay local; `verdicts.csv` summarises them.
- Other runs: the matching config (`non_numeric_v0.yaml`, `_v1`, `_v1_check`, `_v2`, `_v2_check`, `_v2_haiku*`); v0 needs commit
  `2601130` (SEC) / `b29e580` (web), v1 `aa018f9` / `3bb1f3a`.

Not investment advice. A missed claim is not an accusation of bad faith.
