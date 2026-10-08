---
title: Write the milestone roadmap and per-milestone plans (MS2-MS5) and record the two-way sync rule
owner: juyuan
agent: claude-code
stage: docs
status: in-progress
branch: juyuan/docs-milestone-plans
created: 2026-10-08
updated: 2026-10-08
related: [docs/plans/README.md, docs/plans/milestone2/README.md, docs/plans/milestone3/README.md, docs/plans/milestone4/README.md, docs/plans/milestone5/README.md, docs/requirements/README.md]
---

# Milestone roadmap and plans (MS2-MS5)

## Goal
After this task, `docs/plans/README.md` is the overall project roadmap, and each of `docs/plans/milestone2/` ... `milestone5/` holds an index plus several
separate, auditable plan files that map the course milestone requirements onto the Claim Ledger architecture. `AGENTS.md` records the rule that the roadmap
and the detailed plans are updated together. A teammate can open one plan file, audit it, record "follow / modify / reject" in it, and start work.

## Context read
- Course pages for Milestones 2-5 (https://harvard-iacs.github.io/2026-AC215/milestoneN/), fetched 2026-10-08. They give due dates and deliverables; MS2-MS4 give **no grading rubric**
  (evaluation is a 15-minute TF presentation plus Q&A on the slides and the repo); MS5 gives weights (repo 10, video 7, blog 4, showcase 5). The course template repo link is still a placeholder ("[ADD LINK]").
- `AGENTS.md`, `docs/STATUS.md`, `docs/architecture.md`, `docs/requirements/` (both proposals and the disagreement table), `skills/1`-`6`, `scripts/check_plan.py`.
- Code facts that shape MS2: `src/process` has no company-subset flag and stops if the six `AUDIT_FILES` are missing (they are untracked); no Docker image has ever been built and Docker is not installed on this machine;
  `src/ingest` has no Dockerfile; the 500-sentence seed set is drawn only from rule-flagged candidates with equal quotas per stratum (`src/process/seed.py`).
- Measured on the local copy of `proc_20261002_r2` (not re-read from the bucket): 1,673,158 sentences, 145,546 candidate-FLS; candidates by `pre_tier` 0/1/2/3 = 127,662 / 13,602 / 2,072 / 2,210;
  tier-3 `revenue_growth` sentences 1,065 (879 with t0 before 2025, 186 from 2025), present in 242 of 505 company-years; tier-3 `gross_margin` only 41 sentences in 16 company-years. These are sentences, not de-duplicated claims.
- Overlap check: `git branch -r` shows `brianfan`, `universe-2015-nasdaq-top50`, `juyuan/infra-publish-unpushed-work`, `juyuan/process-publish-revenue-audit`; none touches `docs/plans/milestone*`. `gh` is not installed, so open PRs were not listed.
- **Docs vs. repo conflict, corrected in this PR:** `docs/STATUS.md` said PR #3 was "not yet merged", but `origin/main` HEAD `728c856` is "Merge pull request #3". The STATUS entry now records the merge.

## Scope and non-goals
- In scope: the roadmap and milestone-plan documents (`docs/plans/**`, `AGENTS.md`, pointers in `docs/README.md`, `docs/STATUS.md`, `docs/architecture.md`, root `README.md`, `skills/1`, `skills/6`), plus publishing the 58 whitelist-eligible `ingest_outputs/` files after the owner's D9 privacy decision (ADR-0001).
- Not doing: any code, Dockerfile, workflow, GCS write or cloud spend. The plans propose those; each one needs its own task plan, branch and (where marked) approval.
- Not doing: assigning owners. Every `owner` is `TBD` except where `docs/STATUS.md` already names one.
- Not doing: tracking `ingest_outputs/raw_cache/`, `processed_local/`, `full/`, `pilot/`, scratch, or the other ignored audit evidence.
- Not doing: editing `docs/requirements/` (source of truth by team agreement). Differences from the proposals are listed in `docs/plans/README.md` for the team to resolve.

## Plan
1. Create branch `juyuan/docs-milestone-plans`; write this plan first.
2. Write `docs/plans/README.md` (roadmap, plan format, decision register, sync rule).
3. Write `milestone2/` ... `milestone5/`: one `README.md` index with a course-requirement traceability matrix and an exit checklist, plus separate plan files.
4. Add section 9 (the sync rule) and the loop/repo-map updates to `AGENTS.md`; add pointers in the other docs listed under Scope.
5. Verify with a scratch link/structure checker and `scripts/check_plan.py --files ...`; fix what it finds.
6. Hand to the team for audit (each plan file has an Audit log). No commit, push or PR is made by this task until the user asks.

## Verification
- `python scripts/check_plan.py --files <every changed file>`: must print `plan-check ok`.
- `python -m pytest tests/scripts -q`: the checker's own tests still pass.
- Scratch checker (kept out of the repo): every relative Markdown link resolves; every plan file is listed in its milestone index and in the roadmap; every plan has the required headings and front matter keys; every `depends_on`/`course_reqs` id exists.
- Results are recorded in the Progress log below.

## Risks and open questions
- The plans are proposals written from the course pages and the repo state of 2026-10-08. The course pages say "[ADD LINK]" for the template repo and give no rubric for MS2-MS4; both may change.
- MS2 is due 12 days after this task. The MS2 plans are sized to what is feasible and name what to cut first; the team must confirm that cut order.
- Decisions in the register (`docs/plans/README.md`) are "ask first" items under AGENTS.md section 6. The defaults are suggestions, not decisions.

## Progress log
- 2026-10-08  Fetched the four course pages, read repo docs and code, measured candidate counts, created the branch, wrote this plan.
- 2026-10-08  Wrote the roadmap (`docs/plans/README.md`), four milestone indexes and 31 plan files (MS2: 8, MS3: 6, MS4: 9, MS5: 8); added AGENTS.md section 9 and pointers in `docs/README.md`, `docs/STATUS.md`, `docs/architecture.md`, root `README.md`, `skills/1`, `skills/6`, and a PR-template checkbox.
- 2026-10-08  Verification found and fixed: a pipe inside a table cell (M2-05), four index rows that said "all" instead of the plan header's dependency list, an M5-01/M5-02 date inversion, an MS5 day count (63 -> 64) and an MS4 schedule length (18 -> 19), a roadmap scope-tier table that still put a LoRA smoke run in MS2, and "increment" vs "prospective set" defined twice (merged into one definition, D13).
- 2026-10-08  Before owner approval, nothing was committed or pushed; the branch held uncommitted changes.
- 2026-10-08  Owner requested publication. The git-eligible untracked set is 95 files (2,562,004 bytes); gitignored local data remains excluded. Preparing the plan-first commit and PR.
- 2026-10-08  Owner explicitly approved sharing the selected report bundle including its SEC User-Agent contact in this private repository. D9 is recorded as decided in ADR-0001; the 58 whitelist-eligible `ingest_outputs/` files (2,272,815 bytes) are included. The 11 GB ignored local cache/scratch set stays excluded.
- 2026-10-08  Draft PR #4 was opened with the plan-only commit, as required by the plan-first workflow. The remaining requested updates are being added to the same PR.
- 2026-10-08  D9 was recorded in ADR-0001; updated the roadmap, affected milestone plans, `docs/STATUS.md`, process README, and prior share-plan handoff to match.
- 2026-10-08  Committed and pushed the full set as `3d5d80d`; PR #4 was updated and marked ready for review.

## Outcome
Provisional (status stays `in-progress` until the PR is merged).

What changed:
- New: `docs/plans/README.md` (roadmap, calendar, starting state with measured numbers, decision register D1-D17, differences from the proposals, plan format, audit protocol, change log); `docs/plans/milestone{2,3,4,5}/README.md` (course-requirement traceability matrix C2.x-C5.x, schedule, scope tiers with a cut order, exit checklist); 31 plan files `milestoneN/NN-<slug>.md`, all `status: proposed`, each with tasks (ids like `M3-02.4`), acceptance, assumptions to verify, decisions for the auditor, risks and an empty Audit log.
- Edited: `AGENTS.md` (loop steps 1-2, exemption wording, repo map, definition of done, new section 9 = the two-way sync rule), `docs/README.md`, `docs/STATUS.md` (new "Course milestones and plans" section), `docs/architecture.md` (stage-by-milestone table), root `README.md`, `skills/1-plan-first.md`, `skills/6-handoff-and-pr.md`, `.github/pull_request_template.md`.
- Added: 58 whitelist-eligible files from `ingest_outputs/` (2,272,815 bytes), including the six required audit inputs. The owner approved sharing the existing SEC User-Agent contact in eight files in this private repository; ADR-0001 records the decision. The ignored 11 GB cache and scratch data are excluded.
- Updated: D9 in the roadmap and affected milestone plans; `docs/STATUS.md` and `src/process/README.md` now describe PR #4 and the post-merge input availability.

Verified (commands and results):
- Scratch checker (kept out of the repo; `check_milestones.py` in the session scratchpad): 31 plans, 0 errors, 0 warnings. It checks front matter keys, heading order, task-id sequence, table cell counts, relative links, depends_on / course_reqs / D-id references, that each plan header equals its milestone-index row and its roadmap row (status, owner, stage, due date, dependencies, course ids), task-id references in the tier lists, and weekday names for 2026 dates. Mutation test on a scratch copy: 8 injected defects (status drift, broken link, unknown D-id, wrong weekday, extra table cell, task-id gap, nonexistent task reference, unknown dependency) were all reported.
- `xargs python3 scripts/check_plan.py --files <45 changed files>`: `plan-check ok (plan present; 45 changed files)`. Negative control (`src/x.py` without a plan): `plan-check FAILED`, exit 1. (An earlier run with an unquoted zsh variable evaluated one blob and is not counted.)
- Final publication gate: `python3 scripts/check_plan.py --base origin/main` passed (`plan-check ok (plan present; 106 changed files)`). The six `AUDIT_FILES` were present in the staged set, and none of `raw_cache/`, `processed_local/`, `full/`, or `pilot/` was staged.
- `git diff --cached --check` reported trailing whitespace in existing audit CSV fields and the preserved ingest patch. These source artifacts were included unchanged under ADR-0001.
- Publication gate before the final D9 follow-up edits: `git diff --cached --name-only -z | xargs -0 python3 scripts/check_plan.py --files` passed (`plan-check ok`, 106 changed files). Rerun after the final edits before commit.
- `git diff --cached --check` reported trailing whitespace in existing audit CSV fields and the preserved ingest patch. These source artifacts are included unchanged under ADR-0001, so they were not normalized.
- `uv run --with pytest python -m pytest tests/scripts -q`: 21 passed, 0 skipped.
- Numbers in the plans: sentence and tier counts were computed from the local `proc_20261002_r2` with pandas on 2026-10-08; day counts and weekdays computed with Python.

Not done / not verified:
- The course pages were read through the fetch tool's summarizer, not verbatim: dates, deliverables and weights should be re-read by a teammate while auditing (the plans cite the fetch date). The pages give no rubric for MS2-MS4 and no template repository link; both are listed as questions for the TF.
- The plans are proposals. No owner is assigned; D9 is decided in ADR-0001, while the other decision-register items remain open. No cost or GPU-hour estimate was verified, no model id (FinBERT-FLS, base models) was checked on its model card, and no command inside a milestone plan was executed.
- The numbers are from the owner's local copy of the run, not re-read from the bucket. They count sentences, not de-duplicated claims.
- The sync rule is a written rule plus a PR-template checkbox; no CI check enforces it. Turning the scratch checker into `scripts/check_milestones.py` with tests and a workflow step is a code change and needs its own task plan (suggested as a follow-up).
- The docs now record PR #3 as merged at `728c856`.

## Handoff
- First file to read: `docs/plans/README.md`, then `docs/plans/milestone2/README.md`.
- Next step: review PR #4 and audit the milestone plans (roadmap section 12); assign owners, decide D1, D2, D3, D15 by 2026-10-10 and D5 by 10-12, and ask the TF the questions listed in M2-08.1.
- Waiting on a human: a reviewer other than the author for PR #4, the remaining decision-register items, and the billing owner for D10. D9 is decided in ADR-0001; the six audit inputs become available to teammates when PR #4 merges.
- Created in GCS or cloud: nothing.
- Lead-time items to start immediately regardless of the audit: GPU quota request (M2-03.5), annotator scheduling (M2-04.6), TF questions (M2-08.1), the revenue-concept decision D7.
