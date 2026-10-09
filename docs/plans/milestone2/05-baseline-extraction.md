---
title: Baseline extractors (rules, FinBERT-FLS, zero-shot LLM) measured against the seed labels
plan_id: M2-05
milestone: 2
stage: extract
status: in-progress
owner: longtimenos
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-04]
course_reqs: [C2.5]
proposal_refs: ["team proposal MS2: rule-based and zero-shot extraction baselines", "detailed proposal: required baselines (FinBERT-FLS + rules; zero-shot frontier LLM with the same schema)", "architecture.md: proposition record to be frozen as an ADR plus schema file when extract starts"]
created: 2026-10-08
updated: 2026-10-09
---

# M2-05 Baseline extraction

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
`src/extract/` exists as a container with three baselines that turn sentences into proposition records in one fixed schema: B0 the existing rule features, B1 FinBERT-FLS (+ rules), B2 a zero-shot LLM. All are scored on the same gold sentences with confidence intervals, logged as experiments, with an error analysis that states what the LoRA model (M3-02) must fix. One baseline is *adapted* (fine-tuned) to meet the course's "train or adapt a baseline".

## Requirement trace
- C2.5: baseline training/adaptation scripts; documentation of datasets, key hyperparameters and model versions; experiment logs with early results and the planned next iteration.
- Project: baselines 2 and 3 of the detailed proposal's Evaluation section; `skills/3-model-experiment.md` 3.1, 3.3, 3.5 (state hypothesis, baselines, data version, seeds).

## Current state (as of 2026-10-08)
- `src/extract/` does not exist. The proposition schema is only an illustrative JSON in the detailed proposal; `docs/architecture.md` says to freeze it "as an ADR plus a schema file when extract starts". That is task M2-05.2.
- Rule features already exist in `processed/` (`is_candidate_fls`, `in_scope_metric`, `pre_tier`, `direction_cue`, `horizon_kind`, `horizon_quarters_heuristic`, `numbers`, `hedge_proxy`). `docs/STATUS.md` caveat 10: heuristics, no human evaluation yet, "candidate generators, not labels".
- Gold labels: none yet (M2-04). The seed is rule-flagged only (see M2-04: recall cannot be estimated from it).
- Nothing in the repo uses a GPU, a transformer or an LLM API.
- Update 2026-10-09 (longtimenos): `src/extract/` exists. B0 and B1 run on the 500 seed sentences, 500/500 schema-valid each. B1 calls 260 of the 500 rule-flagged candidates forward-looking (52% agreement with B0) and rejects 71% of press-release sentences. Schema v0 and ADR-0004 are drafted. FinBERT-FLS has no license on its model card; the authors' repository is Apache-2.0. Nothing is scored yet (no gold).
- FinBERT-FLS is a public sentence classifier (specific FLS / non-specific FLS / not FLS) cited in the detailed proposal. Exact model id, licence and revision are not recorded: verify on the model card before use.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-05.1 | Evaluation protocol, written first. Tasks: T1 FLS vs not; T2 metric family; T3 direction. Metrics: precision / F1 per class, accuracy, schema validity rate. Pooled numbers are **re-weighted by stratum population** (weights from `seed_strata.json`); per-stratum numbers are also shown. 95% bootstrap intervals, resampling by accession. Baselines are never trained on the sentences they are scored on: anything fitted uses 5-fold CV grouped by accession | `docs/experiments/ms2-baselines.md` (protocol section) | none | done 2026-10-09: protocol in [`docs/experiments/ms2-baselines.md`](../../experiments/ms2-baselines.md) section 1, implemented in `src/extract/evaluate.py` (tested on synthetic labels); [`docs/worklog/longtimenos/1009.md`](../../worklog/longtimenos/1009.md) |
| M2-05.2 | Proposition schema v0 (JSON Schema) with the fields of the detailed proposal: cik, source, raw_span, metric, direction, target_period, comparison (type + base period), magnitude (op, value, unit, source stated/imputed), conditionality, hedge_strength, resolvability_tier, basis. Draft ADR "freeze proposition schema v0" | `src/extract/schema/proposition.schema.json`, `docs/decisions/ADR-NNNN-proposition-schema.md` (draft) | none; contract: consumers are resolve and predict, tag their owners | done 2026-10-09 (draft): `src/extract/schema/proposition.schema.json` v0, [ADR-0004](../../decisions/ADR-0004-proposition-schema-v0.md) `proposed`; consumers (resolve, predict) have no owner yet: the team agrees in the PR; [`docs/worklog/longtimenos/1009.md`](../../worklog/longtimenos/1009.md) |
| M2-05.3 | B0 and B1. B0 maps the existing `processed/` fields to the schema (the rule-based parser). B1 runs FinBERT-FLS on the same sentences as the FLS detector and uses the rule parser for the remaining fields ("FinBERT-FLS + rule-based proposition parsing"). Pin model id and revision; weights downloaded at build time or mounted, not committed | `src/extract/baselines/{rules,finbert_fls}.py` + tests with a 20-row fixture | model download (public, read-only) | done 2026-10-09: `src/extract/baselines/{rules,finbert_fls}.py`, model `yiyanghkust/finbert-fls` @ `443586dc`, tests on a 20-row fixture (`tests/extract/fixtures/seed_rows_20.jsonl`); [`docs/worklog/longtimenos/1009.md`](../../worklog/longtimenos/1009.md) |
| M2-05.4 | B2 zero-shot LLM: one prompt, the same schema via structured output, temperature 0, one call per sentence with the previous / next sentence as context, on the gold sentences (about 500). Record provider, model id, date, prompt hash, tokens, cost, and the rate of schema-valid outputs. **[SIDE EFFECT]** paid API calls; ask first (D5) with a stated cap | `src/extract/baselines/zeroshot_llm.py`, raw outputs cached by sentence id | API spend | todo |
| M2-05.5 | Run all baselines inside the `extract` container on the gold sentences; write `runs/<id>/predictions.jsonl` and `metrics.json`; every run records config, seed, data versions (processed run id, annotation export id), code commit, model versions, wall time | container + logs; the run record is part of `metrics.json` | none | in progress: `src/extract` container built and run on the 500 seed sentences 2026-10-09 (run `ext_20261009_docker`, 500/500 schema-valid); scoring waits for the M2-04 gold; compose wiring with M2-01; [`docs/worklog/longtimenos/1009.md`](../../worklog/longtimenos/1009.md) |
| M2-05.6 | Experiment log: one row per run (id, method, data versions, n, metrics with CIs, cost, date, commit); a separate "planned next iteration" section | `docs/experiments/ms2-baselines.md` | none | in progress: run log with 4 runs (counts and validity, no scores yet) in [`docs/experiments/ms2-baselines.md`](../../experiments/ms2-baselines.md); [`docs/worklog/longtimenos/1009.md`](../../worklog/longtimenos/1009.md) |
| M2-05.7 | Adapt a baseline: fine-tune the FinBERT-FLS head (or a small classifier on frozen embeddings) on the gold labels for T1 and T2, 5-fold CV grouped by accession, seeds fixed; document dataset, hyperparameters, model version. CPU-only is acceptable at this size | `src/extract/baselines/adapt_finbert.py`; rows in the log | none | todo |
| M2-05.8 | Error analysis: the five largest failure classes with 3 examples each (for example "range guidance without a direction word", `level_guidance_flag`: 2,051 sentences are tier 0 by the literal rule; non-GAAP; implicit horizons such as "second half"). For each: which component should fix it in M3-02 | section in the log; input to M3-02 | none | todo |

