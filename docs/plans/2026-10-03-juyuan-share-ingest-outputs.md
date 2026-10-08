---
title: Share the ingest/audit/process reports, scripts and audit inputs through git (stop ignoring them)
owner: juyuan
agent: claude-code
stage: infra
status: done
branch: (not created; uncommitted on universe-2015-nasdaq-top50)
created: 2026-10-03
updated: 2026-10-03
related: [docs/plans/2026-10-03-juyuan-record-unpushed-work.md, docs/plans/2026-10-02-juyuan-processed-layer.md, docs/plans/2026-09-29-juyuan-raw-layer-audit.md]
---

# Share selected `ingest_outputs/` files through git

## Goal
`.gitignore` currently ignores all of `ingest_outputs/`, so teammates cannot read the ingest, audit and process reports or the scripts behind them, and cannot run `src/process`
(it reads six audit files from `ingest_outputs/audit/`). The owner decided these should be shared. Track the small, valuable files; keep the bulky regenerable data local.

## Context read
- `src/process/common.py`: `AUDIT_FILES` requires `audit/c2_published_at_classification.csv`, `audit/audit_report.md`, `audit/8k_exhibits.csv`, `audit/d1_outliers_perdoc.csv`, `audit/f2_sweep_results.csv`, `audit/companyfacts_per_filing.csv`;
  the inventory it needs is `raw_cache/_inventory_raw.jsonl`, which `fetch_raw` regenerates.
- Sizes measured today: reports and scripts 0.59 MB; plus the six audit files 1.77 MB; all of `audit/` 14.7 MB (largest file 4.6 MB); `raw_cache` 8.0 GB and `processed_local` 2.5 GB (always ignored).
- Content scan: no credentials or tokens. Third-party email addresses (company IR contacts scraped from press releases) appear only in `full/ex99_analysis*.csv` and `full/candidate_revisions_raw.csv`.
  The owner's own Harvard email appears in 8 of the files to be shared (SEC User-Agent strings, account names). The GitHub repo is private (anonymous API request returns 404).
- The owner chose "tier A" (reports, scripts, the six audit inputs; about 1.8 MB).

