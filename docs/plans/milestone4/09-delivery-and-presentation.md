---
title: MS4 deployment-readiness check, README, submission and TF presentation
plan_id: M4-09
milestone: 4
stage: docs
status: in-progress
owner: team
reviewers: []
internal_due: 2026-11-30
depends_on: [M4-05, M4-06, M4-07, M4-08]
course_reqs: [C4.6, C4.7]
proposal_refs: []
created: 2026-10-08
updated: 2026-12-03
---

# M4-09 Delivery, deployment-readiness and presentation

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

A clean clone starts every service with one command and no manual configuration, the frontend talks to the backend locally, the evidence the course asks for is in the repo, `milestone4` points at a verified commit whose hash is on Canvas before the deadline, and every member can defend every part.

## Requirement trace

- C4.6: all services run with a single command; the frontend interacts with the backend locally; no manual configuration to start. C4.7: branch `milestone4`; hash on Canvas by 10:00 PM ET on 2026-12-01; 15-minute presentation and Q&A on slides and repo; shared accountability.
- The course text for C4.2 and C4.4 also asks for a screenshot or short demo and test results; they are collected here.

## Current state (as of 2026-10-08)

- Owner since 2026-11-12: the whole team (`owner: team`). Each plan owner writes the README part, evidence and slides of their plan; the cold run, the `milestone4` branch and tag and the Canvas hash are done by whoever is free that day.
- MS2 creates `docker-compose.yml` with `sample` and `full` profiles; MS3 adds cloud pieces. Anything needing credentials is outside the default profile, which is what "no manual configuration" requires.
- Protocol for branches and evidence folders comes from M2-08 and M3-06.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-09.1 | Ask the TF: rubric; whether the live-claim form counts as the model interaction (the course examples are chat and upload); whether a cloud-hosted API is acceptable alongside the local stack; presentation slot | answers in the Audit log and the roadmap Calendar | none | todo |
| M4-09.2 | Deployment-readiness test, three checks, on a clean clone on a machine with only Docker and make: (1) `make run` starts API, frontend and the pipeline pieces with one command; (2) the frontend at `http://localhost:3000` shows data from the API at `http://localhost:9000`; (3) no file needs editing and no environment variable needs setting (defaults work in the `sample` profile) | transcript in `docs/evidence/ms4/cold_run.md` | none | done ([entry](../../worklog/juyuanjuyuan/1203.md), PR #270): clean clone of `main` `d0c5b4d8` on the owner's Mac (2026-12-03), the three checks pass, `tests/system` 10 passed; not on a teammate's machine |
| M4-09.3 | README: application components, setup, usage guide with the documented URLs, the three profiles, test commands (link to `docs/testing.md`), CI status, "what changed since MS3", known gaps | root `README.md` | none | done ([entry](../../worklog/juyuanjuyuan/1203.md), PR #270) |
| M4-09.4 | Evidence pack: frontend screenshots (all five screens plus loading / empty / error states), recording or GIF of the primary flow, CI run link with coverage, design document link, cold-run transcript. Each file records the date and commit | `docs/evidence/ms4/README.md` | none | todo |
| M4-09.5 | Branch and tag: snapshot `main` as `milestone4`, tag `ms4-submit`; no direct commits; no force-push | branch + tag | pushes a branch and a tag | todo |
| M4-09.6 | Slides: what was built and why (design document in 3 slides); live demo of the flow (4); testing and CI (2); evaluation results with caveats (3); selection-bias finding (1); what is next for MS5 (2). Demo fallback: the recording | `docs/slides/ms4.md` outline + link | none | todo |
| M4-09.7 | Q&A bank (5 questions per area, with the file to open): API contract, why precomputed statistics, how tests are layered, what CI does and does not check, how the held-out set was protected, what the selection correction assumes, what is not tested; teach-back two days before | `docs/slides/ms4-qa.md`; submitted-version personal reference: `docs/evidence/ms4/qa-reference.md` | none | in-progress ([entry](../../worklog/longtimenos/1206.md), PR #274): personal cross-project reference prepared; team bank completion and teach-back not established |
| M4-09.8 | Submit the hash by 12:00 ET on 12-01 and record it | Audit log | none | todo |

## Acceptance

- The cold-run transcript shows the three checks passing, with the commit, the date and the machine described.
- The exit checklist in the milestone index is ticked or each gap is written.
- `git rev-parse milestone4` equals the hash submitted.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The `sample` profile needs no secrets | `docker compose --profile sample config` shows no required variable |
| 2 | Port 3000 and 9000 are free on the reviewer's machine | document how to override them with one variable; keep the defaults |
| 3 | A snapshot branch is acceptable | M4-09.1 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Demo mode | live local stack; live cloud URL; recording | live local stack with the cloud URL as a second option and the recording as the fallback | resilient to network failure |
| What to cut if late | trading; extra outcome variants; additional prompt comparisons; IPW | the cut order in the milestone index | stated on the slides |

## Risks and fallbacks

- Thanksgiving week removes working days: the freeze is Saturday 11-28 and the cold run is Sunday 11-29; do not plan integration for 11-26 or 11-27.
- A cold-run failure on the last day: the cold run happens twice, on 11-29 and again after the final fix.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-12-03 | juyuanjuyuan (agent session) | follow | To be submitted with 2 late days (course rule: at most 2 per milestone, so the last time is 2026-12-03 10:00 PM ET). M4-09.2 and M4-09.3 done in PR #270; status `in-progress` (M4-09.1, .4 to .8 open). |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to team by the team's MS4 split of 2026-11-12 (was TBD). The whole team owns it: each plan owner writes their README part, evidence and slides; the cold run, tag and Canvas hash are done by whoever is free that day. |
