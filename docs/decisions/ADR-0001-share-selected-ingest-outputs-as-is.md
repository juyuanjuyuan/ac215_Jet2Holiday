# ADR-0001: Share selected ingest outputs as-is in the private repository

- Status: accepted
- Date: 2026-10-08
- Raised by: juyuan, in `docs/worklog/juyuan/1003.md#share-selected-ingest_outputs-files-through-git` and D9 in `docs/plans/README.md`
- Decided by: repository owner, explicit publication instruction on 2026-10-08 (PR #4)

## Context
The six audit inputs in `src/process/common.py` are required to reproduce the process stage without a local bucket fetch. The selected reports and scripts also record how the audit was run. The earlier share plan held them pending a decision because eight files contain the owner's SEC User-Agent contact. The repository is private, and the owner explicitly approved publishing these existing files unchanged after that fact was called out. Third-party email addresses in `ingest_outputs/full/` are a separate dataset and remain excluded.

## Options
1. Keep the selected files local: avoids sharing the owner's contact, but teammates cannot reproduce the audit or run `process` without recreating the inputs.
2. Redact the existing contact before sharing: reduces contact exposure but changes the audit artifacts after the fact and needs careful consistency checks.
3. Share the selected whitelist unchanged in this private repository: makes the audit reproducible with the contact visible to repository collaborators; approved by the owner.

## Decision
Share the 58 whitelist-eligible files under `ingest_outputs/` unchanged in PR #4. Do not add ignored caches, scratch data, `full/`, or `pilot/`. New scripts that make SEC requests must read the User-Agent contact from an environment variable rather than embedding it.

## Consequences
The selected bundle (2,272,815 bytes) becomes available to collaborators after PR #4 merges. Eight files contain the owner's SEC contact. No stage interface changes. `raw_cache/`, `processed_local/`, `full/`, `pilot/`, and other audit evidence remain ignored. Future additions to the whitelist still need an explicit plan and privacy review.

## Rollback plan
If the owner changes this decision, revert the added files and remove their whitelist entries in a follow-up PR. This will not erase the files from Git history; purging history would require a separate, explicit decision because it rewrites shared history.