## Scope and non-goals
- In scope: replace the `ingest_outputs/` line in `.gitignore` with a whitelist; update every doc that says these files are local-only (STATUS, AGENTS.md, README, `src/process/README.md`, the earlier plans' Handoff notes).
- Not doing: committing or staging anything, editing the contents of any report or script (including the owner's email), tracking `full/`, `pilot/`, the rest of `audit/`, `raw_cache/`, `processed_local/`, or touching GCS.

## Plan
1. Replace `ingest_outputs/` in `.gitignore` with: ignore everything under `ingest_outputs/`, then re-include top-level `*.md`, `ingest_edgar_v0.3.diff`, `scripts/`, `audit/scripts/`, the two audit reports and the six audit inputs.
2. Verify with `git ls-files --others --exclude-standard ingest_outputs` (exact list, total size, nothing over 5 MB), `git check-ignore` on the bulky directories and the third-party-email CSVs, and a programmatic check that every path in `AUDIT_FILES` is not ignored.
3. Update the docs listed in Scope.
4. Close this plan.

## Verification
- The would-be-tracked list equals the intended tier A set; its total size is about 1.8 MB; `raw_cache/`, `processed_local/`, `full/`, `pilot/` and the other audit files are still ignored.
- All six `AUDIT_FILES` paths are not ignored.
- `python3 scripts/check_plan.py --files docs/plans/*.md` passes; `uv run --project src/process pytest tests -q` unchanged (89 passed).

## Risks and open questions
- The owner's email is inside files that will become trackable (listed in Outcome). Content was not altered. The owner decides whether to redact before committing; once committed it stays in git history.
- `audit/scripts/common.py` hard-codes the owner's SEC User-Agent. A teammate running those scripts would send requests under the owner's contact. Better: read it from an environment variable (a code change, left for a separate task).
- A whitelist `.gitignore` is easy to get wrong; the verification above guards it. Sharing another file later means editing the whitelist in a PR with a plan.

## Progress log
- 2026-10-03  Measured sizes, scanned content, owner chose tier A; plan written.
- 2026-10-03  `.gitignore` whitelist written and verified; docs updated; plan closed.
- 2026-10-08  Addendum: the owner explicitly approved sharing the selected bundle with the existing SEC User-Agent contact unchanged in the private repository. ADR-0001 records D9; the 58 whitelist-eligible files are included in PR #4. Ignored caches, scratch, `full/`, and `pilot/` remain excluded.

## Outcome
`.gitignore` now ignores everything under `ingest_outputs/` except a whitelist (lines 5-23 of the file). `git ls-files --others --exclude-standard ingest_outputs` lists exactly **57 files, 2.16 MB, largest 0.69 MB** (`audit/8k_exhibits.csv`):
- top level: `ingest_report.md`, `process_report_en.md`, `process_report_zh.md`, `ingest_edgar_v0.3.diff`;
- `scripts/` (15 files) and `audit/scripts/` (37 files);
- `audit/audit_report.md`, `audit/audit_report_zh.md` and the five CSVs `c2_published_at_classification`, `8k_exhibits`, `d1_outliers_perdoc`, `f2_sweep_results`, `companyfacts_per_filing`.
All six paths in `AUDIT_FILES` (`src/process/common.py`) are not ignored. Still ignored (checked with `git check-ignore`): `raw_cache/` (8 GB), `processed_local/` (2.5 GB), `full/` (contains third-party email addresses), `pilot/`, the other audit files (`runs_reports.json`, `bucket_iam.json`, `fullpass_results.jsonl`, ...), `__pycache__`.
No file in the shared set contains a third-party email address or a credential-like string.

Docs updated to stop saying these files are local-only: `AGENTS.md` (intro and repo map), `skills/6-handoff-and-pr.md`, `README.md` (layout), `src/process/README.md` (inputs), `docs/STATUS.md` (stage row, caveat source, unpushed-work table, reproducibility gaps),
and the Handoff or header notes of the four earlier plans.

Verified: `python3 scripts/check_plan.py --files docs/plans/*.md` and `uv run --project src/process pytest tests -q` (see the final run in the session; 89 passed expected). Not verified: a fresh clone running `src/process`: nothing is committed, so this was checked only by path (`git check-ignore`), not by an actual clone;
`inventory` for `src/process` comes from `raw_cache/_inventory_raw.jsonl`, built by `fetch_raw`, which needs bucket access.

## Handoff
- **Historical note (2026-10-03):** the shared set contains the owner's Harvard email (SEC User-Agent and account name) in 8 files: `ingest_report.md`, `audit/audit_report.md`, `audit/audit_report_zh.md`, `audit/scripts/common.py`, `audit/scripts/make_report.py`,
  `scripts/build_report.py`, `scripts/explain_8k_deviations.py`, `scripts/launch_full.sh` (`ingest_edgar_v0.3.diff` only has the placeholder `you@...`). Contents were not altered. The repo is private, but git history is hard to rewrite: redact first or accept it.
- It was recorded as unresolved at plan closure. On 2026-10-08 the owner explicitly accepted sharing this existing bundle unchanged in the private repository (ADR-0001); PR #4 proposes the 58 whitelist-eligible files. Do not treat the historical warning as a pending decision.
- To check the contact-bearing files without printing the address: `rg -l 'juyuanhuang@' ingest_outputs/scripts ingest_outputs/audit/scripts ingest_outputs/*.md ingest_outputs/audit/*.md`.
- The current whitelist stages 58 files (2,272,815 bytes). Ignored caches, `full/`, `pilot/`, and other audit evidence remain excluded.
- Follow-up task, not done: make the SEC User-Agent in `ingest_outputs/audit/scripts/common.py` and the other scripts an environment variable so teammates do not use the owner's contact.
- To share one more file later: add a `!` line to the whitelist in `.gitignore` in a PR with a plan; keep files small and free of third-party personal data.
- 2026-10-08 update: the privacy choice above was resolved by the owner for this existing selected bundle. It does not authorize embedding the contact in new scripts; use an environment variable for future SEC requests. See ADR-0001.
