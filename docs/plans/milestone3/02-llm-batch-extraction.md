---
title: LLM few-shot batch extraction and quality control
plan_id: M3-02
milestone: 3
stage: extract
status: proposed
owner: paranxia919
reviewers: []
internal_due: 2026-11-02
depends_on: [M2-04, M2-05]
course_reqs: []
proposal_refs: ["ADR-0005: few-shot extraction as preprocessing", "M2-05: versioned proposition schema and extraction audit"]
created: 2026-10-08
updated: 2026-10-29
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
- M2-05 supplies the frozen prompt, `examples_v1` and the complete `ext_doc_v1` run; M2-04 and M2-05 supply no human audit or verification (ADR-0010 rejected 2026-10-17), so M3-02.2 starts from nothing. ADR-0017 (accepted 2026-10-27) decides D5 for added companies and new filings (A1-A4: the team's Claude school accounts through the CLI runner, split by company claims like the `ext_doc_v1` shards, the frozen `ext_doc_v1` configuration, $25 per added company and $40 per quarter at list price; a re-extraction of every company is approved separately) and D17 (`extractions/<run_id>/`, C2).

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
| D5 inference | provider/model, batching, cost cap | decided 2026-10-27 (ADR-0017 A1-A4): the frozen `ext_doc_v1` configuration on the team's Claude school accounts, split by company claims (each claimant's own accounts and agent); a change of model, prompt, examples or runner is a new run id, compared first on the same sample | caps at list price: $25 per added company, $40 per quarter for new filings; a full re-extraction is approved separately |
| D17 outputs | separate extractions prefix; derived prefix | decided 2026-10-27: separate `extractions/` prefix (ADR-0017 C2) | schema contract unchanged; create-only writes by the pipeline approved in advance (C1) |

## Risks and fallbacks

- Provider drift: version every response/config, compare on development audit and publish a new run; keep earlier cache intact.
- Invalid inputs produce incorrect XBRL labels. Use review/indeterminate reasons and retain coverage counts.
- The first development label store can use resolver v0 and MS2 validated extractions; it need not wait for the full batch.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | juyuanjuyuan (team decision; agent session) | modify | Current state: M2-04/M2-05 closed without a human audit or verification of the extraction output (ADR-0010 rejected). Tasks unchanged: whether M3-02.2 and .5 keep an independent extraction quality set is for this plan's owner and audit. |
| 2026-10-27 | juyuanjuyuan (team decision; agent session) | modify | Current state and the D5 and D17 rows: decided by ADR-0017 (accepted 2026-10-27; A1 revised by the owner 2026-10-28 to company claims like the `ext_doc_v1` shards). Tasks unchanged; M3-02.4 over existing filings still needs its own approval (A2). |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | follow | Owner assigned by the team: paranxia919. Tasks, dates and dependencies unchanged; status stays `proposed` until the plan is audited. |
