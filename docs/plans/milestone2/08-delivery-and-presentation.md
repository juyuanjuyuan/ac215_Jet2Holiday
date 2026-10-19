---
title: MS2 submission, evidence pack, slides and Q&A preparation
plan_id: M2-08
milestone: 2
stage: docs
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-19
depends_on: [M2-01, M2-02, M2-03, M2-05, M2-07, M2-09]
course_reqs: [C2.7, C2.8]
proposal_refs: []
created: 2026-10-08
updated: 2026-10-17
---

# M2-08 Delivery and presentation

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

The `milestone2` branch points at a verified commit, the full hash is on Canvas before the deadline, the evidence pack is in the repo, and every team member can present and defend every part in the 15-minute TF session.

## Requirement trace

- C2.7: deliverables on branch `milestone2`; full commit hash on Canvas by 10:00 PM ET on 2026-10-20.
- C2.8: 15-minute team presentation with slides to the assigned TF in the weekly TF meeting, then Q&A on slides and repo (code, configs, infrastructure, tests, design choices). "I didn't do that part" is not acceptable. Be ready to navigate to specific repo files.

## Current state (as of 2026-10-08)

- No `milestone2` branch exists (`git branch -r`: brianfan, universe-2015-nasdaq-top50, juyuan/infra-publish-unpushed-work, juyuan/process-publish-revenue-audit, main).
- Repo rule: never commit to `main` directly; every change comes through a PR (AGENTS.md section 3). The course wants deliverables on `milestone2`. These are reconciled below.
- TF name, meeting day and rubric are not recorded anywhere in the repo.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-08.1 | Ask the TF: which track (D1), the rubric if any, the presentation slot, whether a screenshot of a local Docker host is enough for C2.1, whether the course template repo exists yet; whether numeric outcome baselines on development plus a frozen, smoke-tested but unscored ordinary-LLM outcome baseline (scored later on the held-out test) satisfy C2.5 without weight fitting. Record the exact answer; if fitting is required, activate only the outcome regression contingency M2-09.6. Write the answers into the Audit log of M2-08 and into the roadmap Calendar | answers recorded | none | in progress: baseline question answered 2026-10-18 (the setup meets C2.5, no fitting; ADR-0014); the rubric is on the course page as of 2026-10-18; track, slot, C2.1 screenshot and template questions not recorded yet |
| M2-08.2 | Branch protocol: all work merges to `main` through PRs; at the freeze create `milestone2` from the chosen `main` commit (`git branch milestone2 <hash>` then push); tag `ms2-submit`; never commit directly to `milestone2`, never force-push. If the course needs fixes after the tag, fix on `main` by PR and move `milestone2` forward with a fast-forward | branch + tag | pushes a branch and a tag (outward-facing; the team agrees first) | todo |
| M2-08.3 | Milestone README section: how to run, what is new in MS2, data versions, where the evidence is, known gaps (what was not built / not run / not verified), skipped test counts | root `README.md` section "Milestone 2" | none | todo |
| M2-08.4 | Evidence pack inventory: instances screenshot, run log, sample trace, prompt-example list and extraction run record (no human verification, ADR-0010 rejected), ordinary LLM outcome baseline log scored against XBRL actuals, recorded TF adaptation answer, resolver audit, app screenshot, curl output, test outputs. Each file has a date and the commit it was produced from | `docs/evidence/ms2/README.md` | none | todo |
| M2-08.5 | Cold-run rehearsal on a clean clone by someone who did not write the code, on their own machine with Docker Desktop; fix and rerun until green; paste the run into the evidence log. Also carries the cut M2-03.5: start from `docs/setup.md` as written, record the elapsed time and every stumble, fold the stumbles back into the doc and replace the "not a clean machine" caveat in the header of `docs/evidence/ms2/run.log` | cold-run record | none | todo |
| M2-08.6 | Slides (15 minutes): problem and users 2; architecture and data layers 3; live or recorded pipeline run 4; annotation and baselines (with the intervals and caveats) 3; app skeleton 1; plan for MS3 and risks 2. Keep the outline in the repo, the deck in the team drive | `docs/slides/ms2.md` (outline + link) | none | todo |
| M2-08.7 | Q&A list: one page of likely questions with the file to open for each (for example: why create-only uploads and where is that enforced; what is t0 and where is it computed; how is the sample built and what does it not cover; how is the data version recorded; what does the baseline table not tell us; how does a request flow through the API). Every member reads it before the session | `docs/slides/ms2-qa.md` | none | todo |
| M2-08.8 | Submit the 40-character hash on Canvas by 12:00 ET on 10-20; paste the submitted hash and time into this file's Audit log | submission record | none | todo |

## Acceptance

- `git rev-parse milestone2` equals the hash submitted; `git log --oneline milestone2` contains only commits that came through `main`.
- The exit checklist in the milestone index is ticked or each unticked box has a written gap.
- The Q&A list exists and every member has read it.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The TF accepts a `milestone2` branch that is a snapshot of `main` | M2-08.1 |
| 2 | The course accepts our directory layout without the template repo | M2-08.1; if the template appears, map the layout in a PR |
| 3 | CI `worklog-check` does not block the evidence-only PRs | `docs/`-only changes need no work log entry (`scripts/check_worklog.py`) |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Branch model | `milestone2` as a snapshot of `main`; work directly on `milestone2` | snapshot of `main` | keeps the repo rule "never commit to main directly" and the course rule both true |
| Tag | tag the submitted commit; no tag | tag | proves what was submitted |
| Slides location | repo outline + team drive deck; deck in repo | outline in repo | binary decks bloat the repo |

## Risks and fallbacks

- A failed cold run on 10-19 leaves one day. That is why the freeze is 10-17 and the cold run is on 10-18.
- A late Canvas submission cannot be fixed: submit at noon, not at 9:59 PM.
- If part of the plan is cut, the slides say so, with the reason (honesty is part of the evaluation: the TF questions the repo, not only the slides).

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-10 | juyuan (owner) | modify | M2-08.5 also carries the content of M2-03.5 (cut in plan M2-03): follow `docs/setup.md` on a clean machine, record time and stumbles, update the doc and the `run.log` header. |
| 2026-10-17 | juyuanjuyuan (team decision; agent session) | modify | M2-04 and M2-05 closed without human verification of the extraction output (ADR-0010 rejected): M2-08.4 lists the prompt-example list and the extraction run record instead of an audit report. The slides and Q&A must say that extraction quality is automated checks only. |
| 2026-10-17 | ewu18 (M2-09 owner; team decision) | modify | M2-08.1 TF question reworded to the rescoped M2-09: numeric baselines on development, LLM baseline frozen and scored only in M4-02. |
| 2026-10-18 | ewu18 (M2-09 owner) | follow | TF answer recorded for M2-08.1: asked "Would this setup (rule-based baselines on development, the LLM baseline on the test set only) meet the MS2 baseline requirement?", the TF (Peter) replied by email "Yes! This setup looks good to me." (ADR-0014). |
