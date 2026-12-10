---
title: React frontend with the five screens, usable states and its own tests
plan_id: M4-06
milestone: 4
stage: web
status: in-progress
owner: emilyyyliuu
reviewers: []
internal_due: 2026-11-26
depends_on: [M4-05]
course_reqs: [C4.2]
proposal_refs: ["team proposal MS4: React frontend", "detailed proposal: Application Mock Design, demo script", "ADR-0008 (proposed): explanation of each probability"]
created: 2026-10-08
updated: 2026-11-29
---

# M4-06 Frontend

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

A React application in its own container, reachable at `http://localhost:3000`, talking to the API at `http://localhost:9000` through a configuration value, showing the five screens with loading, empty and error states, the required wording, and one interactive flow where a user submits a claim and the model answers.

## Requirement trace

- C4.2: frontend connects to the API and runs locally; clean desktop layout (mobile optional); loading indicators for long calls; visible error and empty states; screenshot or short demo; containerized with the API and earlier services; documented URLs.
- C4.4 encourages frontend tests (not required for the coverage threshold); C4.3 expects linting such as ESLint in CI.
- `skills/4-service-and-deploy.md` 4.2 and AGENTS.md section 5 "Product and wording": never a single company-level trust score; company x metric family x horizon next to the peer base rate with n and an uncertainty range; source text one click away; not investment advice; a miss is not an accusation of bad faith.

## Current state (as of 2026-10-08)

