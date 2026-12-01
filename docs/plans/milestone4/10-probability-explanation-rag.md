---
title: Explain each predicted probability with a retrieval-augmented LLM, grounded in point-in-time sources and cited
plan_id: M4-10
milestone: 4
stage: predict
status: done
owner: paranxia919
reviewers: []
internal_due: 2026-11-23
depends_on: [M3-01, M3-02, M3-04]
course_reqs: [C4.2]
proposal_refs: ["owner request 2026-10-15: LLM + RAG explanation of the generated probability as a standard goal (ADR-0008)", "AGENTS.md section 5: link every verdict to its source text; not investment advice; a miss is not bad faith", "detailed proposal: Application Mock Design (claim detail, live claim)"]
created: 2026-10-15
updated: 2026-12-01
---

# M4-10 Explain each predicted probability with LLM + RAG (standard goal)

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0008](../../decisions/ADR-0008-explanation-and-recommendation-goals.md) (accepted 2026-11-12), on top of [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Every probability the application shows comes with a short explanation, written by a pretrained LLM from retrieved point-in-time sources. The explanation covers four things:
- why the trained predictor gives this probability and interval for this claim;
- which inputs drove it;
- the company's track record and the peer base rate at `t0`;
- which filing passages support each statement.

Each statement carries a citation. The explanation never changes or restates the number differently, and it uses no information after `t0`. A deterministic template explanation is the baseline and the fallback. No weights are trained: the outcome predictor stays the only learned task (ADR-0005).

## Requirement trace

- Owner request of 2026-10-15: the final project goal is the trained prediction model **plus** an LLM + RAG explanation of the probability it generates (ADR-0008, standard goal).
- C4.2: extend the API and the frontend so the user interacts end to end with the model. The explanation is shown on the Claim detail and Live claim screens (M4-05.9, M4-06.10).
- AGENTS.md section 5: point-in-time (`t0` = EDGAR acceptance time); every verdict linked to its source text; not investment advice; a miss is not an accusation of bad faith; pretrained LLMs may know later outcomes. Section 6: bulk LLM calls are ask-first (D5/D19 cap). The held-out set is touched only after M4-02.
- `skills/3-model-experiment.md` 3.2 (leakage as tests) and 3.7 (no tuning on the test set). `skills/4-service-and-deploy.md` (versions in every response, loading/empty/error states).

## Current state (as of 2026-10-15)

- No explanation code, retrieval index or embedding model. `processed/proc_20261002_r2/` provides `sentences` (with filing acceptance times) and `filing_context` for retrieval. The label store (M3-01) and the predictor (M3-04) do not exist yet.
- The serving plans say serving has no mandatory live LLM call (`docs/STATUS.md`). This plan keeps that: served explanations are precomputed, and on-request generation is optional and capped.
- `raw/crsp/` (ADR-0003) is licensed and must not appear in an explanation. Market data is not part of this plan.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-10.1 | Explanation specification and JSON schema, fixed **before 2026-11-17** so it enters the API v2 freeze. **Contains:** the claim and its source link; probability, interval and threshold copied by code; the top drivers with sign; the track record (company x family x horizon, resolved before `t0`, with n) and the peer base rate with n; at most k cited passages (accession, sentence id); caveats (insufficient support, small n, the family's development calibration); the fixed notice. **Excludes:** information after `t0`, a recomputed number, buy/sell/hold language, an accusation of bad faith. Versions: predictor, prompt, LLM id and release date, index, processed run, label store. | `src/explain/README.md` + `src/explain/schema/explanation.schema.json` | none | done 2026-11-30: contract 1.4.0's `Explanation` (ADR-0048, PR #251, ewu18) is the schema; `src/explain/schema/explanation.schema.json` is generated from `docs/api/openapi.yaml` and a test keeps them equal ([entry](../../worklog/paranxia919/1201.md), PR #255) |
| M4-10.2 | Point-in-time retrieval corpus and index. **Sources:** the claim company's `processed/` sentences and `filing_context`; label-store rows (own company and peers) resolved before `t0`; the predictor's model card and development calibration summary. **Filter:** `cik` and `accepted_at <= t0`, applied **before** ranking. **Excluded:** `raw/crsp/`, held-out outcomes and `*_latest` values. **Index:** chunk = sentence plus neighbours; embedding model and index type per D19; keyed by processed run id and label-store version; rebuildable from versioned inputs. | `src/explain/index.py` + leakage tests | embedding calls under the D19 cap if hosted | done 2026-11-30: BM25 in process per company (ADR-0049), 82,186 passages for 16,446 claims; the filter (day before `t0` or own filing, never the claim sentence) is applied before ranking and the term statistics come from the filtered set. The track record and base rate are copied by code from the label store (resolved before `as_of`), not retrieved. Leakage tests in `tests/explain/` ([entry](../../worklog/paranxia919/1201.md), PR #255) |
| M4-10.3 | Driver attribution from the exported M3-04 artifact: TreeSHAP for gradient boosting, or coefficient x value for linear models, computed in `src/explain/`. This needs no change to the predictor's output contract. If D8 picks a model without a cheap attribution method, use permutation importance on development data or leave drivers out and say so. | `src/explain/drivers.py` + tests | none | done 2026-12-01: B2p is TabPFN, so occlusion of six input groups on the frozen bundle (ADR-0049); 327 snapshots, 660 of 1,962 group effects listed (at least 0.02); gap to the served p at most 0.0086 ([entry](../../worklog/paranxia919/1201.md), PR #255) |
| M4-10.4 | Template explanation (baseline and fallback): code fills a fixed text from the drivers, track record, base rate and caveats. It is deterministic and needs no LLM. | `src/explain/template.py` | none | done 2026-11-30: `template.py`; the fallback of 1 claim in the batch ([entry](../../worklog/paranxia919/1201.md), PR #255) |
| M4-10.5 | LLM generator and validators. **Generator:** versioned prompt with team-written examples on development claims only; temperature 0; structured output. **Validators:** every number in the text equals an input number within rounding; every citation is in the retrieved set; no date or document after `t0`; no advice phrasing outside quoted source text. A failure triggers one regeneration, then the template. **Cache key:** claim id, predictor, prompt, LLM, index. | `src/explain/generate.py`, `validate.py` | API calls under the D19 cap | done 2026-11-30: prompts v1 and v2, `claude -p` with a JSON schema; validators for numbers, citations, `after_as_of`, advice, bad faith and length; a failure goes to Opus, then the template. Cache key in `versions` ([entry](../../worklog/paranxia919/1201.md), PR #255) |
| M4-10.6 | Evaluation on development claims. **Automated, on every generated explanation:** number fidelity, citation validity, temporal validity, driver agreement in sign with M4-10.3, fallback rate, length. **Human audit:** 40 claims stratified by family, tier and probability bin; two raters; rubric on faithfulness to inputs, support by cited text, clarity, wording rule; agreement reported. **Arms:** LLM + RAG vs template vs LLM without retrieval. **Ship rule, written before the audit:** LLM + RAG ships if its faithfulness score is not below the template's and its post-fallback automated checks are 100%; otherwise the template ships and the report says why. | `docs/experiments/ms4-explanations.md` | API calls under the D19 cap; people-hours | done 2026-12-01: `docs/experiments/ms4-explanations.md`. Arms on 30 claims: the cascade's faithfulness 4.60 against 3.20 for the template and 2.60 without retrieval, so LLM + RAG ships by the pre-written rule. Opus judge (bias stated). The two-rater human audit is cut (team decision) ([entry](../../worklog/paranxia919/1201.md), PR #255) |
| M4-10.7 | Batch generation for served claims: development and live claims after the configuration freeze on 2026-11-23, with the predictor; claims issued from 2025-01-01 only after M4-02 has run, with the frozen configuration and no further tuning. Re-run after M5-04 rescoring for new claims. | cached explanations in the serving snapshot | **[SIDE EFFECT]** LLM calls under the D19 cap; publication under D17 | done 2026-12-01: 16,446 explanations for `labels_20261126_r5` / `serving_20261126_r2` (15,844 base rate, 602 B2p dynamic; 16,445 LLM, 1 template); `run.py check` 0 errors; no held-out claim; generated after the M4-02 access log. A new serving or label run (M5-04) needs a rerun ([entry](../../worklog/paranxia919/1201.md), PR #255) |
| M4-10.8 | Optional: on-request explanation for a claim the user enters on the Live claim screen. It is served by a separate call, so `POST /v1/predict` never waits on an LLM; per-request and daily caps, a timeout, and the template on failure. Cut first. | `src/explain/` + M4-05.9 endpoint | **[SIDE EFFECT]** capped API calls in production | cut 2026-11-30 (ADR-0049): precomputed only; a user-entered claim gets the API's template |
| M4-10.9 | Offline tests with a fake LLM client and a small fixture index: temporal filter, CRSP exclusion, validators, regeneration and fallback, cache keys, schema validity; included in the CI coverage set (M4-07) | `tests/explain/` | none | done 2026-11-30: 30 offline tests with a fake LLM client and a fixture corpus; `explain` is in the CI matrix ([entry](../../worklog/paranxia919/1201.md), PR #255) |

## Acceptance

- `src/explain/schema/explanation.schema.json` is committed before 2026-11-17, and the API v2 contract (M4-05.2) includes it.
- `uv run --project src/explain pytest tests/explain -q`: counts and skips quoted. The leakage tests (no retrieved document with `accepted_at > t0`; no `raw/crsp/` path; no label-store row resolved at or after `t0`) pass.
- `docs/experiments/ms4-explanations.md`: automated check rates on all generated explanations, the three arms, the ship decision by the pre-written rule, n and the LLM id with its release date.
- Every served probability has a cached explanation or a visibly labelled template explanation. The number in the response is the predictor's, byte for byte.
- No explanation for a claim issued from 2025-01-01 exists before the M4-02 access-log entry.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The D8 predictor admits per-claim attributions | M3-04 artifact and model card; TreeSHAP on 10 development claims |
| 2 | Retrieval finds relevant passages for the claim | recall@k on 20 development claims, hand-checked |
| 3 | The LLM does not leak hindsight (later results it remembers) into explanations of past claims | temporal validator plus the audit's "mentions information after `t0`" item; count and report |
| 4 | Cost fits the cap | claims to explain x tokens per explanation (measured on 20 claims) vs the D19 cap |
| 5 | Course staff accept the explanation as part of the model interaction on the Live claim screen | ask the TF (M4-09.1) |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D19 (the whole stack) | decided 2026-11-30 (ADR-0049) | BM25 in process; occlusion drivers on B2p; the cascade `claude-sonnet-5-5` then `claude-opus-5-5`, picked by the bake-off rule; precomputed only | no embedding model and no new cloud resource; the generators' June 2026 cutoff is after every development outcome, so hindsight is checked by the validators and stated |
| On-request generation | decided 2026-11-30 (ADR-0049) | precomputed only; M4-10.8 cut | a user-entered claim shows the API's template |
| Human audit | cut (team decision) | none | no human faithfulness score; the report says so |
| Code location (D15 rule) | `src/explain/` own stage; inside `src/predict/` | `src/explain/` | keeps LLM dependencies out of the predictor image |

## Risks and fallbacks

- **Plausible but unfaithful text.** Numbers and drivers come from code, validators check the text, and the template is always available.
- **Hindsight.** A pretrained LLM may know what the company later reported. Retrieval is point-in-time, but memory is not: validate, audit and report it, and prefer explanations of claims after the model's release when quoting quality numbers.
- **Read as advice.** The fixed notice, the advice-phrase check and the wording review (M4-06.9) all apply.
- **Schedule.** MS4 already carries the frontend, CI and the held-out evaluation. Cut M4-10.8 first, then the "without retrieval" arm. If the LLM path is late, ship the template explanation for MS4 and finish LLM + RAG in MS5. The standard goal is then met at MS5.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, agent session) | modify (new plan) | Plan created for the standard goal (ADR-0008, proposed). Status `proposed`, owner TBD; D19 open. M4-05 now depends on this plan (explanation fields in the API v2 freeze). |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to paranxia919 by the team's MS4 split of 2026-11-12 (was TBD). |
| 2026-11-12 | longtimenos (team decisions; agent session) | modify | D19 deferred by the team: a Decisions row says M4-10 waits and the template explanation is the MS4 fallback. Tasks, status, owner, dates and dependencies unchanged. |
| 2026-12-01 | paranxia919 (owner; agent session) | follow | D19 decided (ADR-0049). Tasks .1-.7 and .9 `done`, .8 `cut`; the human audit cut; drivers by occlusion because B2p is TabPFN (.3's fallback clause). Status `done`. [`docs/worklog/paranxia919/1201.md`](../../worklog/paranxia919/1201.md), PR #255. |
