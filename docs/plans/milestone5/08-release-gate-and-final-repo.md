---
title: Release gate, final README, repository hygiene and teardown plan
plan_id: M5-08
milestone: 5
stage: docs
status: in-progress
owner: longtimenos
reviewers: []
internal_due: 2026-12-12
depends_on: [M5-01, M5-02, M5-03, M5-04, M5-05, M5-06, M5-07]
course_reqs: [C5.4]
proposal_refs: ["skills/4-service-and-deploy.md 4.4 release gate A-D", "AGENTS.md section 8 definition of done"]
created: 2026-10-08
updated: 2026-12-15
---

# M5-08 Release gate and final repository

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

`main` is a well-structured, modular repository whose README lets a stranger set it up, deploy it, use it and understand what is known to be wrong; the release gate (A source, B build, C cold run, D users) has been run and recorded; nothing secret or unlicensed is in git; the cloud teardown is planned.

## Requirement trace

- C5.4: well-structured, modular codebase; README with prerequisites and setup, deployment instructions, usage with examples, known issues and limitations; submit the `main` branch. The repository is 2.4 of 24 points, 10% (technical depth, final code quality, 70% coverage, ML workflow validation, coding style, repository structure).
- `skills/4-service-and-deploy.md` 4.4 (release gate) and `skills/5-verify.md` 5.4 (report faithfully: a skip is not a pass; "Dockerfile written" is not "image built" is not "cold-run").

## Current state (as of 2026-10-08)