- No frontend. MS2 creates a static page and the five wireframes (M2-07); MS3 points the static page at the Cloud Run URL.
- Technology: the team proposal says React; the course says "simple or React-based". Choice of build tool and chart library is open.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-06.1 | Scaffold: React + TypeScript with Vite (or the choice recorded in the audit), ESLint and Prettier, Vitest + Testing Library, API client generated or typed from `docs/api/openapi.yaml`; `src/frontend/` with its own `package.json` and lockfile; base URL from an environment variable with a working default for compose | `src/frontend/` | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #247): React 18 + TypeScript + Vite 5 in `src/frontend/`, ESLint 9 (`npm run lint`), Vitest 2 + Testing Library (`npm test`), types from `docs/api/openapi.yaml` 1.3.0 in `src/api/types.ts` (hand-written, not generated), API base `/api` (`VITE_API_BASE` overrides) |
| M4-06.2 | Screen 1 Company ledger: company picker, timeline of claims coloured by verdict (grey for indeterminate / unscorable), filters for metric family and horizon, the peer base rate next to the company's rate with n and interval; no single score anywhere | page + tests | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #247): `/companies/:cik`: picker, track record by family x horizon with n, rate, 95% interval and the peer base rate, claims by year coloured by verdict, metric / horizon / scored filters; no single score |
| M4-06.3 | Screen 2 Claim detail: source sentence with context and a link to the filing, structured proposition, later-reported figure and fact, verdict and reason, tier, data and model versions | page + tests | none | done ([entry](../../worklog/emilyyyliuu/1210.md), PR #299): the claim page also shows the tier ("checkable as"), "How the verdict was checked" (source, evidence with links, the date it became public, the direction test beside the verdict); the sentence's context is not served by the API |
| M4-06.4 | Screen 3 Live claim: choose an open claim or enter one through a structured form (company, metric family, direction, threshold, target period) and call `POST /v1/predict`; show the interval against the threshold, the implied probability or "insufficient support", a loading indicator, and the family's calibration summary beside it. Optional: free-text sentence input if the extractor is exposed (it is not planned) | page + tests | none | done ([entry](../../worklog/emilyyyliuu/1201.md), PR #265): `/live`, an open claim (`GET /v1/claims?state=open`) or a typed claim (contract 1.4.0 `PredictClaimInput`) answered by `POST /v1/predict`: probability, 95% interval, n, the basis in plain words, the value interval against the guidance when served, `withheld` / `insufficient_support` with the reason; 11 tests |
| M4-06.5 | Screen 4 Calibration: reliability diagram, model vs base rate, coverage by year; screen 5 Resolvability ladder: fulfillment by tier, share not falsifiable, selection-corrected table with the assumption text | pages + tests | none | done ([entry](../../worklog/emilyyyliuu/1201.md), PR #266): `/calibration` (error by year against B3 and B4, 80% interval coverage, reliability diagram, Brier against the base rate) and `/ladder` (rate by tier, the share that cannot be falsified, naive next to the corrected estimates with their assumptions, rates by source) from contract 1.4.0; unavailable tables show the reason |
| M4-06.6 | Cross-cutting states: skeleton / spinner for calls over about 300 ms; empty state with an explanation (for example "no scored claims in this family yet"); error state with retry and the request id; 404 route; keyboard focus and contrast checks; footer and page-level disclaimers | components + tests | none | doing ([entry](../../worklog/emilyyyliuu/1129.md), PR #247): loading, empty and error (message, request id, retry) states on every data view, 404 route, footer disclaimers; not yet: the 300 ms delay, a recorded keyboard and contrast check |
| M4-06.7 | Container: multi-stage build (node build, nginx serve) on port 3000 in compose; `docker compose up` brings frontend and API up together with no manual configuration; health check | Dockerfile + compose service | none | done ([entry](../../worklog/emilyyyliuu/1129.md), PR #247): multi-stage `Dockerfile` (node:22-alpine build, nginx:1.27-alpine on 3000, `/api/` proxy, client-route fallback); `make run` healthy, `tests/system` 4 passed |
| M4-06.8 | Demo recording or screenshots of the primary flow: ledger -> a red claim -> an open claim -> calibration -> ladder (the detailed proposal's demo script) | `docs/evidence/ms4/` | none | todo |
| M4-06.9 | Wording review against AGENTS.md section 5 by someone who did not write the text; the check is a list in `docs/design/wording.md` that the tests grep for (for example, no element labelled "trust score") | checklist + a test | none | todo |
| M4-06.10 | Explanation panel (M4-10, served by M4-05.9) on Claim detail and Live claim. **Shows:** the text; each citation as a link to the source sentence and filing; the drivers list; the notice "Written by an LLM from the cited sources. It explains the model's probability and does not change it. Not investment advice." **States:** loading, unavailable, and a visible label when the template explanation is shown. The probability shown is the API's prediction field, never a number parsed from the text | component + tests | none | done ([entry](../../worklog/emilyyyliuu/1201.md), PR #266): explanation panel on Claim detail and Live claim (text, template label, track record with n, drivers, citations linked to the filings, caveats, notice; loading and unavailable states) |

M4-06.3/.4 show the predicted numerical result with metric, target period, unit and interval; if the model predicts a transformed target, convert it for display using the declared contract. Later first-reported XBRL actuals appear separately on resolved claim detail. M4-06.5 includes numerical error and interval coverage/width, with probability reliability only when supported. UI tests cover these distinctions and unavailable outputs. The sole trained model is the outcome predictor; LLM extraction remains offline preprocessing (ADR-0005).

## Acceptance

- `make run` on a clean clone: `http://localhost:3000` shows the ledger for a sample company; the live-claim form returns a result; killing the API container shows the error state rather than a blank page.
- `npm run lint` and `npm test` pass in CI (M4-07); counts quoted.
- Screenshots show loading, empty and error states for at least one screen each.
- No rendered text claims more than the data supports: every rate shows n and an interval.
- The live-claim interaction displays a numerical financial forecast, and a resolved detail can compare it with the later actual in the same unit. Missing actuals on open claims are expected and shown clearly.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Node is acceptable in the repo (the stack is otherwise Python/uv) | course page requires containers only; audit decision |
| 2 | The frozen API contract (M4-05.2) provides every field | build the client from the OpenAPI file; a missing field is a bug report to M4-05 |
| 3 | The live-claim form satisfies "end-to-end interaction with the model" | ask the TF (M4-09.1) |
| 4 | Chart needs are covered by a small library | prototype the reliability diagram early |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Framework | React + Vite + TypeScript; plain JS; Next.js | React + Vite + TypeScript | Next.js adds server concerns we do not need |
| Chart library | Recharts; visx; plain SVG | Recharts for speed | accessibility of charts needs table fallbacks |
| Mobile | desktop only; responsive | desktop only (the course makes mobile optional); revisit for the showcase QR (phones) in M5-06 | visitors scanning a QR code will use phones: plan a minimal responsive layout in MS5 |
| Free-text claim input | out of scope; in scope | out of scope | the extractor stays offline |

## Risks and fallbacks

- Frontend time is the largest in MS4 for a team with little React experience: build screens 1-3 first (course minimum), then 4-5; pre-compute everything on the API side.
- Late contract changes: after 11-17 only additive changes; the client is typed so breakage shows at build time.
- Disclaimer fatigue: put the standing disclaimer once in the footer and the sample-size / interval next to each number.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, agent session) | modify | Standard goal added (ADR-0008, proposed): new task M4-06.10, the explanation panel on Claim detail and Live claim. Dependencies and status unchanged. |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to emilyyyliuu by the team's MS4 split of 2026-11-12 (was TBD). |
| 2026-11-29 | emilyyyliuu (owner; agent session) | follow | `in-progress`: .1, .2 and .7 done, .3 and .6 doing (PR #247, `docs/worklog/emilyyyliuu/1129.md`). Framework React + Vite + TypeScript, no chart library yet (the decision is due with .5). Owner, dates and dependencies unchanged. |
| 2026-12-01 | emilyyyliuu (owner; agent session) | follow | M4-06.4 `done` (PR #265). The answer for every claim today is the family's development base rate (the trained predictor's value is not served for typed claims, ADR-0048 decision 5, nor in the sample deployment); the screen says so in plain words. |
| 2026-12-01 | emilyyyliuu (owner; agent session) | follow | M4-06.5 and M4-06.10 `done` (`docs/worklog/emilyyyliuu/1201.md`, PR #266): all five screens exist. The ladder's M4-03 rows show the API's "not published yet" until `src/api/bundle.py` reads `src/selection`'s output (M4-05). |
| 2026-12-10 | emilyyyliuu (owner; agent session) | follow | M4-06.3 `done` (PR #299). Plan stays `in-progress`: .6, .8 and .9 open. |
