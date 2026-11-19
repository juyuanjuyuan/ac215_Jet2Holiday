---
title: Application design document (the seven parts the course asks for), verified against the code
plan_id: M4-08
milestone: 4
stage: docs
status: in-progress
owner: ewu18
reviewers: []
internal_due: 2026-11-28
depends_on: [M4-05, M4-06]
course_reqs: [C4.1]
proposal_refs: ["docs/architecture.md", "detailed proposal: Technical Approach and Application Mock Design"]
created: 2026-10-08
updated: 2026-11-19
---

# M4-08 Application design document

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

`docs/design/application-design.md` contains the seven parts of the course's design document, each backed by a file in the repo, and a reader who checks any statement against the code finds it true. It reuses `docs/architecture.md` rather than competing with it.

## Requirement trace

- C4.1, part by part: UI mockups / wireframes (screenshots from MS1 / MS2 plus the primary user flows across the key screens); solution architecture (components and interactions); technical architecture (technologies, frameworks, design patterns); data flow diagram (ingestion -> preprocessing -> model / inference -> API -> frontend); sequence diagram of at least one primary user flow; API contract summary (endpoints, methods, request / response shapes; may reference the OpenAPI spec); code organization (frontend, backend, data science kept separate).
- `skills/4-service-and-deploy.md` 4.4 A: docs match code; contracts and schemas checked.

## Current state (as of 2026-10-08)

- `docs/architecture.md` has the pipeline flowchart and the contracts table; it lists `src/extract`, `src/resolve`, `src/predict`, `src/api` and the frontend as proposed.
- Wireframes: none in the repo (M2-07.1 creates them; MS1 figures are missing from the pasted proposals).
- The data flow in the detailed proposal ends at "API and ledger UI"; the actual data flow will also include the serving snapshot, the models prefix and the pipeline triggers (M5-03, M5-04).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-08.1 | Part 1, UI: the MS1 / MS2 screenshots and the wireframes; final screenshots of the five screens; the primary flows as numbered steps across screens (the demo script) | section + images in `docs/design/` | none | todo |
| M4-08.2 | Part 2, solution architecture: components (ingest, process, extract, resolve, predict, selection, API, frontend, pipeline, storage layers) and the interactions between them, as a Mermaid diagram generated from or checked against `docker-compose.yml` service names | section | none | todo |
| M4-08.3 | Part 3, technical architecture: language and framework versions read from the `pyproject.toml` / `package.json` files, storage layout (`raw/`, `processed/`, `annotations/`, `runs/`, plus the prefixes from D17), patterns (immutable layers, create-only writes, point-in-time reads, versioned artifacts), the reasons for each | section | none | todo |
| M4-08.4 | Part 4, data flow diagram from ingestion to the frontend with the data version at each hop and where t0 enters; mark which hops are batch and which are online | diagram | none | todo |
| M4-08.5 | Part 5, sequence diagram of the live-claim flow (browser -> frontend -> API -> predictor artifact -> API -> frontend) and of the ledger flow; include error and "insufficient support" branches | diagrams | none | todo |
| M4-08.6 | Part 6, API contract summary generated from `docs/api/openapi.yaml` (a script writes the table so it cannot drift), with a link to the spec | generated table + script | none | todo |
| M4-08.7 | Part 7, code organization: the tree of `src/`, `tests/`, `deploy/`, `docs/`, the rule that frontend / backend / data science code do not import each other except through documented contracts; cross-stage imports listed (for example the resolver importing `xbrl.as_of`) | section | none | todo |
| M4-08.8 | Verification pass by someone who did not write it: for each claim in the document, open the file it points to; list discrepancies and fix them; record the pass in the Audit log | verification record | none | todo |
| M4-08.9 | Update `docs/architecture.md` (remove "proposed" for stages that now exist; add the new prefixes and contracts) and link the two documents | edit | none | todo |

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
