# ADR-0006: Document-context extraction with agent-drafted, human-reviewed examples; five extraction rules

- Status: accepted (decided by longtimenos as the M2-04 owner on 2026-10-13; the team ran the 2-filing pilot and froze `ext_doc_v1` under it on 2026-10-15 and runs the five shards under it; recorded as accepted in the PR that adds ADR-0010, 2026-10-15). The consequence "The audit sets are unchanged" is superseded by [ADR-0010](ADR-0010-human-verification-of-llm-extraction.md): humans verify the LLM output instead of labelling the audit sets. ADR-0010 was itself rejected on 2026-10-17, so neither the audit sets nor a human verification is done.
- Date: 2026-10-13
- Raised by: longtimenos, in `docs/worklog/longtimenos/1013.md` (entries "Whole-document extraction trial ..." and "Few-shot examples v1 ...")
- Decided by: longtimenos, 2026-10-13 (in the session that produced PR 27 and this PR); team confirmation _pending_

## Context
- ADR-0005 made a fixed pretrained LLM with versioned few-shot examples the extractor.
- M2-05.4 planned its input as one source sentence plus the previous and next sentence and the fiscal context.
- The whole-document trial (`docs/evidence/ms2/doc_level_trial.md`, PR 27) found two problems with that input:
  - Guidance in outlook tables needs header rows that are not adjacent to the row: the period ("Q4 2019"), the basis ("GAAP | Non-GAAP"), "Approximately" and the scale ("(in millions)").
  - The rule prefilter flags only 13.1% of the 17,581 `press_release_outlook` table rows, so a sentence pipeline fed by the rules misses most outlook tables.
- The trial also left five rules open. The examples teach the model whichever rule we pick, so the rules have to be fixed before the examples are written.

## Options
**Extractor input and examples.**
1. Sentence plus neighbours (the M2-05.4 plan). Cheap, but it loses headers and depends on the rule prefilter.
2. **Document context:** a whole 8-K earnings release, or a 10-K/10-Q MD&A in section chunks. A strong model drafts short examples (excerpt with headings -> propositions with a rationale), humans review them, and a cheaper model extracts with them in JSON. Every proposition carries an exact quote, and code maps the quote back to sentence ids.
3. A whole document with no examples (zero-shot). Kept as the required zero-shot baseline, not as the extractor. _(2026-10-15: the zero-shot baseline is cut by [ADR-0011](ADR-0011-no-extraction-baselines.md); only the predictor has baselines.)_

**The five rules.** The option marked **(chosen)** was decided; the others are recorded so nobody proposes them again without new evidence.

| # | Situation (trial example) | Options | Chosen |
|---|---|---|---|
| 1 | Guidance "unchanged from" an earlier release, values not restated (SBUX `0000829224-20-000008`) | A. One empty-shell proposition, unscorable `other`. B. No output. **C. Empty shell marked as a reaffirmation; code later links it to the earlier filing's propositions** | C |
| 2 | The same guidance appears several times in one filing: summary bullet, outlook table, reconciliation (INTC full-year revenue) | A. The model outputs it once. **B. The model outputs every occurrence; a merge step marks the later ones `duplicate_of` the first** | B |
| 3 | Non-financial plans: "30 designs expected to launch in 2019" | **A. Keep: forward-looking, metric `none`, `out_of_scope_metric` (the guideline v1 rule)**. B. Drop them (financial metrics only) | A |
| 4 | An outlook-wide condition stated once: "Business Outlook does not include the potential impact of any business combinations ..." | A. Every proposition of the outlook is `conditional`. B. Not a condition, and not recorded. **C. `conditionality` covers only assumptions stated with the proposition itself; the outlook-wide text goes in a separate field `general_caveat`** | C |
| 5 | A one-to-three-sentence rationale for each example | **A. Included in the prompt's examples**. B. Answers only | A |

## Decision
- **Option 2.** Use document-context extraction with agent-drafted, human-reviewed few-shot examples. The examples, their fields, the coverage matrix, the selection pool and the review steps are specified in `docs/annotation/examples.md`.
- **The five rules above, as chosen.**
- **Schema v0 gains three optional fields** (ADR-0004 Changes, 2026-10-13):
  - `general_caveat` (rule 4);
  - `reaffirmation` (`refers_to`, `linked_proposition_ids`; rule 1);
  - `duplicate_of` (rule 2).
- The extractor never fills `linked_proposition_ids` or `duplicate_of`; code does.

## Consequences
- **M2-05.4.** The input becomes a whole 8-K release or a chunk of a 10-K/10-Q section, not a sentence with its neighbours. The output keeps sentence anchoring through exact quotes. The trial's grounding code (`src/extract/trial/ground.py`) is the starting point.
- **M2-04.**
  - The adjudicated pilot sentences can still serve as examples.
  - New examples drafted by the agent are marked `drafted_by` and reviewed by A (and B for the hard cells).
  - Reports name the source of every example.
  - The audit sets are unchanged. _(2026-10-15: superseded by ADR-0010; the audit sets are replaced by human verification of the run output.)_
  - The audit cannot measure misses on outlook tables (its frame is rule-flagged sentences), so a small whole-document recall read is added (M2-04.10).
- **Guideline v2** (after the pilot) gets three lines:
  - a reaffirmation sentence is forward-looking, with an empty shell and `notes` naming the earlier guidance;
  - outlook-wide exclusions are not `conditional`;
  - non-financial plans stay `yes` with metric `none`, unchanged.
- **Rule 3 costs output tokens:** more unscorable propositions per filing. The counting layers filter on `unscorable_reason`.
- **Code to write:**
  - the merge step (rule 2);
  - the reaffirmation linker (rule 1): it finds the most recent earlier filing of the same company with propositions for the same target period.
  - Until the linker exists, reaffirmations stay unlinked and unscorable.
- **Rule 5 costs prompt tokens.** The first M2-05 run reports the token cost. A run without rationales is allowed as a reported variant.

## Rollback plan
- The three schema fields are optional. Dropping them is a v1 change, but no consumer reads them yet.
- **Back to sentence input:** keep the examples and use their excerpts as the context window. The review work is not lost.
- **Changing a rule:** a new examples version (`examples_v2`) and a guideline version. Earlier extraction runs keep their `examples_sha256`, so their results stay attributable.
