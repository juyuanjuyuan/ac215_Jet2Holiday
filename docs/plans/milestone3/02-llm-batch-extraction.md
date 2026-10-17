---
title: LLM few-shot batch extraction and quality control
plan_id: M3-02
milestone: 3
stage: extract
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-11-02
depends_on: [M2-04, M2-05]
course_reqs: []
proposal_refs: ["ADR-0005: few-shot extraction as preprocessing", "M2-05: versioned proposition schema and extraction audit"]
created: 2026-10-08
updated: 2026-10-17
---

# M3-02 LLM few-shot batch extraction and quality control

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

A fixed LLM, prompt, few-shot example set and schema generate traceable propositions for resolver and predictor inputs. Version the inference configuration, examples, cached outputs and quality audit for reproducible preprocessing.

## Requirement trace

- Supports reliable data preparation for the single outcome prediction task (ADR-0005). C3.1/C3.2 training evidence is provided by M3-03 and M3-04; C3.3 applicability is documented in M3-03.9.
- Use M2-05 proposition schema and B0/B1 checks. Extraction examples/audits and XBRL outcome labels have different roles.

## Current state (as of 2026-10-09)

- 145,546 rule-flagged candidates, 11,130 with revenue/gross-margin in_scope_metric in the current processed run. Counts are sentences, not claims; scope and coverage must be checked.
- M2-05 supplies the frozen prompt, `examples_v1` and the complete `ext_doc_v1` run; M2-04 and M2-05 supply no human audit or verification (ADR-0010 rejected 2026-10-17), so M3-02.2 starts from nothing. D5 supplies model/provider and separate batch-inference cap; D17 supplies the publication prefix.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-02.1 | Freeze extraction configuration: provider, immutable model version where available, release date, prompt, few-shot ids/hashes, schema, decoding settings and contemporaneous fiscal context builder. Document provider terms and runtime requirements | `src/extract/config/` + config manifest | none | todo |
| M3-02.2 | Independent extraction quality set, accession-disjoint from examples and prompt-development rows; hash it before comparing changes. Pre-2025 data for development; outcome-heldout data untouched until M4-02 | extraction audit manifest | people-hours | todo |
| M3-02.3 | Batch inference runner: structured output validation, bounded retries, idempotency and cache key containing source/input, prompt/example, model and schema hashes; record raw response, usage and errors. Cache ambiguous failures too; do not silently discard | `src/extract/run.py` + offline tests | none during implementation | todo |
| M3-02.4 | Run capped batch extraction over the agreed candidates (initially the 11,130 in-scope sentences); preserve accession/source offsets and create-only run ids. Validate mapping to fiscal periods, units and comparison bases; unresolved fields feed review/indeterminate handling | `extractions/<run_id>/propositions.jsonl`, errors, manifest | **[SIDE EFFECT]** API spend D5 and bucket write D17; approvals required | todo |
| M3-02.5 | Compare frozen few-shot preprocessing with zero-shot and B0/B1 on the independent audit: forward-looking status and hard fields, validity, review rate, by source type, intervals, cost and latency. Keep all prompt variants tested | `docs/experiments/ms3-extraction.md` | capped API calls if not cached | todo |
| M3-02.6 | Handoff: errors remaining, prompt/config selected, cache and manifest locations, integration with resolver audit. Freeze development choices before final outcome evaluation | README + run record | none | todo |

## Acceptance

- Every published proposition is tied to source text and extraction configuration; invalid/ambiguous rows have explicit reasons.
- No audit example is in the few-shot prompt. No later reported outcome is passed to extraction or used to choose held-out prompts.
- Offline tests exercise schema, cache identity, retry/error handling; counts/skips recorded. Batch calls and publication happen only under stated caps.
- Extraction improvement is measured as preprocessing quality, not claimed as a trained-model contribution.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Candidate scope captures the guidance needed for labels | inspect random non-candidate sentences; report sampling limitations and cost of expansion |
| 2 | Prompt/context reliably maps target fiscal periods | hard-field audit and resolver review sample |
| 3 | Provider quota and price fit D5 | measured tokens/cost from pilot; stop at cap |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D5 inference | provider/model, batching, cost cap | reuse validated MS2 configuration, separately cap full batch | separate token/call limits and cost cap |
| D17 outputs | separate extractions prefix; derived prefix | decision in ADR before publication | schema contract unchanged |

## Risks and fallbacks

- Provider drift: version every response/config, compare on development audit and publish a new run; keep earlier cache intact.
- Invalid inputs produce incorrect XBRL labels. Use review/indeterminate reasons and retain coverage counts.
- The first development label store can use resolver v0 and MS2 validated extractions; it need not wait for the full batch.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | juyuanjuyuan (team decision; agent session) | modify | Current state: M2-04/M2-05 closed without a human audit or verification of the extraction output (ADR-0010 rejected). Tasks unchanged: whether M3-02.2 and .5 keep an independent extraction quality set is for this plan's owner and audit. |
