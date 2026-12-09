---
title: Incremental ingest of new filings, a new processed run, extraction of new filings only, resolution and rescoring
plan_id: M5-04
milestone: 5
stage: ingest/process
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-12-08
depends_on: [M3-01, M3-02, M3-03]
course_reqs: [C5.3]
proposal_refs: ["team proposal MS5: final evaluation adding Q3 2026 claims resolved during the semester", "detailed proposal: a daily poll of the EDGAR index triggers incremental processing and rescoring of affected claims", "AGENTS.md section 5: SEC fair access, restartable and idempotent ingestion"]
created: 2026-10-08
updated: 2026-12-09
---

# M5-04 Incremental ingest and rescoring

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

New SEC filings for the 50 companies arrive in `raw/` (create-only), flow through a new `processed/` run, are extracted once per accession, resolved and rescored, and appear in a new label-store version and in the API; the claims that resolve between the data cut-offs form a frozen prospective set. The path is repeatable with a runbook and, optionally, on a schedule.

## Requirement trace

- Scope: **team extension** (team proposal MS5: Q3-2026 claims resolved during the semester).
- C5.3 (new data triggers the ML workflow); team proposal MS5 "Q3 2026 claims resolved during the semester"; detailed proposal Scalability ("new filings are processed incrementally").
- AGENTS.md section 5: `raw/` write-once; `processed/<run_id>/` code-generated, new run id each time; SEC limits (10 requests/second across all workers, declared User-Agent, backoff); ingestion restartable and idempotent. `skills/2-data-stage.md` 2.2-2.5.

## Current state (as of 2026-10-08)