## Acceptance
- One table, same sentences, same metrics, four to five rows (B0, B1, B1+rules, B2, adapted B1) each with n and 95% intervals (precision-type metrics only; no recall, because the sample is rule-flagged).
- `uv run --project src/extract pytest tests/extract -q` passes offline (fixtures, no network, no API); quote the skipped count.
- Re-running the same command with the same seed reproduces B0/B1/adapted metrics within a stated tolerance (B2 is cached by sentence id; say so).
- Schema v0 validates the B0, B1 and B2 outputs; the validity rate is reported.
- The log names the next iteration and the cost.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | Gold labels exist for at least 300 sentences by 10-14 | M2-04 report |
| 2 | FinBERT-FLS loads and runs on CPU at about 500 sentences in minutes | try it on 20 sentences first; record the time |
| 3 | The model's licence allows our use and redistribution of results | read the model card; record it in the log |
| 4 | Candidate-FLS rule outputs in `sentences.parquet` can be joined to gold by `sent_id` | `sent_id` is the first 20 hex chars of a SHA-256 over cik, accession, char_start and char_end (`src/process/README.md`, Sentences) |
| 5 | A zero-shot LLM can return schema-valid JSON for most sentences | a 20-sentence dry run before the full call |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| D1 track | other-modalities (this plan); RAG | other-modalities | if the TF says RAG, this plan is replaced, not extended |
| D5 LLM spend | provider, model, cap | a small cap sized to about 500 calls plus a 20-call dry run; amount set by the budget owner | no bulk calls before the cap is written in the work log entry |
| Pretrained-LLM contamination | state it; restrict to post-release claims | state it for B2; extraction does not use outcomes, so the restriction matters mainly from M3-04 on | note kept in the log |
| Schema freeze | v0 now; wait for LoRA results | v0 now, versioned (`v0` -> `v1` is a contract change with an ADR) | resolve and predict can start against it |

## Risks and fallbacks
- Labels late: run B0/B1/B2 on the unlabelled sentences anyway (counts, validity rates, cost) and score when labels land; the course minimum (scripts, versions, hyperparameters, log) is still met.
- `torch` makes the image large. Fallback: keep `extract` out of the default `sample` profile; ship metrics and predictions as artifacts and run only the scoring step in compose (M2-01 risk).
- Tuning decisions made on the gold set contaminate the later numbers: gold is the only labelled set in MS2; say so, and in MS3 build a new untouched check set before claiming improvements.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-09 | longtimenos (owner) | modify | Claimed and started. Changes vs the plan: (1) B0's `is_forward_looking` is the rule flag, so on the rule-flagged seed set B0 says "yes" for every sentence; its T1 precision is the share of true FLS among candidates. (2) T2/T3 are scored on gold-forward-looking sentences only. (3) `torch`/`transformers` are an optional extra with CPU-only torch on Linux, so `make run` without B1 stays light. (4) B2 code is not written before D5. The image with the extra is 2.89 GB: keep `extract` out of the default `sample` profile (M2-01 risk), as this plan's fallback says. |
| | | | |
