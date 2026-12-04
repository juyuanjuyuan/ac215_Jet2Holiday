---
title: Application design document (the seven parts the course asks for), verified against the code
plan_id: M4-08
milestone: 4
stage: docs
status: done
owner: ewu18
reviewers: []
internal_due: 2026-11-28
depends_on: [M4-05, M4-06]
course_reqs: [C4.1]
proposal_refs: ["docs/architecture.md", "detailed proposal: Technical Approach and Application Mock Design"]
created: 2026-10-08
updated: 2026-12-03
---

# M4-08 Application design document

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

`docs/design/application-design.md` contains the seven parts of the course's design document, each backed by a file in the repo, and a reader who checks any statement against the code finds it true. It reuses `docs/architecture.md` rather than competing with it.

## Requirement trace

- C4.1, part by part: UI mockups / wireframes (screenshots from MS1 / MS2 plus the primary user flows across the key screens); solution architecture (components and interactions); technical architecture (technologies, frameworks, design patterns); data flow diagram (ingestion -> preprocessing -> model / inference -> API -> frontend); sequence diagram of at least one primary user flow; API contract summary (endpoints, methods, request / response shapes; may reference the OpenAPI spec); code organization (frontend, backend, data science kept separate).
- `skills/4-service-and-deploy.md` 4.4 A: docs match code; contracts and schemas checked.

## Current state (as of 2026-12-03)

