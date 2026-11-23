---
title: LLM few-shot batch extraction and quality control
plan_id: M3-02
milestone: 3
stage: extract
status: done
owner: paranxia919
reviewers: []
internal_due: 2026-11-02
depends_on: [M2-04, M2-05]
course_reqs: []
proposal_refs: ["ADR-0005: few-shot extraction as preprocessing", "M2-05: versioned proposition schema and extraction audit"]
created: 2026-10-08
updated: 2026-11-23
---

# M3-02 LLM few-shot batch extraction and quality control

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

A fixed LLM, prompt, few-shot example set and schema generate traceable propositions for resolver and predictor inputs. Version the inference configuration, examples, cached outputs and quality audit for reproducible preprocessing.

## Requirement trace

- Supports reliable data preparation for the single outcome prediction task (ADR-0005). C3.1/C3.2 training evidence is provided by M3-03 and M3-04; C3.3 applicability is documented in M3-03.9.
- Use M2-05 proposition schema and B0/B1 checks. Extraction examples/audits and XBRL outcome labels have different roles.

## Current state (as of 2026-11-23)

- Five runs with the one frozen configuration of `ext_doc_v1` (model, prompts, `examples_v1`, verifier): `ext_doc_v1` (MS2, the 50,
  `proc_20261002_r2`, 4,040 filings, 43,236 records); `ext_doc_v1_d25` (five shards by company claims, ADR-0020, `proc_20261030_r2`,
  17,074 filings, 149,989 records); `ext_doc_v1_d25b` (the 41 companies PR #97 brought back, `proc_20261104_r1`, 2,860 filings,
  17,610 records); `ext_doc_v1_d25c` (the 6 companies `proc_20261120_r1` brought back, 569 filings, 4,771 records); `ext_doc_v1_d25d` (the 5
  companies `proc_20261122_r1` brought back, 342 filings, 1,302 records). All are uploaded create-only under `extractions/<run>/`. The
  label store `labels_20261106_r1` (M3-01.11) reads the first three; `labels_20261122_r2` (M4-14.6) reads the first four; no label run
  reads `ext_doc_v1_d25d` yet (M4-14.8).
- Still out: in-scope filings without a fiscal year (17 at `ext_doc_v1_d25`, `docs/extraction/d25_runbook.md`; 2 of FF at
  `ext_doc_v1_d25d`). Every company of the 350 has an extraction run.
- Quality: the automated checks (schema validity, quote grounding, verifier counts). The `ext_doc_v1` output was reviewed by team
  members, not yet documented (ADR-0016); there is no independent quality set (M3-02.2, deferred to MS4).
