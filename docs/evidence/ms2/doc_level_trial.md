# Whole-document extraction trial (exploration, 2026-10-13)

**What this is.** A first look at extracting propositions from a whole filing in one pass, instead of one rule-flagged sentence at a time. It is two documents. The extractor was the coding agent itself (Claude Opus 5.5, in session), zero-shot. Nobody checked its labels independently. It is **not a reported result** and not the M2-05 extractor. Work log: `docs/worklog/longtimenos/1013.md`.

## Setup

| Item | Value |
|---|---|
| Documents | INTC 8-K `0000050863-19-000028`: Q3 2019 release, `t0` 2019-10-24, December fiscal year. SBUX 8-K `0000829224-20-000008`: Q1 FY2020 release, `t0` 2020-01-28, September fiscal year. Both are pre-2025 and in no M2-04 role: their accessions are not in the seed set. |
| Input | The filing text rebuilt from `processed/proc_20261002_r2` `sentences.parquet`, about 34k characters each: 408 and 409 sentences, with table rows on their own lines (`src/extract/trial/doc_text.py`). |
| Prompt | `src/extract/trial/doc_prompt_v0.md`: the guideline v1 fields, a quote for each proposition, and the instruction to use the whole document as context. |
| Grounding | `src/extract/trial/ground.py`: exact-match each quote, map it to `sent_id` and filing offsets, build schema-v0 records, validate them, and compare with the rule flags (`is_candidate_fls`, `pre_tier`). |

```bash
uv run --project src/extract python -m src.extract.trial.doc_text <accession> ingest_outputs/extract_trial
uv run --project src/extract python -m src.extract.trial.ground ingest_outputs/extract_trial 0000050863-19-000028 0000829224-20-000008
```

## Results

| | INTC | SBUX |
|---|---|---|
| Propositions | 18 | 5 |
| Quotes found exactly in the text (ambiguous) | 18 (0) | 5 (0) |
| Schema-v0 valid | 18 | 5 |
| Scorable (revenue / gross margin / capex, GAAP, period, direction or level) | 4 | 0 |
| Propositions in table rows | 17 | 0 |
| Propositions that needed text outside their own sentence | 18 | 5 |
| Sentences holding a proposition | 11 | 2 |
| ... of which the rules flagged (`is_candidate_fls`) | **2** | 2 |
| Rule-flagged sentences in the document | 30 | 21 |
| ... with no proposition | 28 | 19 |

## Findings

1. **The rule prefilter misses the outlook table.**
   - INTC's guidance table ("Business Outlook": Q4 and full-year revenue, operating margin, tax rate, EPS, cash from operations, capital spending, free cash flow) gives 12 of the 18 propositions. None of its rows is rule-flagged.
   - Two of the four scorable claims are in it: Q4 revenue "approximately $19.2 billion" and full-year capital spending "$16.0 billion".
   - The M2-04 seed set and audit frame are drawn from rule-flagged sentences, so they cannot contain such rows. The audit therefore cannot measure this miss. That matches the stated caveat "no population recall", but the size of the miss on outlook tables is new.
   - Across the whole processed layer, 13.1% of the 17,581 table rows in `press_release_outlook` sections (1,073 filings) are rule-flagged, against 55.9% of the outlook paragraphs. Not every table row is a claim, so this bounds the problem rather than measuring it.
2. **Table rows need the document context.** A row like `Revenue | $19.2 billion | $19.2 billion^` has no period, no basis and no "approximately". Those come from header rows two lines up (`Q4 2019 | GAAP | Non-GAAP`, `Approximately`). The outlook-wide condition comes from a paragraph further down: "does not include the potential impact of any business combinations ...". It is the same problem as the bare "$" amount without "(in millions)" found in the M2-04 pilot (`docs/worklog/longtimenos/1012.md`).
3. **Grounding works.** All 23 quotes were exact substrings of the text and none matched twice. All 23 mapped to one sentence each and validated against schema v0, so whole-document input can still produce sentence-anchored records with source offsets.
4. **Some guidance is not in the document at all.**
   - SBUX says its "fiscal year 2020 guidance is unchanged from what was provided in conjunction with its Q4 fiscal 2019 earnings report". The values are in an earlier 8-K. Neither whole-document nor sentence input can recover them; it needs a link to the earlier filing.
   - The same SBUX release has one coronavirus sentence that splits into 4 unscorable propositions: International and consolidated results, each for Q2 and the full year.
5. **Most rule-flagged sentences are not propositions.** In these two releases, 47 of the 51 flagged sentences had none. They are past results, safe-harbor text, webcast logistics and non-GAAP explanations.
6. **Judgment calls the prompt and guideline do not settle yet:**
   - Duplicates: INTC full-year revenue appears in the summary bullet, the outlook table and the reconciliation table. The trial kept one per proposition.
   - Non-financial plans: "30 designs expected to launch in 2019", deal closings, "will update its guidance". The prompt (financial metrics only) excluded them; the guideline would label them `yes` with metric `none`.
   - An outlook-wide exclusion of future transactions: the trial treated it as `conditional`.
   - "We now expect to deliver a fourth record year in a row": the trial mapped it to revenue, which is an inference.

## What it means for the design question

- On these 8-K releases, whole-document input fixes two real problems of the current sentence pipeline: missing context (findings 2 and 4) and a rule prefilter that drops outlook tables (finding 1). It keeps sentence anchoring (finding 3).
- It does not fix cross-filing references, and it adds a duplicate rule.
- **Not tested:**
  - 10-K and 10-Q MD&A, which are much longer;
  - any API model;
  - cost and latency at scale;
  - recall against an independent human reading of the whole document.
- The next step, if the team wants it, is a decision: ADR on the extraction unit; M2-04 and M2-05 plans.
  - Make the rule prefilter keep `press_release_outlook` table rows (an owner decision for the process stage).
  - Have a few whole releases read by a person to measure recall.
