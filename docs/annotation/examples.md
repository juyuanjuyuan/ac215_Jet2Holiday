# Few-shot examples v1 for document-context extraction (M2-04.10)

The examples the M2-05.4 extractor sees in its prompt, and the reference answers for them.
- An example is **an excerpt from a filing** (a paragraph or a table block, with its heading and header rows) and **the list of propositions in it**, with a short rationale. An example with nothing forward-looking has an empty list.
- The coding agent drafts the examples; a human reviews them. Rules: `docs/annotation/guideline.md` v1 plus ADR-0006.
- Code: `src/extract/examples/`.

## 1. Files

| File | In git? | What |
|---|---|---|
| `data/annotation/examples_v1_candidates.json` | yes | Output of `python -m src.extract.examples.select`: the cells, their queries, the seed, and the candidate anchors (ids and line numbers only) |
| `data/annotation/examples_v1_drafts.jsonl` | yes | Output of `python -m src.extract.examples.check <drafts>`: one line per example, with the fields of section 2 and the schema-v0 records. The excerpt text is not stored; it is rebuilt from `processed/` and checked against `excerpt_sha256` |
| `ingest_outputs/annotation_work/examples_v1_review_<UTC>.xlsx` | no (filing text) | Output of `python -m src.extract.examples.review`: one row per proposition, for the reviewer |
| `data/annotation/examples_v1.jsonl` | yes, after review | The frozen set. Its sha256 is the extractor's `examples_sha256`, and `examples_v1` is its `examples_id` |

## 2. Fields of an example

| Group | Fields | In the prompt? |
|---|---|---|
| Identity and provenance | `example_id`, `set_version`, `cell`, `accession`, `cik`, `ticker`, `form`, `processed_run`, `excerpt_lines`, `excerpt_start`, `excerpt_end`, `excerpt_sha256`, `sent_ids` | no |
| Filing context | `t0_date`, `filing_reports`, `fye_month` | **yes**: needed to compute fiscal periods |
| Input | the excerpt text (document text between `excerpt_start` and `excerpt_end`) | **yes** |
| Answer | `propositions`, each with: <ul><li>`quote`: an exact substring of the excerpt;</li><li>`context_used`;</li><li>`metric_text`, `metric_family`, `basis`, `direction`;</li><li>`target_period`, `target_period_kind`, `comparison`, `base_period`;</li><li>`magnitude {op, value, low, high, unit, source}`: values multiplied by the scale;</li><li>`conditionality`, `unscorable_reason`, `general_caveat`, `reaffirmation`.</li></ul> | **yes** |
| Teaching | `rationale` (1-3 sentences), `case_tags` | `rationale` **yes** (ADR-0006 rule 5); tags no |
| Review | `drafted_by`, `reviewed_by` (A/B), `review_status` (accepted / edited / rejected), `edits` (field: draft value -> reviewed value), `guideline_version` | no |
| Check | `schema_records`: the schema-v0 records the answer converts to | no |

## 3. Coverage cells

Each cell has a fixed query in `select.py`. Positives:

| Cell | Teaches |
|---|---|
| P01 | Outlook table: period and GAAP/non-GAAP columns in header rows; "Approximately" |
| P02 | Scale only in a header ("(in millions)"); a forecast column next to actuals |
| P03 | Prose guidance: range, growth, named year |
| P04 | Relative period computed from `filing_reports` ("second half") |
| P05 | Fiscal year not ending in December |
| P06 | Gross margin, GAAP and non-GAAP |
| P07 | Capital expenditures |
| P08 | Band words (low-/mid-/high-single-digit, -teens, double-digit) |
| P09 | Declines |
| P10 | Assumptions stated with the guidance (conditional) |
| P11 | Several metrics in one sentence |
| P12 | Organic / constant currency (non-GAAP) |
| P13 | Vague horizon |
| P14 | 10-K/10-Q MD&A wording |
| P15 | Reaffirmation (shell vs. "unchanged" with values) |
| P16 | Outlook-wide caveat (`general_caveat`) |
| P17 | Non-financial plans |

Negatives (output `[]`):

| Cell | Kind |
|---|---|
| N01 | Safe-harbor list |
| N02 | Past results with guidance words |
| N03 | Non-GAAP reconciliation disclaimer |
| N04 | Call and webcast logistics |
| N05 | Accounting estimates |

Mixed:

