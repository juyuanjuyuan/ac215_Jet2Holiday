---
title: Wireframes and a minimal working app (API plus static UI) over the sample data
plan_id: M2-07
milestone: 2
stage: api/web
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-16
depends_on: [M2-06]
course_reqs: [C2.6]
proposal_refs: ["detailed proposal: Application Mock Design, five screens (wireframes to be attached)", "team proposal MS2: app skeleton"]
created: 2026-10-08
updated: 2026-10-08
---

# M2-07 App skeleton and wireframes

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
The five screens are drawn (wireframes), and a minimal app runs in compose: a read-only FastAPI service over the sample resolved claims and a static page that shows one company's ledger and one claim's detail through that API.

## Requirement trace
- C2.6: "application mock-up/wireframe plus a minimal working app skeleton showing basic UI and back-end interaction". MS4 asks for "screenshots from MS1/MS2" in the design document, so the wireframes must exist as files by MS2.
- `skills/4-service-and-deploy.md` 4.1 (API rules) and 4.2 (five screens, wording rules); AGENTS.md section 5 "Product and wording".

## Current state (as of 2026-10-08)
- The detailed proposal lists five screens (company ledger, claim detail, live claim, calibration, resolvability ladder) and says "(Wireframes to be attached)". The team proposal says "[Figures in the original; not included in the pasted text]". **No wireframe file is in the repo.** Someone must retrieve the MS1 figures or redraw them.
- No `src/api/`, no `src/frontend/`. No resolved claims exist yet (M2-06 produces the first).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-07.1 | Wireframes of the five screens plus the primary flow (ledger -> red claim -> open claim -> calibration -> ladder) as exported PNG/SVG or a Figma export; keep the source link in the file | `docs/design/wireframes/` + `docs/design/README.md` | none | todo |
| M2-07.2 | API skeleton `src/api` (FastAPI): `GET /health`, `GET /version` (code commit, processed run id, data versions), `GET /companies`, `GET /companies/{cik}/claims?metric=&horizon=`, `GET /claims/{claim_id}`. Read-only over the sample `resolved_v0` and `processed` tables; every response carries `data_version`; a verdict links to the source filing and sentence; unscorable claims are returned with the reason; one response shape for list and detail; uniform error body; config by environment variables; structured logs without filing text | `src/api/` + `pyproject.toml` + `uv.lock` + Dockerfile | none | todo |
| M2-07.3 | Static frontend (HTML + JS served by nginx): company picker, ledger timeline (green = fulfilled, red = not fulfilled, grey = indeterminate), claim detail panel with source sentence and later-reported figure; loading, empty and error states; footer: "Not investment advice. A miss is not an accusation of bad faith."; sample sizes visible; no single company score | `src/frontend/` + Dockerfile | none | todo |
| M2-07.4 | API tests with FastAPI's test client against a tiny inline fixture: health, list, detail, unknown id (404 in the uniform error shape), unscorable claim, `data_version` present. These also count toward MS4 coverage | `tests/api/` offline | none | todo |
| M2-07.6 | Screenshot or short recording of the page calling the API in compose; `curl` output of two endpoints | `docs/evidence/ms2/app.png`, `docs/evidence/ms2/curl.txt` | none | todo |

## Acceptance
- After `make run`, `http://localhost:3000` shows the ledger for a sample company and the claim detail loads from the API; `http://localhost:9000/health` returns OK.
- `uv run --project src/api pytest tests/api -q` passes offline; quote passed / failed / skipped.
- The wireframes cover all five screens and the flow; the page does not claim anything the data does not support (it shows sample data and says so).

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | The five-screen description in the detailed proposal is still what the team wants | audit meeting; compare with the MS1 figures |
| 2 | MS1 figures can be retrieved from the team | ask the authors of the team proposal |
| 3 | A static page is acceptable for MS2 (the course says "simple or React-based") | MS4 page text; ask the TF |
| 4 | The sample has at least one fulfilled and one not-fulfilled revenue claim | M2-06.5 output; otherwise add a clearly labelled synthetic fixture for tests only, never for the demo |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Frontend technology now | static HTML/JS; React (Vite) from the start | static now, React in M4-06 | a rewrite later vs two weeks saved now |
| Claim id format | `sent_id` of the source sentence; a hash of the proposition | proposition hash plus `sent_id` | becomes an API contract in MS3 |
| Ports | 9000 api / 3000 frontend as in the course examples | as in the examples | document in `docs/pipeline.md` |

## Risks and fallbacks
- No resolved claims by 10-16: use the B0 parser output with verdicts from M2-06.5 on gold propositions only; label the UI "sample".
- M2-06 (a team extension) slips entirely: the skeleton serves sentences and `fin_periods` rows from the processed sample with no verdicts, labelled "sample"; the course only asks for "basic UI and back-end interaction".
- Showing a verdict with an unsupported number would break the product rules: if a field is missing, show "not available", not a guess.
- Scope creep (calibration and ladder screens are MS3-MS4): MS2 builds only the ledger and claim detail; the other three exist as wireframes.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| | | | |
