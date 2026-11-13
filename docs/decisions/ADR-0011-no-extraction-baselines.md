# ADR-0011: Baselines are required for the outcome predictor only; the extractor has no model baseline

- Status: accepted 2026-11-12 (team decision of 2026-10-15; confirmed on 2026-11-12 by longtimenos, who is not the author)
- Date: 2026-10-15
- Raised by: ewu18, in `docs/worklog/ewu18/1015.md` (entry "Record the team decision that only the predictor has baselines")
- Decided by: team sync 2026-10-15 (verbal); recorded here; confirmed by longtimenos on 2026-11-12 (`docs/worklog/longtimenos/1112.md`)

## Context

- AGENTS.md section 5 listed four required baselines in one line: *base rate per metric family; FinBERT-FLS plus rules; zero-shot LLM with the same schema; for the text-aware predictor, the structured-feature predictor*. Two of them (FinBERT-FLS plus rules; the zero-shot prompt) are extraction baselines from the proposals; the other two belong to the outcome predictor.
- ADR-0005 made outcome prediction the only learned task. Extraction is pretrained-LLM inference (ADR-0006), its quality is measured by human verification of the run output (ADR-0010), and nothing in it is fitted, so there is no model-selection question that a baseline would answer.
- M2-05.3 planned B0 (rules) and B1 (FinBERT-FLS plus rules) as preprocessing checks, and M2-05.4 a zero-shot prompt as a reported variant. B0/B1 code exists only on an unmerged branch (`longtimenos/extract-m2-05-baseline-models`); no run was made. The course requirement for a baseline (MS2, C2.5) concerns the learned task and is covered by M2-09.
- With `ext_doc_v1` running on five teammates' Claude plans, every extra extraction run costs plan usage and people-hours that MS2 (due 2026-10-20) does not have.

## Options

1. **Keep all four** as written: B0, B1 and the zero-shot prompt are scored on the ADR-0010 verification sample next to `ext_doc_v1`. Answers "do the 13 examples help?" and "what does a non-LLM detector reach?", at the cost of three more runs and their write-up.
2. **Keep only the zero-shot prompt**: the cheapest of the three (the same runner without the examples block, on the verification sample's filings only); it is the direct evidence for ADR-0006's few-shot choice. Rejected by the team with option 1.
3. **Predictor baselines only** (chosen): the extractor is not trained, so it gets no model baseline; its quality number is the human verification. B0, B1 and the zero-shot prompt are cut.

Recorded consequence of the choice: the report cannot show that the few-shot examples beat a zero-shot prompt; it can only show the verified quality of the run that was made. If a reviewer asks for that comparison later, option 2 is the fallback and costs one small run.

## Decision

**Option 3.** Required baselines, all for the outcome predictor: the base rate per metric family; the zero-shot (or lightly prompted) pretrained-LLM outcome prediction of M2-09, evaluated only on claims resolved after the model's release; and, for a text-aware predictor, the predictor with structured features only. The extractor has no model baseline. AGENTS.md section 5 is changed in the same PR to say so.

## Consequences

- **AGENTS.md section 5**: the "Required baselines" line is rewritten (this PR; reviewer other than the author).
- **M2-05**: task .3 is `cut` (B0/B1), the zero-shot variant leaves tasks .4/.5, the acceptance criteria and assumption 2; the MS2 index and the roadmap drop "B0/B1 checks"; the roadmap's decision register gets D24 (decided, this ADR).
- **ADR-0006** option 3 ("kept as the required zero-shot baseline") and **ADR-0010** ("the zero-shot run ... remains a required baseline") get dated notes pointing here.
- **`src/extract/README.md`, `docs/architecture.md`, `docs/STATUS.md`**: B0/B1 are listed as cut, not as missing.
- The branch `longtimenos/extract-m2-05-baseline-models` is not deleted (deleting someone's branch is ask-first); it is simply not merged.
- Nothing changes for the predictor: M2-09 and the M3-04 / M4-01 baselines stay as planned.

## Rollback plan

- Option 2 later: run `src.extract.run` with the `examples` block removed on the filings of the verification sample, under a new run id, and score it on the same verified rows. One ADR line and one plan row bring it back; no data is lost.