- `docs/design/application-design.md`, MS4 draft (PR #253, then the follow-up after PR #247 merged): it describes `main` at `77bdcf5` (contract 1.4.0; the React frontend with screens 1 and 2 and its visual design, PRs #247 and #248; M4-05.9's cached explanations in the API; the ladder reading M4-03's estimates, PR #267) plus the weekly cloud run (deployed revision `claimledger-api-00021-zif`, `serving_20261130_r1`). Part 1 has the primary flow and the screenshots of screens 1 and 2 (also on a narrow screen) and the error state; part 5 shows the ledger flow's two screens; part 3's stack table reads the frontend's versions from `src/frontend/package.json`; part 5 has the ledger and live-claim sequence diagrams; part 6 is generated from contract 1.4.0.
- `docs/architecture.md` links the design document; only `src/explain` and `src/recommend` are still proposed.
- Closed 2026-12-03: the team accepted the document as M4-08's deliverable (team decision outside GitHub, recorded in `docs/worklog/ewu18/1203.md`); M4-08.8 cut. Screens 3 to 5 in part 1 come with PR #270.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-08.1 | Part 1, UI: the MS1 / MS2 screenshots and the wireframes; final screenshots of the five screens; the primary flows as numbered steps across screens (the demo script) | section + images in `docs/design/` | none | done ([entry](../../worklog/ewu18/1203.md), team decision 2026-12-03; PRs #253, #257, #264, #268, #270 for screens 3 to 5) |
| M4-08.2 | Part 2, solution architecture: components (ingest, process, extract, resolve, predict, selection, API, frontend, pipeline, storage layers) and the interactions between them, as a Mermaid diagram generated from or checked against `docker-compose.yml` service names | section | none | done ([entry](../../worklog/ewu18/1203.md), team decision 2026-12-03; PRs #253, #257, #264, #268) |
| M4-08.3 | Part 3, technical architecture: language and framework versions read from the `pyproject.toml` / `package.json` files, storage layout (`raw/`, `processed/`, `annotations/`, `runs/`, plus the prefixes from D17), patterns (immutable layers, create-only writes, point-in-time reads, versioned artifacts), the reasons for each | section | none | done ([entry](../../worklog/ewu18/1203.md), team decision 2026-12-03; PRs #253, #257, #264, #268) |
| M4-08.4 | Part 4, data flow diagram from ingestion to the frontend with the data version at each hop and where t0 enters; mark which hops are batch and which are online | diagram | none | done ([entry](../../worklog/ewu18/1203.md), team decision 2026-12-03; PRs #253, #257, #264, #268) |
| M4-08.5 | Part 5, sequence diagram of the live-claim flow (browser -> frontend -> API -> predictor artifact -> API -> frontend) and of the ledger flow; include error and "insufficient support" branches | diagrams | none | done ([entry](../../worklog/ewu18/1203.md), team decision 2026-12-03; PRs #253, #257, #264, #268) |
| M4-08.6 | Part 6, API contract summary generated from `docs/api/openapi.yaml` (a script writes the table so it cannot drift), with a link to the spec | generated table + script | none | done ([entry](../../worklog/ewu18/1203.md), team decision 2026-12-03; PRs #253, #257, #264, #268) |
| M4-08.7 | Part 7, code organization: the tree of `src/`, `tests/`, `deploy/`, `docs/`, the rule that frontend / backend / data science code do not import each other except through documented contracts; cross-stage imports listed (for example the resolver importing `xbrl.as_of`) | section | none | done ([entry](../../worklog/ewu18/1203.md), team decision 2026-12-03; PRs #253, #257, #264, #268) |
| M4-08.8 | Verification pass by someone who did not write it: for each claim in the document, open the file it points to; list discrepancies and fix them; record the pass in the Audit log | verification record | none | cut ([entry](../../worklog/ewu18/1203.md)): the team accepted the document on 2026-12-03 without a separate file-by-file pass by a member who did not write it |
| M4-08.9 | Update `docs/architecture.md` (remove "proposed" for stages that now exist; add the new prefixes and contracts) and link the two documents | edit | none | done ([entry](../../worklog/ewu18/1124.md), PR #177) |

M4-08.2/.3/.4 must document ADR-0005's single learned task: processed sentences -> LLM few-shot structured claims; claims plus t0 history -> outcome predictor inputs; later first-reported XBRL facts -> numerical training/evaluation labels. Human annotations supply examples/audits, and ordinary-LLM outcome responses supply baseline predictions. Show separate inference caches/configs and the trained predictor artifact. M4-08.5/.6 use numerical forecast/unit/period outputs and keep resolved actuals separate from open-claim inputs. The explanation layer (M4-10, ADR-0008 proposed) is drawn as its own component in M4-08.2/.4: point-in-time retrieval index, generator, validators, template fallback and cache. It is separate from the trained predictor and has no learned weights. M4-08.5's live-claim sequence shows the explanation call separately from the prediction call.

## Acceptance

- All seven headings exist; every diagram's component names appear in compose, in the code tree or in the OpenAPI file (a small script checks service names against `docker-compose.yml`).
- The API table is generated; re-running the script produces no diff.
- The verification pass is recorded with the number of discrepancies found and fixed.
- The data-flow diagram marks where actual labels become available after t0 and verifies that only contemporaneous fields feed inference; every training component belongs to outcome prediction.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | MS1 / MS2 UI images are available | M2-07.1 outcome |
| 2 | The final component list is stable by 11-24 | the freeze of M4-05 / M4-06 |
| 3 | Mermaid renders on GitHub for the diagrams used | preview in a PR |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| One document or several | one file with seven headings; one file per part | one file | the course expects one design document |
| Diagram format | Mermaid; exported images | Mermaid in text, images for UI | diffs stay reviewable |
| Where the prose about "why" lives | in this document; in ADRs only | ADR links from each part | avoids two versions of a decision |

## Risks and fallbacks

- The document describes what was planned, not what exists: the verification pass is the guard.
- Time: the document is written alongside the code, section by section, as each plan closes; do not leave it for 11-28.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, agent session) | modify | Standard goal added (ADR-0008, proposed): the design document draws the M4-10 explanation layer as its own component and sequence. Tasks, dependencies and status unchanged. |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to longtimenos by the team's MS4 split of 2026-11-12 (was TBD). |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to ewu18 (was longtimenos) by the team's MS4 split v8. |
| 2026-11-19 | ewu18 (owner; agent session) | follow | Plan `in-progress`: first draft of `docs/design/application-design.md` (parts 2, 3, 4, 7 drafted from `main`; parts 3 and 6 tables generated by `scripts/design_doc.py`, whose `check` is the name check of the Acceptance; parts 1 and 5 wait on M4-06 and the M4-05 freeze), PR #177. Task rows stay `todo` until their parts are final and verified (M4-08.8). Tasks, owner, dates and dependencies unchanged. |
| 2026-11-24 | ewu18 (owner; agent session) | follow | Second draft against `main` `bba1dea` (frozen bundles, contract 1.2.0, current run ids, ml-workflow): M4-08.2, .3, .4, .6, .7 `in-progress` (drafted and checked by the owner; final after M4-08.8, part 6 after PR #176). M4-08.9 `done`. "Current state" rewritten. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-30 | ewu18 (owner; agent session) | follow | MS4 draft against `main` `d42963fc` plus PRs #251, #247, #248 (weekly cloud run, licensed data in the private bucket per the ADR-0041 addendum, contract 1.4.0, both sequence diagrams). Task statuses corrected to the roadmap's task values: `in-progress` was a plan-level value; M4-08.1 to .7 are `doing` until M4-08.8. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-30 | ewu18 (owner; agent session) | follow | After PR #247 merged: part 1 embeds the screenshots of screens 1 and 2 and the error state, the document no longer calls #247 open, and `scripts/design_doc.py` reads the frontend row of part 3 from `src/frontend/package.json` (test added). Task statuses, plan status, owner, dates and dependencies unchanged. |
| 2026-11-30 | ewu18 (owner; agent session) | follow | The document names the live revision `claimledger-api-00021-zif` and its run ids (part 4), PR #263 (cached explanations), the Playwright browser test in CI (M4-07.3) and M4-15.11's held-out result. Task statuses, plan status, owner, dates and dependencies unchanged. |
| 2026-12-01 | ewu18 (owner; agent session) | follow | PR #248's screenshots (emilyyyliuu's request): part 1 adds the narrow-screen screenshot and says #248 merged; part 5 shows the ledger flow's two screens; header describes `main` `77bdcf5`. Task statuses unchanged (.1 and .5 wait for screens 3 to 5); plan status, owner, dates and dependencies unchanged. |
| 2026-12-03 | ewu18 (owner; agent session) | follow | Plan `done` by team decision (2026-12-03, outside GitHub): .1 to .7 `done`, .8 `cut` (no file-by-file pass by a non-author). Acceptance: seven headings present; the API table regenerates with no diff (`scripts/design_doc.py check`); the verification pass is not recorded (cut). Index and roadmap rows synced. |
