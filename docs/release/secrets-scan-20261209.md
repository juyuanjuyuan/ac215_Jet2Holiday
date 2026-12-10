# Secrets and privacy scan, 2026-12-09 (M5-08.4)

Scope: every commit on every ref of the local clone (`git log --all -p`), fetched 2026-12-09 at `origin/main` `cc76dfba`; and the tracked
tree at that commit. Method: targeted patterns, not a dedicated scanner. Counts and file names only; no matched value is written here.

## Keys and tokens (whole history)

| Pattern | What it finds | Matches |
|---|---|---|
| `AKIA[0-9A-Z]{16}` | AWS access key id | 0 |
| `-----BEGIN (RSA \|EC \|OPENSSH )?PRIVATE KEY` | private key | 0 |
| `"type": *"service_account"` | Google service-account key file | 0 |
| `sk-ant-...` | Anthropic API key or Claude Code OAuth token | 0 |
| `ghp_...` | GitHub personal access token | 0 |
| `AIza...` | Google API key | 0 |
| `xox[baprs]-...` | Slack token | 0 |
| `sk-...` (32+ characters) | OpenAI-style API key | 0 |
| file names `.env`, `credentials.json`, `*.pem`, `service*account*.json` | credential files ever committed | 0 |

## E-mail addresses (tracked tree)
- Company addresses (for example investor-relations contacts) appear inside quoted SEC filing text; they are public and expected.
- `@ac215-508218.iam.gserviceaccount.com`: service-account names (not secrets).
- Team members' Harvard addresses appear in 22 files: 10 work logs (2026-10-15 to 2026-11-04) and two MS2/MS3 evidence files (for
  example the gcloud account in a command's output), and 10 files that use one of two members' addresses as the **SEC User-Agent contact**:
  `src/ingest/ingest_edgar.py` (usage text and `--help` example), `ingest_outputs/audit/scripts/common.py` (constants `SEC_UA` and
  `HARVARD`) and `make_report.py`, `ingest_outputs/scripts/launch_full.sh` and `build_report.py`, `explain_8k_deviations.py`, the ingest and audit reports
  and `ingest_edgar_v0.3.diff`. The plan says the User-Agent comes from an environment variable and is never embedded in the repository
  (M5-04.2; ADR-0017 B2); the weekly run already reads it from Secret Manager.
- **A personal Gmail address of one member appears once**, in `docs/worklog/longtimenos/1015.md` (line 138, the account of a first upload
  attempt). It is a privacy issue, not a credential.

## What to do (owner's decision; AGENTS.md section 6)
1. The Gmail address: replace it with "a personal Google account" in the current tree (a privacy fix to a closed day file; CI only
   warns). Removing it from history needs a history rewrite, which is ask-first and would change every later commit hash; the default
   is not to rewrite. **Done 2026-12-09** in the current tree (longtimenos' decision); history not rewritten.
2. The SEC contact in code: replace it with `$SEC_USER_AGENT` / a placeholder such as `"ClaimLedger AC215 <contact e-mail>"` in
   `src/ingest/ingest_edgar.py` and the audit scripts (stage owner of ingest and audit: juyuanjuyuan); reports and logs that record a
   past run can stay. **Done 2026-12-09** (juyuanjuyuan, PR #292): the six scripts read `$SEC_USER_AGENT` (the audit's account check
   reads `$AUDIT_GCLOUD_ACCOUNT`) or describe the account in words; the reports and `ingest_edgar_v0.3.diff` keep it (past runs).
3. The other Harvard addresses: keep (course accounts of the authors), unless a member asks for theirs to be removed.
4. Rerun this scan on the release commit (M5-08.3 gate A).
