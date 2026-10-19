# ADR-0005: Outcome prediction is the learning task

- Status: accepted
- Date: 2026-10-09
- Owner: juyuanjuyuan
- Authority: project owner and team

## Context

Claim Ledger predicts the later financial result associated with a structured forward-looking claim. Producing those claims requires reliable extraction, fiscal-period mapping and source provenance; obtaining actual labels requires first-reported XBRL facts. These steps support one outcome prediction task.

## Decision

Use a fixed pretrained LLM with few-shot examples for extraction. Version the model, prompt, examples, schema, input context and cached responses. Human-checked propositions supply prompt examples and an independent preprocessing audit.

The prediction dataset has these roles:

| Role | Data | Availability |
|---|---|---|
| Input | Structured claim fields and point-in-time financial/company history | Known at the claim's EDGAR acceptance time t0 |
| Label | Later first-reported XBRL realized value/change, or a declared realized-minus-threshold target | Known when the target result is reported |
| Preprocessing reference | Human-checked structured propositions | Used for extraction examples and quality audit |
| Baseline output | Ordinary pretrained LLM numerical prediction from the same allowed inputs | Compared against actual labels by the scorer |

MS2 evaluates the ordinary LLM outcome baseline. MS3 trains the outcome predictor and uncertainty calibration through a tracked Vertex workflow; MS4 compares and freezes outcome candidates; MS5 applies retraining/promotion gates to the outcome predictor. D8 selects the trained predictor architecture, with structured quantile models as the proposed default.

The MS2 course page requests baseline training/adaptation without defining whether prompt/few-shot adaptation qualifies. D1/M2-08.1 records the TF answer. M2-09.6 implements fitted outcome regression if required before submission.

## Implementation requirements

- Proposition schema v0 is reviewed with resolver/predictor consumers. Source provenance, fiscal periods, units and uncertainty are explicit.
- Extraction and outcome LLM calls have separate configurations, caches and D5 inference caps. D10 approves cloud training/deployment resources; D17 approves publication prefixes.
- Issue-date development/held-out split, outcome purge, t0 feature limits and first-reported labels apply throughout. LLM evaluation uses only outcomes resolved after the selected model's release.
- Each plan describes current tasks using the task's filename and sequential identifiers. Execution records belong in the work log and Git history.
- No bucket objects, schemas in code, provider accounts or resources are changed by this documentation decision.

## Validation and rollback

Audit extraction hard fields separately from resolver accuracy and numerical outcome performance. Report actual sample sizes, unavailable results and eligible comparison sets. Restore a previous versioned inference configuration or predictor artifact through the documented rollback flow; changes to learning scope or architecture require owner review and an updated specification.

## Related decisions

- 2026-10-15: [ADR-0008](ADR-0008-explanation-and-recommendation-goals.md) (proposed) adds two goals. The first is an LLM + RAG explanation of each predicted probability; it has no learned weights, so this ADR's single learned task holds. The second is a stretch goal, a fine-tuned investment-recommendation LLM, which would be a second learned task outside this ADR's scope and is gated by D20-D22.
- 2026-10-15: [ADR-0006](ADR-0006-document-context-extraction-rules.md) (accepted) and [ADR-0010](ADR-0010-human-verification-of-llm-extraction.md) (proposed) amend the extraction method decided here, as the team runs it in `ext_doc_v1`: the input is a document (an 8-K release, a 10-K/10-Q MD&A in chunks), not a sentence; the few-shot examples are drafted by an LLM and reviewed by a human; a second LLM call verifies every chunk; and humans verify the LLM's output instead of labelling an independent audit set. The learning task is unchanged.
- 2026-10-17: [ADR-0013](ADR-0013-llm-outcome-baseline-eligibility-and-models.md) (proposed) replaces the release-date test in "Implementation requirements" with eligibility by documented pretraining cutoff (release date when none is published) and predeclares gpt-oss-120b and gpt-oss-20b as the LLM outcome baselines, scored once in M4-02.
- 2026-10-18: [ADR-0014](ADR-0014-ms2-baseline-confirmed-by-tf.md) (accepted) records the TF's answer to the D1 question above: rule-based baselines on development plus the LLM baseline on the held-out test meet the MS2 baseline requirement; no fitted model (M2-09.6) is added.
