---
title: MS3 README, evidence, submission and TF presentation
plan_id: M3-06
milestone: 3
stage: docs
status: done
owner: paranxia919
reviewers: []
internal_due: 2026-11-11
depends_on: [M3-01, M3-02, M3-03, M3-04, M3-05]
course_reqs: [C3.8, C3.9, C3.10]
proposal_refs: ["detailed proposal: demo script for MS3 and MS5"]
created: 2026-10-08
updated: 2026-12-03
---

# M3-06 Delivery and presentation

> Part of Milestone 3 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

A reader who has only the repo can reproduce a training run, deploy the service, run the pipeline and call the API from the README; the evidence the course asks for is in `docs/evidence/ms3/`; `milestone3` points at a verified commit whose hash is on Canvas before the deadline; every member can defend every part.

## Requirement trace

- C3.8 README (reproduce training; deploy; run the ML pipeline; access the API; highlight additions relative to MS2). C3.9 evidence (W&B screenshot; deployed-service screenshot such as `curl`). C3.10 branch `milestone3`, hash on Canvas by 10:00 PM ET on 2026-11-12, 15-minute TF presentation and Q&A, shared accountability.

## Current state (as of 2026-12-03)

- Done (owner paranxia919, 2026-12-03). MS3 was submitted from branch `milestone3` and tag `ms3-submit` at `86d50cd0e7a3` (M3-06.4)
  and presented to the TF.