- Run record and handoff: `src/extract/README.md`, "MS3 runs and handoff".

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M3-02.1 | Freeze extraction configuration: provider, immutable model version where available, release date, prompt, few-shot ids/hashes, schema, decoding settings and contemporaneous fiscal context builder. Document provider terms and runtime requirements | `src/extract/config/` + config manifest | none | done 2026-11-11 ([entry](../../worklog/paranxia919/1111.md), PR #130): `config/extraction.yaml` (frozen 2026-10-15) and its copies `extraction_d25.yaml`, `extraction_d25b.yaml` fix model `claude-sonnet-5-5`, effort, prompts, example ids with the examples file's sha256, schema and runner settings; every record carries the prompt, example, schema and input sha256; the fiscal-context line comes from `filing_meta`. Not recorded: the model's release date and the provider's terms (Claude Code logins, ADR-0017 A1-A4); the CLI has no temperature |
| M3-02.2 | Independent extraction quality set, accession-disjoint from examples and prompt-development rows; hash it before comparing changes. Pre-2025 data for development; outcome-heldout data untouched until M4-02 | extraction audit manifest | none | cut 2026-11-12 (team decision: no human checks in the data part; ADR-0016 rejected). Reports give the extraction's automated checks (AGENTS.md section 5) and call no number accuracy. An agreement figure against an LLM-labelled set would be a new automated check, in its own task |
| M3-02.3 | Batch inference runner: structured output validation, bounded retries, idempotency and cache key containing source/input, prompt/example, model and schema hashes; record raw response, usage and errors. Cache ambiguous failures too; do not silently discard | `src/extract/run.py` + offline tests | none during implementation | done 2026-11-11 ([entry](../../worklog/paranxia919/1111.md), PR #130): built in M2-05.4 (`src/extract/run.py`, PR 32) and used unchanged in MS3: schema-validated output, quote grounding, 3 attempts per chunk, per-filing outputs with chunks, verdicts, rejected changes, cost and time; resumable, and a run under another config or prompt stops. No cache shared across runs (idempotency is per filing within a run) |
| M3-02.4 | Run capped batch extraction `ext_doc_v1_d25` over the claims of ADR-0020: the in-scope filings of the 300 added companies in the next processed run (75 companies per claimant, `data/extraction/claims_d25.csv`) and the filings of the 50 that `ext_doc_v1` did not extract (emilyyyliuu); one shard per claimant, the existing runner and runbook; preserve accession/source offsets and create-only run ids. Validate mapping to fiscal periods, units and comparison bases; unresolved fields feed review/indeterminate handling | `extractions/ext_doc_v1_d25/shard_K/` records, errors, manifest | **[SIDE EFFECT]** usage on the claimants' Claude school accounts (ADR-0017 A1, A4; $40 per added company, ADR-0020) and create-only bucket writes (ADR-0017 C1); approved in advance | done 2026-11-11 ([entry](../../worklog/paranxia919/1111.md), PR #130): five shards of `ext_doc_v1_d25`, 17,074 filings, 149,989 records, uploaded create-only (PRs #92, #90, #93, #91, #96); read by the label store (M3-01.11) |
| M3-02.5 | Compare frozen few-shot preprocessing with zero-shot and B0/B1 on the independent audit: forward-looking status and hard fields, validity, review rate, by source type, intervals, cost and latency. Keep all prompt variants tested | `docs/experiments/ms3-extraction.md` | capped API calls if not cached | cut 2026-11-11 (owner's decision, `docs/worklog/paranxia919/1111.md`): B0/B1 were cut by ADR-0011 (the extractor has no model baseline), and the zero-shot comparison cannot change any choice: the configuration is frozen and `ext_doc_v1`, `ext_doc_v1_d25` and `ext_doc_v1_d25b` are extracted with it. A few-shot vs zero-shot figure for the report can be made later on a small sample |
| M3-02.6 | Handoff: errors remaining, prompt/config selected, cache and manifest locations, integration with resolver audit. Freeze development choices before final outcome evaluation | README + run record | none | done 2026-11-11 ([entry](../../worklog/paranxia919/1111.md), PR #130): `src/extract/README.md`, "MS3 runs and handoff" |
| M3-02.7 | **Processed run with PR #97** (operator juyuanjuyuan, ADR-0017 A1; after PR #97 is merged): a new run id from the current raw state and `audit_20261030_r1`; 339 companies, the 11 `still_held` of the list held, the 298 of `proc_20261030_r2` unchanged. Commands and acceptance below | `processed/proc_<YYYYMMDD>_r1/`; `data_versions.yaml`, STATUS caveat 13 | **[SIDE EFFECT]** create-only bucket write under a new `processed/` run id (ADR-0017 C1, approved in advance); no API spend | done 2026-11-04: `proc_20261104_r1` (`docs/worklog/juyuanjuyuan/1104.md`, PR #101) |
| M3-02.8 | **Config and shard for `ext_doc_v1_d25b`** (juyuanjuyuan; needs M3-02.7): config, one shard over the 41 companies' in-scope filings only, runbook section; in the run's PR | `src/extract/config/extraction_d25b.yaml`, `data/extraction/shards_d25b.json` and `shards_d25b/`, a `scripts/d25_shards.py` option, `docs/extraction/d25_runbook.md` section | none | done 2026-11-04: 2,860 filings, 41 companies (`docs/worklog/juyuanjuyuan/1104.md`, PR #101) |
| M3-02.9 | **Extract the 41 companies** (`ext_doc_v1_d25b`, needs M3-02.8): juyuanjuyuan runs all 41 as shard 1 with the runbook (decided by juyuanjuyuan 2026-11-04: one runner instead of the four claimants); pack, upload | `extractions/ext_doc_v1_d25b/shard_1/` records, manifest | **[SIDE EFFECT]** usage on juyuanjuyuan's Claude school account, about USD 755 at list price in all (estimate), cap USD 40 per company (ADR-0020 item 6: first extraction of added companies, approved in advance); create-only upload (ADR-0017 C1) | done 2026-11-05: 2,860 / 2,860 ok, 17,610 records, USD 707.39; uploaded and checked (`docs/worklog/juyuanjuyuan/1105.md`, PR #101) |
| M3-02.10 | The 11 companies held for D7 (ESS, FCFS, FF, GNE, IPAR, KNDI, MANH, MGPI, NPO, PDLI, SRNE): extract each once a processed run brings it back, the same way as M3-02.7 to .9 under a new run id | `extractions/ext_doc_v1_d25c/`, `extractions/ext_doc_v1_d25d/` | as M3-02.9 | done 2026-11-23. 6 companies 2026-11-21 ([entry](../../worklog/longtimenos/1121.md), PR #201): `proc_20261120_r1` (ADR-0030's R2 guard) brought back ESS, FCFS, IPAR, KNDI, MANH and NPO; `ext_doc_v1_d25c` (`config/extraction_d25c.yaml`), 569 of 569 filings ok, 4,771 records, USD 111.99 at list price, uploaded create-only to `extractions/ext_doc_v1_d25c/shard_1/` and checked against the local files. The last 5 2026-11-23 ([entry](../../worklog/longtimenos/1123.md), PR #204): `proc_20261122_r1` (ADR-0046) brought back FF, GNE, MGPI, PDLI and SRNE; `ext_doc_v1_d25d` (`config/extraction_d25d.yaml`), 342 of 342 filings ok, 1,302 records, USD 49.47 at list price, uploaded create-only to `extractions/ext_doc_v1_d25d/shard_1/` and checked against the local files |

### The re-run of the 41 companies PR #97 brings back (M3-02.7 to M3-02.10, planned 2026-11-04)

**Why they must run.** The 52 companies `proc_20261030_r2` held are absent from every table of the published processed run, so no
extraction shard has a filing of theirs and the resolver can give none of their claims a verdict. The causes were in `src/process`, not in
`raw/` (PR #97's table: a `KeyError` in the xbrl stage, MD&A layouts the locator missed, MD&A in an Exhibit 13 that `raw/` does not store,
image-only 8-K releases, acceptance times 1-5 days after the filing date, gross losses and quarter-vs-YTD mismatches that the D7 gates
rejected for the whole company). So nothing is re-ingested and the audit run `audit_20261030_r1` still applies; the chain from `process`
on runs once: a new processed run (M3-02.7), the first extraction of these companies (M3-02.8, .9), the resolver (M3-01.11), then the
consumers of the labels (M3-04 training set, M3-03 pipeline input, M3-05 API data), which pick up the new label run id.

**Who, which companies.** By CIK in `docs/evidence/d25_run/proc_20261030_r2_held_after_pr97.csv` (52 rows: claimant, r2 gate, what PR #97
does, `after_pr97` = `recovered` 41 / `still_held` 11, raw filing counts, cost estimate). By claimant of `claims_d25.csv`; juyuanjuyuan runs
all 41 in one shard (decided by juyuanjuyuan on 2026-11-04, for speed: one machine, one config, one upload; ADR-0017 A1 splits extraction
by company claims, and the owner who revised A1 sets that aside for this run only; the USD 40 per company cap is unchanged):

| Claimant | Companies (ticker_2015) | Raw filings: all (10-K / 10-Q / 8-K) | Estimate, USD at list price |
|---|---|---|---|
| longtimenos | ACTG AVP CINF FCSC HIG NBL PDVW PN RES THG UTL (11) | 718 (95 / 279 / 344) | 209 |
| juyuanjuyuan | AMRK BKS IMDZ NTRS ORC PRFT SNBC SRE TASR ZIOP (10) | 682 (85 / 245 / 352) | 175 |
| ewu18 | ASH ATRI FFNW FWRD LIND PGR RPM TRXC (8) | 679 (82 / 238 / 359) | 161 |
| paranxia919 | CALM CFNB CSBK FCEL FMBI FTK HTZ IRC PNC SEB TBNK VZ (12) | 822 (97 / 282 / 443) | 211 |
| | 41 | 2,901 (359 / 1,044 / 1,498) | 755 |

Raw counts are from `raw/edgar/` (the operator's inventory of the 2026-10-30 state); the in-scope filings will be fewer (34 Exhibit 13
10-Ks, ORC's 2021 10-K and 4 image-only 8-Ks go out of scope under PR #97; filings without a fiscal year are left out by the runner). The
estimate is raw count x mean reported cost per filing of shard 2 of `ext_doc_v1_d25` by form and FF12 Money / other (10-K 0.27 / 0.50,
10-Q 0.20 / 0.36, 8-K 0.17 / 0.34). Estimated over USD 40: ORC 48, PNC 46; next THG 37, CINF 35, HIG 35, PGR 33, NTRS 33, ACTG 32.

**M3-02.7, processed run (operator).** On `main` with PR #97 merged, on the operator's machine (raw cache present):
```bash
uv run --project src/process pytest tests/process -q
uv run --project src/process python -m src.process.run --stage all --run-id proc_<YYYYMMDD>_r1 --workers 10
uv run --project src/process python -m src.process.run --stage upload --run-id proc_<YYYYMMDD>_r1   # after the checks below
```
Acceptance, before the upload:
- it selects `audit_20261030_r1` by raw digest; if no audit run matches, `raw/` changed since 2026-10-30: stop (a new audit run first);
- every gate passes; `qc/held_companies.csv` holds exactly the 11 `still_held` CIKs of the list (11 of 350, under `max_held_share`);
- the 298 companies of `proc_20261030_r2` are unchanged: their rows of `filings` (r2's columns), `sentences` and `fin_periods`, and their
  text files, equal r2's (`--compare-with` needs identical inputs, so compare per CIK); a difference stops the run, because it would mean
  re-extracting or re-resolving published companies, which ADR-0017 A2 approves separately;
- the 41 are present; the quarantined fiscal years are the 8 PR #97 lists (AVP 2020, UTL 2017, HIG 2026, ZIOP 2024, TBNK 2017, AMRK 2026,
  HTZ 2019, ASH 2016); the per-company count of in-scope filings is recorded.

It writes only `processed/<new run id>/` (create-only, read back); `proc_20261030_r2` stays, and `ext_doc_v1_d25` keeps pointing at it;
`annotations/seed_v0/` is not written (not a run over exactly the 50). No API spend; `proc_20261030_r2` took 11 minutes to run and 5 to
upload on the operator's machine.

**M3-02.8, config and shard (juyuanjuyuan).** In the run's PR, from the M3-02.7 run:
- `src/extract/config/extraction_d25b.yaml`: `extraction_d25.yaml` with only these changed: `run_id: ext_doc_v1_d25b`, `processed_run` and
  `cache_dir` (the M3-02.7 run), `shards.file: data/extraction/shards_d25b.json`, `shards.n: 1` with assignee 1 juyuanjuyuan,
  `upload.prefix: extractions/ext_doc_v1_d25b/`, `upload.approved_by`. Model, prompts, examples, verifier and runner are unchanged, so under
  ADR-0017 A2 it is a new run id without a comparison run.
- `scripts/d25_shards.py`: an option that leaves out every accession already in `shards_v1.json` or `shards_d25.json`, and stops if a
  remaining in-scope filing belongs to a company outside the 41 (that would be a changed filing of a published company).
- `docs/extraction/d25_runbook.md`: a section for `ext_doc_v1_d25b` (config, cache directory, the one shard, upload prefix).
- Acceptance: the shard file covers the 41 recovered CIKs (any with no in-scope filing listed), no accession overlaps `shards_v1.json` or
  `shards_d25.json`, `preflight ok`, `uv run --project src/extract pytest tests/extract -q` passes (skips quoted).

**M3-02.9, the shard (juyuanjuyuan).** The `ext_doc_v1_d25` runbook with `--config src/extract/config/extraction_d25b.yaml`: download the
four files of the processed run into the config's `cache_dir`, `preflight`, `run --shard 1 --handle juyuanjuyuan`, `status`, the hourly USD 40
check over `ingest_outputs/extractions/ext_doc_v1_d25b/shard_1/*.json`, `pack`, `upload` (create-only to
`gs://claimledger/extractions/ext_doc_v1_d25b/shard_1/`). The work log entry, written first, records the `status` and `pack` numbers, the
records sha256, the per-company cost table and the bucket listing.

**Cost and approval.** The extraction is the first extraction of 41 added companies of ADR-0020: none has a filing in `ext_doc_v1_d25`, so
their USD 40 each (ADR-0020 item 6, ADR-0017 A3) is unused, and the standing exception of AGENTS.md 6.3 covers it: up to USD 1,640 at
list price, about USD 755 expected, as usage on juyuanjuyuan's school account (not money spent, ADR-0017 A4). It is not a re-extraction of existing
companies: the 298 published companies' inputs do not change (M3-02.7 checks it), so no `ext_doc_v1_d25` record is redone. Not covered:
a company over USD 40 (reported to juyuanjuyuan, the run continues as in the runbook, juyuanjuyuan decides whether to keep its records),
and any re-extraction of the 298 (separate approval, ADR-0017 A2). The processed run and the resolver have no API cost.

**Order and dates.** PR #97 merged -> M3-02.7 -> M3-02.8 -> M3-02.9 (one shard, at most 2,901 filings; shard 2 of `ext_doc_v1_d25` ran
4,363 filings in 36 hours on the same account with `runner.workers` 1, so about a day) -> M3-01.11. Target: the shards uploaded by 2026-11-07 so
the label store has the 41 before the code freeze (2026-11-09). If they are not, the MS3 label store goes without them, reported as missing
like the 11, and they join in MS4.

## Acceptance

- Every published proposition is tied to source text and extraction configuration; invalid/ambiguous rows have explicit reasons.
- No audit example is in the few-shot prompt. No later reported outcome is passed to extraction or used to choose held-out prompts.
- Offline tests exercise schema, cache identity, retry/error handling; counts/skips recorded. Batch calls and publication happen only under stated caps.
- Extraction improvement is measured as preprocessing quality, not claimed as a trained-model contribution.
- Re-run of the 41 (M3-02.7 to .9): the processed run holds exactly the 11 and leaves the 298 unchanged; `ext_doc_v1_d25b` has one shard
  over the 41 only, every filing `ok`, uploaded create-only with the per-company cost table in the runner's entry.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Candidate scope captures the guidance needed for labels | inspect random non-candidate sentences; report sampling limitations and cost of expansion |
| 2 | Prompt/context reliably maps target fiscal periods | hard-field audit and resolver review sample |
| 3 | Provider quota and price fit D5 | measured tokens/cost from pilot; stop at cap |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D5 inference | provider/model, batching, cost cap | decided 2026-10-27 (ADR-0017 A1-A4): the frozen `ext_doc_v1` configuration on the team's Claude school accounts, split by company claims (each claimant's own accounts and agent); a change of model, prompt, examples or runner is a new run id, compared first on the same sample | caps at list price: $40 per added company (ADR-0020, 2026-10-29), $40 per quarter for new filings; a full re-extraction is approved separately |
| D17 outputs | separate extractions prefix; derived prefix | decided 2026-10-27: separate `extractions/` prefix (ADR-0017 C2) | schema contract unchanged; create-only writes by the pipeline approved in advance (C1) |
| When the 41 come back (M3-02.7) | a processed run now with PR #97 (D7 still open, literal rule as in r2); wait for D7 and bundle it (M3-01.1) | now: D7 is not decided and the code freeze is 2026-11-09 | the 11 stay held; D7, if it changes `fin_periods`, is a later run id; process owner (juyuanjuyuan) decides |
| How the 41's records are stored | new run id `ext_doc_v1_d25b` (own config and prefix); shards 6-9 under `ext_doc_v1_d25` | new run id: the config's processed run changes, and a config change means a new run id (`extraction_d25.yaml` header) | the resolver reads three extraction runs (`ext_doc_v1`, `ext_doc_v1_d25`, `ext_doc_v1_d25b`) |
| Companies over USD 40 (estimated ORC 48, PNC 46) | as in `ext_doc_v1_d25`: report, continue, keep or drop after; skip their remaining filings (a shard-list PR); approve a higher cap now | as in `ext_doc_v1_d25` | juyuanjuyuan decides (ADR-0020 item 6); the seven companies over USD 40 in `ext_doc_v1_d25` (IRM; BAC, PRU, WPC; LNC, WEC; BBT; USD 41.84 to 82.14) ran to the end |
| CALM's 17 and ORC's 8 recovered 10-Qs laid out a few words per block | extract them as they are; leave them out of the shard list | extract (about USD 5); the records are few | a real fix is an `htmltext` change for every filing, a later processed run |

## Risks and fallbacks

- Provider drift: version every response/config, compare on development audit and publish a new run; keep earlier cache intact.
- Invalid inputs produce incorrect XBRL labels. Use review/indeterminate reasons and retain coverage counts.
- The first development label store can use resolver v0 and MS2 validated extractions; it need not wait for the full batch.
- The 41 are not random (banks and insurers with Exhibit 13 annual reports, filers with XBRL range errors): until M3-02.9 is in the label
  store, anything counted over the 350 says they are missing; 8 of their 10-K MD&As stay unextracted (Exhibit 13 is not in `raw/`; adding
  it is an ingest change).

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | juyuanjuyuan (team decision; agent session) | modify | Current state: M2-04/M2-05 closed without a human audit or verification of the extraction output (ADR-0010 rejected). Tasks unchanged: whether M3-02.2 and .5 keep an independent extraction quality set is for this plan's owner and audit. |
| 2026-10-27 | juyuanjuyuan (team decision; agent session) | modify | Current state and the D5 and D17 rows: decided by ADR-0017 (accepted 2026-10-27; A1 revised by the owner 2026-10-28 to company claims like the `ext_doc_v1` shards). Tasks unchanged; M3-02.4 over existing filings still needs its own approval (A2). |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | follow | Owner assigned by the team: paranxia919. Tasks, dates and dependencies unchanged; status stays `proposed` until the plan is audited. |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | modify | D25 decided (ADR-0020): current state replaced (the `ext_doc_v1_d25` scope and claims); D5 cap per added company $40; M3-02.4 replaced in place (`ext_doc_v1_d25` over those claims, approvals from ADR-0017 and ADR-0020). Other tasks and dates unchanged. |
| 2026-11-04 | juyuanjuyuan (agent session, PR #100) | modify | Current state: the five `ext_doc_v1_d25` shards uploaded; 52 claimed companies held. Added M3-02.7 to M3-02.10 and their section (the re-run of the 41 companies PR #97 brings back: processed run, `ext_doc_v1_d25b`, the 11 left for D7), an acceptance item, a risk and four decisions. M3-02.4's status is left to the owner. Header fields other than `updated` unchanged. Needs the owner's (paranxia919) audit. |
| 2026-11-04 | juyuanjuyuan (agent session, PR #100) | modify | M3-02.8 and M3-02.9: juyuanjuyuan runs all 41 companies in one shard instead of the four claimants (juyuanjuyuan's decision, for speed; ADR-0017 A1's split by company claims set aside for this run only, cap unchanged). Needs the owner's (paranxia919) audit. |
| 2026-11-04 | juyuanjuyuan (agent session, PR #101) | follow | M3-02.7 and M3-02.8 done (`proc_20261104_r1`; `ext_doc_v1_d25b` config and shard, 2,860 filings); M3-02.9 in progress. Plan header unchanged. |
| 2026-11-05 | juyuanjuyuan (agent session, PR #101) | follow | M3-02.9 done: `ext_doc_v1_d25b` shard 1 uploaded to `extractions/ext_doc_v1_d25b/shard_1/` (2,860 filings, 17,610 records, USD 707.39; HIG, PNC and CINF over USD 40, run to the end by the owner's decision). Plan header unchanged. |
| 2026-11-11 | paranxia919 (owner; agent session) | modify | M3-02.5 cut (ADR-0011; frozen configuration, all runs extracted). M3-02.2 deferred to MS4 next to M4-02.4 (only route to an extraction accuracy figure, ADR-0016). Plan header, dates and dependencies unchanged. |
| 2026-11-11 | paranxia919 (owner; agent session) | follow | Close-out: .1, .3, .4 and .6 done against what was delivered (what .1 and .3 do not record is in their rows); Current state replaced; status `in-progress` (.2 deferred to MS4, .10 waits for D7). Dates and dependencies unchanged. |
| 2026-11-12 | longtimenos (team decision; agent session) | modify | M3-02.2 (deferred to MS4) cut: the team dropped human checks in the data part and ADR-0016 is rejected; reports give the extraction's automated checks. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-21 | longtimenos (agent session, PR #201) | follow | M3-02.10 in progress: `ext_doc_v1_d25c`, the 6 companies `proc_20261120_r1` brought back, extracted and uploaded; 5 companies stay held. Current state replaced. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-23 | longtimenos (agent session, PR #204) | modify | M3-02.10 done: `ext_doc_v1_d25d`, the 5 companies `proc_20261122_r1` brought back, extracted and uploaded. Every task is done or cut, so the plan is `done` (index and roadmap rows updated). Current state replaced. Owner, dates and dependencies unchanged. |
