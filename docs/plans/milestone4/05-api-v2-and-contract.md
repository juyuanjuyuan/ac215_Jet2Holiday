---
title: API v2 - the data every screen needs, a frozen contract and contract tests
plan_id: M4-05
milestone: 4
stage: api
status: done
owner: ewu18
reviewers: []
internal_due: 2026-11-24
depends_on: [M3-05, M3-04, M4-10, M4-11, M4-12, M4-13]
course_reqs: [C4.2]
proposal_refs: ["detailed proposal: five screens", "skills/4-service-and-deploy.md 4.1", "ADR-0008 (proposed): explanation of each probability"]
created: 2026-10-08
updated: 2026-12-03
---

# M4-05 API v2 and contract

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

The API serves every field the five screens need, the OpenAPI contract is frozen on 2026-11-17 so the frontend and the tests can be built against it, and contract tests keep the code and the document in agreement. The service still starts with one command and needs no manual configuration.

## Requirement trace

- C4.2 "extend or refine the MS3 API as needed"; C4.1 needs an API contract summary; C4.4 needs tests with coverage on API code.
- `skills/4-service-and-deploy.md` 4.1 (read-only, versions in every response, links to source filing and sentence, no single company score, open-claim fields, unscorable claims returned with reasons, uniform shapes and errors, `/health`).

## Current state (as of 2026-12-03)

