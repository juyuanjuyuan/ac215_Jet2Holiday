---
title: Wireframes and a minimal working app (API plus static UI) over the sample data
plan_id: M2-07
milestone: 2
stage: api/web
status: done
owner: emilyyyliuu
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-06, M2-09]
course_reqs: [C2.6]
proposal_refs: ["detailed proposal: Application Mock Design, five screens (wireframes to be attached)", "team proposal MS2: app skeleton"]
created: 2026-10-08
updated: 2026-10-18
---

# M2-07 App skeleton and wireframes

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

The five screens are drawn (wireframes), and a minimal app runs in compose: a read-only FastAPI service over sample claims, cached M2-09 baseline outcome predictions (numeric baselines) and later XBRL actuals. A static page shows one company's ledger and a claim detail that distinguishes the prediction from the realized numerical result. Extraction is LLM few-shot preprocessing (ADR-0005).

## Requirement trace

- C2.6: "application mock-up/wireframe plus a minimal working app skeleton showing basic UI and back-end interaction". MS4 asks for "screenshots from MS1/MS2" in the design document, so the wireframes must exist as files by MS2.
- `skills/4-service-and-deploy.md` 4.1 (API rules) and 4.2 (five screens, wording rules); AGENTS.md section 5 "Product and wording".

## Current state (as of 2026-10-08)

- The detailed proposal lists five screens (company ledger, claim detail, live claim, calibration, resolvability ladder) and says "(Wireframes to be attached)". The team proposal says "[Figures in the original; not included in the pasted text]". **No wireframe file is in the repo.** Someone must retrieve the MS1 figures or redraw them.
- No `src/api/`, no `src/frontend/`. No resolved claims exist yet (M2-06 produces the first).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-07.1 | Wireframes of the five screens plus the primary flow (ledger -> red claim -> open claim -> calibration -> ladder) as exported PNG/SVG or a Figma export; keep the source link in the file | `docs/design/wireframes/` + `docs/design/README.md` | none | done ([entry](../../worklog/emilyyyliuu/1018.md), PR 54) |
| M2-07.2 | API skeleton `src/api` (FastAPI): `GET /health`, `GET /version` (code commit, processed run id, data versions), `GET /companies`, `GET /companies/{cik}/claims?metric=&horizon=`, `GET /claims/{claim_id}`. Read-only over the sample `resolved_v0` and `processed` tables; every response carries `data_version`; a verdict links to the source filing and sentence; unscorable claims are returned with the reason; one response shape for list and detail; uniform error body; config by environment variables; structured logs without filing text | `src/api/` + `pyproject.toml` + `uv.lock` + Dockerfile | none | done ([entry](../../worklog/emilyyyliuu/1018.md), PR 54) |
| M2-07.3 | Static frontend (HTML + JS served by nginx): company picker, ledger timeline (green = fulfilled, red = not fulfilled, grey = indeterminate), claim detail panel with source sentence and later-reported figure; loading, empty and error states; footer: "Not investment advice. A miss is not an accusation of bad faith."; sample sizes visible; no single company score | `src/frontend/` + Dockerfile | none | done ([entry](../../worklog/emilyyyliuu/1018.md), PR 54) |
| M2-07.4 | API tests with FastAPI's test client against a tiny inline fixture: health, list, detail, unknown id (404 in the uniform error shape), unscorable claim, `data_version` present. These also count toward MS4 coverage | `tests/api/` offline | none | done ([entry](../../worklog/emilyyyliuu/1018.md), PR 54) |
| M2-07.5 | Screenshot or short recording of the page calling the API in compose; `curl` output of two endpoints | `docs/evidence/ms2/app.png`, `docs/evidence/ms2/curl.txt` | none | done ([entry](../../worklog/emilyyyliuu/1018.md), PR 54) |

M2-07.2/.3 must expose and display the cached baseline prediction and XBRL actual in separate fields, with metric, target period, unit and respective provenance/model versions. No live LLM call is needed in the sample app. M2-07.4 tests this distinction and the unavailable-prediction state; actuals are not passed back as predictor inputs.

## Acceptance

- After `make run`, `http://localhost:3000` shows the ledger for a sample company and the claim detail loads from the API; `http://localhost:9000/health` returns OK.
- `uv run --project src/api pytest tests/api -q` passes offline; quote passed / failed / skipped.
- The wireframes cover all five screens and the flow; the page does not claim anything the data does not support (it shows sample data and says so).
- One sample detail compares an M2-09 numeric-baseline prediction with its later XBRL actual; unavailable predictions/results are shown with reasons, never fabricated.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The five-screen description in the detailed proposal is still what the team wants | audit meeting; compare with the MS1 figures |
| 2 | MS1 figures can be retrieved from the team | ask the authors of the team proposal |
| 3 | A static page is acceptable for MS2 (the course says "simple or React-based") | MS4 page text; ask the TF |
| 4 | The sample has at least one fulfilled and one not-fulfilled revenue claim | M2-06.4 output; otherwise add a clearly labelled synthetic fixture for tests only, never for the demo |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Frontend technology now | static HTML/JS; React (Vite) from the start | static now, React in M4-06 | a rewrite later vs two weeks saved now |
| Claim id format | `sent_id` of the source sentence; a hash of the proposition | proposition hash plus `sent_id` | becomes an API contract in MS3 |
| Ports | 9000 api / 3000 frontend as in the course examples | as in the examples | document in `docs/pipeline.md` |

## Risks and fallbacks

- LLM extraction is delayed: use validated B0 propositions from M2-05 as a declared preprocessing fallback, still resolved against first-reported XBRL. Human references audit the inputs; they are not the sole source of propositions or outcome labels.
- Resolver or baseline scoring slips: the skeleton serves the available processed/claim fields and clearly marks verdicts, actuals or predictions unavailable. This can show UI/backend interaction but does not complete the outcome-baseline evidence required by M2-09.
- Showing a verdict with an unsupported number would break the product rules: if a field is missing, show "not available", not a guess.
- Scope creep (calibration and ladder screens are MS3-MS4): MS2 builds only the ledger and claim detail; the other three exist as wireframes.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | emilyyyliuu | claim (not an audit yet) | Took ownership; status `in-progress`; M2-07.1, .2 and .4 `doing`. The decisions for the auditor and the assumptions are not audited yet |
| 2026-10-17 | ewu18 (M2-09 owner; team decision) | modify | The cached M2-09 predictions are numeric-baseline predictions (guidance midpoint, prior surprise); the LLM outcome baseline is scored only in M4-02. Owner and status unchanged. |
| 2026-10-18 | emilyyyliuu | modify | All five tasks `done`, plan `done`. The API reads the real resolver output and the extraction records (joined by `proposition_id`) instead of one flat table; the prediction block lists the M2-09 numeric baselines (always fulfilled, development base rate, guidance midpoint, prior surprise) with a reason where a claim has no baseline row. Wireframes were redrawn (the MS1 figures were never in the repo). Not checked: amd64 and clean-machine builds. |
