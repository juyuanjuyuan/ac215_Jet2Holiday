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
proposal_refs: ["ADR-0005: LLM few-shot preprocessing", "ADR-0006: document-context extraction, LLM-drafted reviewed examples", "ADR-0010: human verification of the run output", "ADR-0011: no extraction baselines", "architecture.md: proposition record for resolve and predict"]
created: 2026-10-08
updated: 2026-10-15
---

# M2-05 LLM few-shot extraction and preprocessing quality

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

An inference-only LLM reads a filing at document level (a whole 8-K release; a 10-K/10-Q MD&A in chunks) with LLM-drafted, human-reviewed few-shot examples (ADR-0006) and returns proposition schema v0 records grounded by exact quotes; a second LLM call verifies every chunk (keep / fix / drop, plus missed propositions). Humans verify a sample of the output (ADR-0010); that is the run's quality number. The extractor has no model baseline (ADR-0011). The project's outcome-prediction baseline is M2-09, a separate use of an ordinary LLM on structured claims.

## Requirement trace

- C2.5 preprocessing and experiment documentation; the initial outcome baseline and the unresolved meaning of course adaptation are specified in M2-09 and D1.
- MS2 course page re-read 2026-10-09: [course source](https://harvard-iacs.github.io/2026-AC215/milestone2/). It asks for baseline training/adaptation scripts but does not explicitly classify prompt/few-shot adaptation. M2-08.1 records the TF interpretation; M2-09 evaluates the outcome baseline.

## Current state (as of 2026-10-15)

- `src/extract/run.py` + `config/extraction.yaml` + `docs/extraction/shard_runbook.md` are on main (PR 32). Run `ext_doc_v1` is frozen (config, `rules_v1`, `extract_task_v1`, `verify_task_v1`, 13 examples of `examples_v1`, model `claude-sonnet-5-5` through each teammate's Claude Code login, 5 shards x 808 filings).
- Shard 1 is run and uploaded to `extractions/ext_doc_v1/shard_1/` (808 filings, 9,098 records; `docs/worklog/longtimenos/1015.md`); shards 2, 3 and 4 are running (entries in each runner's `docs/worklog/<handle>/1015.md`, on the shard branches until their PRs merge); shard 5 not started.
- The config was frozen without the development-audit prompt check it planned; the first quality number for the run comes from the verification sample of M2-04.5 (ADR-0010), not from an audit set.
- B0/B1 (M2-05.3) were cut on 2026-10-15 (ADR-0011); their code stays on the unmerged branch `longtimenos/extract-m2-05-baseline-models`.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-05.1 | Freeze extraction evaluation protocol: T1-T3 plus target period, comparison, magnitude and basis accuracy; weighted candidate-frame metrics, accession-bootstrap intervals, schema validity and unscorable reasons. Prompt changes use the development part of the verification sample; the final part stays untouched (ADR-0010) | `docs/experiments/ms2-baselines.md` | none | todo |
| M2-05.2 | Define/version proposition schema v0 with resolve/predict consumer review; changes remain contract changes. Keep source ids and model/prompt provenance | schema + interface ADR | none | in review: v0 + ADR-0004 (proposed) re-landed with few-shot provenance fields ([entry](../../worklog/longtimenos/1010.md), PR 23); `done` when the consumers or the team agree |
| M2-05.3 | B0 rules and B1 pretrained FinBERT-FLS plus rules as extraction baselines | - | none | **cut** 2026-10-15 (ADR-0011): the extractor is not a learned task and gets no model baseline; code remains unmerged on `longtimenos/extract-m2-05-baseline-models` |
| M2-05.4 | Few-shot LLM extraction at document level (ADR-0006): input = a whole 8-K release, or the 10-K/10-Q text `processed/` keeps (MD&A and safe harbor) in 80,000-character chunks with 3,000 overlap, plus the fiscal context known at t0; prompt = task + shared rules + the reviewed `examples_v1`; a verifier call per chunk (same model, same rules and examples) returns keep / fix / drop and missed propositions; every proposition carries an exact quote that code grounds to sentence ids. Version instruction, example ids, model, parameters, parser; record their sha256 in every output. No zero-shot variant (ADR-0011) | `src/extract/run.py`, `config/extraction.yaml`, per-filing JSON, shard records + manifests under `extractions/<run_id>/` | **[SIDE EFFECT]** Claude plan usage per teammate; create-only upload approved per shard by the bucket owner | in progress: `ext_doc_v1` frozen 2026-10-15; shard 1 uploaded, shards 2-4 running ([entry](../../worklog/longtimenos/1015.md), PR 32) |
| M2-05.5 | Score the run on the human verification sample and the recall reads of M2-04.5/.10 (ADR-0010), development and final parts separately. Predictions and metrics record input/config hashes, code commit, model version, prompt/example hashes, tokens, time and cost. Cache by full input/config identity | JSONL + run record + score table | none | todo (waits for the verified rows) |
| M2-05.6 | Log every tested prompt and preprocessing method, including failures; planned next iteration addresses period, comparison, multi-number and GAAP errors | experiment log | none | todo |
| M2-05.7 | Error analysis with examples; use prompt/context/validation improvements as the next iteration in M3-02 | error report | none | todo |

## Acceptance

- The run is scored on the verification sample with actual n, agreement with human verification per field, and schema validity, development and final parts separately.
- Offline fixtures exercise parsing, schema checks, cache identity and provenance without API calls.
- Example ids are disjoint by accession from verified ids. Dates and fiscal context are from information available at t0.
- Record real implementation and verification evidence in the work log. Course adaptation interpretation is supported by the TF answer in M2-08.1.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The provider supports structured output and stable model identification | D5 documentation and 20-sentence dry run |
| 2 | The reviewed examples cover the hard fields the verification sample finds wrong most often | error categories in the verification report; if one field dominates, revise `examples_v2` (no zero-shot comparison: ADR-0011) |
| 3 | Required context can be assembled without later filings | trace ten inputs to source accessions and fiscal metadata |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D1 course track/adaptation | TF accepts prompt-adapted outcome baseline; requires a fitted baseline | ask in M2-08.1; M2-09 implements the initial LLM baseline | M2-09.6 provides fitted outcome regression if required |
| D5 | provider, model, extraction and prediction call caps | separate capped line items | no bulk calls before approval |
| Schema freeze | v0 with consumer review; later version | v0 | resolver and predictor consume the same reviewed schema |

## Risks and fallbacks

- API unavailable in a clean sample run: replay versioned cached extraction artifacts; live calls only in an explicit credentialed profile.
- No verified rows yet: report execution counts, validity and verifier-call agreement only; do not fabricate accuracy.
- LLM output may be schema-valid yet semantically wrong; ambiguous propositions are flagged before resolution.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-13 | longtimenos (M2-04 owner; proposal, M2-05 owner TBD) | modify (proposed) | ADR-0006 (proposed): M2-05.4 input becomes a whole 8-K release or a 10-K/10-Q section chunk instead of a sentence with its neighbours; every proposition carries an exact quote mapped back to sentence ids (`src/extract/trial/ground.py`); few-shot examples come from `docs/annotation/examples.md` (M2-04.10); a merge step sets `duplicate_of`, a linker fills `reaffirmation.linked_proposition_ids`. Task text not changed until the M2-05 owner agrees. |
| 2026-10-15 | longtimenos (proposal; owner TBD) | modify (proposed) | Tooling for M2-05.4/.5: `src/extract/run.py` + `config/extraction.yaml` + `docs/extraction/shard_runbook.md`. The 4,040 in-scope filings are split into 5 shards (`data/extraction/shards_v1.json`), each run by one teammate through `claude -p` with model `claude-sonnet-5-5`, the same prompts (`prompts/extract_task_v1.md` + shared `rules_v1.md`), examples and output schema, followed by a verifier call per chunk (`prompts/verify_task_v1.md`: keep / fix / drop, plus missed propositions). Shards have named assignees; a usage-limit gate waits out plan windows and resumes. Outputs are grounded to sentence ids and carry provenance. `upload` is guarded by the bucket owner's `approved_by`. The real run waits for `status: frozen` (examples reviewed, prompt checked on the development audit). A pilot of 2 filings ran on 2026-10-15. Replaces the per-sentence input of the task text if ADR-0006 is accepted. |
| 2026-10-15 | ewu18 (team decision of 2026-10-14; M2-05 owner TBD, longtimenos ran the tooling) | modify | Task text replaced in place to match `ext_doc_v1` as frozen and run (document-level input, reviewed examples, verifier call; AGENTS.md section 9 rule 10): M2-05.4/.5, M2-05.1 wording, goal, current state, acceptance, assumptions and risks. Scoring moves from an audit set to the human verification sample (ADR-0010). Header unchanged. |
| 2026-10-15 | ewu18 (team decision of 2026-10-15) | modify | ADR-0011: only the predictor has baselines. M2-05.3 cut, the zero-shot variant removed from .4/.5, goal, current state, acceptance and assumption 2 replaced in place. Header unchanged. |
