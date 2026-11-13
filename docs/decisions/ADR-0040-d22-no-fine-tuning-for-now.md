# ADR-0040: D22, no fine-tuning of the M5-09 recommendation LLM for now

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: the roadmap register (D22); task M5-09.6
- Decided by: the team, 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`)
- Related: ADR-0008 (the ultimate goal); ADR-0037 (D20 option (a)); M5-09

## Context
- **What M5-09 is.** An LLM that produces a recommendation for a stock: overweight, neutral or underweight relative to the market.
  - Its inputs are the predicted probability, the company's stock data up to t0 (CRSP) and the macro data known at t0.
  - Its labels are the returns after the target period.
- **What D22 asked.** Whether to fine-tune that LLM, on which base model, where it runs, and how rows derived from CRSP are handled.
  A hosted fine-tuning API would send those rows to a third party.
- **Why little is gained.** Under D20 option (a) (ADR-0037), the output is only a research statistic.

## Options
1. LoRA fine-tuning of an open-weights model in our GCP project.
2. A hosted fine-tuning API.
3. **No fine-tuning for now.** Run only the baselines of M5-09.5, which include a zero-shot LLM.

## Decision
**Option 3.**
- **Baselines.** M5-09 runs its development-fold baselines:
  - always neutral;
  - a rule that uses only the probability;
  - a logistic regression or gradient-boosting model;
  - a zero-shot LLM.
- **No fine-tuning.** M5-09.6 (fine-tuning) is not done.
- **Revisiting.** Fine-tuning later needs a new decision, which also sets the base model, the compute line under D10 and the handling
  of rows derived from CRSP.

## Consequences
- **No fine-tuning compute** is needed for M5-09.
- **No new learned weights:** for now the ultimate goal adds none.

## Rollback plan
A later ADR can choose option 1 or option 2. This ADR trains nothing.
