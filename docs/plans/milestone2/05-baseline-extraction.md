---
title: LLM few-shot extraction and preprocessing quality
plan_id: M2-05
milestone: 2
stage: extract
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-04]
course_reqs: [C2.5]
proposal_refs: ["team proposal MS2: rule-based and zero-shot extraction baselines", "detailed proposal: required baselines (FinBERT-FLS + rules; zero-shot frontier LLM with the same schema)", "architecture.md: proposition record to be frozen as an ADR plus schema file when extract starts"]
created: 2026-10-08
updated: 2026-10-09
---

# M2-05 LLM few-shot extraction and preprocessing quality

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

An inference-only LLM turns candidate sentences plus contemporaneous context into proposition schema v0. Compare zero-shot and few-shot prompts and retain B0 rules / B1 FinBERT-FLS plus rules as preprocessing checks. No extractor weights are trained. The project's outcome-prediction baseline is M2-09, a separate use of an ordinary LLM on structured claims.

## Requirement trace

- C2.5 preprocessing and experiment documentation; the initial outcome baseline and the unresolved meaning of course adaptation are specified in M2-09 and D1.
- MS2 course page re-read 2026-10-09: [course source](https://harvard-iacs.github.io/2026-AC215/milestone2/). It asks for baseline training/adaptation scripts but does not explicitly classify prompt/few-shot adaptation. TF confirmation is pending; fine-tuning FinBERT is not assumed to be mandatory.

## Current state (as of 2026-10-09)

- Open PR #14 implements B0/B1, schema v0 (ADR-0004 proposed), run records, evaluation and an offline test suite. It is not merged into the main baseline of this planning branch. Preserve its code and completed task evidence when integrating plans; its owner is longtimenos.
- 500 seed candidates have empty human labels. B0/B1 schema-valid outputs and agreement counts do not establish accuracy.
- There is no recorded paid LLM extraction run. D5 still needs provider/model and a cost cap.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-05.1 | Freeze extraction evaluation protocol: T1-T3 plus target period, comparison, magnitude and basis accuracy; weighted candidate-frame metrics, accession-bootstrap intervals, schema validity and unscorable reasons. Prompt changes use a development subset, with an untouched audit set | `docs/experiments/ms2-baselines.md` | none | todo |
| M2-05.2 | Adopt/version proposition schema v0 from PR #14 with resolve/predict consumers; changes remain contract changes. Keep source ids and model/prompt provenance | schema + ADR-0004 review | none | todo |
| M2-05.3 | Integrate and preserve PR #14 B0/B1 implementation and its real verification results; no training of FinBERT. Model cache is mounted, not baked into an image | B0/B1 + offline tests | public model download only if needed | todo |
| M2-05.4 | Zero-shot and few-shot LLM extraction: same schema, source sentence plus previous/next sentences and fiscal context known at t0; version the instruction, example ids, provider/model, parameters and output parser. Start with 20 sentences; no later outcomes in the prompt | inference runner + cached raw responses | **[SIDE EFFECT]** API spend; D5 cap required | todo |
| M2-05.5 | Run extraction checks in the container on the frozen audit; predictions and metrics record input/config hashes, code commit, model version, prompt/example hashes, tokens, time and cost. Cache by full input/config identity | JSONL + run record | API spend only for uncached calls, under D5 | todo |
| M2-05.6 | Log every tested prompt and preprocessing method, including failures; planned next iteration addresses period, comparison, multi-number and GAAP errors | experiment log | none | todo |
| M2-05.7 | Former FinBERT fine-tuning / classifier training task canceled by ADR-0005. Outcome prediction is the only learned task | historical task id retained | none | cut |
| M2-05.8 | Error analysis with examples; fixes are prompt/context/validation improvements for M3-02, not an extraction training dataset | error report | none | todo |

## Acceptance

- B0/B1, zero-shot and few-shot outputs use the same schema and reported audit; each method shows actual n, field accuracy and validity separately.
- Offline fixtures exercise parsing, schema checks, cache identity and provenance without API calls.
- Example ids are disjoint by accession from audit ids. Dates and fiscal context are from information available at t0.
- Preserve PR #14's completed work rather than marking it unimplemented after merge. No claim of C2.5 adaptation compliance until the TF answer is recorded.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The provider supports structured output and stable model identification | D5 documentation and 20-sentence dry run |
| 2 | Few-shot examples improve hard fields | predeclared comparison on independent audit, with intervals |
| 3 | Required context can be assembled without later filings | trace ten inputs to source accessions and fiscal metadata |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D1 course track/adaptation | TF accepts prompt-adapted outcome baseline; requires a fitted baseline | ask in M2-08.1; M2-09 implements the initial LLM baseline | contingency remains in the outcome task, never revives extractor training |
| D5 | provider, model, extraction and prediction call caps | separate capped line items | no bulk calls before approval |
| Schema freeze | v0 with consumer review; later version | v0 | retains PR #14 interface |

## Risks and fallbacks

- API unavailable in a clean sample run: replay versioned cached extraction artifacts; live calls only in an explicit credentialed profile.
- No human references: report execution counts and validity only; do not fabricate accuracy.
- LLM output may be schema-valid yet semantically wrong; ambiguous propositions are flagged before resolution.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-09 | juyuanjuyuan (Codex; team decision reported by owner) | modify | ADR-0005: outcome prediction is the only learned task; extraction uses LLM few-shot inference. Preserve existing implementation and evaluate preprocessing quality separately. |
