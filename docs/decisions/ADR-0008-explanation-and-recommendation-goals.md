# ADR-0008: Explain each predicted probability with LLM + RAG (standard goal); a fine-tuned investment-recommendation LLM as the ultimate (stretch) goal

- Status: accepted 2026-11-12 (goal structure)
- Date: 2026-10-15
- Raised by: juyuanjuyuan (project owner, ADR-0005 owner), request of 2026-10-15; plans `docs/plans/milestone4/10-probability-explanation-rag.md` (M4-10) and `docs/plans/milestone5/09-investment-recommendation-llm-stretch.md` (M5-09)
- Decided by: juyuanjuyuan for the goal structure (core, standard, ultimate); longtimenos agreed on 2026-11-12 (`docs/worklog/longtimenos/1112.md`). D19-D22 of the roadmap register: D19 deferred (2026-11-12), D20 decided (ADR-0037), D21 decided (ADR-0009), D22 decided (ADR-0040)
- Numbering: ADR-0006 and ADR-0007 are taken by open PRs #28 and #31; D18 by PR #31

## Context

Until now the final deliverable has been the trained outcome predictor (ADR-0005): for a structured forward-looking claim it returns a numerical outcome, a conformal interval and the implied probability that the claim holds. Two gaps remain:

- A probability on its own is hard to read and hard to check. AGENTS.md section 5 asks that every verdict link to its source text. A probability with no reasons attached does not meet the same standard.
- The project owner wants a longer-term direction in which the probability becomes an input to an investment decision, together with the company's market data and the macro state.

Constraints the decision must keep:

- ADR-0005: outcome prediction is the only learned task, and LLM outputs are predictions, never labels.
- AGENTS.md section 5: point-in-time inputs (`t0` = EDGAR acceptance time); split by issue date with purge; pretrained LLMs are evaluated only on outcomes after their release; **"Not investment advice ... Say so wherever results are shown."** The team proposal says the same: "we only report the prediction results as references for the general users, and give no investment advice."
  (2026-10-17: the LLM evaluation rule is proposed to change from release date to documented pretraining cutoff in [ADR-0013](ADR-0013-llm-outcome-baseline-eligibility-and-models.md).)
- AGENTS.md section 6: a new data source (macro data), GPU/Vertex spend (fine-tuning), bulk LLM calls, licensing (CRSP is licensed, ADR-0003) and any use of the held-out set are ask-first.
- CRSP rows stay out of git, images, public artifacts, third-party requests and the app (ADR-0003). Only derived statistics are published.

## Options

1. **Status quo**: the predictor is the only deliverable. This is cheap, but the app shows numbers without reasons.
2. **Template explanation (no LLM)**: code fills a fixed sentence with the predictor's top drivers, the track record and the peer base rate. It is faithful by construction and cheap, but it cannot cite or summarize filing text.
3. **LLM + RAG explanation**: a pretrained LLM writes a short explanation. It works from retrieved point-in-time sources (filing passages accepted at or before `t0`, label-store rows resolved before `t0`, the predictor's attributions and calibration summary). It cites each source, and code validates it. No weights are trained, so ADR-0005's single learned task is unchanged. This adds LLM calls (cost, caps) and the risk of unfaithful or hindsight text.
4. **Fine-tune an LLM to write explanations**: rejected. There are no labels for a "good explanation", and it would add a learned task for little gain over option 3.
5. **Ultimate goal: a fine-tuned recommendation LLM.** Inputs at `t0` are the probability, the company's stock data up to `t0` and macro data published by `t0`. The output is an investment recommendation over a declared horizon. Labels come from the company's and the market's returns after the target period. This adds a second learned task, a new data source (macro), GPU spend and licence questions, and it conflicts with the "not investment advice" invariant as written.

## Decision

- **Core (unchanged):** the trained outcome predictor of ADR-0005 (M3-04, M4-01, M4-02).
- **Standard goal (added, required for the final deliverable):** option 3, with option 2 as its baseline and its fallback (plan M4-10, due with MS4). Conditions:
  - The probability, interval and every count in the response are copied by code from the predictor and the label store. The LLM text must not restate them differently, and validators enforce this.
  - Retrieval is point-in-time: only documents accepted at or before the claim's `t0`, only label-store rows resolved before `t0`, no `*_latest` values and no `raw/crsp/` rows.
  - Prompt, retrieval and validators are tuned on development claims only. Explanations for claims issued from 2025-01-01 are generated with the frozen configuration and only after M4-02 has run.
  - Explanations follow the product wording rules (not investment advice; a miss is not bad faith). Served explanations are precomputed and cached. On-request generation for user-entered claims is capped and falls back to the template.
  - Generator, embeddings, index and the call cap are decided in D19 (by 2026-11-10, before the API v2 freeze on 2026-11-17).
- **Ultimate goal (stretch, not required by 2026-12-11):** option 5 is planned as M5-09. Nothing in it runs until D20 (framing against AGENTS.md section 5), D21 (macro data source) and D22 (base model, compute, licence) are decided. It never takes time from a course-minimum task. It may continue after the course.
  - **Until D20 and a separate AGENTS.md change say otherwise, its output is a research signal reported as statistics and is not shown to users as advice.**
- ADR-0005 stays in force for the core and the standard goal. If M5-09's fine-tuning is approved, the D22 ADR records it as a second learned task, outside ADR-0005's scope.

## Consequences

- Easier: the app can show why a probability is what it is, with sources one click away. The design document and the showcase have an LLM component that is grounded and testable.
- Harder: MS4 gains a workstream while it already carries the frontend, CI and the held-out evaluation. LLM calls need their own cap. Explanation quality needs automated checks and a small human audit.
- Contracts: the API v2 contract (M4-05, frozen 2026-11-17) gains an `explanation` object. The new stage `src/explain/` (proposed) writes cached explanations under a D17 prefix. M5-09 would add `src/recommend/` (proposed) and `raw/macro/` (after D21).
- Plans updated in the same PR: roadmap (goals, MS4 and MS5 rows, critical path, scope tiers, D19-D22, cross-cutting rules, change log), the MS2/MS4/MS5 indexes, M4-05, M4-06, M4-08, M5-05 and M5-06. Also `docs/architecture.md`, `docs/requirements/README.md`, `docs/STATUS.md` and a pointer in ADR-0005.
- Wording: AGENTS.md is **not** changed by this ADR. The conflict between M5-09 and section 5 is recorded and left to D20.

## Rollback plan

- Standard goal: switch the served explanation to the template (option 2), which needs no LLM. Cached LLM explanations stay in their create-only prefix and are not served. The API field stays, and the template fills it.
- Ultimate goal: mark M5-09 `dropped` with the reason. Objects written under `raw/macro/` (if any) stay. Deleting them is a human's call (AGENTS.md section 5).