- Root README is a short layout page. Several stage documents describe states that have since changed (for example `src/ingest/README.md` "Status" still says the next step is the first full ingest, which was finished on 2026-09-29; `docs/STATUS.md` still lists PR #3 as not merged although `main` contains its merge commit `728c856`).
- D9 is decided in ADR-0001: the owner approved sharing the existing selected bundle, including the SEC User-Agent contact in 8 files, in the private repository. Third-party email addresses in `ingest_outputs/full/` must never enter git.
- No LICENSE decision, no model licence table, no release record.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-08.1 | Final root README (longtimenos assembles; each section from its plan owner: deployment juyuanjuyuan, ML workflow longtimenos, usage and screenshots emilyyyliuu; final 12-12): what it is (one paragraph and the disclaimers), architecture diagram, prerequisites and setup (Docker, uv, make, gcloud, node), running locally (one command), deployment (GKE and the CI/CD route; link to `docs/deployment.md`), usage with API examples and UI tour, testing (link to `docs/testing.md`), reproducing results (commands and run ids from the report), known issues and limitations (honest list), repository map, links to the design document, report, ADRs and STATUS | `README.md` | none | in-progress: assembled 2026-12-10 in `README.md`: prerequisites, MS5 changes and results (ids from `numbers.md`), reproducing the results, known issues as of 12-10 (replaces the out-of-date list, release-gate item D), documents, repository map; juyuanjuyuan's deployment section (#302) unchanged; the usage section keeps the MS4 tour and adds the MS5 phone screenshots, for emilyyyliuu to review by 12-12. [Entry](../../worklog/longtimenos/1210.md) "M5-08.1" |
| M5-08.2 | Repository structure and modularity pass: every stage has the same shape (`README.md`, `pyproject.toml`, `uv.lock`, `Dockerfile`, `config/`, tests); delete dead code and scratch; stale text fixed or removed (the examples above); the course template layout is mapped if the template was released; consistent coding style enforced by the linters | PR(s) | none | done: `docs/release/structure-20261210.md`: the stage-shape table with the reason for each gap (api has no `config/`; eval, selection and explain run offline and have no Dockerfile; the frontend is an npm project); nothing deleted (every module is referenced, no tracked scratch); stale text fixed in AGENTS.md section 4 and the ingest and predict READMEs; the course page names no template; `ruff check .` passes on 325 Python files. The root README is M5-08.1's. [Entry](../../worklog/longtimenos/1210.md) "M5-08.2" |
| M5-08.3 | Release gate, on a clean checkout and a clean environment, recorded in `docs/release/release-gate-<date>.md`: **A** docs match code, contracts and schemas checked, no secrets in git or logs; **B** images build from a clean checkout, tests green with skipped counts, image tags recorded; **C** cold run on a clean machine or cluster: `/health` OK, the demo path (ledger, a red claim, an open claim, calibration, resolvability) works, a restart keeps state, no uncaught errors in the logs; **D** limitations and disclaimers are visible, data and model versions shown, known gaps listed in STATUS. Anything not run is written "not released" with the reason | release record | none | done: rerun 2026-12-15 by juyuanjuyuan (agent session) on a fresh clone of `main` `791694fb` (merge of #333, docs only; code equal to `f537daf8`, the GKE commit), [release-gate-20261215.md](../../release/release-gate-20261215.md): **released for everything that ran**: A (0 key or token matches, contract 1.6.0), B (6 images; 2,304 tests passed, 17 skipped, each for data not in git, Python 3.13 as CI; frontend 65; ruff), C (local smoke 19/19, system test 11 passed, ten joint `api`+`frontend` restarts all serving; GKE and Cloud Run smoke 17/17 and demo path 9/9), D (footer and versions, 0 console errors, README known issues current). Not run, so not released: `kubectl` pod checks, a second machine. The two failures of 12-10 are fixed. [Entry](../../worklog/juyuanjuyuan/1215.md) "Release gate rerun" |
| M5-08.4 | Secrets and privacy scan of the full history (a secret-scanning tool or targeted `git grep` / `git log -S` patterns for keys, tokens, service-account JSON, `.env`, e-mail addresses, the SEC contact); fix by rotating the secret and rewriting history only with the owner's decision (history rewriting is ask-first; AGENTS.md section 6) | scan record | none | done: `docs/release/secrets-scan-20261209.md` (keys and tokens 0; the Gmail address replaced in the current tree, no history rewrite; the SEC contact in code left to the ingest owner). [Entry](../../worklog/longtimenos/1209.md) "M5-08 groundwork" |
| M5-08.5 | Licences and attributions: repository licence decision (the team decides); third-party model/provider licences (FinBERT-FLS checks, extraction and outcome LLM terms, any trained outcome model dependencies); SEC data notes (public filings; no transcripts or podcasts); a `docs/licences.md` table | doc | none | done: `LICENSE` (MIT; longtimenos chose it on 2026-12-10, the team confirms in the PR review) and `docs/licences.md` (data sources and their terms, models and providers, main libraries with versions and licences, SEC note: no transcripts or podcasts). The TabPFN attribution "Built with PriorLabs-TabPFN" is added to the frontend footer and the README. [Entry](../../worklog/longtimenos/1210.md) "M5-08.5" |
| M5-08.6 | Final `docs/STATUS.md`: every stage row current (state, run id, model version, latest plan), caveats updated, open decisions closed or carried, reproducibility gaps closed or listed (DVC decision, the audit files, Docker builds), costs; the "as of" date on each fact | edit | none | in-progress: 2026-12-15 (juyuanjuyuan, [entry](../../worklog/juyuanjuyuan/1215.md) "MS5 close-out"): STATUS has the MS5 state as of 2026-12-15 (blog published, video, forms, what GKE serves, what is open for the submission) and PR #328 in the MLOps row. Not re-audited: the other stage rows, the caveats, the open decisions, the reproducibility gaps and the costs |
| M5-08.7 | Close the loop: every milestone plan's status and Audit log final; every D-item decided with an ADR or carried as "not decided"; the roadmap Change log updated; every work log entry for this milestone is `done`, `abandoned`, or `continued` with a later entry that finishes it | doc edits | none | in-progress: check of 2026-12-15 (juyuanjuyuan): work log entries since 2026-11-24: 114 `done`, 7 `continued` (not traced to the entries that finish them), none `planned` or `in-progress`. Plans not `done`: M2-08 and M5-09 (`proposed`); M4-03, M4-06, M4-09, M5-01, M5-05, M5-06, M5-07 and M5-08 (`in-progress`). M5-07's rows brought up to date in the same PR. Not checked: the D-items and the roadmap Change log |
| M5-08.8 | Freeze and tag: protect `main`, merge freeze from the code freeze on 2026-12-10 except explicit fixes, tag `v1.0-final` on the submitted commit on 2026-12-15; record the hash | tag | pushes a tag | done 2026-12-15 (juyuanjuyuan, [entry](../../worklog/juyuanjuyuan/1215.md) "Tag `v1.0-final`"): annotated tag `v1.0-final` (tag object `bc616c7a`) on `67bd7c28ce8863930d7afe3c3b4cd531eb786769`, the merge of #334, which records the release gate rerun; `main` is protected (`ci result` and `worklog-check` required since 2026-11-23). Whether every merge after the code freeze of 2026-12-10 was a fix was not assessed |
| M5-08.9 | Teardown and handover plan: the list of cloud resources (GKE cluster, static IP, Cloud Run service, Artifact Registry, Vertex artifacts, monitoring, Secret Manager entries, W&B project) with owner, monthly cost, and the date and command to remove each after grades are final; what stays (the bucket and its write-once layers) | `docs/deployment.md` section | later deletions are the owner's decision | done: `docs/deployment.md` section 13 (read-only listings of 2026-12-09; owners of `claimledger-api` and `llm-service-account` to confirm). [Entry](../../worklog/longtimenos/1209.md) "M5-08 groundwork" |

## Acceptance

- A person who has only the README can reach a running local stack and understand how to deploy; they report friction, which is fixed.
- The release record exists with A-D results and explicit "not run" items; STATUS is consistent with it.
- The secret scan finds nothing, or the finding and its handling are written down.
- `git rev-parse v1.0-final` equals the commit submitted through the portal.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | CI is green on `main` at the tag | the run link |
| 2 | A clean cluster or machine is available for the cold run | M5-01 (the cluster) or a teammate's laptop with Docker Desktop (M2-03) |
| 3 | The course template (if released) does not require renaming top-level folders | course announcements |
| 4 | Licences of models and data allow publishing the repository | read each; ask staff if unclear |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Repository licence | permissive; none | the team decides; absent a decision, none (all rights reserved) and say so | determines reuse |
| History rewrite for a found secret | rewrite; rotate only | rotate only unless the owner decides otherwise | rewriting is destructive and ask-first |
| What stays running after the showcase | nothing; the Cloud Run mirror | the Cloud Run mirror at minimum cost until grades are final | cost vs graders clicking the link |

## Risks and fallbacks

- The gate is run on the last day and fails: run it on 12-11, after the code freeze, and again on 12-13.
- Documentation drift: M5-08.2 and the sync rule between roadmap and milestone plans exist for this reason; treat a doc that disagrees with code as a bug.
- Unlabelled gaps are the worst failure: anything unrun is labelled "not released".

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-08 | juyuan (owner) | modify | D9 decided in ADR-0001; final privacy scan must distinguish the approved selected bundle from excluded `full/` data and any new embedded contacts. |
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: the repository is 2.4 of 24 points (10%); due Tue 2026-12-15. Owner longtimenos (was TBD); internal due 2026-12-12 (was 2026-12-09); M5-08.1 names the section writers; M5-08.8 and the gate risk moved to the new dates (code freeze 12-10, tag 12-15). Index and roadmap rows synced. |
| 2026-12-09 | longtimenos (owner; agent session) | follow | Status `in-progress` (was `proposed`): M5-08.4 and M5-08.9 `done`. Index and roadmap rows synced. |
| 2026-12-10 | longtimenos (owner; agent session) | follow | M5-08.2 done. Assumption 3 checked: the MS5 page (fetched 2026-12-10) links no course template. M5-08.5: longtimenos chose the MIT licence; the team confirms in the PR review. Status, owner, dates and dependencies unchanged. |
| 2026-12-10 | longtimenos (owner; agent session) | follow | M5-08.5 done (MIT licence, `docs/licences.md`); the TabPFN attribution added to the frontend footer and the README. Status, owner, dates and dependencies unchanged. |
| 2026-12-10 | longtimenos (owner; agent session) | follow | M5-08.3 first run recorded (not released: two items). Status, owner, dates and dependencies unchanged. |
| 2026-12-10 | longtimenos (owner; agent session) | follow | M5-08.1 in-progress: README assembled; usage section waits for emilyyyliuu's review. Status, owner and dates unchanged. |
| 2026-12-15 | juyuanjuyuan (agent session, before the gate rerun and the tag) | follow | M5-08.6 and M5-08.7 `in-progress` with what this pass did and found. Status, owner, dates and dependencies unchanged. |
| 2026-12-15 | juyuanjuyuan (agent session) | follow | M5-08.3 done: the gate rerun on the final commit is recorded (`docs/release/release-gate-20261215.md`). Status, owner, dates and dependencies unchanged. |
| 2026-12-15 | juyuanjuyuan (agent session) | follow | M5-08.8 done: `v1.0-final` on `67bd7c28`. Status, owner, dates and dependencies unchanged. |
