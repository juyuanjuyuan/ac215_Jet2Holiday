---
title: Publish the completed revenue-concept audit changes for review
owner: juyuan
agent: codex
stage: process
status: done
branch: juyuan/process-publish-revenue-audit
created: 2026-10-08
updated: 2026-10-08
related: [docs/plans/2026-10-08-juyuan-revenue-concept-audit.md, docs/plans/2026-10-02-juyuan-processed-layer.md]
---

# Publish the completed revenue-concept audit changes for review

## Goal
Publish the completed revenue-concept audit code, tests, and shared findings on a task branch with a reviewable PR into `main`. Preserve the production revenue rule and published `proc_20261002_r2` unchanged.

## Context read
- `docs/STATUS.md`, `src/process/README.md`, `docs/plans/2026-10-08-juyuan-revenue-concept-audit.md`, and the process data-stage and handoff rules.
- `git fetch --all --prune`: `origin/main` is `5a9a655`; current local `HEAD` is `940ee9e`, an ancestor of `origin/main` and two commits behind. There are no commits ahead of `main`; the audit implementation exists as local modifications/untracked files.
- PR #2 was merged into `main` in `86f79b7`; no open PR for the process stage was found through the GitHub connector. Create a fresh branch from `origin/main`.
- The local `ingest_outputs/` bundle has 57 files and 2.16 MiB, including the previously identified contact-bearing files. It is outside this plan and will remain excluded.

## Scope and non-goals
- In scope: `src/process/revenue_rules.py`, `qc_revenue_audit.py`, the draft candidate config, XBRL selection hook (default unchanged), related process tests/fixture, process README, `docs/STATUS.md`, the completed audit plan, and this publication plan.
- Not doing: selecting a production revenue rule, changing gates/expectations, uploading a new processed run, making GCS writes, or adding `ingest_outputs/` files.

## Plan
1. Create this plan first, branch from `origin/main`, commit this plan alone, push the branch, and open a draft PR. **[SIDE EFFECT: push/PR]** Authorized by the owner's request to push this work; repository rules require a review PR and prohibit direct pushes to `main`.
2. Add only the scoped audit implementation and records, leaving the separate `ingest_outputs/` bundle out.
3. Run the process tests, plan checker, whitespace check, and verify the branch is based on current `main` with the worktree clean after commit.
4. Update the PR body with results and keep it in draft for review.

## Verification
- `UV_CACHE_DIR=/private/tmp/codex-uv-cache uv run --project src/process pytest tests/process -q`: report pass, xfail, and skip counts.
- `python3 scripts/check_plan.py --files docs/plans/*.md`: all plans pass structural checks.
- `git diff --check`: no whitespace errors.
- `git rev-list --left-right --count origin/main...HEAD`: base is current `main`, and task commits are only on the PR branch.
- No GCS read/write or pipeline rerun is needed for publication; the completed audit plan records the earlier local equivalence run.

## Risks and open questions
- The audit found errors but intentionally did not choose a production rule; the `xfail` captures that decision point. Do not remove it or change the default without the owner choosing R1/R2/R3 in a separate task.
- The revenue audit report and adjudication materials under `ingest_outputs/qc/` remain local. The previously privacy-gated 57-file output bundle is excluded.
- The prior audit unexpectedly listed pilot GCS metadata during QC; this publication task does not rerun the pipeline.

## Progress log
- 2026-10-08  Owner requested publication. Synced remotes, confirmed PR #2 was merged, current local branch has no commits ahead of `main`, and found no competing open process PR. Existing audit plan and implementation were already complete locally; preparing a plan-first PR from current `origin/main`.
- 2026-10-08  Created branch `juyuan/process-publish-revenue-audit` from `origin/main` (`5a9a655`), committed this plan alone as `ff9c33d`, pushed it, and opened draft PR #3. The previous 57-file `ingest_outputs/` bundle is excluded.
- 2026-10-08  Verification before publishing the implementation: `UV_CACHE_DIR=/private/tmp/codex-uv-cache uv run --project src/process pytest tests/process -q`: 89 passed, 1 xfailed, 0 skipped; `python3 scripts/check_plan.py --files docs/plans/*.md`: passed; `git diff --check`: passed.
- 2026-10-08  Committed the scoped implementation and record updates as `a2be65e`, pushed to PR #3, and kept `ingest_outputs/` untracked and excluded.
- 2026-10-08  PR #3 marked ready for review. GitHub `plan-check` run `37787997375` completed successfully.

## Outcome
Published the revenue-concept audit implementation, regression fixture/tests, stage documentation, and current shared status to `juyuan/process-publish-revenue-audit` in PR #3. The branch is based on `origin/main` at `5a9a655`; commits are `ff9c33d` (plan) and `a2be65e` (implementation). The production rule remains the baseline, `proc_20261002_r2` was not changed, and no GCS write or pipeline rerun was performed for this publication.

Verified: `UV_CACHE_DIR=/private/tmp/codex-uv-cache uv run --project src/process pytest tests/process -q` → 89 passed, 1 xfailed, 0 skipped; `python3 scripts/check_plan.py --files docs/plans/*.md` → passed; `git diff --check` → passed. The earlier audit plan records the full-run comparison and its results.

Not included: the 57 local `ingest_outputs/` files (2.16 MiB), which remain pending the owner's privacy decision about the SEC User-Agent contact in 8 files. GitHub `plan-check` run `37787997375` completed successfully; the PR is ready for teammate review.

## Handoff
Read `docs/plans/2026-10-08-juyuan-revenue-concept-audit.md` and review PR #3. The production choice is still open: the owner should choose R1/R2/R3 or another rule in a separate decision, then write an ADR, remove the expected-failure marker when the chosen rule fixes the four CHTR periods, and use a new run id before any upload. Do not include the privacy-gated `ingest_outputs/` bundle without resolving the owner's prior question.