- `raw/` holds 4,192 objects; the latest filing in processed has `t0` 2026-09-24 (8-K 2026-09-24, 10-Q 2026-09-22, 10-K 2026-09-09). Q3-2026 (calendar) earnings releases begin around 2026-10-20 and 10-Q deadlines fall around 2026-11-09, so a meaningful increment exists only from mid-November.
- `ingest_edgar.py` is idempotent (skips stored objects) and takes `--start`, `--max-rps` (default 5), `--user-agent` (or `$SEC_USER_AGENT`), `--dry-run`. Run report goes to `runs/`. Since `edgar-v0.4` (ADR-0018) it also reads every non-2.02 8-K with Item 7.01/8.01/9.01 and keeps earnings releases and guidance updates; `--release-scan-since` limits that scan to recent filings.
- The processed stage recomputes everything: about 100 seconds for 4,123 filings (2026-10-29, `process-0.2.0`) plus upload. Since ADR-0019 part 2 (PR #79) it reads the audit run of its raw state: its expected counts and per-filing tables come from that run, so each new raw state needs an audit run (and its upload) before `process`; t0 is SEC's acceptance time per filing.
- Known data issues that affect new data: `published_at` was Eastern wall-clock time labelled `Z` for nine CIKs until SEC corrected the field, so it is reliable per fetch, not per CIK (`docs/STATUS.md` caveat 1); ADR-0019 takes t0 from SEC's acceptance time instead (the 8-K's SGML header, the 10-K/10-Q's filing-index page stored by `edgar-v0.5`); earnings 8-Ks outside Item 2.02 are captured by the `edgar-v0.4` release scan (caveat 2, D14 decided, ADR-0018), with the title-rule limits listed there; YHOO/Altaba; exhibits vary.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-04.1 | Decide D14 (backfill of the missed non-2.02 earnings 8-Ks: SIRI x3, BIIB, CMCSA, ORLY, AMAT, and AAL IR updates) before the first incremental run, because widening the ingest scope is a re-ingest and an ask-first. Record the effect on claim counts in the final report | ADR | none | done 2026-10-25: backfill, ADR-0018 (`docs/worklog/juyuanjuyuan/1025.md`); 61 filings stored 2026-10-27 UTC (`docs/worklog/juyuanjuyuan/1026.md`, PR #67) |
| M5-04.2 | Incremental ingest window 1 (2026-11-16 to 2026-11-20) and window 2 (the weekly run of Monday 2026-12-07, M5-04.9): run the existing ingest for the 350 CIKs of `data/universe/universe_ingest_all.csv` (ADR-0020) with `--start` at the last stored date (and `--release-scan-since` at the same date, ADR-0018); refresh companyfacts and submissions snapshots (dated, create-only); at most 10 requests/second in total; User-Agent from an environment variable, never embedded in the repo; run report | new `raw/` objects; run report in `runs/` | **[SIDE EFFECT]** SEC requests; bucket writes (create-only); approval = bucket owner | done: window 1 ran on 2026-11-23 for the filings from 2026-10-29: 1,066 objects created create-only, 0 failures, 1,190 SEC requests at most 8 per second, the SEC contact on the command line only (run report `runs/run_report_2026-11-23T190337Z_964a88.json`); [Entry](../../worklog/longtimenos/1123.md) "M5-04"; PR #214. Window 2 ran in the weekly run of 2026-12-07 (`refresh_20261207_r1`) for the filings from 2026-11-30: 720 objects created, 0 failures, 740 SEC requests (`runs/run_report_2026-12-07T080546Z_9a5440.json`); [Entry](../../worklog/longtimenos/1209.md) "M5-05" |
| M5-04.3 | Append-only equivalence test: processing `raw@T1` and `raw@T2` must give identical rows for filings known at T1 (t0, features, `as_of` values; the `*_latest` diagnostics may change and are excluded); implement on the sample slice (offline) and run once on the full data; also test that every new filing's `t0` equals the audit run's `t0_acceptance.csv` (ADR-0019) | `tests/process/test_append_only.py` + a full-data check recorded | none (reads the local cache) | done 2026-12-05: `tests/process/test_append_only.py` (`src/process/append_only.py`): offline, a synthetic company built from the companyfacts snapshots of T1 and T2: old `fin_periods` rows unchanged except `xbrl.FUTURE_COLS`, `as_of` and `filing_context` identical for what T1 knew; the new filings' t0 against the audit run's `t0_acceptance.csv`. Full data (`proc_20261122_r1` -> `proc_20261123_r1`, `docs/evidence/m5/proc_20261123_r1/append_only.json`): no old row missing, sentences unchanged, no first-reported value changed, 238 of 238 new filings' t0 equal to `audit_20261123_r1`'s, no old t0 moved; the other differences are the ones explained in `checks.md` (2026-11-24). [entry](../../worklog/longtimenos/1205.md) "M5-04.3"; PR #284 |
| M5-04.4 | New processed run: `--stage all` then `--stage upload` under a new run id; update `expectations.yaml` counts in a reviewed PR (never the code to fit the data); `--compare-with` the previous run to confirm unchanged filings are byte-identical; keep `data_versions.yaml` current | `proc_<date>_rN` | **[SIDE EFFECT]** bucket write under `processed/` | done 2026-11-24: `proc_20261123_r1` (GCP VM, then `--stage upload`: 25,936 objects, none missing; 38 of 38 gates), after the audit run `audit_20261123_r1` that writes the expected counts (ADR-0017 D1; 0 gates failed). [entry](../../worklog/longtimenos/1124.md) "M5-04 (continued)"; PR #222 |
| M5-04.5 | Extract new filings only: the validated M3-02 extraction model/prompt/example/schema configuration (record its version for the November pilot; use the frozen M4-01.6 version for final-cutoff inference) over candidates from accessions not in the extractions cache; publish create-only; report counts and cost | `extractions/<run_id>/` additions | **[SIDE EFFECT]** extraction within ADR-0017 A4 ($40 per quarter at list price) and create-only publication under `extractions/` (ADR-0017 C1, C2) | done 2026-11-24: `ext_doc_v1_inc20261123` (frozen `ext_doc_v1` settings; 237 filings of 135 companies, 0 failed, 2,133 records; USD 54.84 at list price), uploaded create-only and read back. [entry](../../worklog/longtimenos/1124.md) "M5-04 (continued)"; PR #222 |
| M5-04.6 | Resolve and rescore: run the resolver on claims whose target period is now reported (`live` -> resolved), rescore the remaining open claims with the current promoted model, write a new label-store version and a diff report (newly resolved by verdict, newly open, changed predictions) | label-store version; `docs/experiments/ms5-increment-<date>.md` | **[SIDE EFFECT]** bucket write | done: `labels_20261124_r1` published (development rows unchanged; 104 live claims resolved by the new filings, 210 new live claims; `check.py` 0 errors; `docs/evidence/m5/labels_20261124_r1/`), [entry](../../worklog/longtimenos/1124.md) "M5-04 (continued)", PR #222. Open claims rescored with the frozen A0 (equal in probability to the promoted model), B2p and M4-15's families, published to `models/serving_20261124_r1/`; diff report `docs/experiments/ms5-increment-20261124.md`; [entry](../../worklog/longtimenos/1124.md) "Serving predictions for live claims (continued)", PR #223. API redeployed with them on 2026-11-24 (revision `claimledger-api-00009-84g`; [entry](../../worklog/longtimenos/1124.md) "Deploy script", PR #224) |
| M5-04.7 | Prospective set (D13): at the cut-off, list the claims issued from 2025-01-01 whose outcome was first reported after the M4-02 data cut-off and by the cut-off below (mostly Q3-2026 targets guided in 2026), with ids and hashes, and freeze the manifest; the count is probably tens of claims, not hundreds: state the expected size next to every metric that uses it | `prospective_set_<cutoff>.json` | none | done 2026-12-09: the manifest is attempt 1 of the frozen protocol `ms5_prospective_v1` (`docs/experiments/ms5-final-protocol.md`; scorer `prospective_manifest`) on the cut-off label run `labels_20261207_r1`: 122 held-out rows of 32 companies whose outcome was first reported after 2026-10-29 and before 2026-12-07 (revenue 78, capex 36, gross margin 8); 74 of them are scored revenue `level` / `yoy_pct` rows, 44 claims; identity, dates and group only, no verdict; `window_ids_sha256` `19076346...` (`docs/evidence/ms5/prospective/manifest/`); [Entry](../../worklog/longtimenos/1209.md) "M5-05" |
| M5-04.8 | Runbook and orchestration: `docs/runbooks/incremental-update.md` with the exact commands in order (ingest, process, compare, upload, extract, resolve, publish, restart the API); the same sequence as a manual workflow (`workflow_dispatch`); optionally a weekly schedule via the M5-03.5 mechanism | runbook + workflow | scheduled runs | done: `docs/runbooks/incremental-update.md` holds the commands as first run (2026-11-23/24); [entry](../../worklog/longtimenos/1124.md) "M5-04 (continued)"; PR #222. The manual entry point is `deploy/refresh/setup.sh run-now <commit>` (the same chain as the weekly run, M5-04.9), not a `workflow_dispatch`: the chain needs the VM, the SEC contact and the extraction token from Secret Manager, which GitHub Actions does not hold |
| M5-04.9 | Weekly cloud job (ADR-0017 amendments of 2026-11-24 and 2026-11-27): Cloud Scheduler starts a VM that runs the whole chain (new filings, audit, processed run, extraction of the new filings with the Claude Code CLI under longtimenos' subscription token, withdrawal readers, label run, rescoring, a create-only serving run) and releases a Cloud Run candidate only when its checks pass; a label run is published only if development and purged rows are unchanged | `deploy/refresh/`, `scripts/weekly_refresh.py`, run records under `runs/refresh/` | **[SIDE EFFECT]** service account `claimledger-refresh` (read and create-only on the bucket), weekly VM runs, LLM spend up to USD 30 per run | done: test run 10 (`refresh_20261126_r5`, 2026-11-26) was the first to release; Monday schedule on since 2026-11-27; extraction with longtimenos' Claude Code token since 2026-11-27 (Vertex AI quota denied twice; amendment of 2026-11-27; A2 comparison passed). Scheduled runs: 2026-11-30 (`refresh_20261130_r1` failed at the extraction preflight; `r2` released `serving_20261130_r1`) and 2026-12-07 (`refresh_20261207_r1`, the cut-off: `proc_20261207_r1`, 14 new filings extracted for USD 3.24 estimated, `labels_20261207_r1`, released `serving_20261207_r1`). [Entry](../../worklog/longtimenos/1124.md) "M5-04.9"; [continued](../../worklog/longtimenos/1125.md); [token](../../worklog/longtimenos/1127.md); PR #231; [Entry](../../worklog/longtimenos/1209.md) "M5-05" |

## Acceptance

- `raw/` object count increased by a known number; the ingest run report shows requests per second within the limit, zero overwrites (`if_generation_match=0`) and zero failures (or lists them).
- The append-only equivalence test passes; the new processed run's gates pass; no expectation was relaxed to pass (the diff in `expectations.yaml` is counts only, with the reason).
- The label-store version and the API show the newly resolved claims; the diff report numbers are reproducible from the run ids.
- The prospective manifest is committed before any evaluation (M5-05) reads it.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Most Q3 filings by the 50 companies appear by 2026-11-16 | `ingest_edgar.py --dry-run` on 2026-11-16 and compare submissions with `raw/`; companies with off-cycle fiscal years report on other dates |
| 2 | A full reprocess stays under a few minutes | previous run: about 100 s; time it |
| 3 | Every new 10-K/10-Q has its filing-index page in `raw/` (ADR-0019) | the audit run's evidence `periodic_filings_with_stored_filing_index` reads "N of N" |
| 4 | The raw cache needed by `process` can be updated incrementally | `fetch_raw` skips verified objects (`src/process/README.md`); confirm |
| 5 | Q3 2026 claims exist in meaningful numbers | count in the 2026 Q2 earnings releases already in `raw/` (tier 3, target period Q3 2026) |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D14 backfill | backfill; document | decided 2026-10-25: backfill (ADR-0018) | backfill changes the claim population; the new filings need audit rows before a processed run reads them (ADR-0017) |
| Incremental processing | full recompute with a new run id; process only new accessions | full recompute | simple, deterministic, fast enough |
| Cut-off | the label run of the weekly refresh of Mon 2026-12-07 (M5-04.9); if that run fails, the last published label run | set 2026-12-06 in the MS5 schedule (the course moved the deadline to 2026-12-15; the earlier 2026-12-04 date had no run) | everything after is outside the final evaluation; M5-01.8 builds the final bundle on this run |
| Schedule in production | weekly; none | decided 2026-10-27 (ADR-0017 F2): no schedule; the pipeline runs when the company list changes and each such run also ingests new filings of the companies already listed; windows 1 and 2 are started by hand | the course asks for triggers by new data or code (M5-03) |

## Risks and fallbacks

- Few resolved prospective claims: report the number; do not pad. The held-out result from M4-02 remains the main evidence.
- A silent SEC rate-limit violation: the shared token bucket and the run report prove compliance; stop on repeated 429.
- New data changes `expectations.yaml` counts: that is expected; any gate failure for another reason stops the run (never relax a gate).
- New incremental-ingest scripts must read the owner's SEC contact from an environment variable, never embed it (D9 / ADR-0001). The pre-existing selected audit bundle is shared unchanged by owner approval; this does not authorize adding the contact to new files.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-08 | juyuan (owner) | modify | D9 decided in ADR-0001; future SEC request scripts continue to use an environment variable. |
| 2026-10-25 | juyuanjuyuan (team decision) | modify | D14 decided: backfill (ADR-0018). M5-04.1 done; M5-04.2 passes `--release-scan-since`; current-state lines updated. |
| 2026-10-27 | juyuanjuyuan (team decision; agent session) | modify | ADR-0017 accepted 2026-10-27: M5-04.5 side effect under A4 and C1/C2; the schedule row decided by F2 (no schedule, the two windows started by hand). |
| 2026-10-28 | juyuanjuyuan (owner of ingest/process/audit; agent session) | modify | ADR-0019: t0 from SEC's acceptance time, not the per-CIK `published_at` rule. Current state, M5-04.3 and assumption 3 replaced in place. Tasks and status otherwise unchanged. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | modify | D25 decided (ADR-0020): M5-04.2 ingests the 350 CIKs of `universe_ingest_all.csv`. Status unchanged. |
| 2026-10-29 | juyuanjuyuan (owner of ingest/process/audit; agent session) | modify | ADR-0019 part 2 built (`process-0.2.0`, PR #79): the current-state line on the processed stage replaced in place (audit run inputs, acceptance-time t0). Tasks and status unchanged. |
| 2026-11-23 | longtimenos (agent session) | modify | longtimenos takes M5-04 (owner was TBD) and starts it: status `in-progress`. The first incremental update runs now for the filings after 2026-10-29 (`docs/worklog/longtimenos/1123.md`); tasks unchanged. |
| 2026-11-24 | longtimenos (owner; agent session) | follow | First incremental update run: M5-04.4 and M5-04.5 done; M5-04.2 (window 1 done), M5-04.3 (full-data check done), M5-04.6 (label run published) and M5-04.8 `in-progress`. Plan status, owner, dates and dependencies unchanged. |
| | | | |
| 2026-11-24 | longtimenos (owner; agent session) | follow | M5-04.6 done: the open claims of `labels_20261124_r1` rescored and published (`models/serving_20261124_r1/`), diff report `docs/experiments/ms5-increment-20261124.md` (`docs/worklog/longtimenos/1124.md`, entry "Serving predictions for live claims (continued)"). The API is not redeployed yet. Plan status, dates and owner unchanged. |
| 2026-11-24 | longtimenos (owner; agent session) | follow | The API is redeployed on `labels_20261124_r1` with the serving tables (revision `claimledger-api-00009-84g`; `docs/worklog/longtimenos/1124.md`, entry "Deploy script", PR #224); the M5-04.6 row says so. Plan status, dates and owner unchanged. |
| 2026-12-05 | longtimenos (owner; agent session) | follow | M5-04.3 done: the offline append-only test and the t0 check against the audit run (`docs/worklog/longtimenos/1205.md`). Plan status, owner, dates and dependencies unchanged. |

| 2026-11-25 | longtimenos (owner; agent session) | follow | M5-04.9 added (`docs/worklog/longtimenos/1124.md`, entry "M5-04.9"): longtimenos decided on 2026-11-24 that the whole chain runs in the cloud on a weekly schedule (ADR-0017 amendment). Plan status, dates and dependencies unchanged. |
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: due moved to Tue 2026-12-15. Internal due 2026-12-08 (was 2026-12-04). Cut-off moved to the weekly refresh of 2026-12-07 (decision row, M5-04.2 window 2, M5-04.7). Owner and status unchanged. Index and roadmap rows synced. |
| 2026-12-05 | longtimenos (owner; agent session) | follow | M5-04.7 in progress (draft): the manifest builder exists and runs as the first attempt of the MS5 protocol (M5-05.1, draft). Plan status, dates and owner unchanged. |
| 2026-12-09 | longtimenos (owner; agent session) | follow | M5-04.2 (window 2 = the weekly run of 2026-12-07), .7 (the frozen manifest), .8 (manual entry point `setup.sh run-now`) and .9 done (`docs/worklog/longtimenos/1209.md`, entry "M5-05"). M5-04.3 is done on its own branch (`longtimenos/process-m5-04-append-only-test`); the plan becomes `done` when that branch is merged. Status, owner and dates unchanged. |
| 2026-12-09 | longtimenos (owner; agent session) | follow | Status `done`: every task is `done` (M5-04.3 by PR #284, M5-04.2 and .7 by PR #286). Index and roadmap rows synced. |
