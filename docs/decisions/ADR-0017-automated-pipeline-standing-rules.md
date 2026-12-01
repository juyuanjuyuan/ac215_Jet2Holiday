# ADR-0017: An automated pipeline from the company list to verdicts, under standing rules

- Status: accepted 2026-10-27 (A1 revised 2026-10-28: company claims instead of one runner; it changes AGENTS.md sections 2, 5 and 6,
  those edits merged with this file in PR #66). 2026-10-29: A3's amount is USD 40 per added company (ADR-0020, the owner's decision);
  the D25 rule and list are adopted by ADR-0020. D2 built 2026-10-29 in `audit-0.3.0` and `process-0.3.0` (PR #83): a contained gate
  failure holds the companies it belongs to; more than 10% of the companies held stops the run (a limit chosen in that PR)
- Date: 2026-10-24
- Raised by: juyuanjuyuan, in `docs/worklog/juyuanjuyuan/1024.md`
- Decided by: the team, 2026-10-27, on the owner's answers of 2026-10-24 (below), relayed by juyuanjuyuan in the agent session; the
  owner confirmed A2 and F2 the same day. The PR that sets this status is the record
- Related: D25 (company set), D17 (derived-layer prefixes), D5 (LLM provider and caps), M5-04 (incremental update), ADR-0001

## Context

- Every step of the 50-company build was executed by AI agents: universe (2026-09-25), ingest (`docs/worklog/juyuan/0928.md`), raw
  audit (`0929.md`), `processed/` (`1002.md`), extraction (the five M2-05.4 shard entries of 2026-10-15/16) and resolution
  (`docs/worklog/paranxia919/1017.md`). People decided and approved; they did not run the steps.
- D25 proposes adding companies. Done the same way, every addition repeats a two-day raw audit, a hand encoding of its findings into
  `src/process/config/`, a multi-person extraction run and per-run approvals.
- What stops an unattended rerun today (code reading on 2026-10-21; nothing was run):
  1. The universe build saved no code: only `data/universe/universe.csv` (135 companies examined) and its README.
  2. The raw audit is 31 one-off Python files in `ingest_outputs/audit/scripts/`, with a hard-coded checkout path (the folder's former
     name `ac215_Jet2Holidy`), account and SEC contact, plus document-by-document reading by the agent.
  3. `process` stops unless the audit covers every filing. Gate `A3.class_matches_audit_c2` (`src/process/filings.py:119`) needs one row
     per filing in `ingest_outputs/audit/c2_published_at_classification.csv` and stops stage A on failure (`stage_clean.py:29`);
     `D1`, `D4` and `D5` compare exact counts in `config/expectations.yaml` and the audit's per-accession tables. The three filings added to
     `raw/` on 2026-10-10 (COST 10-K `0000909832-26-000093`, REGN 8-K `0001104659-26-113895`, TSLA 8-K `0001628280-26-064366`) have no
     rows there, so a fresh `fetch_raw` plus `process` run would stop at A3 even for the current 50 companies.
  4. Audit findings are encoded per company by hand: `config/t0_overrides.yaml` (9 CIKs), `config/scope.yaml`,
     `config/expectations.yaml`, and DISH, AAL and YHOO literals in `src/process/qc_checks.py`.
  5. The extraction runner (`src/extract/run.py`) runs `claude -p` under a person's login, assigns shards to five handles, builds shards
     over a whole processed run, refuses to change an assignment (`run.py:510`) and has no "new accessions only" mode. Upload needs
     `upload.approved_by` (`run.py:651`).
  6. No orchestrator: `make run` covers the five-company sample; `make run-full` runs ingest as a dry run, then `process`. Agents copied
     inputs between stages and published outputs by hand.
  7. AGENTS.md asks a person at every run: spend (6.3), credentials and per-account bucket access (3, 6.7), gate expectations (6.5), a
     work log entry before any GCS write (2); the universe is fixed (5).
- Cost reference: `ext_doc_v1` shards 1, 3, 4 and 5 reported $164.17 to $175.07 each at list price for 808 filings (about $0.21 per
  filing). 4,040 filings for 50 companies is about 80 filings and $17 per company. All five shards ran on 2026-10-15/16.

## Options

1. Keep the manual path: each addition repeats the audit, the configuration and the extraction by hand, with approvals per run.
2. Automate every step after people choose the companies, under standing rules written once (this ADR).
3. Automate the choice of companies too. Rejected: D25 requires the selection rule to be fixed in advance by people.

## Decision

**Option 2.** People do two things: they set the company selection rule (D25) and merge the PR that adds the list, and they merge the
pipeline's version PRs. Everything in between runs without a person, under these rules (the owner's answers of 2026-10-24; the ids
follow the decision form):

| Id | Rule |
|---|---|
| A1 | Extraction runs on the team's Claude school accounts through the existing CLI runner, because the accounts' usage covers the cost of the large backfill. Work is split by company claims, as the `ext_doc_v1` shards split filings: once the company list exists, each teammate claims a number of companies, extracts them under their own Google account (B1) and their own Claude school account, and their own agent monitors the run. Only extraction is claimed: one operator runs ingest, the audit stage, `process` and resolve once for all companies, because SEC fair access allows at most 10 requests/second across all workers and the downstream stages read one processed run. Vertex AI in the team project `ac215-508218` replaces it later. (Revised 2026-10-28 by the owner, juyuanjuyuan: the 2026-10-24 answer was one runner over every pending filing; claims spread the usage over the teammates' accounts. Limiting claims to extraction: the owner, the same day.) |
| A2 | Added companies use the frozen `ext_doc_v1` configuration (model `claude-sonnet-5-5`, prompts, `examples_v1`) under a new run id, so every claim stays comparable. Any change of model, prompt, examples or runner, including the switch to Vertex AI, is a new run id and is first compared with the current runner on the same sample of filings. Retiring the model means one re-extraction of every company, approved separately. |
| A3 | Approving a company approves up to $25 of extraction for it, at list price. A company that would exceed it stops and waits for a person. |
| A4 | New filings of existing companies: up to $40 per quarter at list price. On the school accounts, A3 and A4 are usage caps measured at list price, not money spent. |
| B1 | The pipeline runs under the operator's own Google account, with the bucket access the bucket owner grants per account (AGENTS.md section 3): no service account, no key files. The create-only rule then rests on the code, not necessarily on the account's roles: every write the pipeline makes uses `if_generation_match=0` or `gcloud storage cp --no-clobber`. Two uploads do not today, the `runs/` reports of `src/ingest/ingest_edgar.py:320` and `src/ingest/ingest_market.py:150` (plain uploads under a random name); the orchestrator PR makes them create-only. On `403` or `Reauthentication failed` the run stops until the operator logs in again (AGENTS.md section 3). |
| B2 | The SEC User-Agent contact is the owner's email, read from the environment (ADR-0001, D9). |
| C1 | Create-only writes by the pipeline under `raw/`, `processed/<run_id>/`, `extractions/<run_id>/`, `labels/<version>/` and `runs/` are approved in advance. Deleting or overwriting stays a person's call (AGENTS.md section 5). |
| C2 | D17: derived layers keep separate top-level prefixes, as used now (`extractions/`, `labels/`; later `models/`, `serving/`). |
| D1 | Gate expectations come from an independent audit stage, separate code from `process`, that runs on every new raw state and writes the per-filing tables and the expected counts `process` checks. A run passes only when both agree. Expectations written this way for legitimately grown data are not a relaxation (AGENTS.md 6.5); changing gate code is. |
| D2 | A gate failure that is not legitimate data growth stops only the affected company; the rest of the run continues. An agent may add per-company data entries (for example an MD&A location method) only when the audit stage reaches the same result. Any change to gate code waits for a person. |
| E1 | Each run writes its work log entry as handle `pipeline-bot` (`docs/worklog/pipeline-bot/MMDD.md`) before its first GCS write, on a branch `pipeline-bot/<stage>-<slug>`. `scripts/check_worklog.py` already accepts any lowercase handle. |
| E2 | The pipeline opens a PR that updates `data_versions.yaml` and `docs/STATUS.md`; a person merges it. Downstream stages read the new version only after that merge. |
| F1 | People set the selection rule (D25: fixed in advance, keyed by CIK, chosen as of a fixed date, delisted companies kept); code builds the list; merging the PR that adds the list starts the pipeline. |
| F2 | The pipeline runs when the company list changes; there is no schedule. Each such run also ingests new filings of the companies already in the list (ingest is idempotent), within A4. The two M5-04 windows (2026-11-16 to 2026-11-20, and 2026-12-04) are started by hand. |

The owner changed B1 the same day: the form's answer was a dedicated read and create-only service account, dropped as one more account
to create and manage. Two details came from the review of the answers, and the owner confirmed both on 2026-10-27: the comparison before
any runner switch (A2), and the refresh of existing companies plus the manual M5-04 starts (F2).

Not covered: the D25 selection rule itself; how the held-out set (M4-02) and the ADR-0015 run treat added companies; the identity of a run
that leaves a person's machine (personal logins stay on their owner's machine, AGENTS.md section 3; M3-03.3 plans a least-privilege
identity for Vertex AI jobs).

## Consequences

- **AGENTS.md (this PR):** section 2 (`pipeline-bot` entries), section 5 (the universe changes only through an accepted selection-rule
  ADR; the pipeline's create-only writes), section 6 items 1, 3 and 5 (the standing exceptions). Section 3 stays as it is (B1).
- **Building it** (separate PRs, each with its own work log entry; stage owners tagged):
  1. Extraction (`src/extract`, owner longtimenos): shards made of claimed companies instead of shuffled filings, claimed by a teammate
     (A1); only accessions no earlier run extracted; the A3 and A4 caps checked against the reported cost.
  2. Audit stage (new `src/audit`): the scripts of `ingest_outputs/audit/scripts/` made parameterized and rerunnable, writing the tables
     `process` reads and the expected counts.
  3. Process (`src/process`): per-company facts read from data instead of literals; `t0` from the SEC acceptance time for every filing
     (the SGML header for 8-Ks; the EDGAR index page for 10-K/10-Q, which ingest would store), so `t0_overrides.yaml` is no longer
     written by hand; per-company gate failures (D2).
  4. Universe builder: code that turns the D25 rule into `data/universe/` rows.
  5. Orchestrator: chains the stages by run id (the operator's run of ingest, audit and `process`, the claimants' extraction shards, then
     the operator's resolve), writes the `pipeline-bot` entry, publishes create-only (including the two `runs/`
     report uploads of ingest, B1) and opens the version PR.
- **On acceptance, before merge** (AGENTS.md section 9): the roadmap register rows D5 (extraction provider and caps), D17 (decided) and
  D25 (the process part), the plans that list them, `docs/architecture.md` (prefixes) and `docs/STATUS.md`.
- **Easier:** adding companies and the M5-04 increments without repeating the audit and the extraction by hand.
  **Harder:** the audit stage is new code to maintain. The pipeline runs on the operator's and the claimants' machines under their logins, so
  each of them keeps their part going (logins, machine awake, restarts), and an overwrite is prevented by the code, not necessarily by the account's roles (B1).

## Rollback plan

Stop running the pipeline, return AGENTS.md sections 2, 5 and 6 to their previous wording in a reviewed PR, and mark this ADR `rejected`
or `superseded`. Objects already written stay (create-only), identified by their run ids.

## Amendments
- 2026-11-24 (longtimenos, terminal; plan task M5-04.9, work log `docs/worklog/longtimenos/1124.md`, entry "M5-04.9"): the chain also
  runs in the cloud on a schedule, so that new filings reach the served predictions without a person.
  - **F2:** besides the runs a company-list change starts, a weekly run (Cloud Scheduler, Mondays, after M5-03's retraining) ingests the
    new filings of the listed companies and carries them to the served predictions. It never adds companies.
  - **B1:** the weekly run uses a dedicated service account, `claimledger-refresh`, instead of a person's account. On `gs://claimledger`
    it may read and create objects, not delete or overwrite them (`roles/storage.objectViewer` and `roles/storage.objectCreator`); it
    may also run Vertex AI jobs and deploy the API's Cloud Run service. No key file exists; the SEC User-Agent (B2) comes from Secret
    Manager.
  - **A1, A2:** the weekly run calls the frozen `ext_doc_v1` configuration (model `claude-sonnet-5-5`, prompts, `examples_v1`) through
    Vertex AI in `ac215-508218`, billed to the project, instead of the CLI on the school accounts. As A2 requires, the Vertex runner is
    compared with the current runner on already-extracted filings before its first use, and the comparison is recorded.
  - **A4:** a weekly run stops before extraction when its estimate exceeds USD 30 at list price, and waits for a person.
  - **Release:** the run publishes its serving tables create-only, deploys a candidate revision with no traffic, and moves traffic to it
    only when its checks pass (held-out access log unchanged, row counts, sha256 of every input, the smoke test); otherwise the serving
    revision keeps all traffic. longtimenos approved these gated deploys in advance.
  - **E1:** the weekly run has no GitHub credentials, so it writes its run record under `runs/` in the bucket before its first other
    write, instead of a `pipeline-bot` work log entry; the next person's entry cites it. **E2** is unchanged: a person merges the PR
    that updates `data_versions.yaml` and `docs/STATUS.md`.
- 2026-11-27 (longtimenos, terminal; plan task M5-04.9, work log `docs/worklog/longtimenos/1127.md`, entry "M5-04.9 (continued)"):
  Vertex AI refused the `anthropic-claude-sonnet` quota twice (requests of 2026-11-24 and 2026-11-26), so the weekly run could not
  extract.
  - **A1, A2:** the weekly run calls the same frozen `ext_doc_v1` configuration through the Claude Code CLI under longtimenos' own Claude
    subscription, as A1's runs did, instead of Vertex AI. The CLI of the refresh image authenticates with a long-lived token that
    longtimenos created with `claude setup-token` (runner kind `claude-cli-token`). The token is in Secret Manager
    (`claude-code-oauth-token`, us-central1); only `claimledger-refresh` may read it. The VM's startup script passes it to the container
    by name, so it is never in the repository, the image or a log. Without it the run skips extraction. The calls use the
    subscription's usage, not project billing; a usage-limit wait longer than 2 hours fails the extraction step and the run releases
    nothing that week. A usage limit at the preflight's test call is waited out for at most 4 hours (added 2026-11-30, after the
    first scheduled run stopped there). The A4 cap (USD 30 at list price) still bounds a run. As A2 requires, this runner is compared with the current runner
    on already-extracted filings before its first use, and the comparison is recorded.
