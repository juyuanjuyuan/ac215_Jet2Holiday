# ADR-0049: D19, the explanation stack: BM25 in process, occlusion drivers, a Sonnet-then-Opus cascade, precomputed only

- Status: accepted 2026-11-30
- Date: 2026-11-30
- Raised by: paranxia919 (M4-10 owner), in `docs/worklog/paranxia919/1130.md` (entry "M4-10: LLM + RAG explanations")
- Decided by: paranxia919 (M4-10 owner) on 2026-11-30, building M4-10 for MS4 rather than moving it to MS5. The generator was chosen
  by the bake-off rule below, written in `src/explain/config/explain_v1.yaml` before the run.

## Context

- D19 (roadmap decision register) was deferred on 2026-11-12. With D19 open, the API ships only its own template explanation
  (ADR-0048 decision 4).
- The served predictor for live claims is B2p (`m401_B2p_frozen_20261123_r1`), a TabPFN v2 model. It has no tree members, so TreeSHAP
  (the plan's default for M4-10.3) does not apply.
- Every other served probability is the development base rate of the metric family, which has no drivers.

## Options

1. **Retrieval.** BM25 in process, or local sentence embeddings with an in-process index, or a hosted vector store. BM25 needs no model
   download, is deterministic and is rebuilt from `sentences.parquet` alone.
2. **Drivers.** Occlusion of input groups on the frozen B2p, permutation importance on development data, or no drivers.
3. **Generator.** Claude Sonnet 5.5 alone, Claude Opus 5.5 alone, a Sonnet draft edited by Opus, or a cascade (Sonnet, then Opus only
   when Sonnet's text fails a validator).
4. **On-request generation** for user-entered claims (M4-10.8): build now, or precomputed only.

## Decision

- **Retrieval:** BM25 in process, per company. The point-in-time filter is applied before ranking, and the term statistics come from the
  filtered set (`src/explain/index.py`).
- **Drivers:** occlusion on the frozen B2p (`src/explain/drivers.py`). Six input groups are each set to the context's typical value
  (median or mode per year, point and kind), and the change in p is recorded. A group is listed when it moves p by at least 0.02.
- **Generator:** the cascade `claude-sonnet-5-5` then `claude-opus-5-5`, run through `claude -p` at effort medium with a JSON schema. The
  rule was fixed before the bake-off:
  1. keep the strategies whose shipped texts all pass the validators and whose mean judge score is within 0.3 of the best;
  2. among them, take the fastest;
  3. a tie within 10 % goes to the one with fewer tokens.

  The rule picked the cascade for both prompt versions. The M4-10.6 ship rule then held: the cascade's mean faithfulness is not below
  the template's. See `docs/experiments/ms4-explanations.md`.
- **Models:** Opus 5.5 was released on 2026-09-22 and Sonnet 5.5 on 2026-09-28. Both have a June 2026 training-data cutoff.
- **On-request generation:** not built. M4-10.8 is cut for MS4, and a user-entered claim gets the API's template.
- **Call cap:** none set. The batch is run by the owner, and a usage limit stops it with exit 2, after which it resumes.

## Consequences

- The cached explanations are a file of `Explanation` objects (contract 1.4.0), one per claim with a shown probability. The API
  (M4-05.9, ewu18) serves one only when its probability block equals what the API shows now. Otherwise it falls back to its own
  template.
- Both LLMs' training data ends after every development claim's outcome, so they may know outcomes. Explanations get no verdict, and the
  `after_as_of` validator rejects hindsight phrasing and later years. That validator cannot show the model did not use what it
  remembers, and the report says so.
- A new serving run or label run makes the cache stale until `src/explain` is run again.

## Rollback plan

Stop serving the cached file. The API's own template explanation is already the fallback, so nothing else changes.
