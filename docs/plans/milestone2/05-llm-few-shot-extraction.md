---
title: LLM few-shot extraction and preprocessing quality
plan_id: M2-05
milestone: 2
stage: extract
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-04]
course_reqs: [C2.5]
proposal_refs: ["ADR-0005: LLM few-shot preprocessing", "ADR-0006: document-context extraction, LLM-drafted reviewed examples", "ADR-0010 (rejected 2026-10-17): no human verification of the run output", "ADR-0011: no extraction baselines", "architecture.md: proposition record for resolve and predict"]
created: 2026-10-08
updated: 2026-10-27
---

# M2-05 LLM few-shot extraction and preprocessing quality

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

An inference-only LLM reads a filing at document level (a whole 8-K release; a 10-K/10-Q MD&A in chunks) with LLM-drafted, human-reviewed few-shot examples (ADR-0006) and returns proposition schema v0 records grounded by exact quotes; a second LLM call verifies every chunk (keep / fix / drop, plus missed propositions). Nobody verifies the output (ADR-0010 rejected 2026-10-17) and the extractor has no model baseline (ADR-0011): the run is reported with automated checks only (shard checksums, schema validity, quote grounding, the verifier call's keep / fix / drop / added counts), and none of them is called accuracy. The project's outcome-prediction baseline is M2-09, a separate use of an ordinary LLM on structured claims.

## Requirement trace

- C2.5 preprocessing and experiment documentation; the initial outcome baseline and the unresolved meaning of course adaptation are specified in M2-09 and D1.
- MS2 course page re-read 2026-10-09: [course source](https://harvard-iacs.github.io/2026-AC215/milestone2/). It asks for baseline training/adaptation scripts but does not explicitly classify prompt/few-shot adaptation. M2-08.1 records the TF interpretation; M2-09 evaluates the outcome baseline.

## Current state (as of 2026-10-17)

- Plan `done` 2026-10-17 (owner longtimenos). `ext_doc_v1` is complete: 5 shards x 808 filings, 4,040 ok and 0 failed, 43,236 records, no duplicate `proposition_id` across shards. Each shard's records sha256 equals its manifest, and all shards share one config (`src/extract/config/extraction.yaml`, sha256 `5617e8a9...`), prompt, verifier prompt, `examples_v1` and model `claude-sonnet-5-5`. Registered as layer `extractions` in `data_versions.yaml`, digest `baf1e06d...` (PR 47, `docs/worklog/longtimenos/1016.md`).
- Automated counts from that check: the verifier call kept 39,164 records, added 3,254 and fixed 817 (1 unreviewed); 4,164 records are scorable against XBRL (`unscorable_reason` null: revenue 2,656, capex 1,235, gross margin 273). No person has checked any record (ADR-0010 rejected).
- Schema v0 is accepted (ADR-0004, 2026-10-17); the M2-06 resolver v0 (paranxia919) is built on the `ext_doc_v1` records.
- Not in this plan: the duplicate merge (`duplicate_of`) and the reaffirmation linker of ADR-0006, the next step named in the PR 47 handoff.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-05.1 | Freeze extraction evaluation protocol: T1-T3 plus target period, comparison, magnitude and basis accuracy; weighted candidate-frame metrics, accession-bootstrap intervals, schema validity and unscorable reasons. Prompt changes use the development part of the verification sample; the final part stays untouched (ADR-0010) | `docs/experiments/ms2-baselines.md` | none | **cut** 2026-10-17 (team decision): the protocol scored the run on the human verification sample, which is not done (ADR-0010 rejected) |
| M2-05.2 | Define/version proposition schema v0 with resolve/predict consumer review; changes remain contract changes. Keep source ids and model/prompt provenance | schema + interface ADR | none | done 2026-10-17: v0 + validator ([entry](../../worklog/longtimenos/1010.md), PR 23); ADR-0004 accepted by the team; `ext_doc_v1` is written in it and the M2-06 resolver reads it |
| M2-05.3 | B0 rules and B1 pretrained FinBERT-FLS plus rules as extraction baselines | - | none | **cut** 2026-10-15 (ADR-0011): the extractor is not a learned task and gets no model baseline; code remains unmerged on `longtimenos/extract-m2-05-baseline-models` |
| M2-05.4 | Few-shot LLM extraction at document level (ADR-0006): input = a whole 8-K release, or the 10-K/10-Q text `processed/` keeps (MD&A and safe harbor) in 80,000-character chunks with 3,000 overlap, plus the fiscal context known at t0; prompt = task + shared rules + the reviewed `examples_v1`; a verifier call per chunk (same model, same rules and examples) returns keep / fix / drop and missed propositions; every proposition carries an exact quote that code grounds to sentence ids. Version instruction, example ids, model, parameters, parser; record their sha256 in every output | `src/extract/run.py`, `config/extraction.yaml`, per-filing JSON, shard records + manifests under `extractions/<run_id>/` | **[SIDE EFFECT]** Claude plan usage per teammate; create-only upload approved per shard by the bucket owner | done 2026-10-16: `ext_doc_v1` complete, 4,040 / 4,040 filings ok, 43,236 records, layer digest `baf1e06d...` in `data_versions.yaml` ([entry](../../worklog/longtimenos/1016.md), PR 47). Shards: 1 and 2 longtimenos ([entry](../../worklog/longtimenos/1015.md), PRs 40 and 41; shard 2 filings 1-150 by juyuanjuyuan, [entry](../../worklog/juyuanjuyuan/1015.md), PR 35), 3 ewu18 ([entry](../../worklog/ewu18/1016.md), PR 38), 4 paranxia919 ([entry](../../worklog/paranxia919/1015.md), PR 44), 5 emilyyyliuu ([entry](../../worklog/emilyyyliuu/1016.md), PR 45) |
| M2-05.5 | Score the run on the human verification sample and the recall reads of M2-04.5/.10 (ADR-0010), development and final parts separately. Predictions and metrics record input/config hashes, code commit, model version, prompt/example hashes, tokens, time and cost. Cache by full input/config identity | JSONL + run record + score table | none | **cut** 2026-10-17 (team decision; ADR-0010 rejected): there is no verification sample or recall read to score against. The run record is the per-record `extractor` provenance and the shard manifests of M2-05.4 |
| M2-05.6 | Log every tested prompt and preprocessing method, including failures; planned next iteration addresses period, comparison, multi-number and GAAP errors | experiment log | none | **cut** 2026-10-17 (team decision): one frozen prompt was run; the whole-document trial and the 2-filing pilot are recorded in `docs/evidence/ms2/doc_level_trial.md`, `docs/worklog/longtimenos/1013.md` and `1015.md` |
| M2-05.7 | Error analysis with examples; use prompt/context/validation improvements as the next iteration in M3-02 | error report | none | **cut** 2026-10-17 (team decision): no human-verified errors to analyse (ADR-0010 rejected) |

## Acceptance

- Every shard of the run: all filings ok, the records sha256 equals the shard manifest, one config, prompt, examples and model across shards; the layer is registered in `data_versions.yaml`.
- Every record is validated against proposition schema v0 and carries an exact quote grounded to sentence ids and its provenance (model, prompt, examples, config and input sha256).
- Offline fixtures exercise parsing, schema checks, cache identity and provenance without API calls.
- Examples come from pre-2025 filings outside the seed set. Dates and fiscal context are from information available at t0.
- Reports give execution counts, schema validity and verifier-call counts and say that no person verified the output. Course adaptation interpretation is supported by the TF answer in M2-08.1.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The provider supports structured output and stable model identification | D5 documentation and 20-sentence dry run |
| 2 | Required context can be assembled without later filings | trace ten inputs to source accessions and fiscal metadata |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D1 course track/adaptation | TF accepts prompt-adapted outcome baseline; requires a fitted baseline | decided 2026-10-18: the TF accepts rule-based baselines on development plus the LLM baseline on the held-out test (ADR-0014) | no fitted outcome regression (M2-09.6 closed) |
| D5 | provider, model, extraction and prediction call caps | separate capped line items | decided 2026-10-27 for extraction (ADR-0017 A1-A4): the team's Claude school accounts through the CLI runner, the frozen `ext_doc_v1` configuration for added companies and new filings, up to $25 per added company and $40 per quarter for new filings at list price; outcome calls stay under ADR-0013/ADR-0015 |
| Schema freeze | v0 with consumer review; later version | decided 2026-10-17: v0 (ADR-0004 accepted) | resolver and predictor consume the same schema |

## Risks and fallbacks

- API unavailable in a clean sample run: replay versioned cached extraction artifacts; live calls only in an explicit credentialed profile.
- No verified rows exist (ADR-0010 rejected): report execution counts, schema validity and verifier-call counts only; do not call any of them accuracy.
- LLM output may be schema-valid yet semantically wrong; ambiguous propositions are flagged before resolution.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-13 | longtimenos (M2-04 owner; proposal, M2-05 owner TBD) | modify (proposed) | ADR-0006 (proposed): M2-05.4 input becomes a whole 8-K release or a 10-K/10-Q section chunk instead of a sentence with its neighbours; every proposition carries an exact quote mapped back to sentence ids (`src/extract/trial/ground.py`); few-shot examples come from `docs/annotation/examples.md` (M2-04.10); a merge step sets `duplicate_of`, a linker fills `reaffirmation.linked_proposition_ids`. Task text not changed until the M2-05 owner agrees. |
| 2026-10-15 | longtimenos (proposal; owner TBD) | modify (proposed) | Tooling for M2-05.4/.5: `src/extract/run.py` + `config/extraction.yaml` + `docs/extraction/shard_runbook.md`. The 4,040 in-scope filings are split into 5 shards (`data/extraction/shards_v1.json`), each run by one teammate through `claude -p` with model `claude-sonnet-5-5`, the same prompts (`prompts/extract_task_v1.md` + shared `rules_v1.md`), examples and output schema, followed by a verifier call per chunk (`prompts/verify_task_v1.md`: keep / fix / drop, plus missed propositions). Shards have named assignees; a usage-limit gate waits out plan windows and resumes. Outputs are grounded to sentence ids and carry provenance. `upload` is guarded by the bucket owner's `approved_by`. The real run waits for `status: frozen` (examples reviewed, prompt checked on the development audit). A pilot of 2 filings ran on 2026-10-15. Replaces the per-sentence input of the task text if ADR-0006 is accepted. |
| 2026-10-15 | ewu18 (team decision of 2026-10-14; M2-05 owner TBD, longtimenos ran the tooling) | modify | Task text replaced in place to match `ext_doc_v1` as frozen and run (document-level input, reviewed examples, verifier call; AGENTS.md section 9 rule 10): M2-05.4/.5, M2-05.1 wording, goal, current state, acceptance, assumptions and risks. Scoring moves from an audit set to the human verification sample (ADR-0010). Header unchanged. |
| 2026-10-15 | ewu18 (team decision of 2026-10-15) | modify | ADR-0011: only the predictor has baselines. M2-05.3 cut, the zero-shot variant removed from .4/.5, goal, current state, acceptance and assumption 2 replaced in place. Header unchanged. |
| 2026-10-17 | juyuanjuyuan (team decision; agent session) | modify | Plan closed as `done`; owner set to longtimenos (was TBD), who built the shard runner, ran shards 1 and 2 and checked the complete run. The team decided not to verify the extraction output (ADR-0010 rejected): .1, .5, .6 and .7 cut with reasons; .2 done (ADR-0004 accepted); .4 done (PR 47). Goal, current state, acceptance, assumption 2, the schema decision and one risk replaced in place (AGENTS.md section 9 rule 10). Header, MS2 index and roadmap rows synchronized. |
| 2026-10-17 | ewu18 (M2-09 owner; team decision) | modify | D1 row: M2-09 now delivers numeric baselines on development and a frozen LLM baseline scored in M4-02. |
| 2026-10-18 | ewu18 (M2-09 owner) | follow | D1 row updated: decided by the TF's answer (ADR-0014). |
| 2026-10-27 | juyuanjuyuan (team decision; agent session) | modify | D5 row: decided for extraction by ADR-0017 A1-A4 (accepted 2026-10-27). Tasks and status unchanged. |