- README: the MS3 sections of the root `README.md` (M3-06.2).
- Evidence: `docs/evidence/ms3/README.md` (M3-06.3).
- Costs: `docs/experiments/ms3-costs.md`.
- Slides: outline `docs/slides/ms3.md` (M3-06.6).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-06.1 | Ask the TF: rubric, authentication expectation for the public service, whether a documented non-Vertex equivalent is acceptable if quota fails, presentation slot | answers in the Audit log and the roadmap Calendar | none | done (owner, 2026-12-03); authentication answered by the TF (recorded 2026-11-07: public access is fine for MS3; ADR-0024, Audit log) |
| M3-06.2 | README rewrite of the MS3 sections: "What changed since MS2" (with links); "Reproduce a training run" (W&B setup, image tag, Vertex job command, config, seed, data versions); "Deploy the service" (commands for deploy, redeploy, rollback); "Run the ML pipeline"; "Use the API" (endpoints, a curl per endpoint, the OpenAPI file); "Monitoring"; known gaps | root `README.md` | none | done 2026-11-11: root `README.md` rewritten with all seven sections; links, `make` targets, `deploy.sh`/`train.sh` subcommands and the `curl` examples checked against the repo and the live API ([entry](../../worklog/paranxia919/1111.md), PR #126; on `main` with PR #129) |
| M3-06.3 | Evidence pack: W&B run screenshot and link; Vertex job and pipeline screenshots with ids; Cloud Run service screen; `curl` screenshot; Cloud Logging screenshot; cost table; test and coverage output. Each file records the date and commit | `docs/evidence/ms3/README.md` + files | none | done (owner, 2026-12-03); 2026-11-11 ([entry](../../worklog/paranxia919/1111.md), PR #131): index `docs/evidence/ms3/README.md` by requirement, every file with the commit that added it; test run `tests_20261111.txt` (every stage passed: api 219, 97% coverage; predict 98 after `libomp` was installed, PR #132; 15 skipped); `cloudrun_curl_20261111.txt` (text record of the current service) |
| M3-06.4 | Branch and tag: snapshot `main` at the freeze as `milestone3`, tag `ms3-submit`; no direct commits, no force-push (same protocol as M2-08.2) | branch + tag | pushes a branch and a tag | done 2026-11-12: `milestone3` and annotated tag `ms3-submit` at `main` `86d50cd0e7a301039d801deb590a871b5d8ec014` (code equal to the tested commit `48a0a910ac00`), pushed by paranxia919 ([entry](../../worklog/paranxia919/1112.md)) |
| M3-06.5 | Cold-run by someone who did not write the code, on a clean machine, following only the README for each of the four recipes; fix the README; paste the transcript | transcript in the evidence folder | repeat job and deploy spend | done (owner, 2026-12-03) |
| M3-06.6 | Slides: 15 minutes, two slides per member on their own MS3 work (scope: from the MS2 submission to MS4), in pipeline order: what changed since MS2; the D25 universe change (50 -> 350 companies, ADR-0020); extraction; resolver and label store; predictor and results against the baselines; W&B, Vertex job and pipeline; API on Cloud Run with monitoring, tests and a live demo; gaps and MS4. Demo: the ledger of one well-known company, a missed claim with its source text, an open claim with its interval | `docs/slides/ms3.md` outline + link | none | done (owner, 2026-12-03); 2026-11-11: outline written (12 slides, 14:45; [entry](../../worklog/paranxia919/1111.md)) |
| M3-06.7 | Q&A bank (5 per stage, with the file to open) and teach-back two days before; add cloud topics: IAM, why Cloud Run, cost, what is logged, how a model version reaches the API | `docs/slides/ms3-qa.md` | none | done (owner, 2026-12-03) |
| M3-06.8 | Costs and cleanup: final cost table; shut down idle resources that are not needed for MS4; record what stays running and who owns it | `docs/experiments/ms3-costs.md` | deletes / stops cloud resources (confirm with the owner first) | done (owner, 2026-12-03) |
| M3-06.9 | Submit the hash by 12:00 ET on 11-12; record it | Audit log | none | done (owner, 2026-12-03) |

## Acceptance

- The exit checklist in the milestone index is ticked or each gap is written.
- A second person completed the four README recipes without help (transcript).
- `git rev-parse milestone3` equals the submitted hash.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Screenshots can be taken without exposing keys or personal accounts | review each image before commit |
| 2 | The service stays up until MS4 grading | keep min instances 0 and note the cost |
| 3 | The TF is fine with a snapshot branch | M3-06.1 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Live demo vs recording | live against Cloud Run; recorded fallback | live, with a recording as the fallback | network failures are common in demos |
| What to cut if late | extra prompt comparisons; shift-aware calibration; extended tiers | follow the cut order in the milestone index | the slides must say what was cut |

## Risks and fallbacks

- The cold run finds broken instructions on the last day: schedule it on 11-10, not 11-12.
- Cost surprise: the cost table is part of the evidence, and the cap is enforced in the work log entries.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-07 | juyuanjuyuan (M3-05 owner; agent session) | follow | M3-06.1, authentication part only: asked by email by juyuanjuyuan, the TF (Peter) answered "Public access should be fine for MS3." Recorded as ADR-0024 (D11 decided for MS3). Plan status, owner and dates unchanged; the other M3-06.1 questions are still open. |
| 2026-11-11 | paranxia919 (agent session) | follow | Owner set to paranxia919 (was TBD), status `in-progress`; Current state replaced with what exists on `main` on 2026-11-11. Tasks, dates and dependencies unchanged. |
| 2026-11-11 | paranxia919 (agent session) | modify | M3-06.6: the slide structure is now two slides per member on their own MS3 work, in pipeline order, with a slide on the D25 universe change (no MS3 plan lists it as a task); outline in `docs/slides/ms3.md`. Dates and dependencies unchanged. |
| 2026-11-12 | paranxia919 (agent session) | follow | M3-06.4 done: `milestone3` and `ms3-submit` created at `main` `86d50cd0e7a3` as M2-08.2 sets out (snapshot, no commits on the branch). The hash still has to go on Canvas (M3-06.9). |
| 2026-12-03 | paranxia919 (owner; agent session) | follow | Plan `done`: M3-06.1, .3 and .5-.9 set `done` by the owner (MS3 submitted and presented). Current state replaced. MS3 index, roadmap and STATUS synced. |