- Served: contract 1.4.0 (every addition the five screens need; PR #251, merged 2026-11-30), first on Cloud Run revision
  `claimledger-api-00019-baz` (`docs/evidence/ms4/api_1_4_0/`), since the weekly rerun of 2026-11-30 on `claimledger-api-00021-zif`
  (`serving_20261130_r1`, code `a7875290`, without PR #263). ADR-0048 is `accepted` (2026-11-30, emilyyyliuu and
  juyuanjuyuan); the frozen contract is tagged `api-contract-v2` (M4-05.2).
- Closed 2026-12-03: every task `done` except M4-05.9, `cut` and moved to M5-01.8 (serve M4-10's explanations in the deployed
  app). Until then the live revision serves the template explanation.
- Screens and the data they need (to be turned into endpoints in M4-05.1):

| Screen | Question | Data |
|---|---|---|
| Company ledger | Does this management do what it says? | claims timeline per company x metric family x horizon, verdicts, peer base rate, n, interval |
| Claim detail | Why was this claim scored this way? | source text and offsets, proposition, later-reported figure and fact accession, verdict and reason, links; the explanation of the probability predicted at `t0` (M4-10) with its citations |
| Live claim | What later financial result is predicted, and would it meet the claim? | numerical prediction/quantiles, declared target/transform, unit and period, interval against the asserted threshold, supported probability or "insufficient support", model/data/extraction versions; the explanation (cached, or requested separately for a user-entered claim) |
| Calibration | How accurate are the numerical predictions and their uncertainty? | MAE/pinball, coverage/width by year and family; probability reliability/Brier only where supported; common-set comparison with numerical and ordinary-LLM baselines |
| Resolvability ladder | What can and can't be checked? | fulfillment by tier, share not falsifiable, selection-corrected table (M4-03) |

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-05.1 | Map screens to endpoints; add `GET /v1/calibration`, `GET /v1/ladder`, `GET /v1/companies/{cik}/peers`, claim search and filters; extend `POST /v1/predict`; version bump to v2 only if v1 clients break (otherwise additive) | `docs/api/openapi.yaml` v2 | none | done ([entry](../../worklog/ewu18/1129.md), PR #251): contract 1.4.0 in `docs/api/openapi.yaml` (ADR-0048); `/v1` kept, every change additive |
| M4-05.2 | **Freeze the contract on Tue 2026-11-17** (ADR); after the freeze, changes are additive and announced in the PR to the frontend owner | ADR + tag `api-contract-v2` | none | done ([entry](../../worklog/ewu18/1130.md), PR #229, PR #251, PR #259): ADR-0048 accepted 2026-11-30 by emilyyyliuu and juyuanjuyuan; tag `api-contract-v2` at `7770df77` |
| M4-05.3 | Implement the new endpoints from the serving snapshot (labels, predictions, calibration and ladder tables precomputed by the pipeline); pagination, filters, caching headers only where static; input validation; rate limiting at the service level; CORS from config | `src/api/` | none | done ([entry](../../worklog/ewu18/1129.md), PR #251): every 1.4.0 route and claim block in `src/api/`, from the serving bundle; validation, paging and filters; CORS from config (unchanged) |
| M4-05.4 | Precompute calibration and ladder tables in the pipeline (M3-03) and read them in the API; do not compute statistics at request time | pipeline step + files in the serving snapshot | none | done ([entry](../../worklog/ewu18/1129.md), PR #251): `ladder.json` and `calibration.json` built by `bundle.py` (`src/api/tables.py`); the selection rows are M4-03's committed estimates (`docs/evidence/ms4/m4-03_selection/`, PR #249) when present ([entry](../../worklog/ewu18/1201.md)), else `unavailable` |
| M4-05.5 | Contract tests: every response in the examples validates against the OpenAPI file; every endpoint in the file is covered by at least one test; a test fails if a response lacks `data_version` / `model_version` | `tests/api/test_contract.py` | none | done ([entry](../../worklog/ewu18/1129.md), PR #251): `test_contract.py` covers every path (sample mode) and `test_contract_1_4.py` every new route on a bundle |
| M4-05.6 | Unit and integration tests for the new logic; coverage target for `src/api` stated in M4-07 (>= 50% is what the MS4 course page requires; the 70% target belongs to MS5, M5-02.2) | `tests/api/` | none | done ([entry](../../worklog/ewu18/1129.md), PR #251): 358 tests; `src/api` coverage 97% |
| M4-05.7 | No-secrets and no-text-in-logs test for the new endpoints; structured error test | tests | none | done ([entry](../../worklog/ewu18/1129.md), PR #251): `test_contract_1_4.py` checks the new routes' log lines (no text, no query values) and error shape |
| M4-05.8 | Update `docs/api/README.md` with request / response examples (copied from tests so they cannot rot) | doc | none | done ([entry](../../worklog/ewu18/1124.md), PR #228) |
| M4-05.9 | Serve the M4-10 explanation object (`src/explain/schema/explanation.schema.json`) and include it in the 11-17 freeze. **Cached** explanations come from the serving snapshot on claim detail and live-claim responses. **User-entered claims:** a separate call returns the explanation when ready, so `POST /v1/predict` never waits on an LLM; this call is optional (M4-10.8). **Unavailable:** a typed body with the reason. The template fallback is labelled. Contract tests cover cached, template and unavailable | OpenAPI + `src/api/` + tests | none here (the on-request LLM calls are capped in M4-10.8) | cut ([entry](../../worklog/ewu18/1203.md), 2026-12-03): moved to M5-01.8. The API code is on `main` (PR #263, [entry](../../worklog/ewu18/1130.md) "M4-05.9") and M4-10's explanations are published, but no revision serves them yet; the course's MS4 asks for no cloud deployment |

M4-05.1/.3/.5 must keep `prediction` outputs distinct from `actual` first-reported XBRL results, including declared target transformation/unit and missing-result reasons. Open-claim requests contain structured claims and t0 history only; later actuals are available on resolved claim detail, not as prediction inputs. Numerical evaluation tables and calibration summaries are precomputed, versioned and use declared common comparison sets. Extraction is offline few-shot preprocessing (ADR-0005).

## Acceptance

- OpenAPI v2 committed; contract tests pass; all five screens can be rendered from the documented endpoints without a frontend-side computation of any statistic.
- `uv run --project src/api pytest tests/api -q --cov=src/api`: counts, coverage and skips quoted.
- `curl` of each new endpoint against the compose stack returns the documented shape.
- Contract examples show a numerical forecast with its unit/period and a separate later XBRL actual; unsupported probability metrics are explicitly unavailable.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The calibration and ladder tables exist in the label / prediction outputs | M3-04.6, M4-03 outputs; if not, the screens show "not yet available" with the reason |
| 2 | The frontend owner can build against a frozen contract on 11-17 | audit meeting |
| 3 | Peer groups are defined (M3-05 assumption 3) | ADR from M3-05 |
| 4 | Response sizes stay small (ledger for one company is hundreds of claims at most) | measure on the full label store |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Freeze date | 11-17; later | 11-17 | later freeze delays the frontend and tests. Decided: 11-17 passed without a freeze; ADR-0048 (accepted 2026-11-30) freezes every addition the five screens need as 1.4.0, with typed `unavailable` blocks where a producer has not run |
| Additive vs `/v2` | additive under `/v1` unless breaking | additive | simpler for clients |
| Where statistics are computed | precomputed in the pipeline; at request time | precomputed | reproducible and testable; the API stays read-only |
| Streaming for the live claim | no; yes | no (no chat UI) | the course's streaming example is for LLM chat teams |

## Risks and fallbacks

- Missing upstream tables (calibration, ladder): the endpoint returns a typed "unavailable" body, and the screen shows it; do not fake numbers.
- Contract churn after the freeze costs the frontend days: additive-only after 11-17.
- Statistics served without their caveats: every response that carries a rate includes n, interval and the assumption note.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, agent session) | modify | Standard goal added (ADR-0008, proposed). New task M4-05.9 serves the M4-10 explanation; `depends_on` gains M4-10 so the explanation schema is fixed before the 11-17 freeze. Claim detail and Live claim rows list the explanation. Status unchanged. |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to ewu18 by the team's MS4 split of 2026-11-12 (was TBD). Depends on M4-11 (dynamic probability fields in the contract). |
| 2026-11-12 | paranxia919 (agent session) | follow | Depends on M4-12 and M4-13: the contract serves `verdict_source` and evidence for the new sources (ADR-0032). |
| 2026-11-19 | ewu18 (owner; agent session) | follow | Plan `in-progress`: M4-05.1 started with a draft contract 1.2.0 for review (`docs/api/openapi_1.2_draft.yaml`, `docs/api/contract-1.2-draft.md`, PR #176). The 11-17 freeze date of M4-05.2 has passed; the freeze follows the owners' answers on PR #176. Tasks, owner, dates and dependencies unchanged. |
| 2026-11-23 | longtimenos (agent session) | modify | longtimenos implements two blocks of the 1.2.0 draft now, on longtimenos' decision of 2026-11-23 (owner ewu18 named in the PR): `dynamic` (M4-11.5) and a new `family_probability` (M4-15.8) on claim items, `dynamic` on `POST /v1/predict`, bundle inputs `--dynamic` and `--families`; `openapi.yaml` 1.2.0 holds only these additions. The rest of the draft (PR #176) stays for the freeze. Task statuses, dates and dependencies unchanged. |
| 2026-11-24 | ewu18 (owner; agent session) | follow | Draft rebased on `main`'s 1.2.0 as `openapi_1.3_draft.yaml` (PR #176): the two blocks now on `main` are taken as they are, the rest stays a draft. M4-05.1 and M4-05.3 `in-progress` (1.2.0 implements part of both). "Current state" rewritten. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-24 | ewu18 (owner; agent session) | follow | M4-05.8 `done` for contract 1.2.0: `docs/api/README.md` (conventions and one generated example per route); `tests/api/test_examples.py` fails when the examples differ from the API's responses or a contract path has none, so routes added later need an example. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-24 | ewu18 (owner; agent session) | follow | ADR-0048 (`proposed`) for M4-05.2: freeze in two steps; the consumers emilyyyliuu and juyuanjuyuan decide. "Decisions for the auditor" row on the freeze date updated. Task statuses, owner, dates and dependencies unchanged. |
| 2026-11-27 | ewu18 (owner; agent session) | follow | ADR-0048's versions revised: PR #232 (M4-11.6) takes 1.3.0 for the analyst and combined probabilities, so step 1 is 1.4.0 and step 2 1.5.0; the draft is rebased on the served contract before the freeze. "Decisions for the auditor" row updated. Task statuses, owner, dates and dependencies unchanged. |
| 2026-11-29 | ewu18 (owner; agent session) | follow | ADR-0048 revised to one freeze as 1.4.0 (option 1): the team builds all five screens for MS4, so calibration, ladder, explanation (template until M4-10) and the typed claim are frozen now with typed `unavailable` blocks. "Decisions for the auditor" row updated. Task statuses, owner, dates and dependencies unchanged. |
| 2026-11-29 | ewu18 (owner; agent session) | follow | Contract 1.4.0 implemented (PR #251): M4-05.1, .3 to .7 `done`; .2 and .9 `doing`. Task rows written `in-progress` on 2026-11-24 corrected to the roadmap's task statuses (`todo`, `doing`, `done`, `cut`). Plan status stays `in-progress` until .2 and .9 are done. Owner, dates and dependencies unchanged. |
| 2026-11-30 | ewu18 (owner; agent session) | follow | #228, #229, #251 merged after their checks; contract 1.4.0 deployed (revision `claimledger-api-00019-baz`, PR #256 and its record PR). "Current state" rewritten. Task statuses unchanged (.2 and .9 `doing`); plan status, owner, dates and dependencies unchanged. |
| 2026-11-30 | ewu18 (owner; agent session) | follow | M4-05.2 `done`: ADR-0048 accepted by emilyyyliuu and juyuanjuyuan (team decision outside GitHub, recorded in `docs/worklog/ewu18/1130.md`); tag `api-contract-v2` at `7770df77`. "Current state" and the freeze-date decision row updated. Plan stays `in-progress` (M4-05.9 open); owner, dates and dependencies unchanged, so the index and the roadmap rows need no edit. |
| 2026-11-30 | ewu18 (owner; agent session) | follow | M4-05.9: paranxia919 handed the API side of M4-10 to ewu18 (team chat, 2026-11-30); the API serves M4-10's cached explanations when their probability is the one shown (`bundle.py --explanations`, `deploy.sh` `EXPLANATIONS`). Row stays `doing` until a deploy serves the published file. Status, owner, dates and dependencies unchanged. |
| 2026-11-30 | ewu18 (owner; agent session) | follow | "Current state" names the live revision `claimledger-api-00021-zif` (weekly rerun `refresh_20261130_r2`). Task statuses, plan status, owner, dates and dependencies unchanged. |
| 2026-12-01 | ewu18 (owner; agent session) | follow | M4-05.4 note: the ladder's selection rows read M4-03's committed `summary.csv` and `diagnostics.json` (emilyyyliuu's request, PR #249). Task statuses, plan status, owner, dates and dependencies unchanged. |
| 2026-12-03 | ewu18 (owner; agent session) | follow | M4-05.9 `cut` and moved to M5-01.8 (the deploy that serves M4-10's explanations; MS4 asks for no cloud deployment); plan `done`. Index and roadmap rows synced. |