| Cell | Kind |
|---|---|
| M01 | Actuals next to outlook, or guidance for a period that has already ended |

## 4. Pool and selection

- **Pool:** filings with `t0_date` before 2025-01-01 whose accession is not in `annotations/seed_v0`. That is 3,087 filings. No M2-04 audit, pilot or guideline filing can become an example. Later whole-document recall reads must use filings outside the examples.
- **Selection:**
  - Within a cell, the matching sentences are sorted by `sent_id` and shuffled with `Random("20261013:<cell>")`.
  - The first 3 that respect the caps become candidates: one per filing, at most 3 per company. The final set has at most 2 per company.
  - The drafter takes the first candidate that fits the cell, or several when they teach different things, and records why the others were skipped (section 6).

## 5. Steps

1. `select` -> candidates.
2. The agent drafts. `check` writes the drafts file and refuses on any problem:
   - a filing outside the pool;
   - an excerpt that does not match;
   - a quote that is not in the excerpt;
   - an invalid schema-v0 record;
   - more than 2 examples per company.
3. `review` -> sheet.
   - A reviews every row. B reviews the cells P01, P02, P05, P10, P15 and P16 at least.
   - Verdicts: accept / edit / reject / add.
4. Apply the review. Choose 10-12 examples for the prompt:
   - every hard cell at least once;
   - about 30-40% negative or mixed;
   - within a token budget of about 3-4k.
   - The rest stay as reserve.
5. Freeze `examples_v1.jsonl` and record its sha256.
6. Publication with the M2-04 exports (M2-04.8, owner approval).

The adjudicated M2-04 pilot sentences can join the set with `drafted_by: human`. Reports state the source of every example.

## 6. Draft v1 (2026-10-13)

- **Size:** 28 drafts and 106 propositions:
  - families: revenue 27, gross margin 4, capex 5, other 65, none 5;
  - 26 propositions are scorable;
  - 6 drafts have no propositions (5 negatives and one mixed).
- **Coverage:** 23 companies, at most 2 per company; 8-K 23, 10-K 3, 10-Q 2.
- **Skipped candidates (query hit, does not teach the cell):**
  - P03 VRTX: past results;
  - P04 NFLX: safe-harbor text;
  - P06 INTC and MSFT: past gross margin;
  - P09 AAL: the base is two years earlier and the quarter had ended at `t0`. This needs a rule first.
  - P09 PYPL: garbled slide text;
  - P11 QCOM and MDLZ: safe harbor and non-GAAP definitions;
  - P13 PCLN: no metric expectation in the window;
  - P14 EA: replaced by ADP 10-Q, because the EA line mixes capex guidance with a liquidity-sufficiency belief that the M2-04 pilot has not settled.
- **Flagged for the reviewer** (`needs_review` tag or rationale):
  - EBAY: does the text "FX-Neutral" override the "GAAP" column?
  - GILD: does "product gross margin" count as gross margin?
  - BIIB: margin changes in percentage points are written as bps (x100);
  - SBUX: calendar years that span two fiscal years are left without a label.

## 7. Frozen v1 (2026-10-15)

**Review.** longtimenos asked the agent to review the drafts and to ask about anything ambiguous. The review was an agent self-check:
- a rule-order check of every `unscorable_reason`, plus field-consistency checks over all 106 propositions;
- a re-read of every value, period and basis against the excerpts.

longtimenos then decided the ambiguous points: guideline section 7, C1-C8 and N1-N6, all as the agent proposed. **This is not the independent human row-by-row review planned in section 5**, and reports must say so (`reviewed_by` in every row).

**Changes:**
- ex_v1_005 proposition 6: "second half revenue to be negatively impacted" changed to direction `none` and reason `no_direction_or_magnitude` (N5).
- The flagged drafts now follow the decisions: EBAY non_GAAP (C5); GILD gross_margin (C3); BIIB bps x100 (C2); SBUX empty period (C4). No other example changed.

**File:** `data/annotation/examples_v1.jsonl`, 28 examples, sha256 `cfee92d1f985579bc8ae1974746c1e7a7def492e8a2bf42d6e660dcd11552d8c`.
- Every row has `reviewed_by`, `review_status` (27 accepted, 1 edited), `edits` and `guideline_version` "2-draft (2026-10-15)".
- `src/extract/config/extraction.yaml` points to it with `examples.status: frozen`. The prompt uses the 13 ids listed there; the other 15 are reserve.
