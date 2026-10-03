---
title: Publish the current unpushed repository work for review
owner: juyuan
agent: codex
stage: infra
status: in-progress
branch: juyuan/infra-publish-unpushed-work
created: 2026-10-03
updated: 2026-10-03
related: [docs/plans/2026-10-03-juyuan-agent-workflow-framework.md, docs/plans/2026-10-03-juyuan-record-unpushed-work.md, docs/plans/2026-10-03-juyuan-share-ingest-outputs.md, docs/plans/2026-09-28-juyuan-raw-layer-ingest.md, docs/plans/2026-09-29-juyuan-raw-layer-audit.md, docs/plans/2026-10-02-juyuan-processed-layer.md]
---

# Publish the current unpushed repository work for review

## Goal
Publish the accumulated, currently uncommitted repository work on a task branch and open a reviewable PR into `main`. Keep the change traceable to the existing stage plans and do not push directly to `main`.

## Context read
- `docs/STATUS.md`: the working tree contains the ingest v0.3 update, the process implementation and tests, the collaboration framework and records, plus the selected ingest/audit/process outputs; the plans and status explicitly identify these as unpushed.
- Stage contracts: `src/ingest/README.md` and `src/process/README.md`; related records: the raw-ingest, raw-audit, processed-layer, framework, unpushed-work, and selected-output plans.
- Remote sync: `git fetch --all --prune`; only `origin/main` and `origin/universe-2015-nasdaq-top50` exist, both at `f206be6`; no open PRs were returned by the GitHub connector. `gh` is not installed.
- Working tree is on `universe-2015-nasdaq-top50` at `f206be6` with staged changes absent; this equals `origin/main`.

## Scope and non-goals
- In scope: publish the already documented unpushed work in reviewable commits on this task branch, update handoff records as needed, and open a PR into `main`.
- Not doing: direct pushes to `main`, new GCS writes, rerunning data pipelines, changing the universe or stage contracts, or resolving the open process decisions.
- Files containing the owner's SEC User-Agent contact remain gated until the owner chooses whether to redact or publish them in the private repository.

## Plan
1. Commit and push this plan alone, then open a draft PR containing only the plan.
2. Organize the already scoped changes into reviewable commits that follow their existing plans; leave unrelated or privacy-gated files out until resolved.
3. Run the plan checker and the relevant offline test suites; record actual results and skipped tests here.
4. Update `docs/STATUS.md`, complete this plan, and update the PR description with the plan, verification, side effects, and remaining risks.

## Verification
- `python3 scripts/check_plan.py --files docs/plans/*.md`: plan structure is valid and status/outcome/handoff fields are complete.
- `pytest tests/scripts -q`: repository plan-checker tests pass.
- `uv run --project src/process pytest tests -q`: process tests pass; report any skipped data-level checks and why.
- `git status --short --branch`: all intended work is committed and the task branch tracks its remote.
- GitHub PR targets `main`; no changes are pushed directly to `main`.

## Risks and open questions
- The selected ingest/audit outputs include the owner's contact in SEC User-Agent strings. Do not add those files to a commit until the owner chooses whether to redact or publish them.
- Existing process documentation records five unresolved team decisions and states that the stage Docker image was not built; this task will not silently resolve or claim verification of them.
- The aggregate work spans infra/docs, ingest, process, and reports. Keep commits grouped by the existing plans and exclude anything that cannot be reviewed as part of this publication task.

## Progress log
- 2026-10-03  Synced remotes, reviewed `docs/STATUS.md`, relevant stage READMEs and prior plans; found no open PRs or competing remote branches. Identified the uncommitted work groups and a privacy decision needed before adding selected outputs.
- 2026-10-03  Committed the plan alone as `fdd9059`, pushed `juyuan/infra-publish-unpushed-work`, and opened draft PR #2 into `main` with only the plan. `python3 scripts/check_plan.py --files docs/plans/*.md`: passed. Initial plain `pytest` was unavailable and default `uv` cache was not writable; with `UV_CACHE_DIR=/private/tmp/codex-uv-cache`, `uv run --project src/process pytest tests -q`: 89 passed, 0 skipped; `uv run --project src/process pytest tests/scripts -q`: 21 passed.
- 2026-10-03  Added framework/docs as commit `6a3310c`, process code/tests as `68e8e5c`, and ingest v0.3 as `ed9a9b8`; all are pushed to PR #2. Ingest fixture check and `--help` passed. Selected output artifacts remain out of the PR pending the owner's privacy decision.

## Outcome
_TBD_

## Handoff
_TBD_
